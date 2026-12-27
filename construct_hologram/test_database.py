"""The construct database (docs/DATABASE.md): the entry schema, scripts/database.py add, and the pull request's
check (scripts/database.py check and signoff), on small fixtures and on the seeded entries."""

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOLID = HERE / "testdata" / "solid-view"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def database():
    spec = importlib.util.spec_from_file_location("database_under_test", ROOT / "scripts" / "database.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DB = database()


def fixture(scene):
    """A solid-view fixture as a builder's scene: with its research recorded, as every construct is (1.4.6)."""
    doc = json.loads((SOLID / ("%s.json" % scene)).read_text())
    doc.setdefault("authoring", {"tier": "standard", "research": "off"})
    return json.dumps(doc, indent=2) + "\n"


def project(root, scene="bulging-tube.fixed", name="garden-pipe"):
    """A project folder as a builder leaves it: the scene, a finish map, a still, a dossier of photographs."""
    p = Path(root, name)
    (p / "maps").mkdir(parents=True)
    (p / "scene.json").write_text(fixture(scene))
    (p / "maps" / "finish.json").write_text(json.dumps({"materials": [{"parts": "*", "name": "zinc", "color": "#999999"}]}))
    (p / "hero.jpg").write_bytes(JPG)
    photos = p / "dossier" / "photos"
    photos.mkdir(parents=True)
    (photos / "own.jpg").write_bytes(JPG)
    (photos / "closed.jpg").write_bytes(JPG)
    (photos / "stray.png").write_bytes(PNG)
    (photos / "credits.json").write_text(json.dumps([
        {"file": "own.jpg", "page": "https://example.org/own", "author": "A. Builder", "licence": "CC BY 4.0",
         "viewpoint": "from the street"},
        {"file": "closed.jpg", "page": "https://example.org/closed", "author": "A. Photographer",
         "licence": "All rights reserved"}]))
    return p


def entry(root, **kw):
    """A complete entry in <root>/database/<id>/ from the fixture project."""
    db = Path(root, "database")
    kw.setdefault("author", "A. Builder")
    kw.setdefault("model", "Some Model 1")
    kw.setdefault("group", "Buildings and places")
    dest, e, _ = DB.add(project(root, kw.pop("scene", "bulging-tube.fixed")), db, added="2026-11-24", **kw)
    return db, dest, e


class Schema(unittest.TestCase):
    KEYWORDS = {"$schema", "$id", "title", "description", "type", "required", "additionalProperties", "properties",
                "const", "enum", "pattern", "minLength", "maxLength", "minimum", "maximum", "items", "minItems",
                "maxItems", "if", "then", "else"}

    def test_the_schemas_use_only_what_the_check_implements(self):
        for world in (False, True):
            self.walk_schema(DB.load_schema(world))

    def walk_schema(self, schema):

        def walk(s, path="$"):
            for k, v in s.items():
                if path.endswith(".properties"):
                    walk(v, "%s.%s" % (path, k))
                    continue
                self.assertIn(k, self.KEYWORDS, "%s.%s" % (path, k))
                if k in ("properties",):
                    walk(v, path + ".properties")
                elif k in ("items", "additionalProperties", "if", "then", "else") and isinstance(v, dict):
                    walk(v, "%s.%s" % (path, k))
        walk(schema)
        self.assertEqual(set(schema["required"]) - set(schema["properties"]), set())

    def test_groups_are_closed_and_in_display_order(self):
        schema = DB.load_schema()
        groups = ["Buildings and places", "Cars and motorcycles", "Spacecraft", "Space", "Music and sound",
                  "Watches, clocks and instruments", "Furniture", "Characters and fiction", "Uneen:Seen film", "Simulations"]
        self.assertEqual(schema["properties"]["group"]["enum"], groups)
        self.assertEqual(list(DB.GROUPS), groups)
        with tempfile.TemporaryDirectory() as d:
            _, _, e = entry(d)
            for group in groups:
                self.assertEqual(DB.schema_errors(dict(e, group=group), schema), [])
            for group in ("object", "Unknown", "", None):
                self.assertTrue(any("$.group" in x for x in DB.schema_errors(dict(e, group=group), schema)))
            del e["group"]
            self.assertIn("$: group is missing", DB.schema_errors(e, schema))
            e["world"] = "a-yard"
            self.assertEqual(DB.schema_errors(e, schema), [])   # members stay under their world
            self.assertNotIn("group", DB.load_schema(world=True)["properties"])

    def test_a_draft_holds_and_each_broken_field_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            _, dest, e = entry(d)
            schema = DB.load_schema()
            self.assertEqual(DB.schema_errors(e, schema), [])
            for change, words in (
                    ({"id": "Bad_Id"}, "$.id"), ({"licence": ""}, "$.licence: is empty"),
                    ({"scores": {"identity": 4}}, "$.scores.identity"),
                    ({"place": {"latitude": 91, "longitude": 0}}, "$.place.latitude"),
                    ({"place": {"latitude": 10}}, "longitude is missing"),
                    ({"stills": []}, "$.stills: 0 items"),
                    ({"photos": [{"file": "refs/a.jpg", "author": "x"}]}, "licence is missing"),
                    ({"colour": "red"}, "colour is not a field"),
                    ({"training": "yes"}, "$.training: should be boolean")):
                bad = dict(e, **change)
                self.assertTrue(any(words in x for x in DB.schema_errors(bad, schema)), (change, DB.schema_errors(bad, schema)))
            bad = dict(e)
            del bad["author"]
            self.assertIn("$: author is missing", DB.schema_errors(bad, schema))


class Add(unittest.TestCase):
    def test_a_project_goes_in_whole_with_a_draft_entry(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d, "database")
            dest, e, todo = DB.add(project(d), db, added="2026-11-24", group="Buildings and places")
            self.assertEqual(dest, db / "garden-pipe")
            self.assertEqual(sorted(x.relative_to(dest).as_posix() for x in dest.rglob("*") if x.is_file()),
                             ["entry.json", "hero.jpg", "refs/own.jpg", "scene.json", "scene.materials.json"])
            self.assertEqual(json.loads((dest / "entry.json").read_text()), e)
            self.assertEqual((e["id"], e["licence"], e["training"], e["stills"], e["featured"]),
                             ("garden-pipe", "CC BY 4.0", True, ["hero.jpg"], False))
            own, closed = e["photos"]
            self.assertEqual(own, {"file": "refs/own.jpg", "author": "A. Builder", "licence": "CC BY 4.0",
                                   "url": "https://example.org/own", "note": "from the street"})
            self.assertNotIn("file", closed)   # cited, never republished
            self.assertEqual(closed["url"], "https://example.org/closed")
            self.assertEqual(closed["withheld"], "All rights reserved does not allow free redistribution (commercial "
                                                 "use and changes)")
            self.assertTrue(todo[0].startswith("fill in author"))
            self.assertTrue(any("closed.jpg" in t and "the file not published" in t for t in todo))
            self.assertTrue(any("stray.png" in t and "not in credits.json" in t for t in todo))
            with self.assertRaises(DB.DatabaseError):   # never over an entry already there
                DB.add(project(d, name="garden-pipe-2"), db, entry_id="garden-pipe")

    def test_what_the_scene_records_fills_the_draft(self):
        with tempfile.TemporaryDirectory() as d:
            p = project(d)
            s = json.loads((p / "scene.json").read_text())
            s["authoring"] = {"tier": "masterpiece", "rounds": [{"round": 1}, {"round": 2}],
                              "critic": {"verdict": "good", "scores": {"identity": 3, "honesty": 2}}}
            s["history"] = {"periods": [{"id": "then", "label": "THEN", "date": "c. 560–540 BC"},
                                        {"id": "now", "label": "NOW", "date": "2019–2021 evidence, viewed 2026"}]}
            (p / "scene.json").write_text(json.dumps(s))
            _, e, _ = DB.add(p, Path(d, "database"), group="Buildings and places", author="A. Builder")
            self.assertEqual(e["made_with"], {"model": None, "tier": "masterpiece", "rounds": 2})
            self.assertEqual((e["verdict"], e["scores"]), ("good", {"identity": 3, "honesty": 2}))
            self.assertEqual(e["period"], {"label": "THEN (c. 560–540 BC) / NOW (2019–2021 evidence, viewed 2026)",
                                           "from": -560, "to": 2021})
            self.assertTrue(e["sources"] and all(set(x) <= {"id", "title", "url", "kind"} for x in e["sources"]))

    def test_another_licence_brings_its_license_and_no_training(self):
        with tempfile.TemporaryDirectory() as d:
            p = project(d)
            (p / "LICENSE").write_text("CC BY-NC-SA 3.0\n")
            _, e, _ = DB.add(p, Path(d, "database"), group="Buildings and places", author="A. Builder", licence="CC BY-NC-SA 3.0")
            self.assertFalse(e["training"])
            self.assertTrue(Path(d, "database", "garden-pipe", "LICENSE").is_file())

    def test_a_folder_with_no_scene_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "empty-folder")
            w.mkdir()
            with self.assertRaisesRegex(DB.DatabaseError, "no scene.json or world.json"):
                DB.add(w, Path(d, "database"))
            self.assertFalse(Path(d, "database").exists())

    def test_add_requires_a_known_group_before_writing(self):
        with tempfile.TemporaryDirectory() as d:
            p, db = project(d), Path(d, "database")
            for group in (None, "Unknown"):
                with self.subTest(group=group):
                    with self.assertRaisesRegex(DB.DatabaseError, "requires --group|unknown group"):
                        DB.add(p, db, group=group)
                    self.assertFalse(db.exists())
                    args = ["add", str(p), "--db", str(db)]
                    if group is not None:
                        args += ["--group", group]
                    with contextlib.redirect_stderr(io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as exc:
                            DB.main(args)
                    self.assertEqual(exc.exception.code, 2)
                    self.assertIn("--group", err.getvalue())
                    self.assertFalse(db.exists())

    def test_the_command_line_adds_and_prints_what_is_left(self):
        with tempfile.TemporaryDirectory() as d:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = DB.main(["add", str(project(d)), "--db", str(Path(d, "database")), "--author", "A. Builder",
                                "--group", "Buildings and places", "--model", "Some Model 1", "--place", "51.5", "-0.12", "11", "--featured"])
            self.assertEqual(code, 0)
            e = json.loads(Path(d, "database", "garden-pipe", "entry.json").read_text())
            self.assertEqual(e["group"], "Buildings and places")
            self.assertEqual(e["place"], {"latitude": 51.5, "longitude": -0.12, "height": 11.0})
            self.assertTrue(e["featured"])
            self.assertIn("then: python3 scripts/database.py check garden-pipe", out.getvalue())


class Check(unittest.TestCase):
    def check(self, db, ids=None, gate=True):
        with contextlib.redirect_stdout(io.StringIO()):
            return DB.check(ids, db, gate=gate, out=io.StringIO())

    def test_a_complete_entry_passes_the_audit_and_the_gate(self):
        with tempfile.TemporaryDirectory() as d:
            db, _, _ = entry(d)
            self.assertEqual(self.check(db), {})

    def test_the_gate_needs_each_solid_view_warning_fixed_or_given_a_reason(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, _ = entry(d, scene="bulging-tube")
            found = self.check(db)["garden-pipe"]
            self.assertEqual(len(found), 1)
            self.assertIn("the solid-view gate: 1 solid-view warning open without a reason: downpipe (curve-bulge)", found[0])
            self.assertIn("database/garden-pipe/defects.md", found[0])
            self.assertEqual(self.check(db, gate=False), {})   # the quick checks alone do not audit
            (dest / "defects.md").write_text("- downpipe (curve-bulge): the pipe bends that way on the building\n")
            self.assertEqual(self.check(db), {})

    def test_a_scene_construct_check_refuses_fails(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, _ = entry(d)
            s = json.loads((dest / "scene.json").read_text())
            s["parts"][0]["shape"] = {"type": "box"}   # no size
            (dest / "scene.json").write_text(json.dumps(s))
            found = self.check(db)["garden-pipe"]
            self.assertTrue(found[0].startswith("construct check: "), found)

    def test_files_sizes_licences_and_photographs(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, e = entry(d)
            (dest / "notes.txt").write_text("x")
            (dest / "defects.md").write_text("- downpipe: see /Users/someone/project/notes.md\n")
            (dest / ".DS_Store").write_bytes(b"\x00")            # a desktop's own file: git ignores it, so does the check
            (dest / "refs" / ".DS_Store").write_bytes(b"\x00")
            (dest / "refs" / "extra.jpg").write_bytes(JPG)
            (dest / "refs" / "fake.jpg").write_text("not a picture")
            e = dict(e, licence="CC BY-NC 4.0", photos=e["photos"] + [
                {"file": "refs/fake.jpg", "author": "B", "licence": "CC BY-NC 4.0"}, {"author": "C", "licence": "x"}])
            DB.write_entry(dest, e)
            old = dict(DB.LIMITS)
            DB.LIMITS["still"] = 10
            try:
                found = self.check(db, gate=False)["garden-pipe"]
            finally:
                DB.LIMITS.update(old)
            text = "\n".join(found)
            for words in ("notes.txt: not a file an entry holds", "refs/extra.jpg: a photograph with no row",
                          "refs/fake.jpg: not a JPEG", "the licence filter: refs/fake.jpg would be published, but CC BY-NC 4.0 does not allow",
                          "a row with no file names its source (url) or why it is withheld", "hero.jpg: 0.0 MB, over the 0.0 MB a still may be",
                          "carries its own LICENSE file", "is marked training: false",
                          "defects.md: names a path on a computer (/Users/someone/project"):
                self.assertIn(words, text)
            self.assertNotIn(".DS_Store", text)

    def test_the_licence_filter_publishes_only_what_may_be_redistributed(self):
        for lic in ("Public domain", "PD", "Public Domain Mark 1.0", "CC0", "CC0 1.0 Universal", "CC BY 4.0",
                    "CC-BY-4.0", "CC BY-SA 3.0 DE", "CC BY-SA 2.5",
                    "Creative Commons Attribution-ShareAlike 4.0 International"):
            self.assertEqual(DB.licence_status(lic), ("open", None), lic)
        for lic in ("CC BY-NC-SA 3.0", "CC BY-ND 4.0", "CC BY-NC 2.0", "All rights reserved", "permitted",
                    "Copyright 2020 A. Photographer"):
            self.assertEqual(DB.licence_status(lic)[0], "restricted", lic)
        for lic in ("", "unknown", "GFDL", "reference_only"):
            self.assertEqual(DB.licence_status(lic)[0], "unknown", lic)
        self.assertTrue(DB.needs_attribution("CC BY-SA 4.0"))
        self.assertFalse(DB.needs_attribution("CC0"))

    def test_a_withheld_source_is_cited_and_its_file_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = project(d)
            credits = json.loads((p / "dossier/photos/credits.json").read_text())
            credits.append({"file": "stray.png", "author": "C. Someone", "licence": ""})   # no licence, no url
            (p / "dossier/photos/credits.json").write_text(json.dumps(credits))
            db = Path(d, "database")
            dest, e, _ = DB.add(p, db, author="A. Builder", model="Some Model 1", group="Buildings and places")
            self.assertEqual([(r.get("file"), r.get("withheld")) for r in e["photos"]], [
                ("refs/own.jpg", None),
                (None, "All rights reserved does not allow free redistribution (commercial use and changes)"),
                (None, "no licence recorded")])
            self.assertEqual(sorted(x.name for x in (dest / "refs").iterdir()), ["own.jpg"])
            self.assertEqual(self.check(db, gate=False), {})
            # put the withheld file in after all, and lose the attribution of the one published
            shutil.copyfile(p / "dossier/photos/closed.jpg", dest / "refs/closed.jpg")
            e["photos"][1] = dict(e["photos"][1], file="refs/closed.jpg")
            e["photos"][0] = dict(e["photos"][0], url=None, author="A. Photographer")
            e["photos"][0].pop("url")
            DB.write_entry(dest, e)
            text = "\n".join(self.check(db, gate=False)["garden-pipe"])
            self.assertIn("the licence filter: refs/closed.jpg would be published, but All rights reserved does not "
                          "allow free redistribution", text)
            self.assertIn("attribution: refs/own.jpg is under CC BY 4.0, which asks for credit: give its source url", text)
            rep = DB.licence_report(db)["garden-pipe"]
            self.assertEqual(rep["published"], [("refs/own.jpg", "CC BY 4.0"), ("refs/closed.jpg", "All rights reserved")])
            self.assertEqual(len(rep["refused"]), 2)

    def test_a_scene_may_embed_only_a_generated_picture(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, e = entry(d)
            s = json.loads((dest / "scene.json").read_text())
            s["assets"] = [{"id": "photo", "path": "data:image/png;base64,AAAA", "media_type": "image/png",
                            "rights": "permitted", "provenance": "user_photo", "sha256": "0" * 64}]
            (dest / "scene.json").write_text(json.dumps(s))
            found = self.check(db, gate=False)["garden-pipe"]
            self.assertIn("the licence filter: scene.json embeds asset photo (rights permitted, user_photo): only a "
                          "generated picture (rights synthetic) may be published inside a scene", found)

    def test_the_id_is_its_folder_and_unique(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, e = entry(d)
            shutil.copytree(dest, db / "other-pipe")
            found = self.check(db, gate=False)
            self.assertIn("the id 'garden-pipe' is not its folder's name 'other-pipe'", found["other-pipe"])
            self.assertNotIn("garden-pipe", found)
            self.assertEqual(self.check(db, ["missing"], gate=False)["missing"], ["database/missing is not there"])

    def test_check_refuses_missing_or_unknown_group(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, e = entry(d)
            for group, words in ((None, "group is missing"), ("object", "$.group")):
                bad = dict(e, group=group)
                if group is None:
                    del bad["group"]
                DB.write_entry(dest, bad)
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(DB.main(["check", "--db", str(db), "--no-gate"]), 1)
                self.assertIn(words, out.getvalue())
            # A stray world marker cannot bypass the single-entry requirement.
            DB.write_entry(dest, dict(bad, world="a-yard"))
            self.assertIn("but it is a single entry", "\n".join(self.check(db, gate=False)[dest.name]))

    def test_the_command_line_fails_on_a_problem(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, e = entry(d)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(DB.main(["check", "--db", str(db), "--no-gate"]), 0)
            self.assertIn("1 entry and 0 worlds; all pass", out.getvalue())
            DB.write_entry(dest, dict(e, author=""))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(DB.main(["check", "--db", str(db), "--no-gate"]), 1)
            self.assertIn("entry.json $.author: is empty", out.getvalue())


def yard(root, pipe="bulging-tube.fixed"):
    """A world project: the fixture pipe (the same bytes as the single entry garden-pipe) once, a gable twice."""
    w = Path(root, "yard")
    for name, src in (("pipe", pipe), ("gable", "open-gable.fixed")):
        (w / "constructs" / name).mkdir(parents=True)
        (w / "constructs" / name / "scene.json").write_text(fixture(src))
        (w / "constructs" / name / "thumb.jpg").write_bytes(JPG)
    (w / "thumb.jpg").write_bytes(JPG)
    (w / "world.json").write_text(json.dumps({
        "format": "construct-world", "version": 1, "id": "yard", "title": "A yard",
        "origin": {"lat": 51.5, "lon": -0.1, "alt_m": 12.0},
        "placements": [{"id": "pipe", "construct": "constructs/pipe/scene.json", "at": [0, 0, 0]},
                       {"id": "gable-1", "construct": "constructs/gable/scene.json", "at": [30, 0, 0]},
                       {"id": "gable-2", "construct": "constructs/gable/scene.json", "at": [60, 0, 0]}]}))
    return w


class Worlds(unittest.TestCase):
    def add(self, d, **kw):
        db, _, _ = entry(d)   # garden-pipe, a single entry
        kw.setdefault("author", "A. Builder")
        dest, e, todo = DB.add(yard(d), db, "a-yard", added="2026-11-24", **kw)
        return db, dest, e, todo

    def check(self, db, ids=None, gate=True):
        with contextlib.redirect_stdout(io.StringIO()):
            return DB.check(ids, db, gate=gate, out=io.StringIO())

    def test_a_world_goes_in_with_its_members_and_names_the_singles_it_places(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, e, _ = self.add(d)
            self.assertEqual(dest, db / "worlds" / "a-yard")
            self.assertEqual(e["format"], "construct-database-world")
            self.assertEqual(e["members"], [
                {"id": "garden-pipe", "title": e["members"][0]["title"], "entry": "../../garden-pipe", "placements": 1},
                {"id": "gable", "title": e["members"][1]["title"], "entry": "members/gable", "placements": 2}])
            self.assertFalse((dest / "members" / "garden-pipe").exists())   # the single stays single
            self.assertEqual(json.loads((dest / "members/gable/entry.json").read_text())["world"], "a-yard")
            w = json.loads((dest / "world.json").read_text())
            self.assertEqual([p["construct"] for p in w["placements"]],
                             ["../../garden-pipe/scene.json", "members/gable/scene.json", "members/gable/scene.json"])
            self.assertEqual(e["place"], {"latitude": 51.5, "longitude": -0.1, "height": 12.0, "source": "the world's own origin"})
            self.assertEqual(e["stills"], ["thumb.jpg"])
            self.assertEqual(self.check(db), {})
            self.assertEqual(DB.schema_errors(e, DB.load_schema(world=True)), [])

    def test_a_world_that_only_places_constructs_already_here_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            db, _, _ = entry(d)
            w = yard(d)
            doc = json.loads((w / "world.json").read_text())
            doc["placements"] = doc["placements"][:1]   # only the pipe, the single entry's bytes
            (w / "world.json").write_text(json.dumps(doc))
            with self.assertRaisesRegex(DB.DatabaseError, "only places constructs already in the database"):
                DB.add_world(w, db, "a-yard", "A. Builder")
            self.assertFalse((db / "worlds" / "a-yard").exists())

    def test_one_entry_per_construct(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, e = entry(d)
            shutil.copytree(dest, db / "other-pipe")
            DB.write_entry(db / "other-pipe", dict(e, id="other-pipe"))
            found = self.check(db, gate=False)
            self.assertEqual(found, {"other-pipe": ["other-pipe: the same construct as garden-pipe (one entry per "
                                                    "construct: keep one of them)"]})

    def test_the_check_names_a_copy_a_stray_placement_and_a_member_out_of_step(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, e, _ = self.add(d)
            shutil.copytree(db / "garden-pipe", dest / "members" / "pipe-copy")
            DB.write_entry(dest / "members" / "pipe-copy", dict(json.loads((db / "garden-pipe/entry.json").read_text()),
                                                               id="pipe-copy", world="a-yard"))
            w = json.loads((dest / "world.json").read_text())
            w["placements"].append({"id": "far", "construct": "/elsewhere/scene.json", "at": [90, 0, 0]})
            (dest / "world.json").write_text(json.dumps(w))
            e["members"][1]["placements"] = 5
            DB.write_entry(dest, e)
            text = "\n".join(self.check(db, gate=False)["worlds/a-yard"])
            for words in ("members/pipe-copy: a member folder the entry does not list",
                          "worlds/a-yard/members/pipe-copy: the same construct as garden-pipe (one entry per construct: "
                          "a world places a single entry as ../../<id>/scene.json, never a copy)",
                          "placement far names '/elsewhere/scene.json'",
                          "members: gable says 5 placements, world.json has 2"):
                self.assertIn(words, text)

    def test_world_add_does_not_require_group(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d, "database")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(DB.main(["add", str(yard(d)), "--db", str(db), "--author", "A. Builder"]), 0)
            dest = db / "worlds" / "yard"
            e = json.loads((dest / "entry.json").read_text())
            self.assertNotIn("group", e)
            for member in e["members"]:
                self.assertNotIn("group", json.loads((dest / member["entry"] / "entry.json").read_text()))
            self.assertEqual(self.check(db, gate=False), {})

    def site(self, db, d):
        sys.path.insert(0, str(ROOT / "scripts"))
        import database_site
        out = Path(d, "site")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(database_site.main(db, out, pages=False), 0)
        return out, (out / "index.html").read_text()

    def test_the_site_groups_singles_in_curated_order_with_counts_and_sorted_titles(self):
        with tempfile.TemporaryDirectory() as d:
            db, _, _, _ = self.add(d)
            for name, title, group in (("zulu-chair", "Zulu chair", "Furniture"),
                                       ("alpha-chair", "Alpha chair", "Furniture"),
                                       ("a-probe", "A probe", "Spacecraft")):
                DB.add(project(d, name=name), db, title=title, group=group, author="A. Builder")
            out, page = self.site(db, d)
            groups = re.findall(r'<section class="grp" data-group="([^"]+)">', page)
            self.assertEqual(groups, ["Worlds"] + list(DB.GROUPS) + ["World members"])   # Dresden's group first
            cards = re.findall(r'<a class="card" href="(db/[^"]+)"[^>]* data-group="([^"]+)"[^>]*data-title="([^"]+)"', page)
            furniture = [t for _, g, t in cards if g == "Furniture"]
            self.assertEqual(furniture, ["Alpha chair", "Zulu chair"])   # titles A to Z within a group
            self.assertEqual([h for h, g, _ in cards if g == "Worlds"], ["db/worlds/a-yard/"])
            self.assertEqual([h for h, g, _ in cards if g == "World members"], ["db/worlds/a-yard/members/gable/"])
            for href, _, _ in cards:   # every card opens its entry's page
                self.assertTrue((out / href / "index.html").is_file(), href)
            for words in ('data-view="gallery"', 'data-view="all"', 'id="q"', 'id="group"', 'id="licence"',
                          'id="period"', 'id="model"', 'id="sort"'):
                self.assertIn(words, page)

    def proprietary_yard(self, d):
        """garden-pipe and a-yard, both proprietary: the yard places the pipe as a single entry it names."""
        db = Path(d, "database")
        db.mkdir()
        shutil.copyfile(ROOT / "database" / "LICENSE-PROPRIETARY", db / "LICENSE-PROPRIETARY")
        DB.add(project(d), db, group="Furniture", author="A. Builder", licence="proprietary", added="2026-11-24")
        dest, e, _ = DB.add(yard(d), db, "a-yard", author="A. Builder", licence="proprietary", added="2026-11-24")
        return db, dest, e

    def test_a_proprietary_world_reads_the_single_entry_it_names_from_the_private_folder(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {DB.PRIVATE_ENV: str(Path(d, "vault", "private"))}):
            db, dest, e = self.proprietary_yard(d)
            self.assertEqual(e["members"][0]["entry"], "../../garden-pipe")
            private = Path(d, "vault", "private", "a-yard", "world.json")
            self.assertTrue(private.is_file())
            # read beside the private copy, ../../garden-pipe would leave the private folder
            self.assertFalse(Path(d, "vault", "garden-pipe", "scene.json").exists())
            self.assertEqual(DB.resolver(dest)("../../garden-pipe/scene.json", str(private.parent)),
                             Path(d, "vault", "private", "garden-pipe", "scene.json"))
            self.assertEqual(DB.resolver(dest)("members/gable/scene.json", str(private.parent)),
                             Path(d, "vault", "private", "a-yard", "members", "gable", "scene.json"))
            self.assertEqual(self.check(db), {})   # construct check of world.json finds the single it names

    def paged(self, d, detail="overview"):
        """The proprietary yard published as two pages: the whole yard as an overview, and the gables alone."""
        db, dest, e = self.proprietary_yard(d)
        src = DB.source_folder(dest)
        ids = [p["id"] for p in json.loads((src / "world.json").read_text())["placements"]]
        (src / "pages.json").write_text(json.dumps({"format": "construct-world-pages", "version": 1, "pages": [
            {"id": "whole-yard", "title": "The yard", "detail": detail},
            {"id": "gables", "title": "The gables", "placements": ids[1:], "views": []}]}))
        (dest / "gables.jpg").write_bytes(JPG)
        e["pages"] = [{"id": "whole-yard", "title": "The yard", "placements": 3, "detail": detail},
                      {"id": "gables", "title": "The gables", "placements": 2, "still": "gables.jpg"}]
        DB.write_entry(dest, e)
        return db, dest, e, ids

    def test_a_world_published_as_pages_lists_them_and_the_check_holds_them_to_world_json(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {DB.PRIVATE_ENV: str(Path(d, "vault", "private"))}):
            db, dest, e, ids = self.paged(d)
            self.assertEqual(self.check(db, gate=False), {})
            self.assertEqual(DB.schema_errors(e, DB.load_schema(world=True)), [])
            doc = DB.page_world(dest, DB.pages(dest)[1])
            self.assertEqual([p["id"] for p in doc["placements"]], ids[1:])
            self.assertTrue(all(Path(p["construct"]).is_absolute() for p in doc["placements"]))
            self.assertEqual(doc["presentation"]["world_detail"], "full")
            src = DB.source_folder(dest)
            pages = json.loads((src / "pages.json").read_text())
            pages["pages"][1]["placements"] = ids[1:] + ["nowhere"]
            pages["pages"][0]["placements"] = ids[1:]
            (src / "pages.json").write_text(json.dumps(pages))
            e["pages"][1]["placements"] = 9
            DB.write_entry(dest, e)
            text = "\n".join(self.check(db, gate=False)["worlds/a-yard"])
            for words in ("page gables draws nowhere, which world.json does not place",
                          "placement %s is on no page" % ids[0], "pages: whole-yard says 3 placements, pages.json has 2",
                          "pages: gables says 9 placements, pages.json has 3"):
                self.assertIn(words, text)
            shutil.copyfile(src / "pages.json", dest / "pages.json")   # a proprietary world's pages stay private
            self.assertIn("pages.json: a proprietary world's files are in the private folder",
                          "\n".join(self.check(db, gate=False)["worlds/a-yard"]))

    def test_a_world_published_as_pages_has_a_page_for_each_linked_from_the_others(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {DB.PRIVATE_ENV: str(Path(d, "vault", "private"))}):
            db, dest, e, ids = self.paged(d)
            sys.path.insert(0, str(ROOT / "scripts"))
            import database_site
            out = Path(d, "site")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(database_site.main(db, out, jobs=1), 0)
            world = out / "db" / "worlds" / "a-yard"
            page = (world / "index.html").read_text()
            self.assertIn('data-src="live/index.html"', page)   # the first page is the world's own
            self.assertIn('href="../../../db/worlds/a-yard/pages/gables/"', page)
            gables = (world / "pages" / "gables" / "index.html").read_text()
            self.assertIn('data-src="live/index.html"', gables)
            self.assertIn('href="../../../../../db/worlds/a-yard/"', gables)   # back to the world, and its first page
            self.assertIn('aria-current="page"', gables)
            self.assertIn("All rights reserved", gables)
            self.assertTrue((world / "pages" / "gables" / "gables.jpg").is_file())
            for live in (world / "live", world / "pages" / "gables" / "live"):   # each page in pieces, nearest first
                self.assertTrue((live / "index.html").is_file(), live)
                self.assertTrue(any((live / "pieces").glob("p*.bin")), live)
            # the overview page opens a construct whole on a double-click: the database's own page of it
            for here, there in (("garden-pipe", out / "db" / "garden-pipe"), ("gable", world / "members" / "gable")):
                hop = re.search(r'url=([^"]+)"', (world / "live/members" / here / "construct.html").read_text()).group(1)
                self.assertEqual(os.path.normpath(world / "live/members" / here / hop), str(there / "construct.html"))
            self.assertTrue((out / "db" / "garden-pipe" / "construct.html").is_file())
            self.assertTrue((world / "members" / "gable" / "construct.html").is_file())
            self.assertFalse((world / "pages" / "gables" / "live" / "members").exists())   # full detail: none

    def test_the_shipped_gallery_opens_on_dresden_then_the_parthenon(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import database_site
        page = database_site.index_page(database_site.records())   # owner, 7 Dec: Dresden at the top
        ids = [h.rstrip("/").split("/")[-1] for h in re.findall(r'<a class="card" href="(db/[^"]+)"', page)]
        self.assertEqual(ids[0], "dresden-neumarkt")
        self.assertLess(ids.index("parthenon-then-and-now"), ids.index("apollo-at-corinth-then-and-now"))
        built = [i for i in ids if i in ("parthenon-then-and-now", "apollo-at-corinth-then-and-now", "sainte-chapelle")]
        self.assertEqual(built, ["parthenon-then-and-now", "apollo-at-corinth-then-and-now", "sainte-chapelle"])

    def test_an_entry_page_holds_its_still_its_record_and_its_live_construct_on_request(self):
        with tempfile.TemporaryDirectory() as d:
            db, dest, e, _ = self.add(d)
            out, _ = self.site(db, d)
            page = (out / "db" / "garden-pipe" / "index.html").read_text()
            self.assertIn('data-src="construct.html"', page)   # loaded when asked for, not with the page
            self.assertNotIn("<iframe", page)
            self.assertIn('id="play"', page)
            self.assertIn("A. Builder", page)
            self.assertIn('href="scene.json" download', page)
            self.assertTrue((out / "db" / "garden-pipe" / "scene.json").is_file())
            self.assertTrue((out / "db" / "garden-pipe" / "hero.jpg").is_file())
            world = (out / "db" / "worlds" / "a-yard" / "index.html").read_text()
            self.assertIn('data-src="live/index.html"', world)   # a world's page, in pieces
            self.assertIn('href="../../../db/garden-pipe/"', world)   # the single it places, by name
            self.assertIn('href="../../../db/worlds/a-yard/members/gable/"', world)

    def test_a_proprietary_entry_is_shown_never_offered(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {DB.PRIVATE_ENV: str(Path(d, "private"))}):
            db = Path(d, "database")
            dest, e, todo = DB.add(project(d), db, group="Furniture", author="A. Builder", licence="proprietary",
                                   training=True)
            self.assertFalse(e["training"])   # never for training, whatever is asked
            self.assertFalse(any("LICENSE" in t for t in todo))
            self.assertIn("licence proprietary: database/LICENSE-PROPRIETARY is missing", self.check(db, gate=False)["garden-pipe"])
            shutil.copyfile(ROOT / "database" / "LICENSE-PROPRIETARY", db / "LICENSE-PROPRIETARY")
            self.assertEqual(self.check(db, gate=False), {})
            # its scene is in the private folder, not in the repository's database
            self.assertFalse((dest / "scene.json").exists())
            self.assertTrue((Path(d, "private", "garden-pipe", "scene.json")).is_file())
            self.assertEqual(self.check(db), {})   # the audit and the gate read the private copy
            shutil.copyfile(Path(d, "private", "garden-pipe", "scene.json"), dest / "scene.json")
            self.assertIn("scene.json: a proprietary entry's scene files are in the private folder",
                          "; ".join(self.check(db, gate=False)["garden-pipe"]))
            (dest / "scene.json").unlink()
            e["training"] = True
            DB.write_entry(dest, e)
            self.assertIn("licence proprietary: a proprietary entry is marked training: false",
                          self.check(db, gate=False)["garden-pipe"])
            e["training"] = False
            DB.write_entry(dest, e)
            self.assertFalse(DB.is_open(e) or DB.for_training(e))
            self.assertEqual(DB.training_set(Path(d, "train"), db), [])
            out, index = self.site(db, d)
            page = (out / "db" / "garden-pipe" / "index.html").read_text()
            self.assertIn("All rights reserved", page)
            self.assertIn('<meta name="robots" content="noai, noimageai">', page)
            self.assertNotIn("scene.json", page)
            self.assertFalse((out / "db" / "garden-pipe" / "scene.json").exists())
            self.assertNotIn("Live view not built here", page)   # the private copy is there: its live page is built
            self.assertIn('data-licence="proprietary"', index)
            # without the private folder the check and the build still pass, and the page says so
            with mock.patch.dict(os.environ, {DB.PRIVATE_ENV: str(Path(d, "elsewhere"))}):
                self.assertEqual(self.check(db), {})
                out2, _ = self.site(db, Path(d, "second"))
                page2 = (out2 / "db" / "garden-pipe" / "index.html").read_text()
                self.assertIn("Live view not built here", page2)

    def test_the_training_set_holds_only_cc_by_entries_marked_for_training(self):
        with tempfile.TemporaryDirectory() as d:
            db, _, _, _ = self.add(d)
            got = DB.training_set(Path(d, "train"), db)
            self.assertEqual(got, ["garden-pipe", "worlds/a-yard", "worlds/a-yard/members/gable"])
            credits = json.loads(Path(d, "train", "credits.json").read_text())
            self.assertTrue(all(c["licence"] == "CC BY 4.0" and c["author"] for c in credits))
            self.assertFalse(list(Path(d, "train").rglob("refs")))   # photographs keep their own licences


def git(cwd, *args, email="a@example.org"):
    return subprocess.run(["git", "-c", "user.name=A", "-c", "user.email=%s" % email, "-c", "commit.gpgsign=false",
                           *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class PullRequest(unittest.TestCase):
    def repo(self, d):
        git(d, "init", "-q", "-b", "main")
        Path(d, "README").write_text("x")
        git(d, "add", ".")
        git(d, "commit", "-q", "-m", "start")
        git(d, "checkout", "-q", "-b", "contribution")

    def test_changed_entries_are_the_ones_the_branch_touches(self):
        with tempfile.TemporaryDirectory() as d:
            self.repo(d)
            entry(d)
            git(d, "add", "database")
            git(d, "commit", "-q", "-s", "-m", "database: a garden pipe")
            self.assertEqual(DB.changed("main", Path(d, "database"), d), ["garden-pipe"])
            DB.add(yard(d), Path(d, "database"), "a-yard", "A. Builder")
            git(d, "add", "database")
            git(d, "commit", "-q", "-s", "-m", "database: a yard")
            self.assertEqual(DB.changed("main", Path(d, "database"), d), ["garden-pipe", "worlds/a-yard"])
            git(d, "rm", "-q", "-r", "database/garden-pipe", "database/worlds")
            git(d, "commit", "-q", "-s", "-m", "database: not after all")
            self.assertEqual(DB.changed("main", Path(d, "database"), d), [])

    def test_every_commit_is_signed_off_by_its_author(self):
        with tempfile.TemporaryDirectory() as d:
            self.repo(d)
            Path(d, "a").write_text("a")
            git(d, "add", "a")
            git(d, "commit", "-q", "-s", "-m", "signed")
            self.assertEqual(DB.unsigned("main", d), [])
            Path(d, "b").write_text("b")
            git(d, "add", "b")
            git(d, "commit", "-q", "-m", "unsigned")
            Path(d, "c").write_text("c")
            git(d, "add", "c")
            git(d, "commit", "-q", "-m", "someone else's\n\nSigned-off-by: B <b@example.org>")
            self.assertEqual([(s, why) for _, s, why in DB.unsigned("main", d)],
                             [("someone else's", "signed off by another email than the author's"),
                              ("unsigned", "no sign-off")])


class Seeded(unittest.TestCase):
    """database/ as shipped: every gallery construct is in it, featured, and every entry passes the quick checks (the
    audit and the gate run in the pull request's check: `python3 scripts/database.py check`)."""

    def test_every_gallery_construct_is_a_featured_entry(self):
        ex = ROOT / "examples"
        gallery = ["examples/" + e["slug"] for e in json.loads((ex / "examples.json").read_text())["examples"]]
        gallery += ["examples/films/" + f["slug"] for f in json.loads((ex / "films.json").read_text())["films"]]
        gallery += sorted("examples/" + p.name for p in ex.glob("netlogo-*"))
        gallery += ["examples/parthenon-then-and-now", "examples/apollo-at-corinth-then-and-now"]
        found = {}
        for f in DB.entries():
            e = json.loads((f / "entry.json").read_text())
            if e.get("featured") and e.get("gallery"):   # (a featured entry with no gallery folder: shown on the site)
                found[e["gallery"]] = e
                self.assertEqual((f / "scene.json").read_bytes(), (ROOT / e["gallery"] / "scene.json").read_bytes(), f.name)
        self.assertEqual(sorted(found), sorted(gallery))
        for g, e in found.items():
            if g.startswith("examples/netlogo-"):
                self.assertEqual((e["licence"], e["training"]), ("CC BY-NC-SA 3.0", False), g)
            elif e["licence"] == "proprietary":   # its gallery folder says so too, in its own LICENSE
                self.assertFalse(e["training"], g)
                self.assertIn("LICENSE-PROPRIETARY", (ROOT / g / "LICENSE").read_text(), g)
            else:
                self.assertEqual((e["licence"], e["training"]), ("CC BY 4.0", True), g)

    def test_the_worlds_are_worlds_made_as_worlds(self):
        found = {w.name: json.loads((w / "entry.json").read_text()) for w in DB.worlds()}
        self.assertEqual(sorted(found), ["canticle", "dresden-neumarkt", "lyra-studio", "rain-harbour",
                                         "stortorget-at-christmas", "the-complex"])
        for e in found.values():   # built for its world, but for the single entries Canticle names (its street pieces)
            named = sorted(m["id"] for m in e["members"] if not m["entry"].startswith("members/"))
            self.assertTrue(any(m["entry"].startswith("members/") for m in e["members"]), e["id"])
            if e["id"] != "canticle":
                self.assertEqual(named, [], e["id"])
            for m in named:
                self.assertTrue((DB.DB / m / "entry.json").is_file(), m)

    def test_one_entry_per_construct(self):
        self.assertEqual(DB.duplicates(), {})

    def test_every_entry_passes_the_quick_checks(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(DB.check([], gate=False, out=io.StringIO()), {})


if __name__ == "__main__":
    unittest.main()
