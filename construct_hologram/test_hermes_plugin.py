"""Tests for the Hermes plugin (hosts/hermes/construct, packaged by scripts/hermes_plugin.py): the package's contents,
its manifest against what it registers, every tool end to end on real scenes, the loader, the backend's refusals
and the Desktop half's forbidden patterns. Captures and films run when a browser (and ffmpeg) are installed."""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import zipfile
from pathlib import Path

from . import params, png, render, scene as scene_mod, studio

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
V2 = HERE / "examples" / "v2"
CAPTURE = bool(render.find_browser()) and os.environ.get("HOLOGRAM_SKIP_CAPTURE") != "1"
FFMPEG = shutil.which("ffmpeg") is not None
BINARY_MAGIC = (b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"MZ", b"\0asm")


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


generator = _load(ROOT / "scripts" / "hermes_plugin.py", "hermes_plugin_generator")


def manifest(path):
    """plugin.yaml's top-level scalars and flow lists (the subset this manifest uses), without a YAML library."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if not m:
            continue
        key, value = m.groups()
        if value.startswith("["):
            out[key] = [v.strip() for v in value.strip("[]").split(",") if v.strip()]
        else:
            out[key] = value.strip().strip('"')
    return out



def _researched(path):
    """Record the scene's research as its user would (1.4.6: `check` refuses a construct without one)."""
    path = Path(path)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["authoring"] = dict(doc.get("authoring") or {"tier": "standard"}, research="off")
    path.write_text(json.dumps(doc), encoding="utf-8")

class FakeContext:
    """The parts of Hermes's PluginContext the plugin uses, recording what it registers."""

    def __init__(self, config=None):
        self.tools, self.hooks, self.skills, self.unload, self.commands = {}, {}, {}, [], {}
        self.config = dict(config or {})
        self.cron = None
        self.posted = []

    def register_tool(self, name, toolset, schema, handler, check_fn=None, requires_env=None, is_async=False,
                      description="", emoji="", override=False):
        assert name not in self.tools
        self.tools[name] = {"toolset": toolset, "schema": schema, "handler": handler, "check_fn": check_fn}

    def register_hook(self, hook_name, callback, *, hold_stream=False):
        self.hooks[hook_name] = callback

    def register_command(self, name, handler, description="", args_hint="", argument_mode=None):
        assert name not in self.commands
        self.commands[name] = {"handler": handler, "description": description, "args_hint": args_hint}

    def register_skill(self, name, path, description="", frontmatter=None):
        assert Path(path).is_file(), path
        self.skills[name] = {"path": Path(path), "description": description, "frontmatter": frontmatter}

    def on_unload(self, callback):
        self.unload.append(callback)

    def get_config(self, key, default=None):
        return self.config.get(key, default)

    def current_cron_execution(self):
        return self.cron

    def session_surface(self):
        return "desktop"

    def post_message(self, text):
        self.posted.append(text)

        class Handle:
            def edit(_, t):
                self.posted.append(t)
        return Handle()


def media_paths(result):
    paths = []
    for line in result.get("media", []):
        assert line.startswith("MEDIA:"), line
        path = Path(line[len("MEDIA:"):])
        assert path.is_absolute(), line   # MEDIA:/... or, on Windows, MEDIA:C:\... (Hermes reads both)
        paths.append(path)
    return paths


def html_of(view):
    """A page as the Desktop half reads it: text, or (a large page) gzip in base64."""
    if "html" in view:
        return view["html"]
    import base64, gzip
    return gzip.decompress(base64.b64decode(view["html_gz"])).decode("utf-8")


class Plugin(unittest.TestCase):
    """The generated package, loaded as Hermes loads it, with its data folder in a temporary directory."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pkg = generator.build(Path(cls.tmp.name) / "dist")
        # a second build that is never imported: importing the first writes __pycache__ into it
        cls.clean = generator.build(Path(cls.tmp.name) / "clean")
        spec = importlib.util.spec_from_file_location("construct_plugin_under_test", cls.pkg / "__init__.py",
                                                      submodule_search_locations=[str(cls.pkg)])
        cls.mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.mod
        spec.loader.exec_module(cls.mod)
        cls.ctx = FakeContext()
        cls.mod.register(cls.ctx)
        cls.data = Path(cls.tmp.name) / "data"
        cls.mod.runtime.configure(data=cls.data)
        cls.api = _load(cls.pkg / "dashboard" / "plugin_api.py", "construct_plugin_api_under_test")

    @classmethod
    def tearDownClass(cls):
        for fn in cls.ctx.unload:
            fn()
        sys.modules.pop("construct_plugin_under_test", None)
        cls.tmp.cleanup()

    def call(self, name, args=None):
        out = self.ctx.tools[name]["handler"](args if args is not None else {}, task_id="t", session_id="s")
        self.assertIsInstance(out, str)
        return json.loads(out)

    def until_done(self, result, seconds=300):
        deadline = time.time() + seconds
        while result.get("state") == "running" and time.time() < deadline:
            time.sleep(1.0)
            result = self.call("construct_job", {"job_id": result["job_id"]})
        return result

    # ------------------------------------------------------------------ the package

    def test_hermes_never_imports_the_engine(self):
        """Hermes imports the plugin; Construct runs only in a child on the vendored copy, so a module Hermes loads
        that imports construct_hologram works in this test (the repository is on the path) and fails in Hermes."""
        import ast
        children = {"child.py", "netlogo_child.py"}
        for path in sorted(self.clean.rglob("*.py")):
            rel = path.relative_to(self.clean)
            if rel.parts[0] == "_vendor" or rel.name in children:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                if any(n.split(".")[0] == "construct_hologram" for n in names):
                    self.fail("%s:%d imports the engine in Hermes's process" % (rel, node.lineno))

    def test_package_is_complete(self):
        for rel in ("plugin.yaml", "__init__.py", "schemas.py", "tools.py", "jobs.py", "runtime.py", "child.py",
                    "templates/loader.html", "desktop/plugin.js", "dashboard/manifest.json", "dashboard/plugin_api.py",
                    "usage.py", "prices.json",
                    "skills/construct/SKILL.md", "skills/construct/references/craft.md",
                    "skills/construct/references/trace-prompt.md", "README.md", "LICENSE", "NOTICE",
                    "examples/catalog.json", "examples/braun-sk4-knob/scene.json", "examples/kestrel-v2/scene.json",
                    "examples/volkswagen-t1-samba/scene.materials.json", "examples/vespa-gs150/kit-plan.json",
                    "examples/sainte-chapelle/thumb.jpg", "skills/construct/tutorials/01-copy-your-thing.md",
                    "scene_edit.py", "readback.py", "stock.py", "commands.py",
                    "_vendor/construct_hologram/viewer/hologram.js", "_vendor/construct_hologram/construct.nls"):
            self.assertTrue((self.pkg / rel).is_file(), rel)
        sub = _load(ROOT / "scripts" / "hermes_submission.py", "hermes_submission_for_test")
        for module in sub.RUNTIME:
            self.assertEqual((self.pkg / "_vendor" / "construct_hologram" / module).read_bytes(), (HERE / module).read_bytes(),
                             module)
        self.assertFalse(list(self.pkg.glob("plugin.js")), "a root plugin.js would win over desktop/plugin.js")
        self.assertNotIn("python3 TOOLS", (self.pkg / "skills" / "construct" / "references" / "rounds.md").read_text())

    def test_package_has_no_bytecode_binaries_or_environ_misuse(self):
        for p in self.clean.rglob("*"):
            rel = p.relative_to(self.clean)
            self.assertNotIn("__pycache__", rel.parts, rel)
            self.assertFalse(p.is_symlink(), rel)
            if not p.is_file():
                continue
            self.assertNotIn(p.suffix, (".pyc", ".pyo", ".so", ".pyd", ".whl", ".wasm", ".dylib", ".dll", ".exe"), rel)
            head = p.read_bytes()[:4]
            self.assertFalse(any(head.startswith(m) for m in BINARY_MAGIC), rel)
            if p.suffix == ".py":
                for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                    # Hermes's scanner: os.environ other than .get(...) outside comments is a HIGH finding
                    self.assertIsNone(re.search(r"^[^#\n]*os\.environ\b(?!\s*\.get\s*\()", line), "%s:%d" % (rel, n))
                    self.assertNotIn("os.system(", line, "%s:%d" % (rel, n))
                    self.assertNotIn("shell=True", line, "%s:%d" % (rel, n))
            # Hermes's plugin scanner notes a file over 1 MB (tools/plugin_guard.py: MAX_PLUGIN_SINGLE_FILE_KB = 1024,
            # an "oversized_file" finding of severity medium) and never refuses it: medium findings alone leave the
            # verdict "safe" (tools/skills_guard.py _determine_verdict), and a safe verdict installs
            # (plugin_guard.should_allow_plugin_install). Only a shipped world's scenes run over (Dresden's measured
            # houses, up to 1.4 MB); the plugin's own code, skills and pages stay under 1 MB.
            limit = 2 * 1024 * 1024 if rel.parts[:2] == ("examples", "worlds") and p.suffix == ".json" else 1024 * 1024
            self.assertLess(p.stat().st_size, limit, rel)
        self.assertNotRegex((self.clean / "README.md").read_text(encoding="utf-8"), r"/Users/[A-Za-z]|/home/[a-z]")

    def test_dresden_ships_whole_and_compiles_from_the_package(self):
        """Dresden's Neumarkt ships (owner, 7 Dec: "I want Dresden shipped anyway"): every construct it places is in the
        package, byte for byte the repository's, and the world compiles from the package alone."""
        from construct_hologram import world as c_world
        src, pkg = ROOT / "examples" / "worlds" / "dresden-neumarkt", self.pkg / "examples" / "worlds" / "dresden-neumarkt"
        doc = json.loads((pkg / "world.json").read_text(encoding="utf-8"))
        self.assertEqual(len(doc["placements"]), 33)
        for q in doc["placements"]:
            self.assertEqual((pkg / q["construct"]).read_bytes(), (src / q["construct"]).read_bytes(), q["construct"])
        self.assertEqual(c_world.validate(doc), [])
        geo = c_world.compile_world(doc, base_dir=pkg)   # every member found and compiled from the package
        self.assertEqual(len({p["id"].split("/")[0] for p in geo["parts"]}), 33)

    def test_package_is_deterministic(self):
        def digest(root):
            h = hashlib.sha256()
            for p in sorted(x for x in root.rglob("*") if x.is_file()):
                h.update(str(p.relative_to(root)).encode() + b"\0" + p.read_bytes())
            return h.hexdigest()
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(digest(self.clean), digest(generator.build(Path(other))))

    def test_manifest_matches_what_register_registers(self):
        m = manifest(self.pkg / "plugin.yaml")
        self.assertEqual(m["name"], "construct")
        from . import product
        self.assertEqual(m["version"], product.VERSION)   # the plugin keeps Construct's version
        self.assertEqual(m["license"], "Apache-2.0")
        self.assertEqual(m["requires_hermes"], ">=0.22")
        self.assertEqual(m["homepage"], "https://github.com/rtmandreyev/construct")
        self.assertEqual(set(m["provides_tools"]), set(self.ctx.tools))
        self.assertEqual(len(m["provides_tools"]), 13)
        self.assertEqual(set(m["provides_hooks"]), set(self.ctx.hooks))
        self.assertTrue(all(t["toolset"] == "construct" and t["schema"]["name"] == n for n, t in self.ctx.tools.items()))
        # every tool shows while the runtime is there (the NetLogo run too: without NetLogo it says where to set it)
        self.assertTrue(all(t["check_fn"]() for t in self.ctx.tools.values()))
        skill = self.ctx.skills["construct"]
        self.assertTrue(skill["description"])
        self.assertEqual(skill["frontmatter"]["metadata"]["hermes"]["requires_tools"], ["construct_start", "construct_build"])
        self.assertTrue(self.ctx.unload)
        api = json.loads((self.pkg / "dashboard" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((api["name"], api["api"]), ("construct", "plugin_api.py"))

    def test_schemas_follow_construct(self):
        s = self.mod.schemas
        self.assertEqual(s.ARCHETYPES, sorted(params.VARIANTS))
        self.assertEqual(s.CATEGORIES, sorted(studio.STARTER))
        self.assertEqual(tuple(s.PALETTES), scene_mod.PALETTES)
        self.assertEqual(tuple(s.IDENTITIES), scene_mod.IDENTITIES)
        self.assertEqual(tuple(s.SHEETS), render.SHEETS)
        self.assertEqual(self.mod.world_tools.HOUSE_LENS, scene_mod.VIEW_FOV)
        for t in s.TOOLS:
            self.assertTrue(t["name"].startswith("construct_"))
            self.assertGreater(len(t["description"]), 80, t["name"])
            self.assertEqual(t["parameters"]["type"], "object")
            for name, prop in t["parameters"]["properties"].items():
                self.assertIn("type", prop, "%s.%s" % (t["name"], name))
        mentioned = re.findall(r"`(construct_[a-z_]+)`", (self.pkg / "skills" / "construct" / "SKILL.md").read_text())
        self.assertTrue(set(mentioned) <= set(s.NAMES))
        self.assertEqual(set(mentioned), set(s.NAMES))

    # ------------------------------------------------------------------ the Desktop half

    def test_plugin_js_stays_inside_the_sdk(self):
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        self.assertNotRegex(js, r"(?i)<script")
        self.assertNotRegex(js, r"\beval\s*\(|new\s+Function\s*\(|\bimport\s*\(")
        self.assertNotRegex(js, r"createElement\s*\(\s*['\"]script|webview|data-slot|data-testid|\.observe\(\s*document\.body")
        self.assertNotIn("window.hermesDesktop", js)
        # Hermes's own window is never read or written: full screen is a workspace tab the SDK opens (feature-detected)
        own = (generator.SOURCE / "desktop" / "plugin.js").read_text(encoding="utf-8")   # without three.js, bundled in
        self.assertNotRegex(own, r"\bdocument\.|data-shell|querySelector|getElementsBy|getComputedStyle")
        self.assertIn("typeof host.openWorkspace !== 'function'", js)
        specs = re.findall(r"^\s*import\s[^'\"]*['\"]([^'\"]+)['\"]", js, re.M)
        self.assertEqual(set(specs), {"@hermes/plugin-sdk", "react", "react/jsx-runtime"})
        self.assertIn("id: ID", js)
        self.assertIn("const ID = 'construct'", js)
        for area in ("TOOL_MEDIA_RENDERER_AREA", "ROUTES_AREA", "SIDEBAR_NAV_AREA", "PALETTE_AREA"):
            self.assertIn("typeof sdk.%s === 'string'" % area, js)   # feature-detected, never a named import

    def test_designed_things_go_with_what_they_are(self):
        groups = {e["name"]: e["group"] for e in self.api.examples(self.pkg)}
        self.assertEqual(groups["kestrel-v2"], "Vehicles")   # a designed ring-ice pusher is a vehicle, not a group of its own
        self.assertEqual(groups["state-bench"], "Machines and instruments")
        self.assertNotIn("Designed", set(groups.values()))
        self.assertTrue(next(e for e in self.api.examples(self.pkg) if e["name"] == "kestrel-v2")["original"])

    def test_project_ids_keep_their_letters(self):
        slug = self.mod.runtime.slugify
        self.assertEqual(slug("BÖRSHUSET / Nobel Prize Museum"), "borshuset-nobel-prize-museum")
        self.assertEqual(slug("Kraków Market Square"), "krakow-market-square")
        self.assertEqual((slug("Łódź"), slug("Straße"), slug("!!!")), ("lodz", "strasse", "construct"))

    def test_the_page_limit_is_the_same_at_every_step(self):
        # a big world's page passes the backend, the card and the loader, or none of them: a loader that kept the
        # old 64 MB limit dropped Stortorget's 78 MB page in silence and its card stayed "opening" for ever
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        loader = (self.pkg / "templates" / "loader.html").read_text(encoding="utf-8")
        api = (self.pkg / "dashboard" / "plugin_api.py").read_text(encoding="utf-8")
        mb = lambda pattern, text: int(re.search(pattern, text).group(1))
        sizes = {mb(r"const PAGE_MAX = (\d+) \* 1024 \* 1024", js), mb(r"var MAX = (\d+) \* 1024 \* 1024", loader),
                 mb(r"PAGE_MAX = (\d+) \* 1024 \* 1024", api)}
        self.assertEqual(sizes, {192})
        self.assertIn("TOO LARGE TO SHOW HERE", loader)   # one over the limit says so

    def test_worlds_are_arranged_on_their_card(self):
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        loader = (self.pkg / "templates" / "loader.html").read_text(encoding="utf-8")
        self.assertRegex(js, r"MEDIA_TOOLS = \[[^\]]*'construct_world'")
        self.assertIn("['worlds', 'Worlds', 'globe']", js)   # the Worlds tab
        # a saved arrangement is the plugin's own command, run in the gateway: never a model turn, never a REST write
        self.assertIn("host.request('slash.exec', { session_id: sid, command })", js)
        # with no chat open the page keeps one quiet session of its own (no model turn) rather than refusing
        self.assertIn("host.request('session.create', profile ? { profile, title: 'Construct page' }", js)
        self.assertNotIn("open a chat first", js)
        # the Worlds page tidies like the Constructs page: favourites first, scratch worlds archived (folded, kept)
        self.assertIn("const put = mine.filter(r => r.archived)", js)
        self.assertIn("'construct arrange ' + project + ' ' + JSON.stringify(arr.changes)", js)
        self.assertIn('d.type === "construct:arrange"', loader)
        self.assertIn('type: "construct:arranged"', loader)
        self.assertNotIn("@router.post", (self.pkg / "dashboard" / "plugin_api.py").read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ the tools, end to end

    def test_a_card_shown_before_an_update_gets_the_current_loader(self):
        old = '<!doctype html>\n<html lang="en" data-page="assembly.html">\n<head><title>Villa Savoye kit</title></head>OLD'
        new = self.api._current_loader(old)
        self.assertNotIn("OLD", new)
        self.assertIn("<title>Villa Savoye kit</title>", new)
        self.assertIn('data-page="assembly.html"', new)
        self.assertIn(".kc{display:none", new)
        self.assertEqual(self.api._current_loader("not a loader"), "not a loader")

    def test_a_command_that_wrote_its_output_with_problems_has_not_failed(self):
        # `construct kit` exits 1 when it lists problems to fix, after writing the kit: that is not a failure
        jobs = sys.modules["construct_plugin_under_test.jobs"]
        self.assertEqual(jobs.outcome({"code": 0}, ""), "done")
        self.assertEqual(jobs.outcome({"code": 1}, "kit: drawing step 3 of 3\nwrote kit: 20 pieces on 1 plate\n  37 (wall) is 1.3 mm thick"), "warned")
        self.assertEqual(jobs.outcome({"code": 1}, "error: no scene"), "failed")
        self.assertEqual(jobs.outcome({"code": 2}, "wrote x\ncapture not possible"), "failed")

    def test_start_menu_lists_sources(self):
        menu = self.call("construct_start")
        names = [e["name"] for e in menu["examples"]]
        self.assertEqual(set(names), set(self.mod.stock.STOCK))
        self.assertEqual(len(names), len(self.mod.stock.STOCK))
        for e in menu["examples"]:
            self.assertTrue(e["title"] and e["line"] and e["parts"] > 0, e)
        self.assertEqual(next(e for e in menu["examples"] if e["name"] == "kestrel-v2")["parts"], 498)
        self.assertIn("case / jewel", menu["archetypes"])
        self.assertIn("browser", menu["programs"])

    def test_cd_end_to_end(self):
        r = self.call("construct_start", {"from_path": str(V2 / "cd.json"), "title": "Test CD"})
        self.assertNotIn("error", r)
        project, scene = r["project"], Path(r["scene"])
        self.assertTrue(scene.is_file())
        self.assertTrue(scene.resolve().is_relative_to(self.data.resolve()))
        self.assertTrue((scene.parent / "assets" / "disc-cover.png").is_file())   # the artwork it names came along

        check = self.call("construct_check", {"project": project})   # a started project is new work: it researches
        self.assertIn("research", [d["code"] for d in check.get("diagnostics", [])] or str(check))
        _researched(scene)
        check = self.call("construct_check", {"project": project})
        self.assertEqual((check["ok"], check["needs_repair"], check["errors"]), (True, False, 0))

        info = self.call("construct_inspect", {"project": project})
        self.assertEqual(info["title"], "Test CD")
        self.assertEqual(info["parts"]["count"], 6)
        self.assertIn("decorative", info["parts"]["by_certainty"])
        self.assertTrue(info["articulations"]["items"])

        b = self.call("construct_build", {"project": project})
        self.assertTrue(b.get("success"), b)
        self.assertEqual(b["parts"], 6)
        self.assertTrue(b["audit"]["ok"])
        (loader,) = media_paths(b)
        self.assertEqual(loader.name, "loader.html")
        self.assertEqual(b["media_tag"], "MEDIA:%s" % loader)
        page = loader.with_name("construct.html")
        self.assertTrue(page.is_file() and Path(b["page"]).is_file())
        text = loader.read_text(encoding="utf-8")
        self.assertLess(len(text.encode("utf-8")), 200 * 1024)
        template = (self.pkg / "templates" / "loader.html").read_text(encoding="utf-8")
        self.assertEqual(text, template.replace("__TITLE__", "Test CD").replace("__PAGE__", "construct.html"))   # nothing of the construct in it
        geometry = (Path(b["page"]).parent / "geometry.json").read_text(encoding="utf-8")
        self.assertNotIn(geometry[200:400], text)

        # the backend serves it, by ids only
        listed = self.api.projects(self.data)
        self.assertIn(project, [p["project"] for p in listed])
        view = self.api.view(self.data, project, b["build"])
        self.assertEqual(html_of(view), page.read_text(encoding="utf-8"))
        self.assertEqual(view["loader"], text)
        self.assertEqual(view["card"]["parts"], 6)
        if CAPTURE:
            self.assertTrue(self.api.thumb(self.data, project)["data_url"].startswith("data:image/png;base64,"))

        e = self.call("construct_export", {"project": project, "format": "glb", "pieces": "glued"})
        self.assertTrue(e.get("success"), e)
        (glb,) = media_paths(e)
        self.assertEqual(glb.read_bytes()[:4], b"glTF")
        self.assertTrue(glb.resolve().is_relative_to(self.data.resolve()))

        p = self.call("construct_export", {"project": project, "format": "3mf", "size_mm": 80})
        self.assertTrue(p.get("success"), p)
        self.assertIn("printable", p)

        if CAPTURE:
            rv = self.call("construct_review", {"project": project, "sheets": ["views"], "size": "640x400"})
            rv = self.until_done(rv)
            self.assertTrue(rv.get("success"), rv)
            shown = media_paths(rv)
            self.assertTrue(shown and all(x.is_file() and x.suffix == ".png" for x in shown))
            self.assertIn("hero", rv["images"])

    def test_params_document_end_to_end(self):
        r = self.call("construct_start", {"archetype": "object", "variant": "synth", "title": "A Synth"})
        self.assertEqual(r["kind"], "parameter document")
        self.assertTrue(r["scene"].endswith("scene.params.json"))
        _researched(r["scene"])
        self.assertTrue(self.call("construct_check", {"project": r["project"]})["ok"])
        b = self.call("construct_build", {"project": r["project"], "thumbnail": False})
        self.assertTrue(b.get("success"), b)
        self.assertEqual(b["title"], "A Synth")

    def test_scene_by_path_writes_into_a_project(self):
        src = Path(self.tmp.name) / "elsewhere" / "lamp.json"
        src.parent.mkdir()
        shutil.copyfile(V2 / "lighthouse.json", src)
        _researched(src)
        r = self.call("construct_check", {"scene": str(src)})
        self.assertTrue(r.get("ok"), r)
        b = self.call("construct_build", {"scene": str(src), "thumbnail": False})
        self.assertTrue(b.get("success"), b)
        self.assertTrue(Path(b["page"]).resolve().is_relative_to(self.data.resolve()))
        self.assertEqual(sorted(p.name for p in src.parent.iterdir()), ["lamp.json"])   # nothing written beside it

    def test_a_world_overview_opens_a_member_whole_in_the_card(self):
        # a world drawn as an overview: the page asks the card (onMember, relayed by the loader) and the card shows
        # the member's own page from the build's members/ folder
        with tempfile.TemporaryDirectory() as d:
            build = Path(d, "shown", "street", "20261116-200000-abcd")
            Path(build, "members", "house").mkdir(parents=True)
            Path(build, "loader.html").write_text("<!doctype html><title>Street</title><body data-page=\"construct.html\">")
            Path(build, "construct.html").write_text("<!doctype html><title>Street</title>the world")
            Path(build, "members", "house", "construct.html").write_text("<!doctype html><title>House</title>the house whole")
            v = self.api.view(d, "street", build.name, member="house")
            self.assertIn("the house whole", v["html"])
            self.assertEqual(v["member"], "house")
            self.assertIn("the world", self.api.view(d, "street", build.name)["html"])
            for bad in ("../street", "..", "nope", "a/b", ""):
                with self.assertRaises(self.api.NotFound):
                    self.api.view(d, "street", build.name, member=bad)
        loader = (self.pkg / "templates" / "loader.html").read_text(encoding="utf-8")
        self.assertIn("construct:open-member", loader)
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        self.assertIn("construct:open-member", js)
        self.assertIn("Back to the world", js)

    # ------------------------------------------------------------------ a world in pieces (owner, 8 Dec)

    def _pieces_build(self, d, page_bytes=64):
        """A shown build with a page and its pieces beside it (site/index.html, site/pieces/*), as runtime.show
        leaves a world too large to travel whole."""
        build = Path(d, "shown", "big", "20261208-030000-abcd")
        (build / "site" / "pieces").mkdir(parents=True)
        Path(build, "loader.html").write_text("<!doctype html><title>Big</title><body data-page=\"construct.html\">")
        Path(build, "construct.html").write_text("<!doctype html><title>Big</title>the single page" + "x" * page_bytes)
        Path(build, "site", "index.html").write_text('<!doctype html><title>Big</title><script id="hologram-geometry" '
                                                     'type="application/json"></script>the page in pieces')
        for name, data in (("geometry.json.gz", b"\x1f\x8bG"), ("solid.json.gz", b"\x1f\x8bS"), ("p0000.bin", b"\x1f\x8b0"),
                           ("p0001-1.bin", b"\x1f\x8b1")):
            Path(build, "site", "pieces", name).write_bytes(data)
        return build

    def test_a_world_over_the_threshold_opens_in_pieces(self):
        import base64
        keep = self.api.PIECES_FROM
        with tempfile.TemporaryDirectory() as d:
            build = self._pieces_build(d, page_bytes=4096)
            try:
                self.api.PIECES_FROM = 1 << 20   # the page under it: today's single page, exactly, pieces or not
                v = self.api.view(d, "big", build.name)
                self.assertIn("the single page", v["html"])
                self.assertNotIn("pieces", v)
                with self.assertRaises(self.api.NotFound):
                    self.api.piece(d, "big", build.name, "p0000.bin")   # not opened in pieces: none served
                self.api.PIECES_FROM = 1024      # over it: the page in pieces, and where the card asks for them
                v = self.api.view(d, "big", build.name)
                self.assertIn("the page in pieces", v["html"])
                self.assertEqual(v["pieces"], {"project": "big", "build": build.name})
                self.assertEqual(v["kind"], "construct")
                shutil.rmtree(build / "site" / "pieces")   # no pieces beside it: the single page, as before
                self.assertIn("the single page", self.api.view(d, "big", build.name)["html"])
            finally:
                self.api.PIECES_FROM = keep
        # a world under the threshold, built by the plugin: no pieces kept; over it, kept, shown and served
        with tempfile.TemporaryDirectory() as d:
            child = _load(self.pkg / "child.py", "construct_plugin_child_under_test")
            scene = self.pkg / "examples" / "worlds" / "the-shed" / "world.json"
            argv = []
            real = child._cli
            child._cli = lambda a: (argv.append(list(a)), real(a))[1]
            try:
                self.assertEqual(child.build({"scene": str(scene), "out": str(Path(d, "small"))}), 0)
                self.assertIn("--pieces", argv[-1])
                self.assertTrue(Path(d, "small", "construct.html").is_file())
                self.assertFalse(Path(d, "small", "site").exists())   # under PIECES_FROM: the single page only
                self.assertNotIn("pieces", Path(d, "small", "audit.txt").read_text(encoding="utf-8"))
                child.PIECES_FROM = 0
                self.assertEqual(child.build({"scene": str(scene), "out": str(Path(d, "big"))}), 0)
            finally:
                child._cli = real
            argv.clear()   # a construct is never built in pieces (the engine refuses --pieces for one)
            child._cli = lambda a: (argv.append(list(a)), 0)[1]
            try:
                child.build({"scene": str(V2 / "book.json"), "out": str(Path(d, "book"))})
            finally:
                child._cli = real
            self.assertEqual(argv, [["build", str(V2 / "book.json"), "--out", str(Path(d, "book"))]])
            site = Path(d, "big", "site")
            self.assertTrue((site / "index.html").is_file())
            self.assertIn("its card opens it in pieces", Path(d, "big", "audit.txt").read_text(encoding="utf-8"))
            folder = self.mod.runtime.show("shed-pieces", "20261208-031500-beef", Path(d, "big", "construct.html"),
                                           {"title": "The shed"}, site=site)
            served = sorted(p.name for p in (folder / "site" / "pieces").iterdir())
            self.assertEqual(served, sorted(p.name for p in (site / "pieces").iterdir()))
            keep = self.api.PIECES_FROM
            self.api.PIECES_FROM = 0
            try:
                v = self.api.view(self.data, "shed-pieces", folder.name)
                self.assertIn("text/x-construct-later", v["html"])   # the page's code, its scripts waiting for the JSON
                self.assertEqual(v["pieces"]["build"], folder.name)
                for name in served:
                    got = self.api.piece(self.data, "shed-pieces", folder.name, name)
                    self.assertEqual(base64.b64decode(got["data"]), (site / "pieces" / name).read_bytes(), name)
            finally:
                self.api.PIECES_FROM = keep

    def test_the_piece_route_refuses_what_is_not_a_piece(self):
        import base64
        keep = (self.api.PIECES_FROM, self.api.PIECE_MAX)
        with tempfile.TemporaryDirectory() as d:
            build = self._pieces_build(d)
            Path(d, "secret.bin").write_bytes(b"secret")
            self.api.PIECES_FROM = 0
            try:
                got = self.api.piece(d, "big", build.name, "p0001-1.bin")   # a good piece: its bytes, as they are
                self.assertEqual((got["file"], base64.b64decode(got["data"])), ("p0001-1.bin", b"\x1f\x8b1"))
                self.assertEqual(base64.b64decode(self.api.piece(d, "big", build.name, "geometry.json.gz")["data"]), b"\x1f\x8bG")
                for bad in ("../construct.html", "../../loader.html", "pieces/p0000.bin", "p0000.bin/../p0001-1.bin",
                            "P0000.bin", "p000.bin", "p00000.bin", "p0000.bin.gz", "x.bin", "index.html", "", ".",
                            "p0000-.bin", "/etc/passwd", "p0000.bin\x00", None, 5):
                    with self.assertRaises(self.api.NotFound, msg=repr(bad)):
                        self.api.piece(d, "big", build.name, bad)
                with self.assertRaises(self.api.NotFound):   # missing
                    self.api.piece(d, "big", build.name, "p0009.bin")
                os.symlink(Path(d, "secret.bin"), build / "site" / "pieces" / "p0002.bin")   # a link out of the build
                with self.assertRaises(self.api.NotFound):
                    self.api.piece(d, "big", build.name, "p0002.bin")
                for project, b in (("../big", build.name), ("big", "../big"), ("big", "20261208-030000-zzzz"),
                                   ("big", None), ("nope", build.name)):
                    with self.assertRaises(self.api.NotFound):
                        self.api.piece(d, project, b, "p0000.bin")
                self.api.PIECE_MAX = 2   # oversize: too large, said so (413), never sent
                with self.assertRaises(self.api.TooLarge):
                    self.api.piece(d, "big", build.name, "p0000.bin")
            finally:
                self.api.PIECES_FROM, self.api.PIECE_MAX = keep
        api = (self.pkg / "dashboard" / "plugin_api.py").read_text(encoding="utf-8")
        self.assertIn('@router.get("/piece")', api)
        self.assertIn("GET /piece?project=&build=&file=", api)

    def test_pieces_travel_the_same_road_at_every_step(self):
        # the threshold is one number in the build (child.py) and the backend; the piece names and size cap are the
        # same in the backend, the Desktop half and the loader; the single page keeps its 192 MB guard
        child = (self.pkg / "child.py").read_text(encoding="utf-8")
        api = (self.pkg / "dashboard" / "plugin_api.py").read_text(encoding="utf-8")
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        loader = (self.pkg / "templates" / "loader.html").read_text(encoding="utf-8")
        mb = lambda pattern, text: int(re.search(pattern, text).group(1))
        self.assertEqual({mb(r"\nPIECES_FROM = (\d+) \* 1024 \* 1024", child), mb(r"\nPIECES_FROM = (\d+) \* 1024 \* 1024", api)}, {32})
        self.assertEqual({mb(r"PIECE_MAX = (\d+) \* 1024 \* 1024", api), mb(r"const PIECE_MAX = (\d+) \* 1024 \* 1024", js),
                          mb(r"var MAXP = (\d+) \* 1024 \* 1024", loader)}, {25})
        names = r"p\d{4}(?:-\d{1,4})?\.bin|geometry\.json\.gz|solid\.json\.gz"
        self.assertIn(names, api.replace("\\\\", "\\"))
        self.assertIn(names, js)
        self.assertIn(names, loader)
        for text in (js, loader):
            self.assertIn("construct:piece", text)
        self.assertIn("'/piece?'", js)
        self.assertIn("pieces: !!piecesRef.current", js)
        self.assertIn('d.pieces === true && kind === "construct" ? PIECES : ""', loader)
        # the engine writes what the card asks for: its base and the names above
        self.assertEqual(render.write_pieces.__defaults__[-1], "pieces/")
        self.assertIn('"p%04d%s.bin"', (HERE / "render.py").read_text(encoding="utf-8"))

    def test_dresden_opens_in_pieces_from_the_plugin_alone(self):
        """Dresden's Neumarkt (206 MB as one page, over the card's 192 MB): built by the plugin's own child on its
        vendored engine from the world it ships, shown, and every file its page asks for served by /piece."""
        if sys.version_info < (3, 11):
            # CI 11 Dec, run 4: on Python 3.10 (macOS, Linux, Windows) the whole build ran past 1800 s although the
            # three-placement probe predicted far less; 3.10 runs this suite about three times slower than 3.11+
            # (10 500 s against 3 700 s). The same test runs and passes on 3.11+ on all three systems.
            self.skipTest("Dresden's whole build is checked on Python 3.11 and later (too slow on %d.%d)"
                          % sys.version_info[:2])
        import base64
        import gzip
        world = self.pkg / "examples" / "worlds" / "dresden-neumarkt" / "world.json"
        # the whole world is built (that is the test), so its time is sized from this runner's measured speed: the
        # same child first builds a three-placement Neumarkt (its ground and its two smallest members) the same way,
        # and the whole world takes about ten times that (11 Dec, one laptop: 13.7, 16.3 and 14.4 s against 145 s).
        # A member's compile alone did not predict it: on CI's py3.10 runners the build ran past 1800 s although a
        # member compiled as fast as on 3.x. A runner on which the whole would take over an hour skips it and says so.
        keep = ("neumarkt-ground", "lutherdenkmal", "friedensbrunnen")
        with tempfile.TemporaryDirectory() as d:
            mini = Path(d, "mini")
            for k in keep:
                shutil.copytree(world.parent / "constructs" / k, mini / "constructs" / k)
            w = json.loads(world.read_text(encoding="utf-8"))
            w["placements"] = [p for p in w["placements"] if p["id"] in keep]
            (mini / "world.json").write_text(json.dumps(w), encoding="utf-8")
            spec = Path(d, "spec.json")
            spec.write_text(json.dumps({"scene": str(mini / "world.json"), "out": str(Path(d, "out"))}))
            t0 = time.perf_counter()
            code, _, err = self.mod.runtime.run_child("build", spec, timeout=1800)
            took = time.perf_counter() - t0
            self.assertEqual(code, 0, err[-2000:])
        expected = 12 * took
        if expected > 3600:
            self.skipTest("this runner would build Dresden's Neumarkt in about %d s (three of its placements took "
                          "%.0f s): over an hour" % (expected, took))
        with tempfile.TemporaryDirectory() as d:
            out = Path(d, "build")
            spec = Path(d, "spec.json")
            spec.write_text(json.dumps({"scene": str(world), "out": str(out)}))
            code, _, err = self.mod.runtime.run_child("build", spec, timeout=max(1800, int(2 * expected)))
            self.assertEqual(code, 0, err[-2000:])
            self.assertGreater((out / "construct.html").stat().st_size, self.api.PIECES_FROM)
            folder = self.mod.runtime.show("dresden-pieces", "20261208-040000-d0d0", out / "construct.html",
                                           {"title": "Neumarkt"}, site=out / "site")
        v = self.api.view(self.data, "dresden-pieces", folder.name)
        self.assertEqual(v["pieces"], {"project": "dresden-pieces", "build": folder.name})
        self.assertLess(len(v["html"]), 2 * 1024 * 1024)
        geo = json.loads(gzip.decompress(base64.b64decode(self.api.piece(self.data, "dresden-pieces", folder.name,
                                                                          "geometry.json.gz")["data"])))
        files = geo["pieces"]["files"]
        self.assertEqual(len({f["placement"] for f in files}), 33)
        for f in files:   # every piece the page will ask for: served, under the cap, its runs' bytes all there
            got = base64.b64decode(self.api.piece(self.data, "dresden-pieces", folder.name, f["file"])["data"])
            self.assertLess(len(got), self.api.PIECE_MAX)
            self.assertEqual(len(gzip.decompress(got)), sum(n for _, _, n in f["runs"]), f["file"])
        self.api.piece(self.data, "dresden-pieces", folder.name, "solid.json.gz")

    def test_inspect_board_shows_the_evidence_board(self):
        """construct_inspect board=true: the evidence board, shown in the chat like a build (no new tool), but never
        the project's page or one of its builds on the Constructs page."""
        props = self.ctx.tools["construct_inspect"]["schema"]["parameters"]["properties"]
        self.assertEqual(props["board"]["type"], "boolean")
        r = self.call("construct_start", {"example": "volkswagen-t1-samba"})
        b = self.call("construct_inspect", {"project": r["project"], "board": True})
        self.assertEqual((b["kind"], b["project"]), ("construct", r["project"]))
        self.assertGreater(b["sources"], 0)
        loader = media_paths(b)[0]
        self.assertEqual(loader.name, "loader.html")
        card = json.loads((loader.parent / "card.json").read_text(encoding="utf-8"))
        self.assertEqual(card["kind"], "board")
        self.assertIn("window.BOARD = ", html_of(self.api.view(self.data, r["project"], loader.parent.name)))
        with self.assertRaises(Exception):   # no construct page yet: the board is not one
            self.api.view(self.data, r["project"])
        self.assertTrue(Path(r["project_dir"], "board.html").is_file())
        built = self.call("construct_build", {"project": r["project"], "thumbnail": False})
        row = self.api.project(self.data, r["project"])
        self.assertEqual([x["build"] for x in row["builds"]], [built["build"]])
        self.assertEqual(self.api.view(self.data, r["project"])["card"]["build"], built["build"])
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        self.assertRegex(js, r"MEDIA_TOOLS = \[[^\]]*'construct_inspect'")
        # removing its pictures goes through construct_command, inside the project only
        out = self.call("construct_command", {"argv": ["board", "/", "--remove-images"]})
        self.assertIn("outside", json.dumps(out))

    def test_open_a_shipped_world_opens_yours_and_every_build_is_published(self):
        """The Worlds page's Open (owner's finding: nine clicks made nine copies, one shown): a world you already have
        opens as yours; only Another copy (open-world <name> new) copies it again; a build that ended while no page
        followed it is published by settle; the page's backend lists your copies of each shipped world."""
        handle, wt, jobs = self.mod.commands.handle, self.mod.world_tools, self.mod.jobs
        out = handle("open-world the-shed new")
        m = re.match(r"^Opened the-shed as (\S+)\. Building \(build (\S+), job ([0-9a-f]{12})\)\.", out)
        self.assertTrue(m, out)
        mine, build, job = m.groups()
        self.assertEqual(wt.copies_of_example("the-shed")[0][0], mine)            # the newest copy
        jobs.wait(job, 600)                                                       # ended, and nobody asked
        self.assertFalse(wt._shown(mine))
        # a build job with no record of what it built (an older or foreign record) is passed over, never fatal
        odd = jobs.start("build", "build", project="no-such-build", label="a build without its finish record")
        jobs.wait(odd, 120)
        self.assertRegex(handle("settle"), r"^Settled \d+ ended build")
        self.assertTrue(wt._shown(mine))                                          # published all the same
        self.assertEqual(self.api.card(self.data, mine, build)["kind"], "world")
        n = len(wt.copies_of_example("the-shed"))
        self.assertEqual(handle("open-world the-shed"), "Yours already: %s (shown)." % mine)   # no new copy
        self.assertEqual(handle("open-world the-shed"), "Yours already: %s (shown)." % mine)
        self.assertEqual(len(wt.copies_of_example("the-shed")), n)
        rows = {r["name"]: r for r in self.api.example_worlds(self.pkg, root=self.data)}
        self.assertIn({"project": mine, "shown": True}, [{k: c[k] for k in ("project", "shown")} for c in rows["the-shed"]["yours"]])
        self.assertEqual(self.api.example_worlds(self.pkg)[0].get("yours"), [])   # without the data folder: none known
        # a copy whose build still runs: Open follows that build instead of starting another or copying again
        again = re.match(r"^Opened the-shed as (\S+)\. Building \(build (\S+), job ([0-9a-f]{12})\)\.", handle("open-world the-shed new"))
        self.assertTrue(again)
        out = handle("open-world the-shed")
        self.assertIn(out, ("Building yours: %s (build %s, job %s)." % again.groups(), "Yours already: %s (shown)." % again.group(1)))
        self.assertEqual(len(wt.copies_of_example("the-shed")), n + 1)
        jobs.wait(again.group(3), 600)
        handle("settle")
        self.assertIn("could not", handle("open-world nowhere"))
        # the page asks with its own quiet session, never the chat in front; it opens once per click
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        self.assertNotIn("focusedSessionId", js)
        for needle in ("const OPEN_VERB = { world: 'open-world', construct: 'open-example' }", "openShippedThing('world', w, again,",
                       "if (was && was.state !== 'failed') return",
                       "'construct settle'", "Open yours", "Another copy", "function Crumbs", "'Where you are'",
                       "position: 'sticky'", "if (busyRef.current) return"):
            self.assertIn(needle, js)

    def test_a_shipped_then_and_now_brings_what_its_board_reads(self):
        """The Parthenon and Corinth ship as then-and-nows: on the start-from list with their periods, and opened,
        the project holds the build input, the check, the open questions and the credited photographs (never the
        dossier's texts or the held-out material), so its board and its Check work at once."""
        catalog = {c["name"]: c for c in json.loads((self.pkg / "examples" / "catalog.json").read_text(encoding="utf-8"))}
        for name in ("parthenon-then-and-now", "apollo-at-corinth-then-and-now"):
            self.assertEqual(len(catalog[name]["periods"]), 2)
            shipped = [p.relative_to(self.pkg / "examples" / name).as_posix() for p in (self.pkg / "examples" / name).rglob("*") if p.is_file()]
            self.assertFalse([x for x in shipped if x.endswith((".pdf", ".txt")) or x.startswith(("heldout", "dossier/sources"))
                              or "ground_truth" in x], shipped)
        self.assertEqual(catalog["garden-shed"]["periods"], [])
        r = self.call("construct_start", {"example": "apollo-at-corinth-then-and-now"})
        folder = Path(r["project_dir"])
        for rel in ("build/facts.json", "build/import-report.json", "dossier/open_questions.md", "dossier/photos/credits.json",
                    "verification/calibration.json", "defects.md", "scene.materials.json"):
            self.assertTrue((folder / rel).is_file(), rel)
        credits = json.loads((folder / "dossier" / "photos" / "credits.json").read_text(encoding="utf-8"))
        self.assertTrue(credits and all((folder / "dossier" / "photos" / Path(c["file"]).name).is_file() for c in credits))
        check = self.api._check(self.api.home(folder / "scene.json"))
        self.assertEqual(check["line"], "No independent check")   # consistency checks only, as its import report says
        self.assertIn("Consistency checks only", check["why"])
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        self.assertIn("Array.isArray(e.periods) && e.periods.length > 1", js)

    def test_a_shipped_then_and_now_opens_with_its_board_and_opens_yours_after(self):
        """Owner: opening the shipped Parthenon made a second copy, with no evidence board. Open makes the board with
        the build (from the files the example brings) and both are published even with no page following them;
        Open again opens yours; only Another copy (open-example <name> new) copies again."""
        handle, wt, jobs = self.mod.commands.handle, self.mod.world_tools, self.mod.jobs
        out = handle("open-example apollo-at-corinth-then-and-now new")
        m = re.match(r"^Opened apollo-at-corinth-then-and-now as (\S+)\. Building \(build (\S+), job ([0-9a-f]{12})\)\. "
                     r"Making its evidence board \(board job ([0-9a-f]{12})\)\.$", out)
        self.assertTrue(m, out)
        mine, build, job, board_job = m.groups()
        jobs.wait(job, 900)
        jobs.wait(board_job, 900)
        self.assertRegex(handle("settle"), r"^Settled \d+")      # both published, though nothing followed them
        h = self.api.history(self.data, mine)
        self.assertTrue(h["board"] and not h["board"]["stale"], h)
        self.assertFalse(h["board_making"])
        self.assertEqual(h["check"]["line"], "No independent check")
        n = len(wt.copies_of_construct("apollo-at-corinth-then-and-now"))
        self.assertEqual(handle("open-example apollo-at-corinth-then-and-now"), "Yours already: %s (shown)." % mine)
        self.assertEqual(len(wt.copies_of_construct("apollo-at-corinth-then-and-now")), n)   # no new copy, no new board
        rows = {r["name"]: r for r in self.api.examples(self.pkg, root=self.data)}
        self.assertEqual(rows["apollo-at-corinth-then-and-now"]["yours"][0]["project"], mine)
        self.assertEqual(self.api.examples(self.pkg)[0]["yours"], [])
        # a plain shipped construct: no board, and Open twice is one copy
        first = re.match(r"^Opened state-bench as (\S+)\.", handle("open-example state-bench new"))
        self.assertTrue(first)
        self.assertNotIn("evidence board", handle("open-example state-bench"))
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        for needle in ("openShippedThing('construct', e, again, note)", "'Open yours'", "'Make board'",
                       "h && h.board_making", "'construct settle'"):
            self.assertIn(needle, js)

    # The Desktop half's Open run in Node with a fake host and backend (no browser): the import lines become stubs and
    # the scenarios below drive the page's own functions, with a clock that moves only when the page sleeps.
    OPEN_DRIVER = r"""
const out = {}
const fake = { now: 0 }
clock.now = () => fake.now
function host(answers) {   // answers: command -> [answer or Error, ...] (the last repeats)
  const asked = []
  sdk.host = { state: { profile: { get: () => '' } }, request: async (method, params) => {
    if (method === 'session.create') return { session_id: 'page' }
    asked.push(params.command)
    const key = Object.keys(answers).find(k => params.command.startsWith(k))
    if (!key) throw new Error('unexpected command ' + params.command)
    const list = answers[key]
    const a = list.length > 1 ? list.shift() : list[0]
    if (a instanceof Error) { fake.now += 30000; throw a }
    return { output: typeof a === 'function' ? a() : a }
  } }
  return asked
}
function backend(routes) {   // routes: path prefix -> function(path) returning a value or throwing
  CTX = { setTimeout: (fn, ms) => { fake.now += ms; setImmediate(fn) },
    rest: async path => { const k = Object.keys(routes).find(p => path.startsWith(p)); if (!k) throw new Error('404 Not Found'); return routes[k](path) } }
}
const late = () => new Error('request timed out after 30s: slash.exec')
const B = '20261211-060000-abcd', J = '0123456789ab'
const dresden = { name: 'dresden-neumarkt', title: 'Dresden Neumarkt with the Frauenkirche', placements: 33 }
async function world(answers, routes) {
  fake.now = 0
  const asked = host(answers)
  backend(routes)
  const notes = []
  openListeners.clear()
  openListeners.add(() => { const o = OPENS[dresden.name]; if (o) notes.push(o.state + ': ' + o.note) })
  delete OPENS[dresden.name]
  await openShippedWorld(dresden)
  return { asked, notes, end: Object.assign({}, OPENS[dresden.name]), seconds: fake.now / 1000 }
}
const notThere = () => { throw new Error('404 no such build') }

// 1. a slow open: the first ask runs out of the host's 30 s, the second finds the copy it made; the build runs for
// minutes, then ends; the gateway publishes it; the world opens
let built = false, runningFor = 0
out.slow = await world({
  'construct open-world dresden-neumarkt': [late(), 'Building yours: dresden-neumarkt-with-the-frauenkirche (build ' + B + ', job ' + J + ').'],
  'construct job': [() => built ? 'Job ' + J + ' finished (build ' + B + ').' : 'Job ' + J + ' is running.'] },
  { '/card': () => { if (!built) notThere(); return { kind: 'world' } },
    '/job': () => { runningFor += 1; const state = runningFor < 200 ? 'running' : 'ended'
      if (state === 'ended' && runningFor > 201) built = true
      return { job: J, state, elapsed_s: Math.min(runningFor, 200) * 2 } } })

// 2. the build fails: its own last lines on the card, not a silent nothing
out.failed = await world({
  'construct open-world dresden-neumarkt': ['Opened dresden-neumarkt as dresden-neumarkt-with-the-frauenkirche. Building (build ' + B + ', job ' + J + ').'],
  'construct job': ['Job ' + J + ' failed: the build failed:\nconstruct: compiling world\nWorldError: placement coselpalais stands on nothing.'] },
  { '/card': notThere, '/job': () => ({ job: J, state: 'failed', elapsed_s: 95,
      error: 'construct: compiling world\nWorldError: placement coselpalais stands on nothing.' }) })

// 3. the gateway's own refusal, said as it is
out.refused = await world({ 'construct open-world dresden-neumarkt': ['Construct could not do that: no example world \'dresden-neumarkt\''] }, {})

// 4. Hermes never answers: asked six times, then an error that says so
out.silent = await world({ 'construct open-world dresden-neumarkt': [late()] }, {})

// 5. a backend without /job (not restarted since the update): the gateway's word, every poll
let polls = 0
out.oldBackend = await world({
  'construct open-world dresden-neumarkt': ['Opened dresden-neumarkt as dresden-neumarkt-with-the-frauenkirche. Building (build ' + B + ', job ' + J + ').'],
  'construct job': [() => ++polls < 40 ? 'Job ' + J + ' is running.' : 'Job ' + J + ' finished (build ' + B + ').'] },
  { '/card': () => { if (polls < 40) notThere(); return { kind: 'world' } } })

// 6. a construct (Open yours on the Constructs page): yours already, opened at once
host({ 'construct open-example parthenon-then-and-now': ['Yours already: parthenon-then-and-now (shown).'] })
backend({})
out.yours = await openShippedThing('construct', { name: 'parthenon-then-and-now', title: 'The Parthenon' }, false, () => {})
console.log(JSON.stringify(out))
"""

    def run_desktop(self, driver):
        """plugin.js as the package ships it, its three imports replaced by stubs, with `driver` appended; its JSON."""
        import subprocess
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        stubs = ("const sdk = {}\nconst React = { Fragment: 'f', useCallback() {}, useEffect() {}, useRef() {}, useState() {} }\n"
                 "const jsx = () => null, jsxs = () => null\n")
        imports = re.findall(r"^import .*$", js, re.M)
        self.assertEqual(len(imports), 3, imports)
        for line in imports:
            js = js.replace(line + "\n", "", 1)
        js = js.replace("export default {", "const PLUGIN = {", 1)
        with tempfile.TemporaryDirectory() as t:
            page = Path(t) / "page.mjs"
            page.write_text(stubs + js + "\n" + driver, encoding="utf-8")
            r = subprocess.run(["node", str(page)], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js to run the Desktop half")
    def test_an_open_longer_than_the_hosts_timeout_ends_in_the_view_or_its_error(self):
        """Owner's finding, 11 Dec: Dresden's Open showed "building" for 15 s, then nothing; the Parthenon's said
        "request timed out after 30s: slash.exec". The host gives up on a command after 30 s while a world builds for
        minutes: an Open now follows the build itself (/job), asks again when a command runs out of time, and ends in
        the view or the real error, on the card."""
        r = self.run_desktop(self.OPEN_DRIVER)
        slow = r["slow"]
        self.assertEqual(slow["end"]["state"], "ready", slow)
        self.assertEqual(slow["end"]["project"], "dresden-neumarkt-with-the-frauenkirche")
        self.assertGreater(slow["seconds"], 400)   # far past the host's 30 s
        self.assertEqual(slow["asked"][:2], ["construct open-world dresden-neumarkt"] * 2)   # asked again, never "new"
        self.assertTrue(any("did not answer in time" in n for n in slow["notes"]), slow["notes"])
        self.assertTrue(any(n.startswith("building: Building it: 6 min") and "33 constructs takes several minutes" in n
                            for n in slow["notes"]), slow["notes"])
        self.assertTrue(any("putting it on the page" in n for n in slow["notes"]), slow["notes"])
        self.assertLess(len([c for c in slow["asked"] if c.startswith("construct job")]), 20)   # read from /job, not asked
        failed = r["failed"]
        self.assertEqual(failed["end"]["state"], "failed")
        self.assertIn("WorldError: placement coselpalais stands on nothing.", failed["end"]["note"])
        self.assertTrue(failed["end"]["note"].startswith("Its build failed: "), failed["end"])
        self.assertEqual(r["refused"]["end"]["state"], "failed")
        self.assertIn("no example world", r["refused"]["end"]["note"])
        silent = r["silent"]
        self.assertEqual((silent["end"]["state"], len(silent["asked"])), ("failed", 6), silent)
        self.assertIn("did not answer, 6 times", silent["end"]["note"])
        self.assertFalse([n for n in silent["notes"] if "7 of 6" in n])
        self.assertEqual(r["oldBackend"]["end"]["state"], "ready", r["oldBackend"])
        self.assertEqual(r["yours"], {"project": "parthenon-then-and-now", "ready": True})
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        # the error and the progress are on the world's own card, and an error frees the Constructs page
        self.assertIn("o && o.state !== 'ready' ? o.note : str(w.summary, 170)", js)
        self.assertIn("const busy = !!(opening && !opening.failed)", js)
        self.assertIn("else missed('It was built as", js)

    def test_an_open_returns_at_once_and_its_build_is_read_without_a_command(self):
        """The Worlds page's Open of Dresden took 90 s in the gateway (Construct's check of its 33 constructs, on a
        busy Mac): the page's Open writes the world as it ships and its build checks it. /job reads a build's state
        for the page (never writes, never publishes), and a failed build's own last lines."""
        handle, wt, jobs = self.mod.commands.handle, self.mod.world_tools, self.mod.jobs
        checked = []
        real = wt.check
        wt.check = lambda *a, **k: checked.append(a) or real(*a, **k)
        try:
            t0 = time.time()
            out = handle("open-world dresden-neumarkt new")
            took = time.time() - t0
        finally:
            wt.check = real
        m = re.match(r"^Opened dresden-neumarkt as (\S+)\. Building \(build (\S+), job ([0-9a-f]{12})\)\.", out)
        self.assertTrue(m, out)
        mine, build, job = m.groups()
        try:
            self.assertEqual(checked, [])   # no check in the command: its build checks it
            self.assertLess(took, 25, "the page's Open must answer well inside the host's 30 s")
            folder = self.mod.runtime.project_dir(mine)
            self.assertIn("summary", json.loads((folder / "world.json").read_text(encoding="utf-8")))
            st = self.api.job(self.data, job)
            self.assertEqual((st["state"], st["project"], st["build"]), ("running", mine, build))
            self.assertIsInstance(st["elapsed_s"], float)
        finally:
            jobs.cancel(job)   # the whole of Dresden is built by test_dresden_opens_in_pieces_from_the_plugin_alone
            jobs.wait(job, 60)
        self.assertIn(self.api.job(self.data, job)["state"], ("ended", "stopped"))
        # a build that fails: its own error, read by /job, then the gateway's answer, then /job again with its result
        bad = json.loads((folder / "world.json").read_text(encoding="utf-8"))
        bad["placements"][1]["construct"] = "constructs/no-such-house/scene.json"
        (folder / "world.json").write_text(json.dumps(bad), encoding="utf-8")
        _, job = wt._rebuild_later(mine, folder, folder / "world.json")
        jobs.wait(job, 300)
        self.assertEqual(self.api.job(self.data, job)["state"], "ended")
        self.assertRegex(handle("job " + job), r"^Job %s failed" % job)
        st = self.api.job(self.data, job)
        self.assertEqual(st["state"], "failed")
        self.assertIn("no-such-house", st["error"])
        self.assertLessEqual(len(st["error"]), 600)
        for wrong in ("../jobs", "zzzzzzzzzzzz", "0123456789ab"):
            with self.assertRaises(self.api.NotFound):
                self.api.job(self.data, wrong)
        api = (self.pkg / "dashboard" / "plugin_api.py").read_text(encoding="utf-8")
        self.assertIn('@router.get("/job")', api)
        self.assertIn("GET /job?id=", api)
        # the description each shipped world's card shows: Dresden's too
        worlds = json.loads((self.pkg / "examples" / "worlds.json").read_text(encoding="utf-8"))
        self.assertEqual([w["name"] for w in worlds if not w["summary"].strip()], [])
        self.mod.runtime.remove_tree(folder)

    def test_a_process_that_has_ended_is_seen_gone_without_being_touched(self):
        """CI, 11 Dec: on Windows a cancelled build stayed 'running' on the page (its end record is never written
        and the page took every pid for alive), and os.kill(pid, 0) there would end a live job. Both the page and the
        gateway ask without touching the process."""
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait(timeout=60)
        for alive in (self.api._pid_alive, self.mod.runtime.pid_alive):
            self.assertTrue(alive(os.getpid()))
            self.assertFalse(alive(child.pid))
            self.assertFalse(alive(None))
            self.assertFalse(alive("x"))
        live = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            self.assertTrue(self.mod.runtime.pid_alive(live.pid))
            self.assertTrue(self.api._pid_alive(live.pid))
            self.assertIsNone(live.poll())   # asked, never ended
        finally:
            live.kill()
            live.wait(timeout=30)

    def test_two_packs_in_the_same_second_never_share_a_name(self):
        """The default pack name in Hermes: two packs of one world started in the same second (or the same
        microsecond, the first still being written) each get their own file, and a pack on disk is never reused."""
        tools = self.mod.tools
        t = time.mktime(time.strptime("2026-11-17 21:00:08", "%Y-%m-%d %H:%M:%S")) + 0.25
        a, b = tools.pack_out("street-a", now=t), tools.pack_out("street-a", now=t)   # nothing written yet
        self.assertNotEqual(a, b)
        self.assertEqual(sorted([b.name, a.name]), [a.name, b.name])   # in the order they were made
        c = tools.pack_out("street-a", now=t + 0.5)
        self.assertEqual(len({a, b, c}), 3)
        self.assertTrue(all(p.name.startswith("street-a-20261117T210008-") for p in (a, b, c)))
        # a pack already on disk from another process: its name is passed over, the file never touched
        d = self.mod.runtime.data_dir() / "packs" / "street-b-20261117T210008-250000.construct-pack.zip"
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_bytes(b"an earlier pack")
        e = tools.pack_out("street-b", now=t)
        self.assertNotEqual(e, d)
        self.assertEqual(d.read_bytes(), b"an earlier pack")
        # through construct_command, two packs of the same world back to back both finish, each in its own file
        w = self.until_done(self.call("construct_world", {"op": "new", "title": "Same second street", "construct": "garden-shed"}))
        self.assertTrue(w.get("success"), w)
        jobs = [self.until_done(self.call("construct_command", {"argv": ["pack", "--no-audit"], "project": w["project"]}))
                for _ in range(2)]
        for k in jobs:
            self.assertEqual(k.get("exit"), 0, k)
        outs = [k["argv"][k["argv"].index("--out") + 1] for k in jobs]
        self.assertNotEqual(outs[0], outs[1])
        self.assertTrue(all(Path(o).is_file() for o in outs))

    def test_desktop_board_report_and_consent_commands(self):
        """The project view's Evidence board and Report (jobs started by /construct board and /construct explain), a
        build card's engine version, and the info panel's Turn on (/construct usage), with no new tool."""
        from .test_board import project as temple_project
        folder = temple_project(self.mod.runtime.projects_root(), calibration=True)
        cal = folder / "ground-truth" / "calibration.json"
        doc = json.loads(cal.read_text())
        for row in doc["checks"]:
            row["status"] = "checked"   # as calibrate writes each row
        cal.write_text(json.dumps(doc))
        built = self.call("construct_build", {"project": "temple", "thumbnail": False})
        self.assertEqual(self.api.card(self.data, "temple", built["build"])["engine"], self.mod.runtime.version())
        handle = self.mod.commands.handle
        rows = {r["project"]: r for r in self.api.projects(self.data)}
        self.assertTrue(rows["temple"]["historical"])
        self.assertIsNone(rows["temple"]["board"])
        out = handle("board temple")
        m = re.search(r"\(build (\S+), job ([0-9a-f]{12})\)", out)
        self.assertTrue(m, out)
        self.mod.jobs.wait(m.group(2), 600)
        self.assertIn("(build %s)" % m.group(1), handle("job " + m.group(2)))
        h = self.api.history(self.data, "temple")
        self.assertEqual((h["board"]["build"], h["board"]["stale"]), (m.group(1), False))
        self.assertEqual(h["check"]["line"], "1 of 1 within band")
        b = self.api.board(self.data, "temple")
        self.assertIn("window.BOARD = ", html_of(b))
        self.assertEqual(self.api.view(self.data, "temple")["card"]["build"], built["build"])   # the page stays the construct's
        out = handle("explain temple")
        job = re.search(r"job ([0-9a-f]{12})", out).group(1)
        self.mod.jobs.wait(job, 600)
        self.assertIn("finished", handle("job " + job))
        report = self.api.history(self.data, "temple")["report"]
        self.assertIn("Test temple", report["text"])
        self.assertFalse(report["stale"])
        self.assertFalse(list((self.data / "shown" / "temple").glob(".explain-*")))   # its work file is gone
        self.assertIn("Usage: /construct usage on|off", handle("usage maybe hermes"))
        with tempfile.TemporaryDirectory() as cfg:
            old = os.environ.get("XDG_CONFIG_HOME"), os.environ.pop("CONSTRUCT_USAGE", None)
            os.environ["XDG_CONFIG_HOME"] = cfg
            try:
                self.assertIn("may now read hermes", handle("usage on hermes"))
                self.assertTrue(self.mod.usage.enabled("hermes"))
                self.assertIn("no longer reads", handle("usage off hermes"))
                self.assertFalse(self.mod.usage.enabled("hermes"))
            finally:
                if old[0] is None:
                    os.environ.pop("XDG_CONFIG_HOME", None)
                else:
                    os.environ["XDG_CONFIG_HOME"] = old[0]
                if old[1] is not None:
                    os.environ["CONSTRUCT_USAGE"] = old[1]
        self.assertEqual(len(self.ctx.tools), 13)
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        for needle in ("'Historical'", "'Then & Now'", "construct:period", "'construct board '", "'construct usage on '",
                       "How it was made", "kind: 'board'"):
            self.assertIn(needle, js)
        loader = (self.pkg / "templates" / "loader.html").read_text(encoding="utf-8")
        self.assertIn('kind === "board"', loader)
        self.assertIn("construct:link", loader)

    def test_inspect_t1_reads_its_record(self):
        r = self.call("construct_start", {"example": "volkswagen-t1-samba"})
        self.assertTrue(Path(r["project_dir"], "scene.materials.json").is_file())
        info = self.call("construct_inspect", {"project": r["project"]})
        groups = info["parts"]["by_certainty"]
        self.assertEqual(sum(g["count"] for g in groups.values()), info["parts"]["count"])
        self.assertIn("designed", groups)
        self.assertIn("wheelbase 2.4 m", info["dimensions"]["verified"])
        self.assertEqual(len(info["articulations"]["items"]), 9)
        self.assertTrue(all(re.match(r"^-?[0-9.]+ (deg|m)$", a["travel"]) for a in info["articulations"]["items"]))
        self.assertEqual(info["authoring"]["tier"], "masterpiece")
        self.assertGreater(info["authoring"]["rounds"]["count"], 0)
        self.assertTrue(any(s.get("ref", "").startswith("https://") for s in info["sources"]["items"]))
        self.assertLess(len(json.dumps(info)), 24000)

    def test_check_fit_t1_names_parts_and_fixes(self):
        r = self.call("construct_start", {"example": "volkswagen-t1-samba"})
        c = self.until_done(self.call("construct_check", {"project": r["project"], "fit": True}))
        self.assertIn("fit", c, json.dumps(c)[:1500])
        issues = c["fit"]["issues"]
        self.assertTrue(issues)
        self.assertTrue(all(i["fix"] and (len(i["parts"]) == 2 and i["code"] in ("pokes", "buried", "crosses-glass") or
                                          len(i["parts"]) == 1 and i["code"] in ("open", "glass-gap")) for i in issues), issues)
        mirror = [i for i in issues if set(i["parts"]) == {"mirror-arm", "mirror-head"}]
        self.assertTrue(mirror, [i["parts"] for i in issues])
        self.assertIn("mirror-head", mirror[0]["fix"])

    @unittest.skipUnless(CAPTURE and FFMPEG, "a film needs a Chromium-family browser and ffmpeg")
    def test_film_runs_as_a_job(self):
        r = self.call("construct_start", {"from_path": str(V2 / "cd.json")})
        f = self.call("construct_film", {"project": r["project"], "seconds": 1, "fps": 12, "size": "320x200"})
        self.assertIn(f.get("state"), ("running", "done"), f)   # a one-second film may end while the call waits
        done = self.until_done(self.call("construct_job", {"job_id": f["job_id"]}), 240)
        self.assertTrue(done.get("success"), done)
        (mp4,) = media_paths(done)
        self.assertTrue(mp4.is_file() and mp4.suffix == ".mp4")
        self.assertEqual(done["film"]["reactivity"], 1)   # the default, said
        self.assertEqual(self.call("construct_job", {"job_id": f["job_id"]})["file_path"], done["file_path"])  # kept
        self.assertIn(f["job_id"], [j["job_id"] for j in self.call("construct_job")["jobs"]])

    @unittest.skipUnless(CAPTURE and FFMPEG, "a film needs a Chromium-family browser and ffmpeg")
    def test_jobs_stop_on_cancel_and_unload(self):
        r = self.call("construct_start", {"from_path": str(V2 / "lighthouse.json")})
        a = self.call("construct_film", {"project": r["project"], "seconds": 120, "size": "320x200"})
        b = self.call("construct_film", {"project": r["project"], "seconds": 120, "size": "320x200"})
        c = self.call("construct_job", {"job_id": a["job_id"], "cancel": True})
        self.assertTrue(c["cancelled"])
        self.assertEqual(self.until_done(c, 30)["state"], "failed")
        self.mod.jobs.stop_all()   # what ctx.on_unload runs
        self.assertEqual(self.until_done(self.call("construct_job", {"job_id": b["job_id"]}), 30)["state"], "failed")

    # ------------------------------------------------------------------ edit, inspect sizes, verified exports, jobs

    def test_edit_by_part_id(self):
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        project, scene = r["project"], Path(r["scene"])
        before = json.loads(scene.read_text(encoding="utf-8"))
        body = next(p for p in before["parts"] if p["id"] == "knob-body")
        ops = [{"op": "move", "part": "knob-body", "by": [0, 0.001, 0]},
               {"op": "set", "part": "knob-*", "field": "look.weight", "value": 1.3},
               {"op": "add_fact", "fact": {"key": "test-depth", "value": 0.02, "unit": "m", "certainty": "user_supplied",
                                           "source": before["sources"][0]["id"]}},
               {"op": "certainty", "part": "knob-body", "certainty": "inferred", "basis": ["test-depth"]}]
        dry = self.call("construct_edit", {"project": project, "operations": ops, "dry_run": True})
        self.assertFalse(dry["written"], dry)
        self.assertEqual(json.loads(scene.read_text(encoding="utf-8")), before)
        e = self.call("construct_edit", {"project": project, "operations": ops})
        self.assertTrue(e["written"], e)
        self.assertTrue(e["check"]["ok"], e["check"])
        self.assertEqual(e["applied"][0]["changes"][0]["before"], body["at"])
        self.assertAlmostEqual(e["applied"][0]["changes"][0]["after"][1], body["at"][1] + 0.001)
        self.assertGreater(len(e["applied"][1]["changes"]), 1)   # the pattern matched every knob part
        after = json.loads(scene.read_text(encoding="utf-8"))
        self.assertEqual(next(p for p in after["parts"] if p["id"] == "knob-body")["basis"], ["test-depth"])
        self.assertEqual(json.loads(Path(e["undo"]).read_text(encoding="utf-8")), before)
        # an edit that breaks the scene is not written, and names its step
        bad = self.call("construct_edit", {"project": project, "operations": [
            {"op": "move", "part": "knob-body", "by": [0, 0.001, 0]}, {"op": "set", "part": "knob-body", "field": "role", "value": "nope"}]})
        self.assertFalse(bad["written"])
        self.assertTrue(bad["introduced"])
        self.assertIn("new_problems", bad["applied"][1])
        self.assertEqual(json.loads(scene.read_text(encoding="utf-8")), after)
        for refused in ([{"op": "set", "path": "assets.0.path", "value": "/etc/passwd"}],
                        [{"op": "set", "path": "notes", "value": {"path": "../../outside.png"}}],
                        [{"op": "move", "part": "no-such-part", "by": [0, 0, 0]}],
                        [{"op": "set", "part": "knob-body", "field": "id", "value": "x"}], [{"op": "launch"}], []):
            out = self.call("construct_edit", {"project": project, "operations": refused})
            self.assertFalse(out.get("written"), refused)
            self.assertIn("error", out, refused)
        self.assertEqual(json.loads(scene.read_text(encoding="utf-8")), after)
        outside = Path(self.tmp.name) / "outside-edit" / "knob.json"
        outside.parent.mkdir()
        shutil.copyfile(scene, outside)
        self.assertIn("outside the projects", self.call("construct_edit", {"scene": str(outside), "operations": ops[:1]})["error"])

    def test_edit_paths_take_brackets_pointers_and_dashes(self):
        se = _load(self.pkg / "scene_edit.py", "construct_scene_edit_under_test")
        self.assertEqual(se._segments("presentation.views[1].distance"), ["presentation", "views", "1", "distance"])
        self.assertEqual(se._segments("/authoring/rounds/5/summary"), ["authoring", "rounds", "5", "summary"])
        self.assertEqual(se._segments("assets[0].sha256"), ["assets", "0", "sha256"])
        self.assertEqual(se._segments("anchors.wall-mount"), ["anchors", "wall-mount"])
        for bad in ("a.__proto__.x", "/constructor/x", "notes.prototype", "a..b", "a[x]", "/a//b", "-a", "a.__init__",
                    "/a~1b", "a b"):
            with self.assertRaises(se.EditError, msg=bad):
                se._segments(bad)
        doc = {"anchors": {}, "presentation": {"views": [{"id": "a"}, {"id": "b", "distance": 1}]},
               "authoring": {"rounds": [{"summary": "x"}] * 6}}
        se.apply(doc, {"op": "set", "path": "presentation.views[1].distance", "value": 5})
        se.apply(doc, {"op": "set", "path": "/authoring/rounds/5/summary", "value": "shorter"})
        se.apply(doc, {"op": "set", "path": "anchors.wall-mount", "value": [0, 1, 0]})
        self.assertEqual(doc["presentation"]["views"][1]["distance"], 5)
        self.assertEqual(doc["authoring"]["rounds"][5]["summary"], "shorter")
        self.assertEqual(doc["anchors"]["wall-mount"], [0, 1, 0])
        se.apply(doc, {"op": "unset", "path": "anchors.wall-mount"})
        self.assertEqual(doc["anchors"], {})
        for refused in ({"op": "set", "path": "/placements/0/at", "value": [0, 0, 0]},
                        {"op": "set", "path": "parts[0].id", "value": "x"},
                        {"op": "set", "path": "assets[0].path", "value": "/etc/passwd"}):
            with self.assertRaises(se.EditError, msg=refused):
                se.apply({"assets": [{"path": "a.png"}], "parts": [{"id": "p"}], "placements": [{}]}, refused)
        # end to end: a bracketed path is written and validated like any other
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        e = self.call("construct_edit", {"project": r["project"], "operations": [
            {"op": "set", "path": "/title", "value": "A knob"}], "dry_run": True})
        self.assertNotIn("error", e)
        self.assertFalse(e.get("introduced"), e)
        self.assertEqual(e["applied"][0]["changes"][0]["field"], "/title")

    def test_an_update_the_gateway_has_not_loaded_is_said(self):
        # a Sol run met tools of an older version: the gateway had loaded them before the update reached the disk
        f = self.pkg / "tools.py"
        st = f.stat()
        self.assertNotIn("plugin_stale", self.call("construct_start", {}))
        try:
            os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
            r = self.call("construct_start", {})
            self.assertIn("restart the Hermes gateway", r["plugin_stale"])
            bad = self.call("construct_command", {"argv": ["no-such-command"]})
            self.assertIn("restart the Hermes gateway", bad["error"])
        finally:
            os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertNotIn("plugin_stale", self.call("construct_start", {}))

    def test_the_certainty_edit_takes_every_word_the_engine_does(self):
        # a Sol run found construct_edit refusing "analogy", which the scene itself accepts
        se = _load(self.pkg / "scene_edit.py", "construct_scene_edit_under_test")
        self.assertEqual(set(se.PART_CERTAINTIES), set(scene_mod.PART_CERTAINTIES))
        doc = {"parts": [{"id": "col-lost", "certainty": "inferred"}]}
        se.apply(doc, {"op": "certainty", "part": "col-lost", "certainty": {"size": "traced", "shape": "analogy"},
                       "analogy": {"of": "col-standing", "strength": "same_building"}})
        self.assertEqual(doc["parts"][0]["analogy"], {"of": "col-standing", "strength": "same_building"})
        with self.assertRaises(se.EditError):
            se.apply(doc, {"op": "certainty", "part": "col-lost", "certainty": "analogy", "analogy": "a column"})

    def test_removing_a_part_takes_what_is_written_on_it(self):
        se = _load(self.pkg / "scene_edit.py", "construct_scene_edit_under_test")
        doc = {"parts": [{"id": "a"}, {"id": "b"}], "annotations": [{"id": "n1", "part": "a"}, {"id": "n2", "part": "b"}],
               "labels": [{"id": "l1", "part": "b"}]}
        changes = se.apply(doc, {"op": "remove_part", "part": "b"})
        self.assertEqual((doc["annotations"], doc["labels"]), ([{"id": "n1", "part": "a"}], []))
        self.assertEqual([c["field"] for c in changes], ["", "annotations[n2]", "labels[l1]"])
        r = self.call("construct_start", {"example": "braun-sk4-knob"})   # the knob's flute carries a note
        e = self.call("construct_edit", {"project": r["project"], "operations": [{"op": "remove_part", "part": "knob-flute"}]})
        self.assertTrue(e["written"], e)
        self.assertIn("annotations[a-flute]", [c["field"] for c in e["applied"][0]["changes"]])

    def test_inspect_keeps_notes_requirements_and_the_provenance_note(self):
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        e = self.call("construct_edit", {"project": r["project"], "operations": [
            {"op": "add_fact", "fact": {"key": "fits-shaft", "value": "a 6 mm shaft with one flat", "certainty": "user_supplied",
                                        "source": "request", "requirement": True, "note": "the owner's. " * 40}},
            {"op": "unset", "part": "knob-bore-flat", "field": "source"},
            {"op": "certainty", "part": "knob-bore-flat", "certainty": "inferred", "basis": ["fits-shaft"]}]})
        self.assertTrue(e["written"], e)
        info = self.call("construct_inspect", {"project": r["project"]})
        fact = next(f for f in info["facts"]["items"] if f["key"] == "fits-shaft")
        self.assertTrue(fact["requirement"])
        self.assertLessEqual(len(fact["note"]), 240)
        self.assertTrue(next(f for f in info["facts"]["items"] if f["key"] == "bore")["note"].startswith("DESIGNED"))
        self.assertEqual(info["parts"]["by_certainty"]["designed"]["evidence"], {"designed to a requirement": 1})
        self.assertIn("Sizes are of two kinds", info["authoring"]["provenance_note"])

    def test_a_command_reports_only_what_it_wrote(self):
        tools = self.mod.tools
        folder = Path(self.tmp.name) / "cmd-folder"
        folder.mkdir()
        (folder / "earlier.png").write_bytes(b"x")    # the previous command's, a moment ago
        (folder / "changed.png").write_bytes(b"x")
        before = tools._snapshot(folder)
        (folder / "new.png").write_bytes(b"y")
        os.utime(folder / "changed.png", ns=(before[str(folder / "changed.png")] + 10**9,) * 2)
        rec = {"project": None, "finish": {"folder": str(folder), "since": time.time(), "argv": ["check"], "before": before}}
        out = tools._finish_command(rec, {"code": 0}, "")
        self.assertEqual(sorted(Path(f).name for f in out["files"]), ["changed.png", "new.png"])

    def test_a_file_url_is_held_to_the_project_like_a_path(self):
        """fetch copies a file the user attached from inside the projects only, given as a path or as a file: URL in
        any spelling; web addresses are left to fetch itself, which reaches public destinations only."""
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        with tempfile.TemporaryDirectory() as t:
            secret = Path(t) / "secret.png"
            secret.write_bytes(b"not for the agent")
            for arg in (str(secret), secret.as_uri(), secret.as_uri().replace("file://", "FILE://"),
                        "file://localhost" + secret.as_posix(), "file:" + secret.as_posix(), "file:///etc/hosts"):
                out = self.call("construct_command", {"argv": ["fetch", arg, "--into", "."], "project": r["project"]})
                self.assertIn("outside the project", out.get("error", ""), (arg, out))
        tools = self.mod.tools
        self.assertEqual(Path(tools.local_source("file:///a/b.png")), Path("/a/b.png"))   # a Windows path on Windows
        self.assertEqual(tools.local_source("photos/a.png"), "photos/a.png")
        self.assertIsNone(tools.local_source("https://example.org/a.png"))
        self.assertIsNone(tools.local_source("HTTP://example.org/a.png"))
        # inside the project, a file: URL is fetched as an attached file
        inside = Path(r["scene"]).parent / "mine.png"
        inside.write_bytes(png.encode(4, 4, lambda x, y: (1, 2, 3)))
        out = self.until_done(self.call("construct_command", {"argv": ["fetch", inside.as_uri(), "--into", "."],
                                                              "project": r["project"]}))
        self.assertEqual(out.get("exit"), 0, out)

    def test_usage_reading_is_turned_on_by_the_user_never_by_a_tool_call(self):
        """The agent may ask; only the user's own answer (/construct usage on <host>, the info panel's Turn on, or
        CONSTRUCT_USAGE in Hermes's environment) turns a host's usage reading on. `--usage off` stays allowed."""
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        with tempfile.TemporaryDirectory() as cfg, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": cfg}):
            os.environ.pop("CONSTRUCT_USAGE", None)
            for argv in (["metrics", ".", "--usage", "on"], ["metrics", ".", "--usage", "on", "--host", "hermes"],
                         ["metrics", ".", "--usage=on", "--host", "claude-code"]):
                out = self.call("construct_command", {"argv": argv, "project": r["project"]})
                self.assertIn("turned on by the user", out.get("error", ""), (argv, out))
                self.assertIn("/construct usage on <host>", out["error"])
            self.assertFalse(any(Path(cfg).rglob("*")), "nothing stored")
            self.assertFalse(self.mod.usage.enabled())
            out = self.until_done(self.call("construct_command", {"argv": ["metrics", ".", "--usage", "off"],
                                                                  "project": r["project"]}))
            self.assertEqual(out.get("exit"), 0, out)
            self.assertFalse(self.mod.usage.enabled())
            # the user's own slash command still turns it on
            self.assertIn("may now read hermes", self.ctx.commands["construct"]["handler"]("usage on hermes"))
            self.assertTrue(self.mod.usage.enabled("hermes"))
            # for the active profile's database only, never another profile's
            u = self.mod.usage
            self.assertTrue(u.enabled("hermes", hermes_db=u.state_db(self.mod.runtime.data_dir())))
            self.assertFalse(u.hermes_allowed(Path(cfg) / "profiles" / "other" / "state.db"))
        skill = (self.pkg / "skills" / "construct" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn('"--usage", "on"', skill)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js to run the Desktop half")
    def test_full_screen_opens_a_workspace_tab_through_the_sdk(self):
        r = self.run_desktop("""
const opened = []
const out = {}
out.without = openWhole('card-x', 'X', () => 'never')
sdk.host = { openWorkspace(id, opts) { opened.push({ id, title: opts.title, minWidth: opts.minWidth, page: opts.render() }); return () => opened.push('closed') } }
out.with = openWhole('card-x', 'X', close => { out.close = close; return 'the card' })
out.close()
sdk.host = { openWorkspace() { throw new Error('not here') } }
out.throws = openWhole('card-y', 'Y', () => 'never')
out.opened = opened
console.log(JSON.stringify(out))
""")
        self.assertFalse(r["without"])   # an older Hermes: the card grows in place instead
        self.assertTrue(r["with"])
        self.assertFalse(r["throws"])
        self.assertEqual(r["opened"], [{"id": "construct-card-x", "title": "X", "minWidth": 480, "page": "the card"},
                                       "closed"])

    def test_the_world_runs_scheduler_runs_through_construct_command(self):
        """`world schedule` is the one world op construct_command runs (construct_world has no op for it): it reads the
        members' runs and writes the world's schedule.json, inside the project; any other world op goes to
        construct_world, as before."""
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        folder = Path(r["scene"]).parent
        (folder / "w").mkdir()
        (folder / "w" / "world.json").write_text("{}")
        for mid, st in (("a", {"step": "recorded", "status": "running"}), ("b", {"step": "packet", "status": "running"})):
            (folder / "w" / "members" / mid).mkdir(parents=True)
            (folder / "w" / "members" / mid / "state.json").write_text(json.dumps(dict(st, round=2, best_round=1, no_gain=0,
                                                                                        max_rounds=12)))
        out = self.until_done(self.call("construct_command", {"argv": ["world", "schedule", "w", "--runs", "members/*"],
                                                              "project": r["project"]}))
        self.assertEqual(out.get("exit"), 0, out)
        self.assertIn("jobs at once now", out["output"])
        self.assertIn("ONE fresh critic", out["output"])
        self.assertTrue((folder / "w" / "schedule.json").is_file())
        bad = self.call("construct_command", {"argv": ["world", "place", "w"], "project": r["project"]})
        self.assertIn("construct_world", json.dumps(bad))
        far = self.call("construct_command", {"argv": ["world", "schedule", "/", "--runs", "x/*"], "project": r["project"]})
        self.assertIn("outside", json.dumps(far))

    def test_an_edit_reports_only_what_it_changed_and_checks_once(self):
        """Finding 54: every construct_edit result carried the whole check again (9 of its 10 thousand characters on
        a Prague house), re-read every later turn, and each edit checked the scene twice. Now the check lists only
        what the edit changed, and the scene as it stood is the last edit's check, kept beside the edits."""
        r = self.call("construct_start", {"example": "garden-shed-planned"})
        op = lambda y: {"op": "move", "part": "door-latch-keep", "by": [0, y, 0]}
        first = self.call("construct_edit", {"project": r["project"], "operations": [op(0.001)]})
        self.assertTrue(first.get("written"), first)
        self.assertIn("unchanged", first["check"])
        self.assertTrue((Path(r["scene"]).parent / "edits" / ".check-cache.json").is_file())
        second = self.call("construct_edit", {"project": r["project"], "operations": [op(-0.001)]})
        self.assertTrue(second.get("written"), second)
        self.assertEqual([d for d in second["check"]["diagnostics"] if d.get("severity") != "error"], [])
        self.assertEqual(second["check"]["unchanged"], second["check"]["warnings"])

    def test_an_edit_that_times_out_says_nothing_was_written(self):
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        scene = Path(r["scene"])
        before = scene.read_bytes()
        tools = self.mod.tools
        old = tools.EDIT_TIMEOUT
        tools.EDIT_TIMEOUT = 0.001
        try:
            out = self.call("construct_edit", {"project": r["project"], "operations": [
                {"op": "move", "part": "knob-body", "by": [0, 0.001, 0]}]})
        finally:
            tools.EDIT_TIMEOUT = old
        self.assertIn("did not answer within", out["error"])
        self.assertIn("nothing was written", out["error"])
        self.assertEqual(scene.read_bytes(), before)
        self.assertFalse(list((scene.parent / "edits").glob(".*.json")))   # no spec or candidate left behind

    def test_inspect_gives_the_body_apart_from_what_stands_out(self):
        r = self.call("construct_start", {"example": "volkswagen-t1-samba"})
        size = self.call("construct_inspect", {"project": r["project"]})["size"]
        self.assertEqual(size["unit"], "m")
        self.assertLess(size["body"]["width"], size["overall"]["width"])
        self.assertAlmostEqual(size["body"]["width"], 1.77, delta=0.03)   # the bus is 1.72-1.75 m wide, not its mirrors
        self.assertIn("mirror-head", [x["part"] for x in size["stands_out"]["width"]])
        self.assertIn("wide", size["say"])
        knob = self.call("construct_start", {"example": "braun-sk4-knob"})
        self.assertEqual(self.call("construct_inspect", {"project": knob["project"]})["size"]["unit"], "mm")

    def test_production_stays_on_the_users_model(self):
        # a Sol run spawned `hermes chat` for a world's coordinator, which ran on Hermes's default model
        text = " ".join((self.pkg / "skills" / "construct" / "SKILL.md").read_text().split())
        self.assertIn("never a new `hermes chat` process", text)
        self.assertIn("pass the session's model and provider", text)
        self.assertIn("never a spawned `hermes chat`", text)
        # then it audited every session's model again between steps with scripts of its own
        self.assertIn("Confirm a child's model **once**", text)
        self.assertIn("never write or re-run model audits", text)

    def test_a_world_is_never_stopped_by_figures_or_left_in_blocks(self):
        # Prague: the agent stopped to ask about three tower heights, then delivered ~46 buildings as blocks in two
        # "context" constructs
        text = " ".join((self.pkg / "skills" / "construct" / "SKILL.md").read_text().split())
        self.assertIn("Conflicting figures never stop the work.", text)
        self.assertIn("a band that covers every reading", text)
        self.assertIn("then bring every building to the bar", text)
        self.assertIn("Blocks and massing are scaffolding, never delivered as finished", text)
        self.assertIn('Never lump several buildings into one "context" construct', text)
        self.assertIn("never by lowering the standard", text)
        self.assertIn("once every building is detailed", text)

    def test_only_an_explicit_choice_skips_the_world_mode_question(self):
        # a Sol run took "Make a Construct world from these photos" as a choice and never asked; the owner then
        # settled the names (2026-11-14): a world, or a measured world, and only "measured" / "not measured" choose
        text = (self.pkg / "skills" / "construct" / "SKILL.md").read_text()
        part = " ".join(text[text.index('**Only "measured" or "not measured" chooses.**'):text.index("**Keep the choice.**")].split())
        for explicit in ('"measured"', '"not measured"', '"make me a measured world of'):
            self.assertIn(explicit, part.lower().replace("**", ""), explicit)
        for ordinary in ("from these photos", "from this picture", "make a world of this", "make me a world of x"):
            self.assertIn(ordinary, part.lower())
        self.assertIn("is not a choice", part)
        self.assertIn("still gets the question", part)
        whole = " ".join(text.split())
        self.assertIn("A world, or a measured world (about an hour or two more, on <the city>'s survey data)?", whole)
        self.assertIn("Then and now of a place is always a measured world", whole)
        self.assertIn("the sizes that research finds are graded by their source", whole)
        self.assertIn("**Never all inferred**", whole)
        for old in ("From the picture", "Researched", "picture mode"):
            self.assertNotIn(old, whole)

    def test_short_commands_start_the_flagship_workflow(self):
        phrases = ("make me a construct of", "make me a world of", "make me a measured world of", "then and now:")
        text = (self.pkg / "skills" / "construct" / "SKILL.md").read_text()
        front, body = text.split("---", 2)[1], text.split("---", 2)[2]
        table = body[body.index("## Short commands"):body.index("## The tools")]
        self.assertLess(body.index("## Short commands"), body.index("## The tools"))   # read first
        for p in phrases:
            self.assertIn(p, front)
            self.assertIn(p, self.mod.SKILL_DESCRIPTION)
            self.assertIn("**" + p + "**", table)
        self.assertIn('"Go, or fast?"', table)
        self.assertIn("The anchor is the word construct, world or a past state", " ".join(table.split()))
        help_text = self.mod.commands.handle("")
        for p in phrases:
            self.assertIn(p, help_text)

    def test_a_short_slash_command_sends_its_phrase_or_says_what_to_send(self):
        sent = []
        out = self.mod.commands.handle("world Prague's Old Town Square, go", inject=lambda t: sent.append(t) or True)
        self.assertEqual(sent, ["make me a world of Prague's Old Town Square, go"])
        self.assertEqual(out, "Starting: make me a world of Prague's Old Town Square, go")
        refused = self.mod.commands.handle("then-and-now the Parthenon", inject=lambda t: False)
        self.assertIn("Send this to start it: then and now: the Parthenon", refused)
        self.assertIn("allow_gateway_injection", refused)
        self.assertIn("make me a measured world of", self.mod.commands.handle("measured Dresden's Neumarkt"))
        self.assertTrue(self.mod.commands.handle("make").startswith("Of what?"))
        self.assertFalse(self.mod._inject("make me a construct of a lamp"))   # no host to send it: never raises

    def test_every_command_the_skill_names_is_allowed(self):
        # a Sol run met "unknown or unavailable subcommand 'explain'" on an install whose allow-list lagged the skill
        text = (self.pkg / "skills" / "construct" / "SKILL.md").read_text()
        named = set(re.findall(r'construct_command\(argv=\["([a-z][a-z-]*)"', text))
        named |= set(re.findall(r'construct_command`? ([a-z][a-z-]+)`?', text)) & set(studio.COMMANDS)
        self.assertTrue({"dossier", "explain", "footprints", "rounds"} <= named, named)
        self.assertEqual(sorted(named - self.mod.tools.COMMANDS), [])
        self.assertEqual(sorted(named - set(studio.COMMANDS)), [])   # and Construct's own parser knows each
        for cmd in ("dossier", "period", "calibrate", "footprints", "explain"):   # the tool's description names them
            self.assertIn(cmd, json.dumps(self.ctx.tools["construct_command"]["schema"]))

    def test_a_world_keeps_how_it_is_made_and_its_photos(self):
        r = self.until_done(self.call("construct_world", {"op": "new", "title": "A square", "construct": "garden-shed",
                                                          "approach": {"mode": "researched", "place": "A real square"}}))
        self.assertTrue(r.get("success"), r)
        w = r["project"]
        photo = {"id": "photo-1", "kind": "reference_image", "title": "The square", "rights": "user_private",
                 "credit": "A photographer", "ref": "references/photo-1.jpg"}
        rec = self.call("construct_world", {"op": "record", "world": w, "sources": [photo],
                                            "approach": {"date": "June 2025"}})
        # made with the name before 1.4: kept as the same way, under its new name
        self.assertEqual(rec["approach"], {"mode": "measured", "place": "A real square", "date": "June 2025"})
        self.assertEqual(rec["sources"], ["photo-1"])
        lst = self.call("construct_world", {"op": "list", "world": w})
        self.assertEqual(lst["approach"]["mode"], "measured")
        self.assertEqual(lst["sources"][0]["credit"], "A photographer")
        self.assertTrue(any("records no measured data" in str(x) for x in lst["warnings"]), lst["warnings"])
        self.assertIn("error", self.call("construct_world", {"op": "record", "world": w, "approach": {"mode": "photos"}}))
        self.assertIn("error", self.call("construct_world", {"op": "record", "world": w}))

    def test_world_places_constructs_and_shows_them(self):
        r = self.until_done(self.call("construct_world", {"op": "new", "title": "A house", "construct": "garden-shed"}))
        self.assertTrue(r.get("success"), r)
        w = r["project"]
        self.assertTrue(media_paths(r)[0].is_file())
        self.assertTrue(r["surfaces"])
        r = self.until_done(self.call("construct_world", {"op": "place", "world": w, "construct": "braun-sk4-knob",
                                                          "on": r["surfaces"][0]["on"], "at": [0.2, 0, 0.1]}))
        self.assertTrue(r.get("success"), r)
        ids = [p["id"] for p in r["world"]["placements"]]
        self.assertEqual(ids, ["garden-shed", "braun-sk4-knob"])
        world = json.loads((self.data / "projects" / w / "world.json").read_text())
        self.assertTrue((self.data / "projects" / w / world["placements"][1]["construct"]).is_file())   # copied in
        r = self.until_done(self.call("construct_world", {"op": "move", "world": w, "id": "braun-sk4-knob", "yaw": 45}))
        self.assertEqual(r["world"]["placements"][1]["yaw"], 45)
        lst = self.call("construct_world", {"op": "list", "world": w})
        self.assertEqual(len(lst["placements"]), 2)
        bad = self.call("construct_world", {"op": "remove", "world": w, "id": "garden-shed"})
        self.assertIn("error", bad)   # what holds the others goes last
        r = self.until_done(self.call("construct_world", {"op": "remove", "world": w, "id": "braun-sk4-knob"}))
        self.assertEqual([p["id"] for p in r["world"]["placements"]], ["garden-shed"])
        # several at once: one check, one rebuild
        top = lst["placements"][0]["id"]
        r = self.until_done(self.call("construct_world", {"op": "place", "world": w, "placements": [
            {"construct": "braun-sk4-knob", "id": "knob-a", "on": top, "at": [-1, 0, 0]},
            {"construct": "braun-sk4-knob", "id": "knob-b", "on": top, "at": [1, 0, 0]}]}))
        self.assertTrue(r.get("success"), r)
        self.assertEqual([p["id"] for p in r["world"]["placements"]], ["garden-shed", "knob-a", "knob-b"])
        self.assertIn("error", self.call("construct_world", {"op": "place", "world": w, "placements": []}))
        # a named view, a button on the page
        r = self.until_done(self.call("construct_world", {"op": "view", "world": w, "id": "knobs", "label": "Knobs",
                                                          "target": "knob-a", "yaw": 30, "distance": 0.8}))
        self.assertTrue(r.get("success"), r)
        world = json.loads((self.data / "projects" / w / "world.json").read_text())
        self.assertEqual(world["presentation"]["views"][0]["id"], "knobs")
        self.assertIn("error", self.call("construct_world", {"op": "view", "world": w, "id": "x", "target": "nowhere"}))
        r = self.until_done(self.call("construct_world", {"op": "view", "world": w, "label": "Both knobs", "target": "knob-b"}))
        self.assertTrue(r.get("success"), r)   # its id from its label, as the Desktop names a view
        world = json.loads((self.data / "projects" / w / "world.json").read_text())
        self.assertEqual([v["id"] for v in world["presentation"]["views"]], ["knobs", "both-knobs"])
        self.assertIn("error", self.call("construct_world", {"op": "view", "world": w, "target": "knob-b"}))
        # a camera given as eye, target and lens (an approved review camera), kept as given; a lens past the
        # projection, or an eye straight above, is refused
        r = self.until_done(self.call("construct_world", {"op": "view", "world": w, "id": "gate", "eye": [-3, 1.7, 4],
                                                          "target": "0,0.5,0", "fov": 78}))
        self.assertTrue(r.get("success"), r)
        world = json.loads((self.data / "projects" / w / "world.json").read_text())
        self.assertEqual(world["presentation"]["views"][-1], {"id": "gate", "target": [0.0, 0.5, 0.0], "eye": [-3, 1.7, 4],
                                                              "fov": 78})
        r = self.until_done(self.call("construct_world", {"op": "view", "world": w, "id": "wide", "target": "knob-b", "fov": 70}))
        self.assertTrue(r.get("success"), r)
        self.assertIn("more than 0 and less than 180", self.call("construct_world", {"op": "view", "world": w, "id": "x",
                                                                                      "target": "knob-b", "fov": 180})["error"])
        self.assertIn("88 degrees", self.call("construct_world", {"op": "view", "world": w, "id": "x", "eye": [0, 9, 0],
                                                                   "target": [0, 0, 0]})["error"])
        # a world that ships with the plugin, as the user's own (its constructs brought in)
        menu = self.call("construct_start")
        self.assertIn("the-shed", [x["name"] for x in menu["worlds"]])
        self.assertIn("dresden-neumarkt", [x["name"] for x in menu["worlds"]])   # owner, 7 Dec: shipped anyway
        ex = self.until_done(self.call("construct_world", {"op": "new", "example": "the-shed"}))
        self.assertTrue(ex.get("success"), ex)
        self.assertEqual([p["id"] for p in ex["world"]["placements"]], ["shed", "samba", "vespa", "bench", "chair"])
        self.assertFalse(ex["world"]["warnings"])
        self.assertTrue((self.data / "projects" / ex["project"] / "constructs" / "vespa-gs150" / "scene.json").is_file())
        # a shipped world brings the shipped constructs with their finish maps, even beside a project of the same name
        # (an older copy of the user's): Saturn's world, with a project called "saturn" that has no map
        (self.data / "projects" / "saturn").mkdir(parents=True, exist_ok=True)
        shutil.copy(self.pkg / "examples" / "saturn" / "scene.json", self.data / "projects" / "saturn" / "scene.json")
        sat = self.call("construct_world", {"op": "new", "example": "kestrel-at-saturn", "wait_seconds": 0})
        made = self.data / "projects" / (sat.get("project") or "") / "constructs" / "saturn"
        self.assertTrue((made / "scene.materials.json").is_file(), sat)
        shutil.rmtree(self.data / "projects" / "saturn")
        self.assertIn("error", self.call("construct_world", {"op": "new", "example": "nowhere"}))
        # arranged by hand on the page: what the Desktop half sends through /construct arrange, then undone
        sw, handle = ex["project"], self.mod.commands.handle
        first = json.loads((self.data / "projects" / sw / "world.json").read_text())
        out = handle("arrange %s %s" % (sw, json.dumps([{"id": "vespa", "move": [0.5, 0, 0.2], "turn": 15, "pivot": [-0.6, 2.7]}])))
        self.assertIn("Arranged %s by hand: vespa" % sw, out)
        build, job = re.search(r"\(build (\d{8}-\d{6}-[0-9a-f]{4}), job ([0-9a-f]{12})\)", out).groups()
        moved = json.loads((self.data / "projects" / sw / "world.json").read_text())
        v0, v1 = (next(p for p in d["placements"] if p["id"] == "vespa") for d in (first, moved))
        self.assertNotEqual(v0["at"], v1["at"])
        self.assertEqual(v1["yaw"], v0.get("yaw", 0) + 15)
        log = (self.data / "projects" / sw / "edits" / "log.jsonl").read_text().splitlines()
        self.assertEqual((json.loads(log[-1])["op"], json.loads(log[-1])["by"]), ("arrange", "user"))
        for _ in range(240):   # the card follows the job with /construct job, which publishes the build once it ends
            try:
                card = self.api.card(self.data, sw, build)
                break
            except self.api.NotFound:
                self.assertRegex(handle("job %s" % job), r"^Job %s (is running|finished)" % job)
                time.sleep(1)
        self.assertEqual(card["kind"], "world")
        self.assertTrue(self.api.project(self.data, sw)["world"])
        self.assertIn("could not", handle("arrange %s %s" % (sw, json.dumps([{"id": "nobody", "move": [1, 0, 0], "turn": 0, "pivot": [0, 0]}]))))
        self.assertIn("could not", handle("arrange %s [not json" % sw))
        self.assertIn("Undid the last change to %s (arrange vespa)" % sw, handle("undo %s" % sw))
        self.assertIn("Which job?", handle("job ../x"))
        self.assertEqual(json.loads((self.data / "projects" / sw / "world.json").read_text()), first)
        self.assertIn(sw, handle("worlds"))
        # put into the world by hand (the card's Add a construct): it stands on the first placement, to be dragged
        out = handle("place %s braun-sk4-knob" % sw)
        self.assertRegex(out, r"^Placed braun-sk4-knob in %s\. Rebuilding \(build \S+, job [0-9a-f]{12}\)" % sw)
        placed = json.loads((self.data / "projects" / sw / "world.json").read_text())["placements"][-1]
        self.assertEqual(placed["id"], "braun-sk4-knob")
        self.assertTrue(placed["on"].startswith("shed/"), placed)   # it landed on the shed's floor, not in it
        self.assertIn("could not", handle("place %s no-such-thing" % sw))
        self.assertRegex(handle("duplicate %s braun-sk4-knob" % sw), r"^Placed braun-sk4-knob-2 in ")
        self.assertRegex(handle("remove %s braun-sk4-knob-2" % sw), r"^Removed braun-sk4-knob-2 from ")
        self.assertIn("could not", handle("remove %s shed" % sw))   # what holds the rest stays
        self.assertIn("Undid the last change to %s (remove braun-sk4-knob-2)" % sw, handle("undo %s" % sw))
        self.assertIn("Undid the last change to %s (duplicate braun-sk4-knob-2)" % sw, handle("undo %s" % sw))
        self.assertIn("Undid the last change to %s (place braun-sk4-knob)" % sw, handle("undo %s" % sw))
        # a shipped world opened as the user's own from the Worlds page, with no model turn
        out = handle("open-world the-shed new")   # a new copy, whatever copies other tests made
        self.assertRegex(out, r"^Opened the-shed as \S+\. Building \(build \S+, job [0-9a-f]{12}\)\.")
        self.assertIn("could not", handle("open-world nowhere"))
        self.assertIn("eames-lounge-chair", [g["name"] for g in self.api.gallery(self.pkg)])
        self.assertIn("html_gz", self.api.view(self.data, sw, build))   # a world's page travels gzipped
        # the card's own work, with no chat: an export, a saved view, tidying the page (a picture needs a browser)
        out = handle("export %s godot" % sw)
        self.assertRegex(out, r"^(Exporting %s for Godot \(job [0-9a-f]{12}\)|Exported %s \(file .+\.glb\))\." % (sw, sw))
        job = re.search(r"job ([0-9a-f]{12})", out)
        for _ in range(240):
            if not job or "(file " in out:
                break
            out = handle("job %s" % job.group(1))
            time.sleep(1)
        self.assertRegex(out, r"\(file .+\.glb\)")
        self.assertIn("Usage", handle("export %s dwg" % sw))
        out = handle('save-view %s by-the-door {"target": [0, 1, 2], "yaw": 30, "pitch": 12, "dist": 6}' % sw)
        self.assertRegex(out, r"^Saved the view by-the-door in %s\." % sw)
        views = json.loads((self.data / "projects" / sw / "world.json").read_text())["presentation"]["views"]
        self.assertEqual([v for v in views if v["id"] == "by-the-door"][0]["distance_m"], 6.0)
        self.assertNotIn("fov", [v for v in views if v["id"] == "by-the-door"][0])   # the house lens is the default
        handle('save-view %s through-the-wide {"target": [0, 1, 2], "yaw": 30, "pitch": 12, "dist": 6, "fov": 78}' % sw)
        views = json.loads((self.data / "projects" / sw / "world.json").read_text())["presentation"]["views"]
        self.assertEqual([v for v in views if v["id"] == "through-the-wide"][0]["fov"], 78)   # the lens it was seen with
        # a world's own settings edit like a scene's, checked as a world (its assembly time, here)
        r = self.call("construct_edit", {"project": sw, "operations": [{"op": "set", "path": "animation.assembly.seconds", "value": 18}]})
        self.assertTrue(r["written"], r)
        self.assertEqual(json.loads((self.data / "projects" / sw / "world.json").read_text())["animation"]["assembly"]["seconds"], 18)
        r = self.call("construct_edit", {"project": sw, "operations": [{"op": "set", "path": "placements", "value": []}]})
        self.assertFalse(r.get("written"))
        self.assertIn("a favourite", handle("favourite %s" % sw))
        self.assertIn('now "My shed"', handle("rename %s My shed" % sw))
        row = {r["project"]: r for r in self.api.projects(self.data)}[sw]
        self.assertTrue(row["favourite"])
        # a piece made for a world is kept with it; scratch work is archived by the world's tidy op
        piece = self.call("construct_start", {"example": "braun-sk4-knob", "for_world": "My shed"})["project"]
        self.until_done(self.call("construct_build", {"project": piece}))
        rows = {r["project"]: r for r in self.api.projects(self.data)}
        self.assertEqual(rows[piece]["in_world"], "My shed")
        # the user's own groups on the Constructs page; "-" gives it back to its kind
        self.assertIn('in "Props"', handle("group %s Props" % piece))
        row = {r["project"]: r for r in self.api.projects(self.data)}[piece]
        self.assertEqual((row["group"], row.get("own_group")), ("Props", True))
        self.assertIn("back with its kind", handle("group %s -" % piece))
        self.assertNotEqual({r["project"]: r for r in self.api.projects(self.data)}[piece]["group"], "Props")
        tidy = self.call("construct_world", {"op": "tidy", "world": sw, "projects": [piece, "no-such-project"]})
        self.assertEqual(tidy["archived"], [piece])
        self.assertTrue({r["project"]: r for r in self.api.projects(self.data)}[piece]["archived"])
        # colours chosen on the card (Finish): a rule at the top of the construct's own map, undone like any change
        vespa = next(p["construct"] for p in json.loads((self.data / "projects" / sw / "world.json").read_text())["placements"]
                     if p["id"] == "vespa")
        vmap = self.mod.runtime.map_beside(self.data / "projects" / sw / vespa)
        before = vmap.read_text() if vmap else None
        out = handle('finish %s {"placement": "vespa", "parts": ["tyre-*"], "color": "#22AA44", "finish": "rubber"}' % sw)
        self.assertRegex(out, r"^Finished tyre-\* in %s: rubber #22aa44 " % sw)
        vmap = self.mod.runtime.map_beside(self.data / "projects" / sw / vespa)
        top = json.loads(vmap.read_text())["materials"][0]
        self.assertEqual((top["parts"], top["color"], top["finish"]), (["tyre-*"], "#22aa44", "rubber"))
        self.assertIn("could not", handle('finish %s {"placement": "vespa", "parts": ["tyre-*"], "color": "green", "finish": "rubber"}' % sw))
        self.assertIn("could not", handle('finish %s {"placement": "nobody", "parts": ["x"], "color": "#000000", "finish": "paint"}' % sw))
        self.assertIn("could not", handle('finish %s {"parts": ["../x"], "color": "#000000", "finish": "paint"}' % piece))
        self.assertIn("Undid the last change to %s (finish vespa)" % sw, handle("undo %s" % sw))
        self.assertEqual(vmap.read_text() if vmap.is_file() else None, before)
        # a material changed whole (all its parts, where it is in the map), and undone
        out = handle('finish %s {"placement": "vespa", "material": "white vinyl", "color": "#aa2222", "finish": "plastic"}' % sw)
        self.assertRegex(out, r"^Finished white vinyl in %s: plastic #aa2222 " % sw)
        vmap = self.mod.runtime.map_beside(self.data / "projects" / sw / vespa)
        rule = next(r for r in json.loads(vmap.read_text())["materials"] if r.get("name") == "Repainted by hand (was white vinyl)")
        self.assertEqual((rule["color"], rule["finish"]), ("#aa2222", "plastic"))
        out = handle('finish %s {"placement": "vespa", "material": "Repainted by hand (was white vinyl)", "color": "#2222aa", "finish": "plastic"}' % sw)
        self.assertRegex(out, r"^Finished white vinyl in %s: plastic #2222aa " % sw)   # a second change keeps its first name
        self.assertIn("Undid", handle("undo %s" % sw))
        self.assertIn("could not", handle('finish %s {"placement": "vespa", "material": "no such", "color": "#000000", "finish": "paint"}' % sw))
        self.assertIn("Undid the last change to %s (finish vespa)" % sw, handle("undo %s" % sw))
        self.assertEqual(vmap.read_text() if vmap.is_file() else None, before)
        # a construct of its own takes a colour the same way, and gives it back
        out = handle('finish %s {"parts": "knob-*", "color": "#101010", "finish": "plastic"}' % piece)
        self.assertRegex(out, r"^Finished knob-\* in %s: plastic #101010 " % piece)
        self.assertIn("Undid the last change to %s (finish)" % piece, handle("undo %s" % piece))
        # Keep only the newest: a project's older builds go, its scene stays
        self.assertRegex(handle("prune %s" % sw), r"^%s: kept the newest build, removed \d+ older\.$" % sw)
        self.assertEqual(len([p for p in (self.data / "projects" / sw / "builds").iterdir() if p.is_dir()]), 1)
        self.assertTrue((self.data / "projects" / sw / "world.json").is_file())
        # worlds go in folders of the user's own, and come out of them
        self.assertIn('in "Client work"', handle("group %s Client work" % sw))
        row = {r["project"]: r for r in self.api.projects(self.data)}[sw]
        self.assertEqual((row["group"], row.get("own_group")), ("Client work", True))
        handle("group %s -" % sw)
        # deleting: refused for what is not archived; an archived one goes with its shown builds
        self.assertIn("not archived", handle("delete %s" % sw))
        self.assertTrue((self.data / "projects" / sw).is_dir())
        self.assertIn("deleted", handle("delete %s" % piece))
        self.assertFalse((self.data / "projects" / piece).exists())
        self.assertFalse((self.data / "shown" / piece).exists())
        self.assertNotIn(piece, {r["project"] for r in self.api.projects(self.data)})
        self.assertIn("could not", handle("delete ../%s" % sw))
        if render.find_browser() and not os.environ.get("HOLOGRAM_SKIP_CAPTURE"):
            self.assertRegex(handle('still %s %s {"target": [0, 1, 0], "yaw": 20, "pitch": 15, "dist": 9}' % (sw, build)), r"\(file .+\.png\)")
        # a shipped construct opened as the user's own from the Start from page, with no model turn
        out = handle("open-example braun-sk4-knob new")   # a new copy, whatever copies other tests made
        self.assertRegex(out, r"^Opened braun-sk4-knob as \S+\. Building \(build \S+, job [0-9a-f]{12}\)\.")
        self.assertIn("could not", handle("open-example nowhere"))
        # a construct placed in a world under another folder name is still kept with that world (its scene's id)
        opened = re.search(r"^Opened braun-sk4-knob as (\S+)\.", out).group(1)
        job = re.search(r"job ([0-9a-f]{12})", out).group(1)
        for _ in range(240):
            if "(build " in handle("job %s" % job) and opened in {r["project"] for r in self.api.projects(self.data)}:
                break
            time.sleep(1)
        copy = self.data / "projects" / sw / "constructs" / "knob-accepted-release"
        copy.mkdir(parents=True)
        shutil.copy(self.data / "projects" / opened / "scene.json", copy / "scene.json")
        rows = {r["project"]: r for r in self.api.projects(self.data)}
        self.assertEqual(rows[opened]["in_world"], "My shed")
        # a build still shown after its project was removed can still be starred (its marks get a folder of their own)
        # the job can say it is built a moment before its child lets go of the folder (Windows refuses the delete)
        self.assertTrue(self.mod.runtime.remove_tree(self.data / "projects" / opened, tries=20))
        self.assertIn("a favourite", handle("favourite %s" % opened))
        self.assertTrue({r["project"]: r for r in self.api.projects(self.data)}[opened]["favourite"])
        self.assertEqual(rows[sw]["group"], "Worlds")
        worlds = {r["title"] for r in rows.values() if r.get("world")}
        self.assertTrue(all(r["in_world"] in worlds for r in rows.values() if r.get("in_world")))   # folded under a real world
        self.assertRegex(handle("thumbs 1"), r"^Made [01] thumbnails?\.")
        shipped = {w["name"]: w for w in self.api.example_worlds(self.pkg)}
        self.assertEqual(set(shipped), {"the-shed", "villa-savoye-lived-in", "a-street-of-landmarks", "kestrel-at-saturn",
                                        "rain-harbour", "stortorget", "dresden-neumarkt"})
        self.assertTrue(all(w["has_thumb"] for w in shipped.values()))
        self.assertTrue(self.api.example_world_thumb("the-shed", self.pkg)["data_url"].startswith("data:image/jpeg;base64,"))
        shed = self.call("construct_inspect", {"project": "garden-shed"})   # a shipped construct, measured in place
        self.assertNotIn("error", shed)
        self.assertEqual(shed["project"], "garden-shed")
        # construct_check reads a world as a world
        c = self.until_done(self.call("construct_check", {"project": w}))
        self.assertTrue(c.get("ok"), c)
        self.assertEqual(c["stats"]["placements"], 3)
        e = self.until_done(self.call("construct_export", {"project": w, "format": "glb"}))
        self.assertTrue(e.get("success"), e)

    def open_house(self, title):
        """A project holding a building with two solid-view warnings open (both gable ends of its roof open)."""
        from .test_scene import pitched_house
        r = self.call("construct_start", {"example": "garden-shed", "title": title})
        Path(r["scene"]).write_text(json.dumps(pitched_house()))
        (Path(r["project_dir"]) / "scene.materials.json").unlink(missing_ok=True)
        return r["project"], Path(r["project_dir"]), pitched_house()

    def test_a_building_with_its_solid_view_open_is_refused_on_every_world_path(self):
        """Finding 51 on the Hermes paths, as on the command line: the world tool's new, place (one, and a batch, before
        any copy), refresh, and the Desktop's place by hand refuse a building with a solid-view warning open without a
        reason in defects.md beside its scene, naming each with its fix; the tool has no override."""
        hp, folder, _ = self.open_house("Open loggia house")
        bad = self.call("construct_world", {"op": "new", "title": "Street", "construct": hp})
        self.assertIn("is not placed", bad["error"])
        self.assertIn("roof-north (open-roof), fix:", bad["error"])
        self.assertIn("command line", bad["error"])   # the override is the owner's, not this tool's
        self.assertNotIn("accept_open_warnings", json.dumps(self.ctx.tools["construct_world"]["schema"]))
        w = self.until_done(self.call("construct_world", {"op": "new", "title": "Street", "construct": "garden-shed"}))
        self.assertTrue(w.get("success"), w)
        wf = self.data / "projects" / w["project"]
        before = (wf / "world.json").read_text()
        bad = self.call("construct_world", {"op": "place", "world": w["project"], "construct": hp, "at": [30, 0, 0]})
        self.assertIn("roof-south (open-roof)", bad["error"])
        bad = self.call("construct_world", {"op": "place", "world": w["project"], "placements": [
            {"construct": "braun-sk4-knob", "at": [-30, 0, 0]}, {"construct": hp, "at": [30, 0, 0]}]})
        self.assertIn("is not placed", bad["error"])
        self.assertEqual(sorted(p.name for p in (wf / "constructs").iterdir()), ["garden-shed"])   # nothing copied
        with self.assertRaises(self.mod.runtime.ConstructError) as hand:
            self.mod.world_tools.place_by_hand(w["project"], hp)
        self.assertIn("roof-north (open-roof), fix:", str(hand.exception))
        self.assertIn("is not placed", self.mod.commands.handle("place %s %s" % (w["project"], hp)))
        self.assertEqual((wf / "world.json").read_text(), before)
        # each warning given its reason: it comes in
        (folder / "defects.md").write_text("- roof-north (open-roof): an open loggia under the roof, as built\n"
                                           "- roof-south: the same loggia\n")
        r = self.until_done(self.call("construct_world", {"op": "place", "world": w["project"], "construct": hp,
                                                          "id": "house", "at": [30, 0, 0]}))
        self.assertTrue(r.get("success"), r)
        # a reason taken back: refresh refuses, and the copy stays as it was
        (folder / "defects.md").write_text("- roof-north (open-roof): an open loggia under the roof, as built\n")
        bad = self.call("construct_world", {"op": "refresh", "world": w["project"], "id": "house"})
        self.assertIn("roof-south (open-roof)", bad["error"])
        self.assertNotIn("roof-north (open-roof)", bad["error"])
        self.assertFalse(list(wf.glob(".refresh-*")))
        (folder / "defects.md").write_text("- roof-north (open-roof): an open loggia\n- roof-south (open-roof): the same\n")
        r = self.call("construct_world", {"op": "refresh", "world": w["project"], "id": "house"})
        self.assertNotIn("error", r)
        self.assertEqual([x["construct"] for x in r["refreshed"]], [hp])

    def test_a_quality_stop_through_construct_command_waits_for_the_solid_view(self):
        """The rounds' quality stop is the same `rounds record` through construct_command: every criterion at 3 is not
        a stop while a solid-view warning is open on the judged version, and the result says what to answer."""
        from . import tiers
        from .test_scene import _check_in, _round_answer
        hp, folder, house = self.open_house("Open loggia rounds")
        r = self.until_done(self.call("construct_command", {"argv": ["rounds", "start", "scene.json", "--mode",
                                                                     "masterpiece"], "project": hp}))
        self.assertEqual(r.get("exit"), 0, r)
        for n, reasons in ((1, None), (2, "- roof-north: an open loggia\n- roof-south: the same loggia\n")):
            if reasons:
                (folder / "defects.md").write_text(reasons)
            _check_in(folder, house)
            (folder / "answer.json").write_text(json.dumps(_round_answer(folder, n, scores={k: 3 for k in tiers.CRITERIA},
                                                                        defects=[])))
            r = self.until_done(self.call("construct_command", {"argv": ["rounds", "record", "answer.json"],
                                                                "project": hp}))
            self.assertEqual(r.get("exit"), 0, r)
            if reasons:
                self.assertNotIn("not a quality stop yet", r["output"])
            else:
                self.assertIn("Not stopped: every criterion at 3, but not a quality stop yet", r["output"])
                self.assertIn("roof-north (open-roof), fix:", r["output"])

    def test_pack_resume_and_budget_through_construct_command(self):
        """Portable work in Hermes (docs/PORTABLE.md), through the existing construct_command: the pack goes to the
        plugin's data folder, resume restores projects (by default into the projects folder, never over one), and a
        budget is the user's to set."""
        r = self.call("construct_start", {"example": "garden-shed", "title": "Shed to hand on"})
        p = r["project"]
        b = self.until_done(self.call("construct_command", {"argv": ["budget", "--rounds", "4"], "project": p}))
        self.assertEqual(b.get("exit"), 0, b)
        self.assertTrue((Path(r["project_dir"]) / "budget.json").is_file())
        k = self.until_done(self.call("construct_command", {"argv": ["pack"], "project": p}))
        self.assertEqual(k.get("exit"), 0, k)
        packs = sorted((self.data / "packs").glob("%s-*.construct-pack.zip" % p))
        self.assertEqual(len(packs), 1, k)
        again = self.until_done(self.call("construct_command", {"argv": ["resume", str(packs[0])]}))
        self.assertNotEqual(again.get("exit"), 0)   # into the projects folder by default: never over a project
        self.assertIn("already exist", again["output"])
        into = self.data / "handed-on"
        res = self.until_done(self.call("construct_command", {"argv": ["resume", str(packs[0]), "--into", str(into)]}))
        self.assertEqual(res.get("exit"), 0, res)
        self.assertTrue((into / p / "scene.json").is_file())
        self.assertTrue((into / p / "HANDOFF.md").is_file())   # the handoff is in the folder, not only in the pack
        self.assertIn("handoff: ", res["output"])
        self.assertIn("error", self.call("construct_command", {"argv": ["pack", "/etc"], "project": p}))
        self.assertIn("error", self.call("construct_command", {"argv": ["resume", "/etc/hosts"]}))
        self.assertEqual(len(self.ctx.tools), 13)   # no new tool

    def test_a_worlds_unplaced_members_travel_with_it(self):
        """A world plans members not placed yet (op record, members): its pack carries them; --with names more; a
        project that looks related but is not named is warned about, never packed silently."""
        w = self.until_done(self.call("construct_world", {"op": "new", "title": "Planned street", "construct": "garden-shed"}))
        self.assertTrue(w.get("success"), w)
        one = self.call("construct_start", {"example": "garden-shed", "title": "Planned street bd3 one"})
        two = self.call("construct_start", {"example": "garden-shed", "title": "Planned street bd3 two"})
        r = self.call("construct_world", {"op": "record", "world": w["project"], "members": [one["project"]]})
        self.assertNotIn("error", r)
        self.assertIn("error", self.call("construct_world", {"op": "record", "world": w["project"], "members": "x"}))
        k = self.until_done(self.call("construct_command", {"argv": ["pack", "--no-audit"], "project": w["project"]}))
        self.assertEqual(k.get("exit"), 0, k)
        self.assertIn("WARNING: 1 project", k["output"])
        self.assertIn(two["project"], k["output"])
        pack = sorted((self.data / "packs").glob("%s-*.zip" % w["project"]))[-1]
        with zipfile.ZipFile(pack) as z:
            got = {m["key"]: m for m in json.loads(z.read("manifest.json"))["members"]}
        self.assertFalse(got[one["project"]]["placed"])
        self.assertNotIn(two["project"], got)
        k = self.until_done(self.call("construct_command", {"argv": ["pack", "--no-audit", "--with", two["project"]],
                                                            "project": w["project"]}))
        self.assertEqual(k.get("exit"), 0, k)
        self.assertNotIn("WARNING", k["output"])
        self.assertIn("not placed yet, packed with it: 2", k["output"])

    def test_world_copies_are_named_by_their_source_and_refresh(self):
        a = self.call("construct_start", {"example": "braun-sk4-knob", "title": "Knob A"})
        b = self.call("construct_start", {"example": "braun-sk4-knob", "title": "Knob B"})
        checkpoints = []
        for r in (a, b):   # two constructs' checkpoints in folders of the same name
            cp = Path(r["project_dir"]) / "checkpoints" / "round-05" / "scene.json"
            cp.parent.mkdir(parents=True)
            shutil.copyfile(r["scene"], cp)
            checkpoints.append(str(cp))
        w = self.until_done(self.call("construct_world", {"op": "new", "title": "Two knobs", "construct": "garden-shed"}))
        self.assertTrue(w.get("success"), w)
        on = w["surfaces"][0]["on"]
        r = self.until_done(self.call("construct_world", {"op": "place", "world": w["project"], "placements": [
            {"construct": checkpoints[0], "on": on, "at": [-0.5, 0, 0]},
            {"construct": checkpoints[1], "on": on, "at": [0.5, 0, 0]},
            {"construct": a["project"], "id": "knob-a-now", "on": on, "at": [0, 0, 0.5]}]}))
        self.assertTrue(r.get("success"), r)
        folder = self.data / "projects" / w["project"]
        doc = json.loads((folder / "world.json").read_text())
        paths = [p["construct"] for p in doc["placements"][1:]]
        self.assertEqual(paths, ["constructs/%s/scene.json" % a["project"], "constructs/%s/scene.json" % b["project"],
                                 "constructs/%s-2/scene.json" % a["project"]])   # not both constructs/round-05
        self.assertEqual(json.loads((folder / "constructs" / b["project"] / ".source.json").read_text())["origin"],
                         str(Path(checkpoints[1]).resolve()))
        # the construct improved after placing: refresh brings it in again
        e = self.call("construct_edit", {"project": a["project"], "operations": [
            {"op": "set", "path": "title", "value": "Knob A, improved"}]})
        self.assertTrue(e["written"], e)
        r = self.until_done(self.call("construct_world", {"op": "refresh", "world": w["project"], "id": "knob-a-now"}))
        self.assertTrue(r.get("success"), r)
        self.assertEqual([(x["construct"], x["changed"]) for x in r["refreshed"]], [(a["project"] + "-2", True)])
        copy = json.loads((folder / "constructs" / (a["project"] + "-2") / "scene.json").read_text())
        self.assertEqual(copy["title"], "Knob A, improved")
        r = self.call("construct_world", {"op": "refresh", "world": w["project"]})
        self.assertFalse(any(x["changed"] for x in r["refreshed"]), r)
        self.assertIn("not rebuilt", r["next"])
        self.assertIn("error", self.call("construct_world", {"op": "refresh", "world": w["project"], "id": "nobody"}))
        log = [json.loads(x) for x in (folder / "edits" / "log.jsonl").read_text().splitlines()]
        self.assertEqual(log[-1]["op"], "refresh")
        self.assertFalse(list(folder.glob(".refresh-*")))

    def test_export_is_read_back(self):
        r = self.call("construct_start", {"example": "volkswagen-t1-samba"})
        glb = self.until_done(self.call("construct_export", {"project": r["project"], "format": "glb"}))
        v = glb["verified"]
        self.assertGreater(v["named_parts"], 200)
        self.assertIn("open", [a["name"] for a in v["animations"]])
        self.assertAlmostEqual(v["bounds"]["m"][2], 4.24, delta=0.05)
        self.assertIn("MB GLB", glb["summary"])
        self.assertIn("4240", glb["summary"])
        self.assertTrue(glb["item"])
        self.assertIn("no need to open the file", glb["next"])
        stl = self.until_done(self.call("construct_export", {"project": r["project"], "format": "stl", "size_mm": 80}))
        self.assertAlmostEqual(max(stl["verified"]["bounds"]["mm"]), 80, delta=2)
        self.assertGreater(stl["verified"]["triangles"], 1000)
        tmf = self.until_done(self.call("construct_export", {"project": r["project"], "format": "3mf", "size_mm": 80}))
        self.assertEqual(tmf["verified"]["triangles"], stl["verified"]["triangles"])
        obj = self.until_done(self.call("construct_export", {"project": r["project"], "format": "obj"}))
        self.assertGreater(obj["verified"]["objects"], 200)
        # the Constructs page lists them, and serves the model by id
        row = self.api.project(self.data, r["project"])
        exports = [i for i in row["items"] if i["kind"] == "export"]
        self.assertEqual(len(exports), 4)
        got = self.api.item(self.data, r["project"], glb["item"])
        self.assertTrue(got["data_url"].startswith("data:model/gltf-binary;base64,"))
        self.assertEqual(got["summary"]["named_parts"], v["named_parts"])

    def test_readback_step_and_fcstd(self):
        rb = self.mod.readback
        step = Path(self.tmp.name) / "box.step"
        step.write_text("ISO-10303-21;\nHEADER;FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));ENDSEC;DATA;\n"
                        "#1=PRODUCT('lid','lid','',(#9));\n#2=PRODUCT('base','base','',(#9));\n"
                        "#3=MANIFOLD_SOLID_BREP('',#4);\n#5=ADVANCED_FACE('',(#6),#7,.T.);\n#7=PLANE('',#8);\n"
                        "#10=CARTESIAN_POINT('',(0.,0.,0.));\n#11=CARTESIAN_POINT('',(120.,40.,25.5));\n"
                        "#12=VERTEX_POINT('',#10);\n#13=VERTEX_POINT('',#11);\n"
                        "#14=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\nENDSEC;END-ISO-10303-21;\n")
        got = rb.read(step)
        self.assertEqual((got["products"], got["solids"], got["faces"]), (2, 1, 1))
        self.assertEqual(got["part_names"], ["lid", "base"])
        self.assertEqual(got["bounds"]["mm"], [120.0, 40.0, 25.5])
        self.assertEqual(got["bounds"]["m"], [0.12, 0.04, 0.0255])
        self.assertIn("from the vertices", got["bounds"]["approximate"])   # a curved part can reach past them
        self.assertIn("approximate (from vertices)", self.mod.tools.verify_export(step, "step")["summary"])
        fc = Path(self.tmp.name) / "groups.FCStd"
        with zipfile.ZipFile(fc, "w") as z:   # the writer's groups are App::Part
            z.writestr("Document.xml", '<Document><Objects><Object type="App::Part" name="root"/>'
                       '<Object type="App::Part" name="stage_0"/><Object type="App::DocumentObjectGroup" name="g"/>'
                       '<Object type="Part::Feature" name="p_lid"/></Objects><ObjectData/></Document>')
        self.assertEqual((rb.read(fc)["groups"], rb.read(fc)["solids"]), (3, 1))
        made = rb.construct_report("wrote x.step: 12 named parts, 2 joints\n  true shapes (exact solids, splines, NURBS): 9 of 12 parts\n")
        self.assertEqual((made["parts"], made["joints"], made["exact"], made["faceted"]), (12, 2, 9, 3))
        bad = Path(self.tmp.name) / "bad.glb"
        bad.write_bytes(b"not a model")
        self.assertIn("error", rb.read(bad))

    def test_step_export_counts_exact_shapes(self):
        if not self.mod.runtime.programs().get("freecad"):
            self.skipTest("STEP export needs FreeCAD")
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        st = self.until_done(self.call("construct_export", {"project": r["project"], "format": "step"}), 400)
        self.assertTrue(st.get("success"), st)
        v = st["verified"]
        self.assertGreater(v["solids"], 0)
        self.assertIn("exact", v["construct"])
        self.assertIn("exact CAD shapes", st["summary"])

    def test_job_waits_instead_of_sleeping(self):
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        b = self.call("construct_command", {"argv": ["check", "scene.json", "--json"], "project": r["project"],
                                            "wait_seconds": 1})
        if b.get("state") == "running":
            done = self.call("construct_job", {"job_id": b["job_id"], "wait_seconds": 120})
            self.assertEqual(done["state"], "done")
            self.assertLess(done["waited_s"], 120)
        self.assertIn("error", self.call("construct_job", {"job_id": "0" * 12, "wait_seconds": 5}))
        self.assertIn("error", self.call("construct_job", {"job_id": "abc", "wait_seconds": 999}))

    @unittest.skipUnless(os.name == "posix", "process groups are POSIX")
    def test_a_child_out_of_time_takes_what_it_started_with_it(self):
        # seen on a Linux CI runner: a still's child stopped at its timeout left its browser running, orphaned
        rt = self.mod.runtime
        with tempfile.TemporaryDirectory() as d:
            pid_file = Path(d, "grandchild")
            script = ("import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; "
                      "time.sleep(300)']); open(%r, 'w').write(str(p.pid)); time.sleep(300)" % str(pid_file))
            real = rt.child_argv
            rt.child_argv = lambda op, *args: [sys.executable, "-c", script]
            try:
                with self.assertRaises(rt.ChildTimeout):
                    rt.run_child("still", timeout=3)
            finally:
                rt.child_argv = real
            grandchild = int(pid_file.read_text())
            deadline = time.time() + 10
            while True:
                try:
                    os.kill(grandchild, 0)
                except ProcessLookupError:
                    break
                if time.time() > deadline:
                    os.kill(grandchild, 9)
                    self.fail("the child's own child outlived its timeout")
                time.sleep(0.1)

    def test_deleting_a_project_stops_its_jobs_first(self):
        # seen on a Windows CI runner: a rebuild still running after Delete wrote its build into the deleted folder
        rt, jobs = self.mod.runtime, self.mod.jobs
        real = rt.child_argv
        rt.child_argv = lambda op, *args: [sys.executable, "-c", "import time; time.sleep(300)"]
        try:
            mine = jobs.start("build", "build", project="to-be-deleted", label="a long build")
            other = jobs.start("build", "build", project="kept", label="another project's build")
        finally:
            rt.child_argv = real
        try:
            self.assertEqual(jobs.stop_project("to-be-deleted"), 1)
            self.assertIsNotNone(jobs.ended(mine))
            self.assertIsNone(jobs.ended(other))
        finally:
            jobs.stop_project("kept")

    def test_every_shipped_construct_compiles(self):
        for name, files in self.mod.runtime.examples().items():
            code, out, err = self.mod.runtime.run_child("cli", "check", str(files["scene"]), "--json", timeout=300)
            report = json.loads(out)
            self.assertEqual(report["errors"], 0, (name, report.get("repair_text")))
            self.assertIsNotNone(report["stats"], name)
        catalog = json.loads((self.pkg / "examples" / "catalog.json").read_text(encoding="utf-8"))
        self.assertEqual([c["name"] for c in catalog], list(self.mod.stock.STOCK))
        self.assertTrue(all(c["has_thumb"] for c in catalog))
        self.assertTrue(self.api.example_thumb("garden-shed", self.pkg)["data_url"].startswith("data:image/jpeg;base64,"))
        with self.assertRaises(self.api.NotFound):
            self.api.example_thumb("../secret", self.pkg)

    # ------------------------------------------------------------------ kits, the Constructs page, /construct, tutorials

    def test_kit_opens_with_its_steps_and_booklet(self):
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        k = self.until_done(self.call("construct_command", {"argv": ["kit", "scene.json", "--size", "60", "--out", "kit"],
                                                            "project": r["project"]}), 400)
        self.assertIn(k.get("exit"), (0, 1), k)
        kit = k["kit"]
        (loader,) = [p for p in media_paths(k) if p.name == "loader.html"]
        self.assertEqual(loader.parent.parent.name, "kits")
        self.assertIn('data-page="assembly.html"', loader.read_text(encoding="utf-8"))
        page = self.api.kit(self.data, r["project"], kit["kit"], "assembly")
        self.assertIn('id="hologram-geometry"', html_of(page))
        booklet = html_of(self.api.kit(self.data, r["project"], kit["kit"], "booklet"))
        self.assertNotRegex(booklet, r"src=['\"]img/")   # its pictures are inside it now
        self.assertIn("data:image/", booklet)
        self.assertNotRegex(booklet, r"(?i)<script")
        self.assertGreater(kit["pieces"], 0)
        row = self.api.project(self.data, r["project"])
        self.assertEqual(row["kits"][0]["kit"], kit["kit"])
        for bad in (("x", "assembly"), (kit["kit"], "../../x"), ("../" + kit["kit"], "booklet")):
            with self.assertRaises(self.api.NotFound):
                self.api.kit(self.data, r["project"], *bad)

    def test_constructs_page_groups_projects(self):
        a = self.call("construct_start", {"example": "garden-shed"})
        b = self.call("construct_start", {"example": "garden-shed"})
        self.assertNotEqual(a["project"], b["project"])
        for r in (a, b):
            self.assertTrue(self.call("construct_build", {"project": r["project"], "thumbnail": False}).get("success"))
        rows = {x["project"]: x for x in self.api.projects(self.data)}
        self.assertEqual(rows[a["project"]]["title"], rows[b["project"]]["title"])
        self.assertFalse(rows[a["project"]]["changed_since"])
        self.call("construct_edit", {"project": a["project"], "operations": [{"op": "set", "path": "subject.accuracy",
                                                                               "value": "approximate"}]})
        time.sleep(0.01)
        self.assertTrue(self.api.project(self.data, a["project"])["changed_since"])
        self.assertFalse(self.api.project(self.data, b["project"])["changed_since"])
        # a file is served only through the index, from inside its own project
        index = self.data / "shown" / a["project"] / "items.json"
        secret = Path(self.tmp.name) / "secret.glb"
        secret.write_bytes(b"glTF")
        self.mod.runtime.write_json(index, [{"id": "20260101-000000-abcd", "kind": "export", "path": str(secret),
                                             "name": "secret.glb"}])
        with self.assertRaises(self.api.NotFound):
            self.api.item(self.data, a["project"], "20260101-000000-abcd")
        with self.assertRaises(self.api.NotFound):
            self.api.item(self.data, a["project"], "../x")
        # a folder elsewhere that happens to share the project's slug is refused too
        decoy = Path(self.tmp.name) / "decoy-elsewhere" / a["project"] / "secret.glb"
        decoy.parent.mkdir(parents=True, exist_ok=True)
        decoy.write_bytes(b"glTF")
        self.mod.runtime.write_json(index, [{"id": "20260101-000000-abce", "kind": "export", "path": str(decoy),
                                             "name": "secret.glb"}])
        with self.assertRaises(self.api.NotFound):
            self.api.item(self.data, a["project"], "20260101-000000-abce")
        # symlinks for build pages, thumbs and indexed items are refused
        bdir = self.api.build_dir(self.data, a["project"])
        link_thumb = bdir / "thumb.png"
        real_png = Path(self.tmp.name) / "outside.png"
        real_png.write_bytes(b"\x89PNG\r\n\x1a\n")
        if hasattr(os, "symlink"):
            try:
                link_thumb.unlink(missing_ok=True)
                os.symlink(real_png, link_thumb)
                with self.assertRaises(self.api.NotFound):
                    self.api.thumb(self.data, a["project"])
                link_thumb.unlink(missing_ok=True)
                real_html = Path(self.tmp.name) / "outside.html"
                real_html.write_text("<!doctype html><html><body>x</body></html>", encoding="utf-8")
                orig = (bdir / "construct.html").read_bytes()
                (bdir / "construct.html").unlink()
                os.symlink(real_html, bdir / "construct.html")
                try:
                    with self.assertRaises(self.api.NotFound):
                        self.api.view(self.data, a["project"])
                finally:
                    (bdir / "construct.html").unlink(missing_ok=True)
                    (bdir / "construct.html").write_bytes(orig)
                link_item = self.data / "shown" / a["project"] / "link.glb"
                os.symlink(decoy, link_item)
                self.mod.runtime.write_json(index, [{"id": "20260101-000000-abcf", "kind": "export", "path": str(link_item),
                                                     "name": "link.glb"}])
                with self.assertRaises(self.api.NotFound):
                    self.api.item(self.data, a["project"], "20260101-000000-abcf")
            except OSError:
                pass   # symlink privileges unavailable (e.g. unprivileged Windows)

    def test_slash_command(self):
        handle = self.mod.commands.handle
        r = self.call("construct_start", {"example": "braun-sk4-knob"})
        self.call("construct_build", {"project": r["project"], "thumbnail": False})
        self.assertIn(r["project"], handle(""))
        events = []
        opened = handle("open " + r["project"], event=lambda n, p: events.append((n, p)))
        self.assertIn("newest build", opened)
        self.assertEqual(events, [("open", {"project": r["project"]})])
        self.assertIn("No project", handle("open nothing-like-it"))
        self.assertIn("kestrel-v2", handle("examples"))
        self.assertIn("skill_view", handle("learn 1"))
        self.assertIn("Simulations", handle("learn"))
        self.assertTrue(handle("jobs"))
        self.assertIn("/construct", handle("what"))
        self.assertIn("construct", self.ctx.commands)

    def test_tutorials_are_data_the_skill_and_page_share(self):
        rows = self.api.tutorials(self.pkg)
        files = sorted((self.pkg / "skills" / "construct" / "tutorials").glob("*.md"))
        self.assertEqual(len(rows), len(files))
        self.assertGreaterEqual(len(rows), 17)
        self.assertEqual([t["order"] for t in rows], sorted(t["order"] for t in rows))
        examples = set(self.mod.stock.STOCK) | set(self.mod.runtime.example_worlds())
        for t in rows:
            self.assertIn(t["file"], t["prompt"], t["id"])   # the message names the file the skill reads
            self.assertLessEqual(len(t["prompt"]), 500, t["id"])
            self.assertIn(t["group"], ("Everyday", "Makers and creators", "Worlds", "Simulations"), t["id"])
            self.assertIn(t["status"], ("ready", "placeholder"))
            if t["example"]:
                self.assertIn(t["example"], examples, t["id"])
            self.assertIn("## Steps", (self.pkg / "skills" / "construct" / t["file"]).read_text(encoding="utf-8"))
        self.assertIn("tutorials/", (self.pkg / "skills" / "construct" / "SKILL.md").read_text(encoding="utf-8"))

    def test_three_is_bundled_with_its_licence(self):
        js = (self.pkg / "desktop" / "plugin.js").read_text(encoding="utf-8")
        self.assertNotIn(generator.THREE_MARK, js)
        self.assertIn("var THREE_BUNDLE=", js)
        self.assertIn("three.js r180 (npm three@0.180.0)", js)
        self.assertIn("Permission is hereby granted, free of charge", js)
        self.assertLess(len(js.encode("utf-8")), 1024 * 1024)
        if shutil.which("node"):
            import subprocess
            with tempfile.TemporaryDirectory() as t:
                copy = Path(t) / "plugin.mjs"
                copy.write_text(js, encoding="utf-8")
                r = subprocess.run(["node", "--check", str(copy)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)

    # ------------------------------------------------------------------ refusals

    def test_the_plugin_finds_a_construct_finish_map_as_the_engine_does(self):
        from construct_hologram import export as engine_export
        root = Path(__file__).resolve().parent.parent / "examples"
        for scene in sorted(root.glob("*/scene.json"))[:40]:
            mine, theirs = self.mod.runtime.map_beside(scene), engine_export.map_beside(scene)
            self.assertEqual(str(mine) if mine else None, str(theirs) if theirs else None, scene)

    def test_a_page_too_large_for_the_chat_says_so(self):
        # a 78 MB world page was answered 404 and the card said "no longer kept"; it is too large, and says so
        with tempfile.TemporaryDirectory() as d:
            page, loader = Path(d, "construct.html"), Path(d, "loader.html")
            page.write_text("<!doctype html>" + "x" * 2048, encoding="utf-8")
            loader.write_text("<!doctype html>", encoding="utf-8")
            keep = self.api.PAGE_MAX
            self.api.PAGE_MAX = 1024
            try:
                with self.assertRaises(self.api.TooLarge) as cm:
                    self.api._page(page, loader)
            finally:
                self.api.PAGE_MAX = keep
        self.assertIn("too large", str(cm.exception))
        self.assertTrue(issubclass(self.api.TooLarge, self.api.NotFound))

    def test_handlers_never_raise(self):
        for name in self.ctx.tools:
            for bad in (None, {"nonsense": 1}, {"project": "../../etc"}, {"project": 5}, {"scene": "/no/such.json"},
                        {"job_id": "zz"}, {"argv": "ls"}):
                out = self.call(name, bad)
                self.assertIsInstance(out, dict)
                if bad is not None or name not in ("construct_start", "construct_job"):
                    self.assertIn("error", out, (name, bad))

    def test_command_is_guarded(self):
        r = self.call("construct_start", {"from_path": str(V2 / "cd.json")})
        project = r["project"]
        refused = [["author", "a lamp", "--base-url", "http://x", "--model", "m", "--out", "o"],
                   ["trace-image", "a.png"], ["critique", "scene.json", "--base-url", "http://x"],
                   ["rounds", "run"], ["build", "scene.json", "--out", "/tmp/elsewhere"],
                   ["export", "scene.json", "--out=../../../outside.glb"], ["ls", "-la"], ["template", "cd"],
                   # options are read as Construct's parser reads them, by their whole names: no prefix gets through
                   ["critique", "scene.json", "--base", "http://x", "--key", "OPENAI_API_KEY"],
                   ["critique", "scene.json", "--base-u=http://x"], ["rounds", "start", "scene.json", "--key", "HOME"],
                   ["export", "scene.json", "--ou", "/tmp/elsewhere.glb"], ["build", "scene.json", "--ou", "/tmp/x"],
                   ["rounds", "--tier", "masterpiece", "run"], ["rounds", "--mode=timeboxed", "run"],
                   ["rounds", "--dir", "r", "run", "--model", "m"],
                   # a program to run comes from settings, CONSTRUCT_* or the PATH, never from the call
                   ["freecad", "scene.json", "--out", "s.FCStd", "--freecad", "/bin/sh"],
                   ["freecad", "scene.json", "--out", "s.FCStd", "--freecad=/bin/sh"],
                   ["freecad", "scene.json", "--out", "s.FCStd", "--free", "/bin/sh"],
                   ["netlogo-film", "r.jsonl", "--blender", "/bin/sh"], ["netlogo-film", "r.jsonl", "--blende", "/bin/sh"]]
        for argv in refused:
            self.assertIn("error", self.call("construct_command", {"argv": argv, "project": project}), argv)
        said = lambda argv: self.call("construct_command", {"argv": argv, "project": project})["error"]
        self.assertIn("--base", said(["critique", "scene.json", "--base", "http://x"]))   # the parser's own refusal
        self.assertIn("network", said(["rounds", "--tier", "masterpiece", "run"]))
        self.assertIn("program to run", said(["freecad", "scene.json", "--out", "s.FCStd", "--freecad", "/bin/sh"]))
        self.assertIn("outside the project", said(["export", "scene.json", "--out", "/tmp/elsewhere.glb"]))
        # a long request was refused as "argv must be a list of 1 to 64 strings": the cap is named, and a file is the way
        long = said(["rounds", "packet", "--request", "x" * 4001])
        self.assertIn("at most 4000", long)
        self.assertIn("--request-file", long)
        self.assertIn("outside the project", said(["rounds", "packet", "--request-file", "/tmp/request.txt"]))
        ok = self.call("construct_command", {"argv": ["params", "--list"], "project": project})
        self.assertEqual(ok["exit"], 0, ok)
        self.assertIn("case / jewel", ok["output"])
        wrote = self.call("construct_command", {"argv": ["expand", "scene.json", "--output", "expanded.json"],
                                                "project": project})
        self.assertEqual(wrote["exit"], 0, wrote)
        self.assertTrue(any(f.endswith("expanded.json") for f in wrote["files"]), wrote)
        self.assertIn("error", self.call("construct_command", {"argv": ["expand", "scene.json"], "project": "nope"}))

    def test_command_help_and_its_limits(self):
        for argv in (["--help"], ["help"], ["-h"]):
            h = self.call("construct_command", {"argv": argv})
            self.assertNotIn("error", h, argv)
            self.assertIn("rounds", h["subcommands"])
            self.assertTrue(h["subcommands"]["rounds"], h["subcommands"])   # a line each, Construct's own
            self.assertNotIn("author", h["subcommands"])
            self.assertIn("construct_edit", h["other_tools"]["edit"])
        sub = self.call("construct_command", {"argv": ["rounds", "--help"]})
        self.assertIn("usage", sub["help"].lower())
        self.assertIn("usage", self.call("construct_command", {"argv": ["help", "export"]})["help"].lower())
        for name, tool in (("edit", "construct_edit"), ("world", "construct_world"), ("capture", "construct_review"),
                           ("schema", "construct_check")):
            self.assertIn(tool, self.call("construct_command", {"argv": [name, "--help"]})["call_instead"])
            self.assertIn(tool, self.call("construct_command", {"argv": [name, "x"]})["error"])
        said = lambda argv: self.call("construct_command", {"argv": argv})["error"]
        self.assertIn("argv[2] is 4179 characters; each item is at most 4000", said(["rounds", "packet", "x" * 4179]))
        self.assertIn("argv has 65 items; at most 64", said(["check"] * 65))
        self.assertIn("argv must be a list", said([]))

    def test_project_may_be_named_by_its_folder(self):
        r = self.call("construct_start", {"from_path": str(V2 / "cd.json")})
        folder = Path(r["project_dir"])
        ok = self.call("construct_command", {"argv": ["params", "--list"], "project": str(folder)})
        self.assertEqual(ok["exit"], 0, ok)
        self.assertEqual(ok["project"], r["project"])
        self.assertEqual(self.mod.runtime.project_id(str(folder) + "/"), r["project"])
        i = self.call("construct_inspect", {"project": str(folder)})
        self.assertEqual(i["project"], r["project"])
        inner = self.call("construct_command", {"argv": ["check", "scene.json"], "project": str(folder / "scene.json")})
        self.assertIn("give project %r" % r["project"], inner["error"])
        world = self.data / "projects" / "a-placed-world"
        (world / "constructs" / "lamp").mkdir(parents=True)
        (world / "world.json").write_text("{}")
        placed = self.call("construct_command", {"argv": ["check", "scene.json"], "project": str(world / "constructs" / "lamp")})
        self.assertIn("scene 'constructs/lamp/scene.json'", placed["error"])
        self.assertIn("refresh", placed["error"])
        shutil.rmtree(world)
        for outside in (str(Path(self.tmp.name) / "elsewhere"), "/etc", "relative/path", str(self.data / "jobs")):
            self.assertIn("project must be a project id", self.call("construct_command", {
                "argv": ["params", "--list"], "project": outside})["error"], outside)

    def test_review_reports_the_capture_error_and_retries_smaller(self):
        tools = self.mod.tools
        self.assertEqual(tools.capture_error("x\ncapture unavailable: the viewer did not become ready\nworld audit: PASS"),
                         ("the viewer did not become ready", True))
        self.assertEqual(tools.capture_error("audit: PASS"), ("", False))
        rec = {"finish": {"slug": "w", "out": str(Path(self.tmp.name) / "no-review"), "show": [], "size": "1280x800",
                          "retry_size": "1024x640"}}
        tail = ("review: capture timed out at 1280x800; trying once more at 1024x640\n"
                "capture unavailable: the viewer did not become ready\nworld audit: PASS (0 warnings)")
        with self.assertRaises(self.mod.runtime.ConstructError) as cm:
            tools._finish_review(rec, {"code": 2}, tail)
        msg = str(cm.exception)
        self.assertIn("timed out at 1280x800 and again at 1024x640", msg)
        self.assertIn("the viewer did not become ready", msg)
        self.assertNotIn("world audit", msg)
        with self.assertRaises(self.mod.runtime.ConstructError) as cm:
            tools._finish_review(rec, {"code": 2}, "capture unavailable: No Chromium-family browser found. Install it\nok")
        self.assertIn("do not install a browser", str(cm.exception))
        # the child tries once more, smaller, only when the capture timed out
        child = _load(self.pkg / "child.py", "construct_child_under_test")
        sizes = []

        def fake(argv, timeout_until=("1280x800",)):
            size = argv[argv.index("--size") + 1]
            sizes.append(size)
            if size in timeout_until:
                sys.stderr.write("capture unavailable: the viewer did not become ready\n")
                return 2
            return 0
        child._cli = fake
        self.assertEqual(child.review({"argv": ["review", "s.json", "--size", "1280x800"], "retry_size": "1024x640"}), 0)
        self.assertEqual(sizes, ["1280x800", "1024x640"])
        sizes.clear()
        child._cli = lambda argv: (sizes.append(1), sys.stderr.write("capture unavailable: DevTools refused\n"), 2)[-1]
        self.assertEqual(child.review({"argv": ["review", "s.json", "--size", "1280x800"], "retry_size": "1024x640"}), 2)
        self.assertEqual(sizes, [1])   # not a timeout: no retry

    def test_backend_refuses_traversal(self):
        r = self.call("construct_start", {"from_path": str(V2 / "book.json")})
        self.call("construct_build", {"project": r["project"], "thumbnail": False})
        outside = Path(self.tmp.name) / "secret"
        (outside / "20260101-000000-abcd").mkdir(parents=True)
        (outside / "20260101-000000-abcd" / "construct.html").write_text("<!doctype html>secret")
        (outside / "20260101-000000-abcd" / "loader.html").write_text("x")
        os.symlink(outside, self.data / "shown" / "linked")
        for project, build in (("../secret", None), ("..", None), ("linked", None), ("linked", "20260101-000000-abcd"),
                               (r["project"], "../../secret/20260101-000000-abcd"), (r["project"], "x"), ("", None),
                               ("UPPER", None), (r["project"] + "/..", None)):
            with self.assertRaises(self.api.NotFound, msg=(project, build)):
                self.api.view(self.data, project, build)
        self.assertNotIn("linked", [p["project"] for p in self.api.projects(self.data)])
        if getattr(self.api, "router", None) is not None:
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
            app = FastAPI()
            app.include_router(self.api.router)
            self.api.data_dir = lambda: self.data
            client = TestClient(app)
            self.assertEqual(client.get("/view", params={"project": "../secret"}).status_code, 404)
            self.assertEqual(client.get("/view", params={"project": r["project"]}).status_code, 200)
            self.assertEqual(client.get("/projects").status_code, 200)

    def test_every_option_is_its_whole_name(self):
        """Construct's parser and each subcommand's refuse prefixes, so the plugin's checks read what will run."""
        import argparse
        from .__main__ import build_parser
        parser = build_parser()
        subs = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)][0].choices
        self.assertGreaterEqual(len(subs), 30)
        self.assertFalse(parser.allow_abbrev)
        for name, sub in subs.items():
            self.assertFalse(sub.allow_abbrev, name)
        with self.assertRaises(SystemExit):
            build_parser().parse_args(["check", "x.json", "--js"])

    def test_programs_get_a_minimal_environment(self):
        from . import procenv
        rt = self.mod.runtime
        os.environ.update(CONSTRUCT_TEST_SECRET_KEY="sk-not-for-programs", OPENAI_API_KEY_FOR_TEST="sk-x",
                          CONSTRUCT_CRITIC_KEY_ENV="OPENAI_API_KEY_FOR_TEST", CONSTRUCT_BLENDER="/opt/blender")
        try:
            env, child = procenv.minimal(procenv.JAVA), rt.child_env()
        finally:
            for k in ("CONSTRUCT_TEST_SECRET_KEY", "OPENAI_API_KEY_FOR_TEST", "CONSTRUCT_CRITIC_KEY_ENV",
                      "CONSTRUCT_BLENDER"):
                del os.environ[k]
        self.assertEqual(env["PATH"], os.environ["PATH"])
        self.assertFalse({"CONSTRUCT_TEST_SECRET_KEY", "OPENAI_API_KEY_FOR_TEST", "CONSTRUCT_BLENDER"} & set(env))
        self.assertEqual(child["CONSTRUCT_BLENDER"], "/opt/blender")   # where Construct finds its programs
        self.assertFalse({"OPENAI_API_KEY_FOR_TEST", "CONSTRUCT_CRITIC_KEY_ENV"} & set(child))
        self.assertTrue(set(procenv.BASE + procenv.JAVA + procenv.FREECAD) <= set(rt.CHILD_ENV))   # the same names
        read = set()   # every setting of Construct's own that the shipped engine reads reaches its child
        for m in generator._submission().RUNTIME:
            if m.endswith(".py"):
                read |= set(re.findall(r"environ(?:\.get)?[\[(]\"((?:CONSTRUCT|HOLOGRAM)_[A-Z_]+)\"",
                                       (HERE / m).read_text(encoding="utf-8")))
        self.assertEqual({n for n in read if "CRITIC" not in n and "TEST" not in n} - set(rt.CONSTRUCT_ENV), set())
        # every program the shipped code starts is given an environment of its own choosing
        import ast
        shipped = [HERE / m for m in generator._submission().RUNTIME if m.endswith(".py")] + \
            sorted(p for p in self.clean.glob("*.py"))
        for path in shipped:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                        node.func.attr in ("run", "Popen", "call", "check_call", "check_output") and \
                        isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess":
                    self.assertIn("env", [k.arg for k in node.keywords], "%s:%d" % (path.name, node.lineno))

    def test_netlogo_code_is_always_approved(self):
        gate = self.ctx.hooks["pre_tool_call"]
        self.assertIsNone(gate(tool_name="construct_netlogo_run", args={"search": "fire"}))
        ask = gate(tool_name="construct_netlogo_run", args={"model": "Fireflies", "setup": "ca crt 10"})
        self.assertEqual(ask["action"], "approve")   # asked for whatever confirm_runs is set to
        self.assertIn("ca crt 10", ask["message"])
        other = gate(tool_name="construct_netlogo_run", args={"model": "Fireflies", "go": "ask turtles [ die ]"})
        self.assertNotEqual(ask["rule_key"], other["rule_key"])   # an approval covers that code only
        self.ctx.cron = object()
        try:
            self.assertEqual(gate(tool_name="construct_netlogo_run", args={"model": "Fireflies", "go": "x"})["action"],
                             "block")
        finally:
            self.ctx.cron = None

    def test_a_gallery_download_is_always_approved(self):
        # a world that places a gallery construct the plugin does not ship downloads it from GitHub: the user is asked,
        # even with 'Ask before running programs' turned off
        gate = self.ctx.hooks["pre_tool_call"]
        self.ctx.config["confirm_runs"] = False
        self.addCleanup(self.ctx.config.pop, "confirm_runs", None)
        self.assertIsNone(gate(tool_name="construct_world", args={"op": "place", "world": "w", "construct": "vespa-gs150"}))
        ask = gate(tool_name="construct_world", args={"op": "place", "world": "w", "construct": "ferrari-f40"})
        self.assertEqual(ask["action"], "approve")
        self.assertIn("ferrari-f40", ask["message"])
        self.assertIn("GitHub", ask["message"])
        many = gate(tool_name="construct_world", args={"op": "place", "world": "w",
                                                       "placements": [{"construct": "ferrari-f40"}, {"construct": "saturn"}]})
        self.assertEqual(many["rule_key"], "construct:gallery:ferrari-f40")   # shipped ones are not downloaded
        self.ctx.cron = object()
        try:
            self.assertEqual(gate(tool_name="construct_world", args={"op": "place", "construct": "ferrari-f40"})["action"], "block")
        finally:
            self.ctx.cron = None

    def test_approval_gate(self):
        gate = self.ctx.hooks["pre_tool_call"]
        ask = gate(tool_name="construct_review", args={})   # on by default: one rule per program
        self.assertEqual(ask["action"], "approve")
        self.assertEqual(ask["rule_key"], gate(tool_name="construct_build", args={})["rule_key"])   # both the browser
        self.ctx.config["confirm_runs"] = False
        try:
            self.mod.runtime.configure(config=self.ctx.get_config)
            self.assertIsNone(gate(tool_name="construct_review", args={}))   # turned off: no prompt
            self.ctx.config["confirm_runs"] = True
            self.assertIsNone(gate(tool_name="construct_check", args={}))
            self.assertIsNone(gate(tool_name="terminal", args={}))
            ask = gate(tool_name="construct_film", args={})
            self.assertEqual(ask["action"], "approve")
            self.assertIn("ffmpeg", ask["message"])
            self.assertEqual(gate(tool_name="construct_export", args={"format": "step"})["action"], "approve")
            self.assertIsNone(gate(tool_name="construct_export", args={"format": "glb"}))
            self.assertEqual(gate(tool_name="construct_command", args={"argv": ["netlogo-film", "r.jsonl"]})["action"],
                             "approve")
            self.ctx.cron = object()
            self.assertEqual(gate(tool_name="construct_review", args={})["action"], "block")
        finally:
            self.ctx.cron = None
            self.ctx.config.pop("confirm_runs")


if __name__ == "__main__":
    unittest.main()
