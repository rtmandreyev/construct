"""Every command and every Hermes tool that can start an outside program (a headless browser, ffmpeg, FreeCAD,
Blender, NetLogo) is asked about first and refused in a scheduled run.

The code is read, not run: each place that starts a program is found (subprocess and os calls in the engine and the
plugin), each command (studio.run's branches) and each tool (the plugin's handlers, the child ops and the commands
they run) is followed through the functions it calls, and what it can reach is held to programs.py, the engine's
table, and to the Hermes plugin's programs_for. A new command, option or launch site that starts a program without
being declared fails here. NetLogo is the plugin's own (netlogo_child.py runs it), so it is checked for the tools only.
"""

import ast
import importlib.util
import sys
import tempfile
import unittest
from collections import deque
from pathlib import Path

from . import programs, studio

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PLUGIN = ROOT / "hosts" / "hermes" / "construct"
NETLOGO = "netlogo"

# Every place in the engine and the plugin that starts a process, by (module, function): the program it starts, or
# None with why it is not one the user is asked about. A launch site missing here fails the test.
SITES = {
    ("render", "Browser.__init__"): programs.BROWSER,
    ("render", "encode_video"): programs.FFMPEG,
    ("film_audio", "_decode"): programs.FFMPEG,
    ("compact", "Previews.make"): programs.FFMPEG,
    ("freecad", "make"): programs.FREECAD,
    ("export", "via_blender"): programs.BLENDER,
    ("studio", "run"): programs.BLENDER,            # netlogo-film's branch (the only launch in studio.run)
    ("p.netlogo_child", "run_model"): NETLOGO,
    ("render", "kill_helpers"): None,               # `ps`, to find a closed browser's leftover helpers
    ("scheduler", "reading"): None,                 # `vm_stat` and `sysctl`: the machine's memory
    ("portable", "engine_commit"): None,            # `git rev-parse` of the engine's own checkout
    ("mcp_server", "_run"): None,                   # Construct itself (the MCP server's child); not in the plugin
    ("p.runtime", "run_child"): None,               # Construct itself, the plugin's child
    ("p.jobs", "start"): None,                      # Construct itself, the plugin's child, as a background job
    ("p.stock", "fetch_gallery"): None,             # curl: a gallery download, asked about on its own (always)
}
# Functions that reach a program only when a parameter is true: `if`s on it are left out of a call that does not set
# it (a constant false, or not given), and a call that passes the caller's own parameter carries the caller's state.
GUARDS = {("evidence", "trace_findings"): "verify", ("audit", "audit"): "verify_traces",
          ("diagnose", "diagnose"): "verify_traces", ("diagnose", "diagnose_text"): "verify_traces"}
LAUNCH = {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"}

# The calls that make each tool start what it can: together they must ask about every program the tool can reach.
TOOL_ARGS = {
    "construct_build": [{}],
    "construct_review": [{}],
    "construct_film": [{}],
    "construct_world": [{"op": "new"}],
    "construct_inspect": [{"board": True}],
    "construct_export": [{"format": f} for f in ("fbx", "usd", "usdz", "fcstd", "step")],
    "construct_netlogo_run": [{"model": "Fireflies"}],
    "construct_netlogo_draw": [{}],
}


class Module:
    def __init__(self, name, path, package):
        self.name, self.package = name, package
        self.tree = ast.parse(path.read_text(encoding="utf-8"))
        self.defs, self.classes = {}, {}
        for n in self.tree.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.defs[n.name] = n
            elif isinstance(n, ast.ClassDef):
                methods = [m for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
                self.classes[n.name] = [m.name for m in methods]
                for m in methods:
                    self.defs[n.name + "." + m.name] = m
        self.aliases = self.imports(self.tree)

    def imports(self, node):
        """{local name: ("mod", module) or ("obj", module, name)} for the Construct modules imported in node."""
        out = {}
        for n in ast.walk(node):
            if not isinstance(n, ast.ImportFrom):
                continue
            module = n.module or ""
            if module.split(".")[0] == "construct_hologram":
                prefix, module = "", module[len("construct_hologram"):].lstrip(".")
            elif n.level >= 1:
                prefix = self.package
            else:
                continue
            for a in n.names:
                if module:
                    out[a.asname or a.name] = ("obj", prefix + module.split(".")[-1], a.name)
                else:
                    out[a.asname or a.name] = ("mod", prefix + a.name)
        return out


def _launches(node):
    for n in ast.walk(node):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name):
            v, a = n.func.value.id, n.func.attr
            if (v == "subprocess" and a in LAUNCH) or (v == "os" and (a in ("system", "popen") or
                                                                      a.startswith(("exec", "spawn", "posix_spawn")))):
                yield n


def _selected(test, attr):
    """The words an `if` on args.command (attr "command") or on op (attr "op") selects."""
    out = set()
    for n in ast.walk(test):
        if not isinstance(n, ast.Compare):
            continue
        left = n.left
        if not ((isinstance(left, ast.Attribute) and left.attr == attr) or (isinstance(left, ast.Name) and left.id == attr)):
            continue
        for op, c in zip(n.ops, n.comparators):
            if isinstance(op, ast.Eq) and isinstance(c, ast.Constant):
                out.add(c.value)
            elif isinstance(op, ast.In) and isinstance(c, (ast.Tuple, ast.List, ast.Set)):
                out |= {e.value for e in c.elts if isinstance(e, ast.Constant)}
    return out


class Code:
    """The engine's and the plugin's modules, read."""

    def __init__(self):
        self.mods = {}
        for p in sorted(HERE.glob("*.py")):
            if not p.name.startswith("test_"):
                self.mods[p.stem] = Module(p.stem, p, "")
        for p in sorted(PLUGIN.glob("*.py")):
            self.mods["p." + p.stem] = Module("p." + p.stem, p, "p.")
        self._memo = {}

    def resolve(self, mod, local, cls, expr, own=()):
        if isinstance(expr, ast.Name):
            if expr.id in own:   # a local variable of that name (netlogo_child.draw's `run`), not the function
                return None
            if expr.id in mod.defs or expr.id in mod.classes:
                return (mod.name, expr.id)
            a = local.get(expr.id)
            if a and a[0] == "obj":
                return (a[1], a[2])
        elif isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
            v = expr.value.id
            if v in ("self", "cls") and cls:
                return (mod.name, cls + "." + expr.attr)
            a = local.get(v)
            if a and a[0] == "mod":
                return (a[1], expr.attr)
            if v in mod.classes:
                return (mod.name, v + "." + expr.attr)
        return None

    def expand(self, target):
        """A def, or every method of a class (made: its __init__ runs; used: any method may)."""
        if target is None or target[0] not in self.mods:
            return []
        m, q = self.mods[target[0]], target[1]
        if q in m.classes:
            return [(m.name, q + "." + x) for x in m.classes[q]]
        return [target] if q in m.defs else []

    def body(self, mod, node, cls=None, guard=None, on=True, scope=None):
        """What a body can call, [((module, def), guard on)], and the launch sites in it. `scope`: the function the
        body is part of (its local names hide the module's)."""
        local = dict(mod.aliases)
        local.update(mod.imports(node))
        own = _locals(scope or node)
        nodes, todo = [], [node]
        while todo:   # the body, without the `if`s on a guard that is off
            n = todo.pop()
            nodes.append(n)
            if not on and guard and isinstance(n, ast.If) and \
                    any(isinstance(x, ast.Name) and x.id == guard for x in ast.walk(n.test)):
                todo.append(n.test)
                todo.extend(n.orelse)
                continue
            todo.extend(ast.iter_child_nodes(n))
        kept = set(map(id, nodes))
        out, called = [], set()
        for n in nodes:
            if isinstance(n, ast.Call):
                called.add(id(n.func))
                for t in self.expand(self.resolve(mod, local, cls, n.func, own)):
                    g, state = GUARDS.get(t), True
                    if g:
                        kw = next((k.value for k in n.keywords if k.arg == g), None)
                        if kw is None or (isinstance(kw, ast.Constant) and not kw.value):
                            state = False
                        elif isinstance(kw, ast.Name) and kw.id == guard:
                            state = on
                    out.append((t, state))
        for n in nodes:   # a function passed on, not called here: it may be called
            if id(n) not in called and isinstance(n, (ast.Name, ast.Attribute)) and \
                    not (isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)):
                out += [(t, True) for t in self.expand(self.resolve(mod, local, cls, n, own))]
        return out, [s for s in _launches(node) if id(s) in kept]

    def reach(self, starts, skip=(("studio", "run"),)):
        """{program: the chain of calls to it} from starts [((module, def), guard on)]."""
        found, seen = {}, set()
        todo = deque((s, [s[0]]) for s in starts)
        while todo:
            key, chain = todo.popleft()
            if key in seen or key[0] in skip:
                continue
            seen.add(key)
            (mn, q), on = key
            mod = self.mods[mn]
            calls, launches = self.body(mod, mod.defs[q], q.split(".")[0] if "." in q else None,
                                        GUARDS.get((mn, q)), on)
            if launches and SITES.get((mn, q)):
                found.setdefault(SITES[(mn, q)], chain)
            todo += [(c, chain + [c[0]]) for c in calls]
        return found

    def commands(self):
        """{command: {program: chain}} for every branch of studio.run."""
        st = self.mods["studio"]
        run = st.defs["run"]
        out = {c: {} for c in studio.COMMANDS}
        for n in ast.walk(run):
            if not isinstance(n, ast.If):
                continue
            words = _selected(n.test, "command")
            if not words:
                continue
            block = ast.Module(body=n.body, type_ignores=[])
            calls, launches = self.body(st, block, scope=run)
            found = self.reach(calls)
            if launches:
                found.setdefault(SITES[("studio", "run")], [("studio", "run")])
            for w in words:
                for p, chain in found.items():
                    out.setdefault(w, {}).setdefault(p, chain)
        return out

    def handler(self, tool):
        for mod in self.mods.values():
            if not mod.name.startswith("p."):
                continue
            for q, d in mod.defs.items():
                for dec in getattr(d, "decorator_list", []):
                    if isinstance(dec, ast.Call) and dec.args and isinstance(dec.args[0], ast.Constant) and \
                            dec.args[0].value == tool:
                        return (mod.name, q)
        return None

    def runs(self, key):
        """The child ops and the commands a plugin function starts, and the options it can give them: ({op},
        {command}, {option})."""
        mod = self.mods[key[0]]
        node = mod.defs[key[1]]
        local = dict(mod.aliases)
        local.update(mod.imports(node))
        ops, cmds = set(), set()
        flags = {n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str) and
                 n.value.startswith("--")}

        def command_of(lst):
            if isinstance(lst, ast.List) and lst.elts and isinstance(lst.elts[0], ast.Constant) and \
                    lst.elts[0].value in studio.COMMANDS:
                cmds.add(lst.elts[0].value)
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                t = self.resolve(mod, local, None, n.func)
                if t == ("p.runtime", "run_child") and n.args and isinstance(n.args[0], ast.Constant):
                    ops.add(n.args[0].value)
                    if n.args[0].value == "cli" and len(n.args) > 1 and isinstance(n.args[1], ast.Constant):
                        cmds.add(n.args[1].value)
                    for a in n.args[1:]:
                        command_of(a)
                elif t == ("p.jobs", "start") and len(n.args) > 1 and isinstance(n.args[1], ast.Constant):
                    ops.add(n.args[1].value)
                    for a in n.args[2:]:
                        command_of(a)
            elif isinstance(n, (ast.Assign, ast.AugAssign)):
                targets = n.targets if isinstance(n, ast.Assign) else [n.target]
                if any(isinstance(t, ast.Name) and t.id == "argv" for t in targets):
                    for v in ast.walk(n.value):
                        command_of(v)
        return ops, cmds, flags

    def tool(self, name, by_command):
        """{program: chain} a tool can start: through the plugin's functions, the child ops and the commands."""
        start = self.handler(name)
        assert start, "no handler for %s" % name
        found, seen, todo = {}, set(), deque([(start, [start])])
        while todo:
            key, chain = todo.popleft()
            if key in seen:
                continue
            seen.add(key)
            mod = self.mods[key[0]]
            calls, launches = self.body(mod, mod.defs[key[1]], key[1].split(".")[0] if "." in key[1] else None)
            if launches and SITES.get(key):
                found.setdefault(SITES[key], chain)
            todo += [(c, chain + [c]) for c, _ in calls if c[0].startswith("p.") and c[0] not in
                     ("p.child", "p.netlogo_child")]
            for c, on in calls:   # the engine in Hermes's process (none expected)
                if not c[0].startswith("p."):
                    for p, ch in self.reach([(c, on)]).items():
                        found.setdefault(p, chain + ch)
            ops, cmds, flags = self.runs(key)
            for op in ops:
                for p, ch in self.op(op, by_command).items():
                    found.setdefault(p, chain + ["op %s" % op] + ch)
            for c in cmds:
                for p, ch in _given(by_command.get(c, {}), c, flags).items():
                    found.setdefault(p, chain + ["construct %s" % c] + ch)
        return found

    def op(self, op, by_command):
        """{program: chain} a child op can start."""
        if op in ("cli", "job"):
            return {}
        if op.startswith("netlogo-"):
            nc = self.mods["p.netlogo_child"]
            starts = []
            for n in ast.walk(nc.defs["run"]):
                if isinstance(n, ast.If) and op in _selected(n.test, "op"):
                    starts += self.body(nc, ast.Module(body=n.body, type_ignores=[]), scope=nc.defs["run"])[0]
            assert starts, "netlogo_child.run has no branch for %s" % op
        else:
            assert op in self.mods["p.child"].defs, "child.py has no function for op %s" % op
            starts = [(("p.child", op), True)]
        found = {}
        for (key, on) in starts:
            for p, ch in self.reach([(key, on)], skip=(("studio", "run"), ("p.child", "run"))).items():
                found.setdefault(p, ch)
        for key, _ in starts:   # a child op that runs a command (child.build: `construct build`)
            _, cmds, flags = self.runs(key)
            for c in cmds:
                for p, ch in _given(by_command.get(c, {}), c, flags).items():
                    found.setdefault(p, [key, "construct %s" % c] + ch)
        return found


def _locals(fn):
    """The names a function assigns (its parameters too): inside it, these are not the module's functions."""
    out = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        elif isinstance(n, ast.arg):
            out.add(n.arg)
    return out


def _given(found, command, flags):
    """What a command reaches when it is run only with `flags`: a program the table starts only on a flag (check's
    --verify-traces) is left out when the caller never writes that flag. A condition on a value (export's --format
    or --out) is kept: the value is the caller's."""
    out = dict(found)
    for p in found:
        entries = [when for progs, when in programs.RUNS.get(command, ()) if p in progs]
        if entries and all(when and all(v is True for v in when.values()) and not set(when) & flags
                           for when in entries):
            out.pop(p)
    return out


def _sample(command, when):
    """A command line that meets an entry's condition."""
    argv = [command, "scene.json"]
    for option, values in (when or {}).items():
        if values is True:
            argv.append(option)
        elif option == "--out":
            argv += [option, "model." + values[0]]
        else:
            argv += [option, values[0]]
        break
    return argv


def _chain(chain):
    return " -> ".join(c if isinstance(c, str) else "%s.%s" % c for c in chain)


class FakeContext:
    def __init__(self):
        self.cron = None

    def current_cron_execution(self):
        return self.cron


class OutsidePrograms(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.code = Code()
        cls.by_command = cls.code.commands()
        cls.tmp = tempfile.TemporaryDirectory()
        spec = importlib.util.spec_from_file_location("construct_plugin_programs_test", PLUGIN / "__init__.py",
                                                      submodule_search_locations=[str(PLUGIN)])
        cls.plugin = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.plugin
        spec.loader.exec_module(cls.plugin)
        cls.plugin.runtime.configure(data=Path(cls.tmp.name) / "data", config=lambda key, default=None: default)
        cls.ctx = FakeContext()
        cls.gate = staticmethod(cls.plugin.make_gate(cls.ctx))
        cls.names = {programs.BROWSER: cls.plugin.BROWSER, programs.FFMPEG: cls.plugin.FFMPEG,
                     programs.FREECAD: cls.plugin.FREECAD, programs.BLENDER: cls.plugin.BLENDER, NETLOGO: cls.plugin.NETLOGO}

    @classmethod
    def tearDownClass(cls):
        sys.modules.pop("construct_plugin_programs_test", None)
        cls.tmp.cleanup()

    def asked(self, tool, args, wanted):
        """The gate asks about every program in `wanted` (display names) for this call, and refuses it unattended."""
        got = self.plugin.programs_for(tool, args)
        self.assertTrue(got, "programs_for(%r, %r) returns nothing; it can start %s" % (tool, args, ", ".join(wanted)))
        self.assertFalse(set(wanted) - set(got), "%s %r: programs_for says %s, it can start %s"
                         % (tool, args, got, wanted))
        ask = self.gate(tool_name=tool, args=args)
        self.assertEqual((ask or {}).get("action"), "approve", (tool, args, ask))
        self.ctx.cron = object()
        try:
            self.assertEqual((self.gate(tool_name=tool, args=args) or {}).get("action"), "block", (tool, args))
        finally:
            self.ctx.cron = None

    def test_every_place_that_starts_a_program_is_known(self):
        found = set()
        for mod in self.code.mods.values():
            for q, d in mod.defs.items():
                if any(True for _ in _launches(d)):
                    found.add((mod.name, q))
                    self.assertIn((mod.name, q), SITES, "%s.%s starts a process: name it in SITES (the program it "
                                                        "starts, or None and why the user is not asked)" % (mod.name, q))
        self.assertEqual(sorted(set(SITES) - found), [], "SITES names places that start nothing now")

    def test_the_table_is_what_the_commands_reach(self):
        for c in programs.RUNS:
            self.assertIn(c, studio.COMMANDS, "programs.RUNS names %s, not a command" % c)
        for c, found in sorted(self.by_command.items()):
            declared = {p for progs, _ in programs.RUNS.get(c, ()) for p in progs}
            for p in sorted(set(found) - declared):
                self.fail("construct %s can start %s (%s), and programs.RUNS does not say so"
                          % (c, p, _chain(found[p])))
            for p in sorted(declared - set(found)):
                self.fail("programs.RUNS says construct %s starts %s; nothing it runs does" % (c, p))
        # the reviewer's cases, by name
        for c, p in (("board", "browser"), ("compact", "ffmpeg"), ("compact", "browser"), ("trace-photo", "browser"),
                     ("export", "blender"), ("review", "browser"), ("video", "ffmpeg"), ("freecad", "freecad"),
                     ("netlogo-film", "blender"), ("rounds", "browser"), ("check", "browser")):
            self.assertIn(p, self.by_command[c], c)

    def test_every_command_that_starts_a_program_is_asked_about(self):
        commands = self.plugin.tools.COMMANDS
        self.assertFalse(set(commands) - set(studio.COMMANDS), "construct_command runs commands this test cannot read")
        for c in sorted(commands | set(self.plugin.tools.NETWORK)):
            for progs, when in programs.RUNS.get(c, ()):
                with self.subTest(command=c, when=when):
                    self.asked("construct_command", {"argv": _sample(c, when)}, [self.names[p] for p in progs])
        # a command line that starts nothing is let through, and an option that starts a program is read
        self.assertEqual(self.plugin.programs_for("construct_command", {"argv": ["export", "s.json", "--out", "m.glb"]}), [])
        self.assertEqual(self.plugin.programs_for("construct_command", {"argv": ["check", "s.json", "--json"]}), [])
        for argv in (["export", "s.json", "--out", "m.USDZ"], ["export", "s.json", "--format=fbx", "--out", "m"],
                     ["export", "s.json", "--out=m.usd"]):
            self.assertEqual(self.plugin.programs_for("construct_command", {"argv": argv}), [self.plugin.BLENDER], argv)
        self.assertEqual(self.plugin.programs_for("construct_command", {"argv": ["check", "--verify-traces", "s.json"]}),
                         [self.plugin.BROWSER])

    def test_every_tool_that_starts_a_program_is_asked_about(self):
        names = [t["name"] for t in self.plugin.schemas.TOOLS]
        for name in names:
            if name == "construct_command":   # any command: the test above
                continue
            found = self.code.tool(name, self.by_command)
            if not found:
                self.assertNotIn(name, TOOL_ARGS, "%s starts nothing now" % name)
                continue
            with self.subTest(tool=name):
                self.assertIn(name, TOOL_ARGS, "%s can start %s (%s): add the call that does to TOOL_ARGS and make "
                                               "programs_for say so" % (name, ", ".join(found), _chain(next(iter(found.values())))))
                said = set()
                for args in TOOL_ARGS[name]:
                    got = self.plugin.programs_for(name, args)
                    self.assertTrue(got, "programs_for(%r, %r) returns nothing" % (name, args))
                    said |= set(got)
                    self.asked(name, args, got)
                for p in sorted(found):
                    self.assertIn(self.names[p], said, "%s can start %s (%s); programs_for never says so"
                                  % (name, p, _chain(found[p])))
        # the reviewer's cases, by name
        self.asked("construct_inspect", {"board": True}, [self.plugin.BROWSER])
        self.assertEqual(self.plugin.programs_for("construct_inspect", {}), [])
        for fmt in ("fbx", "usd", "usdz"):
            self.asked("construct_export", {"format": fmt}, [self.plugin.BLENDER])
        self.assertEqual(self.plugin.programs_for("construct_export", {"format": "glb"}), [])

    def test_the_table_imports_nothing(self):
        # Hermes loads programs.py by path in its own process: nothing of the engine may come with it
        tree = ast.parse((HERE / "programs.py").read_text(encoding="utf-8"))
        self.assertFalse([n.lineno for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))])
        self.assertTrue(self.plugin._table() is not None)


if __name__ == "__main__":
    unittest.main()
