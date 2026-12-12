"""Tests for the host packages: structure, frontmatter, manifests and an isolated run."""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from . import package

HERE = Path(__file__).resolve().parent


def frontmatter(path):
    fields, body = package.split_frontmatter(path.read_text(encoding="utf-8"))
    return fields, body


class Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.roots = package.build(Path(cls.tmp.name) / "dist")
        cls.hermes = cls.roots["hermes"]
        cls.claude = cls.roots["claude-code"]
        cls.claude_skill = cls.claude / "skills" / package.NAME

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_hermes_frontmatter_follows_its_conventions(self):
        fields, body = frontmatter(self.hermes / "SKILL.md")
        self.assertEqual(fields["name"], package.NAME)
        self.assertEqual(fields["version"], package.VERSION)
        self.assertEqual(fields["license"], package.LICENSE)
        self.assertTrue(json.loads(fields["description"]))
        self.assertIn("metadata", fields)
        self.assertIn("${HERMES_SKILL_DIR}/runtime/cli.py", body)
        self.assertNotIn("{{", body)

    def test_claude_code_plugin_and_skill(self):
        plugin = json.loads((self.claude / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(plugin["name"], package.NAME)
        self.assertEqual(plugin["version"], package.VERSION)
        fields, body = frontmatter(self.claude_skill / "SKILL.md")
        self.assertEqual(set(fields), {"name", "description", "license", "compatibility"})
        self.assertIn(package.SKILL_DIR_TOKEN["claude-code"] + "/runtime/cli.py", body)
        self.assertNotIn("{{", body)

    def test_references_linked_from_the_skill_exist(self):
        for root in (self.hermes, self.claude_skill):
            _, body = frontmatter(root / "SKILL.md")
            links = re.findall(r"\]\((references/[^)]+)\)", body)
            self.assertGreaterEqual(len(links), 5)
            for link in links:
                self.assertTrue((root / link).is_file(), link)

    def test_manifest_matches_the_files(self):
        for root in (self.hermes, self.claude):
            manifest = json.loads((root / "MANIFEST.json").read_text())
            self.assertEqual(manifest["contract"], "construct/0.2")
            on_disk = {p.relative_to(root).as_posix() for p in root.rglob("*")
                       if p.is_file() and p.name != "MANIFEST.json"}
            self.assertEqual(set(manifest["files"]), on_disk)
            for rel, digest in manifest["files"].items():
                self.assertEqual(hashlib.sha256((root / rel).read_bytes()).hexdigest(), digest)

    def test_no_private_or_foreign_material(self):
        for path in Path(self.tmp.name).rglob("*"):
            if not path.is_file():
                continue
            self.assertNotIn(path.suffix, {".sqlite3", ".db", ".env", ".key", ".pem"}, path)
            if path.suffix in {".md", ".json", ".py", ".js", ".html"}:
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("/Users/", text, path)
                self.assertNotRegex(text, r"(?i)(api[_-]?key|secret|token)\s*[:=]\s*['\"][A-Za-z0-9]", path)

    def test_refuses_a_non_empty_output_folder(self):
        with self.assertRaises(package.PackageError):
            package.build(Path(self.tmp.name) / "dist")

    def test_runs_from_an_isolated_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "elsewhere" / package.NAME
            shutil.copytree(self.claude_skill, skill)
            work = Path(tmp) / "work"
            work.mkdir()
            cli = str(skill / "runtime" / "cli.py")

            def run(*args):
                return subprocess.run([sys.executable, "-I", cli] + list(args), cwd=work,
                                      capture_output=True, text=True, timeout=120)

            for example in sorted((skill / "examples").glob("*.json")):
                r = run("check", str(example))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("audit: PASS", r.stdout)
            r = run("new", "machine", "--output", "m.json")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run("build", "m.json", "--out", "out")
            self.assertEqual(r.returncode, 0, r.stderr)
            html = (work / "out" / "construct.html").read_text(encoding="utf-8")
            self.assertIn("construct-geometry", html)
            r = run("build", str(skill / "examples" / "cd.json"), "--out", "cd")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("data:image/png;base64,", (work / "cd" / "construct.html").read_text())
            # the prompts quote packaged examples: critique, author and prompts must work from an install
            r = run("prompts", "--out", "pr")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue((work / "pr" / "critic.md").exists())
            from . import render
            if render.find_browser() and os.environ.get("HOLOGRAM_SKIP_CAPTURE") != "1":  # seen live: critique crashed in the packaged skill
                shutil.copyfile(skill / "examples" / "cd.json", work / "cd.json")
                r = run("critique", "cd.json", "--out", "crit")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertTrue((work / "crit" / "packet.md").exists())

    def test_starters_open_without_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            cli = str(self.hermes / "runtime" / "cli.py")
            for category in ("object", "architecture", "machine", "organism", "cd", "book"):
                out = str(Path(tmp) / (category + ".json"))
                subprocess.run([sys.executable, "-I", cli, "new", category, "--output", out],
                               check=True, capture_output=True)
                r = subprocess.run([sys.executable, "-I", cli, "check", out], capture_output=True, text=True)
                self.assertIn("audit: PASS (0 errors, 0 warnings)", r.stdout, category)


if __name__ == "__main__":
    unittest.main()


class ExamplesGallery(unittest.TestCase):
    """The example constructs and the static gallery built from them."""

    def test_every_example_is_complete_and_checks_clean(self):
        from . import diagnose
        root = HERE.parent / "examples"
        doc = json.loads((root / "examples.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(doc["examples"]), 21)
        for ex in doc["examples"]:
            d = root / ex["slug"]
            for name in ("scene.json", "hero.jpg", "thumb.jpg", "README.md"):
                self.assertTrue((d / name).is_file(), (ex["slug"], name))
            self.assertEqual(set(ex), {"slug", "title", "mode", "model"}, ex["slug"])  # the label: object, mode, model
            self.assertIn(ex["mode"], ("fast", "masterpiece"), ex["slug"])
            self.assertIn(ex["model"], ("Claude Opus 5.5", "GPT-6.1 Sol", "DeepSeek V4.1 Flash"), ex["slug"])  # exact names
            text = (d / "scene.json").read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"/Users/|/private/|/var/folders|references/", text), ex["slug"])
            self.assertTrue(diagnose.diagnose_text(text)["ok"], ex["slug"])
        # every shipped world and every construct inside it: no path from the machine it was made on
        for path in sorted((root / "worlds").rglob("*.json")):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"/Users/|/home/[a-z]|/private/|/var/folders|\.hermes/", text), str(path.relative_to(root)))

    def test_the_site_has_only_relative_links_that_resolve(self):
        spec = __import__("importlib.util").util.spec_from_file_location("build_site", HERE.parent / "scripts" / "build_site.py")
        site = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(site)
        with tempfile.TemporaryDirectory() as d:
            out = site.build(Path(d, "site"))
            self.assertTrue((out / ".nojekyll").exists())
            self.assertTrue((out / "tour.html").exists())
            recs = site.database_site.records()
            for r in recs:   # every database entry has its page, and its live construct (a world's in pieces)
                self.assertTrue((out / r["path"] / "index.html").is_file(), r["path"])
                live = out / r["path"] / ("live/index.html" if r["kind"] == "world" else "construct.html")
                if r["live"]:
                    self.assertTrue(live.is_file(), r["path"])
                else:   # a proprietary entry built without CONSTRUCT_PRIVATE_DB: its still, and says so
                    self.assertFalse(live.exists(), r["path"])
                    self.assertIn("Live view not built here", (out / r["path"] / "index.html").read_text(encoding="utf-8"))
            beyond = {b["slug"] for b in site._load_beyond()}
            pages = [p for p in out.rglob("*.html") if p.name != "construct.html" and "live" not in p.parts]
            for page in pages:
                own = page.parent.name in beyond  # a "beyond" page, published as it is: its fonts, licence link
                cited = "db" in page.relative_to(out).parts   # an entry's page cites its sources where they are
                for ref in re.findall(r'(?:href|src)="([^"]+)"', page.read_text(encoding="utf-8")):
                    if ref.startswith("#"):   # a place on the same page
                        continue
                    if ref.startswith(("https://", "http://")):
                        self.assertTrue(own or cited or ref.startswith((site.SITE_URL, site.REPO_URL)), (page, ref))
                        continue
                    ref = ref.split("#")[0]   # a place on another page: the page must exist
                    target = (page.parent / ref.split("?")[0]).resolve()
                    if ref.endswith("/"):
                        target = target / "index.html"
                    self.assertTrue(target.exists(), (page, ref))
            # the gallery's old addresses send the reader on to the entry's page
            old = (out / "examples" / "sainte-chapelle" / "index.html").read_text(encoding="utf-8")
            self.assertIn('location.replace("../../db/sainte-chapelle/"', old)
            self.assertIn("../../db/sainte-chapelle/construct.html",
                          (out / "examples" / "sainte-chapelle" / "construct.html").read_text(encoding="utf-8"))
            self.assertIn("../../db/worlds/stortorget-at-christmas/",
                          (out / "worlds" / "stortorget" / "index.html").read_text(encoding="utf-8"))
            for slug in ("sainte-chapelle", "saturn", "andromeda-galaxy"):  # no round history in a live page
                built = (out / "db" / slug / "construct.html").read_text(encoding="utf-8")
                self.assertNotRegex(built, r'"rounds":\s*\[\{', slug)
            for slug in ("sainte-chapelle", "saturn", "andromeda-galaxy"):   # an open entry offers its scene as approved
                self.assertIn('"rounds"', (out / "db" / slug / "scene.json").read_text(encoding="utf-8"))
            self.assertFalse((out / "db" / "kagero" / "scene.json").exists())   # a proprietary one does not
            self.assertIn("All rights reserved", (out / "db" / "kagero" / "index.html").read_text(encoding="utf-8"))
            html_ = (out / "db" / "leica-m3" / "construct.html").read_text(encoding="utf-8")
            self.assertIsNone(re.search(r'<script[^>]+src=|<link[^>]+href="http', html_))  # self-contained
            # link previews: a picture by its absolute address (platforms ignore a relative one), the page's own words
            def meta(text):
                return dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[a-z:_]+)" content="([^"]*)"', text))
            index = meta((out / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(index["og:image"], site.SITE_URL + "assets/preview.jpg")
            self.assertEqual((index["og:image:width"], index["og:image:height"]), ("2400", "1200"))
            self.assertEqual((index["og:url"], index["og:site_name"], index["og:type"]), (site.SITE_URL, "Construct", "website"))
            self.assertEqual(index["twitter:card"], "summary_large_image")
            self.assertTrue((out / "assets" / "preview.jpg").is_file())
            samba = meta((out / "db" / "volkswagen-t1-samba" / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(samba["og:image"], site.SITE_URL + "db/volkswagen-t1-samba/hero.jpg")
            self.assertEqual(samba["twitter:image"], samba["og:image"])
            self.assertEqual(samba["og:url"], site.SITE_URL + "db/volkswagen-t1-samba/")
            scene_ = json.loads((site.EXAMPLES / "volkswagen-t1-samba" / "scene.json").read_text(encoding="utf-8"))
            self.assertTrue(scene_["subject"]["summary"].startswith(samba["og:description"].rstrip("…")[:60]))
            for r in recs:   # every entry's page, from the gallery or not, a world's and its members' too
                tags = meta((out / r["path"] / "index.html").read_text(encoding="utf-8"))
                self.assertEqual(tags.get("og:url"), site.SITE_URL + r["path"], r["path"])
                self.assertTrue(tags.get("og:title") and tags.get("og:description") and tags.get("twitter:card"), r["path"])
            dresden = meta((out / "db" / "worlds" / "dresden-neumarkt" / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(dresden["og:image"], site.SITE_URL + "db/worlds/dresden-neumarkt/hero.jpg")
            for page in pages:   # every preview picture is absolute and is in the site
                for url in re.findall(r'<meta (?:property="og:image"|name="twitter:image") content="([^"]+)"',
                                      page.read_text(encoding="utf-8")):
                    self.assertTrue(url.startswith(site.SITE_URL), (page, url))
                    self.assertTrue((out / url[len(site.SITE_URL):]).is_file(), (page, url))
            built = (out / "db" / "volkswagen-t1-samba" / "construct.html").read_text(encoding="utf-8")
            self.assertIn('<meta property="og:title"', built)
            self.assertNotIn("og:image", built)   # a page built by construct build names no picture

    def test_the_netlogo_example_keeps_its_licence_and_credit(self):
        from . import diagnose
        d = HERE.parent / "examples" / "netlogo-viral-marketing"
        page = (d / "index.html").read_text(encoding="utf-8")
        self.assertIn("© 2012 Uri Wilensky", page)  # the credit, on the page itself
        self.assertIn("https://creativecommons.org/licenses/by-nc-sa/3.0/", page)
        self.assertIn("NetLogo, 100 BehaviorSpace runs", page)  # the neutral wording
        self.assertNotRegex(page, r"(?i)week 2|my behaviorspace|/Users/|@asu")
        self.assertIn("CC BY-NC-SA 3.0", (d / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("Uri Wilensky", (d / "README.md").read_text(encoding="utf-8"))
        self.assertIn("examples/netlogo-viral-marketing/", (HERE.parent / "NOTICE").read_text(encoding="utf-8"))
        self.assertTrue(diagnose.diagnose_text((d / "scene.json").read_text(encoding="utf-8"))["ok"])

    def test_recorded_runs_have_a_legend_and_the_live_model_stands_apart(self):
        spec = importlib.util.spec_from_file_location("build_site", HERE.parent / "scripts" / "build_site.py")
        site = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(site)
        items = {b["slug"]: b for b in site._load_beyond()}
        for slug in ("netlogo-flocking", "netlogo-wolf-sheep", "netlogo-fire", "netlogo-virus-on-a-network",
                     "netlogo-virus-compare", "netlogo-fireflies"):
            with self.subTest(slug):
                page = site.data_page(items[slug])
                self.assertIn('class="legend"', page)
                self.assertGreaterEqual(page.count("<svg"), 4)
                self.assertTrue(all(g in site.GLYPHS and t in site.TONE_HEX for g, t, _, _ in items[slug]["legend"]))
        self.assertEqual(items["netlogo-viral-marketing"].get("kind"), "simulation")
        index = site.index_page([], (), list(items.values()))
        self.assertIn("Run the simulation", index)
        self.assertIn("No simulation runs on", index)
        self.assertLess(index.index('id="pipeline"'), index.index('id="constructs"'))   # the pipeline first
        page = site.data_page(items["netlogo-fire"], entry="../../db/netlogo-fire/")
        self.assertIn('href="../../db/netlogo-fire/">Its database entry</a>', page)

    def test_links_to_a_moved_page_go_straight_to_where_it_moved(self):
        spec = importlib.util.spec_from_file_location("build_site", HERE.parent / "scripts" / "build_site.py")
        site = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(site)
        database_site = site.database_site
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            for path, text in {"db/fire/index.html": "<p>entry</p>", "db/fire/construct.html": "<p>live</p>",
                               "examples/fire/index.html": database_site.redirect_page("../../db/fire/"),
                               "examples/fire/construct.html": database_site.redirect_page("../../db/fire/construct.html"),
                               "tour.html": '<a href="examples/fire/">a</a><a href="examples/fire/construct.html?rounds=0#x">'
                                            'b</a><a href="examples/fire/kit.html">c</a><a href="https://e.org/">d</a>',
                               "worlds/w/index.html": '<a href="../../examples/fire/">e</a>'}.items():
                (out / path).parent.mkdir(parents=True, exist_ok=True)
                (out / path).write_text(text, encoding="utf-8")
            site.follow_moved(out)
            self.assertEqual((out / "tour.html").read_text(encoding="utf-8"),
                             '<a href="db/fire/">a</a><a href="db/fire/construct.html?rounds=0#x">b</a>'
                             '<a href="examples/fire/kit.html">c</a><a href="https://e.org/">d</a>')
            self.assertEqual((out / "worlds/w/index.html").read_text(encoding="utf-8"), '<a href="../../db/fire/">e</a>')
            self.assertIn("refresh", (out / "examples/fire/index.html").read_text(encoding="utf-8"))   # still sends on

    def test_every_kit_is_made_from_its_example(self):
        from . import diagnose
        spec = importlib.util.spec_from_file_location("build_site", HERE.parent / "scripts" / "build_site.py")
        site = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(site)
        examples = {e["slug"]: e for e in site._load_examples()}
        kits = site._load_kits()
        self.assertGreaterEqual(len(kits), 4)
        for k in kits:
            with self.subTest(k["slug"]):
                self.assertIn(k["slug"], examples)   # a kit sits beside its gallery construct
                self.assertLessEqual(set(k), {"slug", "scene", "scale", "printer", "plan", "materials"})
                d = HERE.parent / "examples" / k["slug"]
                for name in (k.get("scene", "scene.json"), k.get("plan"), k.get("materials"), "kit-thumb.jpg"):
                    self.assertTrue(name is None or (d / name).is_file(), name)
                text = (d / k.get("scene", "scene.json")).read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"/Users/|/private/|/var/folders|references/", text))
                self.assertTrue(diagnose.diagnose_text(text)["ok"])
                page = site.example_page(examples[k["slug"]], {"slug": k["slug"]})
                self.assertIn('href="kit/assembly.html"', page)
                self.assertIn('href="kit/booklet.html"', page)
                self.assertIn('href="%s"' % (site.KIT_ZIP % k["slug"]), page)   # the plates, from the latest release
        made = [{"slug": "vespa-gs150", "title": "Vespa", "scale": "1:12", "pieces": 32, "steps": 21}]
        index = site.index_page([], (), (), made)
        self.assertIn('id="kits"', index)
        self.assertIn('href="examples/vespa-gs150/kit/booklet.html"', index)
        self.assertNotIn('id="kits"', site.index_page([], (), ()))   # no kits built, no section

    def test_every_film_is_complete_and_checks_clean(self):
        from . import diagnose
        root = HERE.parent / "examples"
        films = json.loads((root / "films.json").read_text(encoding="utf-8"))["films"]
        self.assertEqual([f["slug"] for f in films], ["james-webb-space-telescope", "voyager-1", "arecibo-observatory"])
        for film in films:
            self.assertEqual(set(film), {"slug", "title", "mode", "model", "video"}, film["slug"])  # no track names
            names = sorted(p.name for p in (root / "films" / film["slug"]).iterdir() if p.name != "maps")
            self.assertIn(names, (["poster.jpg", "scene.json"], ["poster.jpg", "scene.json", "thumb.jpg"]))  # no video; a
            # film that also ships as a stock construct (Webb) keeps its picker preview and its finish map beside it
            text = (root / "films" / film["slug"] / "scene.json").read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"/Users/|/private/|/var/folders|references/", text), film["slug"])
            self.assertTrue(diagnose.diagnose_text(text)["ok"], film["slug"])
        self.assertEqual(list(root.rglob("*.mp4")), [])  # the films live on the site only

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_the_films_on_the_site(self):
        spec = __import__("importlib.util").util.spec_from_file_location("build_site", HERE.parent / "scripts" / "build_site.py")
        site = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(site)
        films = site._load_films()
        with tempfile.TemporaryDirectory() as d:
            videos = Path(d, "videos")
            videos.mkdir()
            for film in films:  # a second of test picture with a tone stands in for each film
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=12:duration=1",
                                "-f", "lavfi", "-i", "sine=duration=1", "-shortest", "-pix_fmt", "yuv420p",
                                str(videos / film["video"])], check=True)
            out = site.build(Path(d, "site"), videos)
            index = (out / "tour.html").read_text(encoding="utf-8")
            for film in films:
                dst = out / "films" / film["slug"]
                for name in ("index.html", "film.mp4", "poster.jpg", "construct.html", "scene.json"):
                    self.assertTrue((dst / name).is_file(), (film["slug"], name))
                page = (dst / "index.html").read_text(encoding="utf-8")
                for text in (index, page):
                    self.assertIn("masterpiece, DeepSeek V4.1 Flash", text)
                    self.assertNotIn("Music:", text)  # no music credit or track names
                # the choice: the live construct (the default), or the film, both on the film's page
                self.assertIn('href="films/%s/"' % film["slug"], index)
                self.assertIn('href="films/%s/#film"' % film["slug"], index)
                self.assertIn('id="live" checked', page)
                for words in ("Watch the film", "Open the live construct", "Why a film?"):
                    self.assertIn(words, page)
                self.assertIn('src="film.mp4"', page)
                self.assertIn("construct.html?ui=0&amp;rounds=0", page)  # the live construct
                self.assertNotRegex((dst / "construct.html").read_text(encoding="utf-8"), r'"rounds":\s*\[\{')
            for page in out.glob("films/*/index.html"):  # controls, never autoplaying
                for video in re.findall(r"<video[^>]*>", page.read_text(encoding="utf-8")):
                    self.assertIn("controls", video)
                    self.assertNotIn("autoplay", video)
            for page in out.glob("films/*/index.html"):
                for ref in re.findall(r'(?:href|src|poster)="([^"]+)"', page.read_text(encoding="utf-8")):
                    if not ref.startswith(("https://", "http://")):
                        path = ref.split("#")[0].split("?")[0]
                        target = (page.parent / path).resolve()
                        self.assertTrue((target / "index.html" if path.endswith("/") else target).exists(), (page, ref))
        r = subprocess.run([sys.executable, str(HERE.parent / "scripts" / "build_site.py"), "--out", str(Path(d, "x"))],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)  # films listed: the videos must be given, or --no-films
        self.assertIn("--films", r.stderr)


class EveryImportShips(unittest.TestCase):
    """Every module the command line reaches (studio.py's relative imports, and theirs) ships in the skill
    package and in the Hermes skill, so no command fails with an ImportError there."""

    def test_the_runtime_lists_hold_every_module_reached(self):
        import re
        import importlib.util
        reached, todo = set(), ["studio.py", "__main__.py"]
        while todo:
            name = todo.pop()
            if name in reached or not (HERE / name).is_file():
                continue
            reached.add(name)
            src = (HERE / name).read_text(encoding="utf-8")
            for group in re.findall(r"from \. import ([\w, ]+(?:\([^)]*\))?)", src):
                todo += [m.strip().split(" as ")[0] + ".py" for m in group.strip("()").split(",") if m.strip()]
            todo += [m + ".py" for m in re.findall(r"from \.(\w+) import", src)]
        spec = importlib.util.spec_from_file_location("hs", HERE.parent / "scripts" / "hermes_submission.py")
        hs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hs)
        self.assertEqual(sorted(reached - set(package.RUNTIME_MODULES)), [])
        self.assertEqual(sorted(reached - set(hs.RUNTIME)), [])


class Distributions(unittest.TestCase):
    """What a pip install and the NetLogo extension carry: the data the runtime reads, not the tests."""

    def test_the_wheel_carries_the_runtimes_data_and_not_the_test_data(self):
        import fnmatch
        try:
            import tomllib
        except ImportError:   # Python 3.10
            self.skipTest("tomllib needs Python 3.11")
        project = tomllib.loads((HERE.parent / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]
        patterns = project["package-data"]["*"]
        for name in package.DATA_FILES + ["film/" + f for f in package.FILM] + ["viewer/" + f for f in package.VIEWER_FILES]:
            self.assertTrue(any(fnmatch.fnmatch(name, p) for p in patterns), name)
        self.assertIn("construct_hologram.testdata*", project["packages"]["find"]["exclude"])

    def test_the_netlogo_zip_carries_the_committed_runtime_without_tests(self):
        if not (HERE.parent / ".git").exists():
            self.skipTest("not a git checkout")
        spec = importlib.util.spec_from_file_location("bne", HERE.parent / "scripts" / "build_netlogo_extension.py")
        bne = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bne)
        names = {p.as_posix() for p in bne.runtime_files()}
        want = {"construct_hologram/" + m for m in package.RUNTIME_MODULES + package.DATA_FILES}
        want |= {"construct_hologram/film/" + f for f in package.FILM}
        want |= {"construct_hologram/viewer/" + f for f in package.VIEWER_FILES}
        self.assertEqual(sorted(want - names), [])
        self.assertEqual([n for n in names if Path(n).name.startswith("test_") or "/testdata/" in n
                          or "/skill/" in n or "/examples/" in n], [])


class McpBundle(unittest.TestCase):
    """scripts/build_mcpb.py: the MCP server as a bundle Claude Desktop installs, and the registry entry for it."""

    @classmethod
    def setUpClass(cls):
        if not (HERE.parent / ".git").exists():
            raise unittest.SkipTest("not a git checkout")
        spec = importlib.util.spec_from_file_location("bmcpb", HERE.parent / "scripts" / "build_mcpb.py")
        cls.b = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.b)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path, cls.sha = cls.b.build(Path(cls.tmp.name, "one"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_build_is_reproducible_and_the_entry_names_its_hash(self):
        again, sha = self.b.build(Path(self.tmp.name, "two"))
        self.assertEqual(sha, self.sha)
        self.assertEqual(sha, hashlib.sha256(self.path.read_bytes()).hexdigest())
        entry = json.loads((self.path.parent / "server.json").read_text(encoding="utf-8"))
        from . import product
        self.assertEqual(entry["version"], product.VERSION)
        self.assertLessEqual(len(entry["description"]), 100)     # the registry's limit
        pkg = entry["packages"][0]
        self.assertEqual(pkg["fileSha256"], sha)
        self.assertTrue(pkg["identifier"].endswith("/v%s/%s" % (product.VERSION, self.path.name)))
        self.assertIn("mcp", pkg["identifier"].rsplit("/", 1)[1])   # the registry asks for "mcp" in the URL
        self.assertTrue(entry["name"].startswith("io.github.rtmandreyev/"))

    def test_it_carries_the_runtime_without_tests(self):
        import zipfile
        names = zipfile.ZipFile(self.path).namelist()
        self.assertIn("manifest.json", names)
        self.assertIn("construct_hologram/server.py", names)
        self.assertEqual([n for n in names if Path(n).name.startswith("test_") or "/testdata/" in n
                          or "__pycache__" in n], [])
        m = json.loads(zipfile.ZipFile(self.path).read("manifest.json"))
        from . import mcp_server, product
        self.assertEqual((m["name"], m["version"]), (product.NAME, product.VERSION))
        self.assertEqual([t["name"] for t in m["tools"]], [t["name"] for t in mcp_server.TOOLS])

    def test_its_server_runs_from_the_unpacked_bundle(self):
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            ext, cwd = Path(tmp, "ext"), Path(tmp, "elsewhere")
            cwd.mkdir()
            zipfile.ZipFile(self.path).extractall(ext)
            m = json.loads((ext / "manifest.json").read_text(encoding="utf-8"))
            args = [a.replace("${__dirname}", str(ext)) for a in m["server"]["mcp_config"]["args"]]
            msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
                        "name": "construct_params_template", "arguments": {"archetype": "book", "variant": "paperback"}}}]
            r = subprocess.run([sys.executable, "-I"] + args, cwd=cwd, capture_output=True, text=True, timeout=120,
                               input="".join(json.dumps(x) + "\n" for x in msgs))
            out = [json.loads(x) for x in r.stdout.splitlines() if x.strip()]
            self.assertEqual(len(out[1]["result"]["tools"]), len(m["tools"]), r.stderr)
            self.assertEqual(json.loads(out[2]["result"]["content"][0]["text"])["archetype"], "book")


class Versions(unittest.TestCase):
    """The places PUBLISHING.md's release checklist names say the version product.py does."""

    def test_every_hand_kept_version_is_the_products(self):
        from . import product
        root = HERE.parent
        if not (root / "PUBLISHING.md").exists():
            self.skipTest("not a checkout")
        v = re.escape(product.VERSION)
        # a development build (X.Y.Z.dev0) keeps its version in the hand-kept fields; what names the latest release
        # (PUBLISHING.md, the upstream tag) still names it: the newest dated release in the CHANGELOG
        released = product.VERSION if ".dev" not in product.VERSION else re.search(
            r"(?m)^## (\d+\.\d+\.\d+) — \d{4}-\d\d-\d\d$", (root / "CHANGELOG.md").read_text(encoding="utf-8")).group(1)
        r = re.escape(released)

        def found(path, *patterns, version=v):
            text = (root / path).read_text(encoding="utf-8")
            for pattern in patterns:
                self.assertRegex(text, pattern % version, "%s: release checklist in PUBLISHING.md" % path)

        found("pyproject.toml", r'(?m)^version = "%s"$')
        found("scripts/hermes_submission/SKILL.md", r"(?m)^version: %s$")
        found("scripts/hermes_submission/SKILL.md", r"(?m)^    upstream: \S+ \(v%s\)$", version=r)
        found("scripts/hermes_submission/PR.md", r"\(Apache-2\.0, v%s\)", version=r)
        found("hosts/hermes/construct/plugin.yaml", r'(?m)^version: "%s"$')
        found("PUBLISHING.md", r"the latest is `v%s`", r"git push origin v%s\n", r"tag `v%s`",
              r"`construct-blender-%s\.zip`", r"`construct-%s\.zip`", version=r)
        # and nothing names another version where the release's own belongs
        text = (root / "PUBLISHING.md").read_text(encoding="utf-8")
        self.assertEqual(sorted(set(re.findall(r"git push origin v([\d.]+)|construct(?:-blender)?-(\d[\d.]*\d)\.zip", text))
                                - {(released, ""), ("", released)}), [])


class HermesPlugin(unittest.TestCase):
    """hermes/construct/: the plugin as `hermes plugins install rtmandreyev/construct#hermes/construct` fetches it."""

    def test_it_matches_a_fresh_build(self):
        spec = __import__("importlib.util").util.spec_from_file_location("hp", HERE.parent / "scripts" / "hermes_plugin.py")
        hp = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(hp)
        built = HERE.parent / "hermes" / "construct"
        with tempfile.TemporaryDirectory() as d:
            fresh = hp.build(Path(d))
            want = {str(p.relative_to(fresh)): p.read_bytes() for p in fresh.rglob("*") if p.is_file()}
            have = {str(p.relative_to(built)): p.read_bytes() for p in built.rglob("*") if p.is_file()
                    and "__pycache__" not in p.parts and p.name != ".DS_Store"}
            self.assertEqual(sorted(have), sorted(want), "run: python3 scripts/hermes_plugin.py")
            stale = [k for k in want if have[k] != want[k]]
            self.assertEqual(stale, [], "run: python3 scripts/hermes_plugin.py")


class HermesHub(unittest.TestCase):
    """skills/construct/: the Hermes skill as `hermes skills install rtmandreyev/construct/skills/construct` fetches it."""

    def test_it_matches_a_fresh_build(self):
        spec = __import__("importlib.util").util.spec_from_file_location("hs", HERE.parent / "scripts" / "hermes_submission.py")
        hs = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(hs)
        hub = HERE.parent / "skills" / "construct"
        with tempfile.TemporaryDirectory() as d:
            fresh = hs.build(Path(d, "draft"))
            want = {str(p.relative_to(fresh)): p.read_bytes() for p in fresh.rglob("*") if p.is_file()}
            have = {str(p.relative_to(hub)): p.read_bytes() for p in hub.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
            self.assertEqual(sorted(have), sorted(want), "run: python3 scripts/hermes_submission.py --hub")
            stale = [k for k in want if have[k] != want[k]]
            self.assertEqual(stale, [], "run: python3 scripts/hermes_submission.py --hub")
        self.assertNotIn("{{", (hub / "SKILL.md").read_text(encoding="utf-8"))
