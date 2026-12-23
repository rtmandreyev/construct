"""Construct for Hermes: build constructs (animated, audited holographic models of real or invented things,
every part saying how it is known) with tools, and see them live in the chat.

The agent half registers the `construct_*` tools, the `construct` skill that teaches the craft, an optional
approval gate for the outside programs Construct runs (a headless browser, ffmpeg, FreeCAD, Blender), and
stops its background jobs when the plugin unloads. It also registers the /construct slash command. The Desktop half
(desktop/plugin.js) shows each built construct live in the chat (and glTF, STEP and kits in their own viewers), keeps
the Constructs page and the Learn page; its backend is dashboard/plugin_api.py.
"""

import hashlib
import json
from pathlib import Path

from . import commands, jobs, netlogo_tools, runtime, schemas, stock, tools, world_tools

HERE = Path(__file__).resolve().parent
SKILL = HERE / "skills" / "construct" / "SKILL.md"
SKILL_DESCRIPTION = ("Construct: research a thing and write one exact, checked description of it (named parts at real "
                     "sizes, how they fit, open and move, how each is known), then build from it with the construct_* "
                     "tools: a live hologram, glTF with joints, print, kit, CAD/STEP, films; edit by part id; NetLogo runs; "
                     "tutorials. Say 'make me a construct of …', 'make me a world of …', 'make me a measured world of …' "
                     "or 'then and now: …'.")

# The tools, schemas and commands live in the gateway's own process: an update on disk takes effect only when the
# gateway restarts (closing the Desktop app does not restart it). Seen in a Sol run: files of one version on disk,
# tools of an older one loaded. Each answer then says so.
_INPROCESS = ("__init__.py", "tools.py", "schemas.py", "commands.py", "world_tools.py", "scene_edit.py", "runtime.py",
              "usage.py")


def _stamp():
    out = {}
    for name in _INPROCESS:
        try:
            out[name] = (HERE / name).stat().st_mtime_ns
        except OSError:
            out[name] = None
    return out


_LOADED = _stamp()
STALE = ("the Construct plugin on disk is newer than the one this Hermes gateway loaded: restart the Hermes gateway "
         "for the update to take effect (closing and reopening the Desktop app does not restart it)")


def stale():
    """Whether the plugin's files changed on disk since the gateway loaded them."""
    return _stamp() != _LOADED


def _flagged(handler):
    """The tool's answer, with a note when the loaded plugin is older than the files on disk."""
    def run(args=None, **kw):
        out = handler(args, **kw)
        if not stale():
            return out
        try:
            doc = json.loads(out)
        except (TypeError, ValueError):
            return out
        if isinstance(doc, dict):
            doc["plugin_stale"] = STALE
            if "error" in doc:
                doc["error"] = "%s. (%s.)" % (str(doc["error"]).rstrip("."), STALE)
            return json.dumps(doc)
        return out
    return run


# what each call runs outside Python, for the approval gate. The engine's table (construct_hologram/programs.py) says
# which of its commands start which program; the tools below are named by the commands they run.
BROWSER, FFMPEG, FREECAD, BLENDER, NETLOGO = "a headless browser", "ffmpeg", "FreeCAD", "Blender", "NetLogo (Java)"
_ALL = [BROWSER, FFMPEG, FREECAD, BLENDER]
_TABLE = []


def _table():
    """construct_hologram/programs.py, loaded by path (plain data and one function, importing nothing: no other part
    of the engine comes into Hermes's process); None when it cannot be read."""
    if not _TABLE:
        try:
            import importlib.util
            path = runtime.vendor_root() / "construct_hologram" / "programs.py"
            spec = importlib.util.spec_from_file_location("_construct_programs", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _TABLE.append(mod)
        except Exception:
            return None
    return _TABLE[0]


def command_programs(argv):
    """The outside programs a command line (the words after `construct`) can start. Without the engine's table every
    program is said, so a call is asked about rather than let through."""
    table = _table()
    if table is None:
        return list(_ALL) if argv else []
    return [{"browser": BROWSER, "ffmpeg": FFMPEG, "freecad": FREECAD, "blender": BLENDER}[p]
            for p in table.for_argv(argv)]


EXPORT_COMMAND = {"glb": "export", "obj": "export", "fbx": "export", "usd": "export", "usdz": "export",
                  "stl": "print", "3mf": "print", "fcstd": "freecad", "step": "freecad"}   # tools.EXT, by command


def programs_for(tool_name, args):
    """The outside programs a call would run (empty: none)."""
    args = args if isinstance(args, dict) else {}
    if tool_name == "construct_build":   # the gallery's still
        return [BROWSER] if args.get("thumbnail", True) is not False else []
    if tool_name == "construct_world" and args.get("op") != "list":   # thumbnails and pictures of the world
        return [BROWSER]
    if tool_name == "construct_review":
        return command_programs(["review"])
    if tool_name == "construct_film":   # frames, the music's features, the encoding
        return [p for p in _ALL if p in command_programs(["video"]) + command_programs(["audio"])]
    if tool_name == "construct_export":
        fmt = args.get("format")
        cmd = EXPORT_COMMAND.get(fmt if isinstance(fmt, str) else None)
        return command_programs([cmd, "--out", "model." + fmt]) if cmd else []
    if tool_name == "construct_inspect":   # board=true: the evidence board (`construct board`)
        return command_programs(["board"]) if args.get("board") else []
    if tool_name == "construct_check":
        return command_programs(["check"])
    if tool_name == "construct_netlogo_run":
        return [NETLOGO, BROWSER] if args.get("model") is not None else []
    if tool_name == "construct_netlogo_draw":
        return [BROWSER]
    if tool_name == "construct_command":
        argv = args.get("argv") if isinstance(args.get("argv"), list) else []
        return command_programs(argv) if argv and isinstance(argv[0], str) else []
    return []


def make_gate(ctx):
    """A pre_tool_call hook: with `confirm_runs` on (the default), a call that runs an outside program asks the user
    first, once per program (Hermes's approval is keyed by program, so "always" covers it from then on).
    In an unattended run (cron) nobody can answer, so the call is refused with a reason instead."""
    def unattended():
        try:
            return ctx.current_cron_execution() is not None
        except Exception:
            return False

    def gate(tool_name=None, args=None, **kwargs):
        if not str(tool_name or "").startswith("construct_"):
            return None
        if tool_name == "construct_netlogo_run":   # code the agent wrote, or a model from outside the library: always asked
            why = netlogo_tools.custom_run(args)
            if why:
                if unattended():
                    return {"action": "block",
                            "message": "Construct asks before running NetLogo with %s, and nobody can answer in a "
                                       "scheduled run." % "; ".join(why)}
                key = hashlib.sha256(json.dumps([args.get("model"), args.get("setup"), args.get("go")],
                                                sort_keys=True).encode("utf-8")).hexdigest()[:16]
                return {"action": "approve", "rule_key": "construct:netlogo-code:" + key,
                        "message": "Construct wants to run NetLogo (Java, on this machine, no network) with %s. "
                                   "NetLogo code runs with your rights: check it first." % "; ".join(why)}
        if tool_name == "construct_world":   # a gallery construct not shipped is downloaded from GitHub: always asked
            fetch = runtime.gallery_downloads(args)
            if fetch:
                if unattended():
                    return {"action": "block",
                            "message": "Construct asks before downloading %s from its GitHub release, and nobody can "
                                       "answer in a scheduled run." % ", ".join(fetch)}
                return {"action": "approve", "rule_key": "construct:gallery:" + "+".join(fetch),
                        "message": "Construct wants to download %s from its own GitHub release (scene data, JSON only, "
                                   "this version's tag) to place in the world." % ", ".join(fetch)}
        if not runtime.setting("confirm_runs", True):
            return None
        progs = programs_for(tool_name, args)
        if not progs:
            return None
        what = " and ".join(progs)
        if unattended():
            return {"action": "block",
                    "message": "Construct asks before running %s (the plugin's 'Ask before running programs' setting), and "
                               "nobody can answer in a scheduled run. Turn that setting off to allow it." % what}
        return {"action": "approve", "message": "Construct wants to run %s on this machine (no network) for %s." % (
            what, tool_name), "rule_key": "construct:%s" % "+".join(p.split()[0 if p == NETLOGO else -1].lower() for p in progs)}
    return gate


def _event(name, payload):
    from hermes_cli.plugin_events import broadcast_plugin_event
    broadcast_plugin_event("construct", name, payload)


def register(ctx):
    runtime.configure(config=ctx.get_config)
    jobs.set_reporters(post=ctx.post_message, event=_event)
    _CTX[:] = [ctx]
    tools.set_surface(ctx.session_surface)
    handlers = dict(tools.HANDLERS, **netlogo_tools.HANDLERS, **world_tools.HANDLERS)
    for schema in schemas.TOOLS:
        ctx.register_tool(name=schema["name"], toolset="construct", schema=schema, handler=_flagged(handlers[schema["name"]]),
                          check_fn=_runtime_present,
                          description=schema["description"].split(". ")[0])
    ctx.register_hook("pre_tool_call", make_gate(ctx))
    ctx.register_skill("construct", SKILL, description=SKILL_DESCRIPTION,
                       frontmatter={"metadata": {"hermes": {"requires_tools": ["construct_start", "construct_build"]}}})
    ctx.register_command("construct", _slash, description="Start a construct or a world in a few words; your constructs, "
                         "the examples to start from, the tutorials, background jobs",
                         args_hint="[make|world|measured|then-and-now <it> | open <project> | examples | learn [n] | jobs | "
                                   "worlds | undo <world>]")
    ctx.on_unload(jobs.stop_all)


def _slash(raw_args="", **kwargs):
    return commands.handle(raw_args, event=_event, inject=lambda text: _inject(text, kwargs.get("session_key")))


_CTX = []


def _inject(text, session_key=None):
    """Send a short command's phrase as the user's message, which starts the turn; False when the host refuses (in
    the gateway, unless plugins.entries.construct.allow_gateway_injection is set) or cannot."""
    fn = getattr(_CTX[0], "inject_message", None) if _CTX else None
    if fn is None:
        return False
    try:
        return bool(fn(text, session_key=session_key) if session_key else fn(text))
    except Exception:
        return False


def _runtime_present():
    try:
        runtime.vendor_root()
        return True
    except runtime.ConstructError:
        return False
