"""The evidence board (board.py, viewer/board.html): what it reads, what it draws, what it never opens, and the page
in a headless browser (skipped without one)."""

import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from . import board, png, render, scene as scene_mod, studio
from .__main__ import build_parser

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CAPTURE = bool(render.find_browser()) and os.environ.get("HOLOGRAM_SKIP_CAPTURE") != "1"
SECRET = 987.654321   # a held-out value: it must never reach a board


def box(pid, size, at, cert="verified", source="survey", stage=0, **kw):
    p = {"id": pid, "label": pid.replace("-", " "), "role": "structure", "shape": {"type": "box", "size": size},
         "at": at, "certainty": cert, "source": source, "stage": stage}
    p.update(kw)
    return p


def temple():
    """A historical construct: a platform (measured), columns (two standing, two lost by analogy), a roof (lost,
    a reconstruction) and a competing porch (two hypotheses)."""
    parts = [box("platform", [12, 0.5, 6], [0, 0.25, 0], basis=["platform-length"]),
             box("column-a", [1, 5, 1], [-5, 3, -2]), box("column-b", [1, 5, 1], [-5, 3, 2]),
             box("column-c", [1, 5, 1], [5, 3, -2], cert="analogy", analogy={"of": "column-a", "strength": "same_building"},
                 history={"state": "lost", "band_m": 0.05}),
             box("column-d", [1, 5, 1], [5, 3, 2], cert="analogy", analogy={"of": "column-a", "strength": "same_building"},
                 history={"state": "lost", "band_m": 0.05}),
             box("roof", [12, 1, 6], [0, 6, 0], cert="inferred", source="proposal", stage=1,
                 history={"state": "lost", "band_m": 0.3}),
             box("porch-open", [2, 4, 2], [0, 2.5, 0], cert="inferred", source="proposal", stage=1,
                 history={"state": "lost", "hypothesis": "open", "band_m": 0.4}),
             box("porch-closed", [2, 4, 3], [0, 2.5, 0], cert="inferred", source="proposal", stage=1,
                 history={"state": "lost", "hypothesis": "closed", "band_m": 0.4})]
    for p in parts:
        p.setdefault("history", {"state": "surviving"})
    return {"format": "construct-scene", "version": 2, "id": "test-temple", "title": "Test temple", "units": "m",
            "seed": 1, "subject": {"category": "architecture", "summary": "A small temple for the board's tests.",
                                   "accuracy": "approximate", "synthetic": False},
            "sources": [{"id": "survey", "kind": "report", "title": "Smith (2001), Survey of the test temple",
                         "rights": "reference_only", "ref": "https://example.org/survey", "date": "2001"},
                        {"id": "proposal", "kind": "reconstruction", "title": "Jones 2010: a proposed roof",
                         "rights": "reference_only", "date": "2010"}],
            "facts": [{"key": "platform-length", "value": 12.0, "unit": "m", "certainty": "verified", "source": "survey",
                       "label": "Platform length", "about": "platform"},
                      {"key": "platform-length-jones", "value": 12.4, "unit": "m", "certainty": "inferred",
                       "source": "proposal", "quantity": "platform-length", "grade": "analogy",
                       "note": "a proposed reconstruction", "label": "Platform length", "about": "platform"},
                      {"key": "column-count", "value": 4, "unit": "count", "certainty": "verified", "source": "survey"}],
            "parts": parts,
            "presentation": {"views": [{"id": "now-west", "label": "Today from the west", "yaw": -90, "pitch": 5,
                                        "distance": 1},
                                       {"id": "then", "label": "As built", "yaw": 30, "pitch": 12, "distance": 1}]},
            "history": {"periods": [{"id": "then", "label": "As built", "date": "c. 500 BC", "kind": "then"},
                                    {"id": "now", "label": "Today", "kind": "now"}],
                        "default": "then", "built": "c. 500 BC",
                        "hypotheses": [{"id": "open", "label": "Open porch", "sources": ["proposal"], "confidence": "moderate"},
                                       {"id": "closed", "label": "Closed porch", "sources": ["proposal"], "confidence": "low"}],
                        "default_hypothesis": "open"},
            "authoring": {"tier": "standard", "research": "done", "sources": ["survey", "proposal"],
                          "rounds": [{"round": 1, "result": "baseline", "summary": "first draft"},
                                     {"round": 2, "result": "kept", "summary": "columns fluted"}]}}


def project(tmp, photos=True, calibration=False):
    """A project folder: the scene, its dossier (photographs with credits, open questions, the held-out truth), the
    build input and the held-out file."""
    d = Path(tmp) / "temple"
    (d / "dossier" / "photos").mkdir(parents=True)
    (d / "build").mkdir()
    (d / "heldout").mkdir()
    s = temple()
    (d / "scene.json").write_text(json.dumps(s), encoding="utf-8")
    (d / "build" / "facts.json").write_text(json.dumps(s["facts"]), encoding="utf-8")
    (d / "build" / "sources.json").write_text(json.dumps(s["sources"]), encoding="utf-8")
    (d / "build" / "import-report.json").write_text(json.dumps({"held_out": 1, "truth_checks": 1}), encoding="utf-8")
    (d / "heldout" / "holdout.json").write_text(json.dumps({"facts": [{"key": "secret", "value": SECRET}]}))
    (d / "dossier" / "ground_truth.json").write_text(json.dumps({"checks": [{"key": "secret", "value": SECRET}]}))
    (d / "dossier" / "facts.json").write_text(json.dumps(s["facts"] + [{"key": "secret", "value": SECRET,
                                                                         "unit": "m", "source": "survey"}]))
    (d / "dossier" / "open_questions.md").write_text(
        "- [roof] How steep was the roof? Only Jones 2010 proposes a pitch (proposal).\n"
        "- The survey predates the restoration (survey).\n", encoding="utf-8")
    credits = []
    if photos:
        (d / "dossier" / "photos" / "west.png").write_bytes(png.encode_rows(8, 6, bytes([90, 120, 160] * 48)))
        credits = [{"file": "photos/west.png", "page": "https://commons.wikimedia.org/wiki/File:West.png",
                    "author": "A. Photographer", "licence": "CC BY-SA 4.0", "date": "2017-10-10",
                    "viewpoint": "from the west, eye level"},
                   {"file": "photos/old.jpg", "page": "https://example.org/old", "author": "B. Older",
                    "licence": "Public domain", "date": "1853", "viewpoint": "looking SE"}]
    (d / "dossier" / "photos" / "credits.json").write_text(json.dumps(credits), encoding="utf-8")
    if calibration:
        (d / "ground-truth").mkdir()
        (d / "ground-truth" / "calibration.json").write_text(json.dumps({
            "hypothesis": "open", "checked": 1, "inside": 1, "rate": 1.0, "unmapped": [],
            "checks": [{"key": "platform-width", "truth": 6.02, "unit": "m", "construct": 6.0, "difference": -0.02,
                        "band": 0.05, "inside": True, "blindness": "blind", "period": "then"}]}), encoding="utf-8")
    return d


def board_data(html):
    m = re.search(r"window\.BOARD = (\{.*?\});\n", html, re.S)
    return json.loads(m.group(1).replace("<\\/", "</"))


class Words(unittest.TestCase):
    def test_citations_are_short_and_mechanical(self):
        self.assertEqual(board.cite({"id": "a", "title": "Dimitra Andrikou (2019), The Temple"}), "Andrikou 2019")
        self.assertEqual(board.cite({"id": "w", "title": "Wikipedia: Volkswagen Type 2"}), "Wikipedia")
        self.assertEqual(board.cite({"id": "penrose1888", "title": "An Investigation"}), "Penrose 1888")
        self.assertEqual(board.cite({"id": "x", "author": "Francis Cranmer Penrose", "year": 1888, "title": "t"}),
                         "Penrose 1888")
        self.assertEqual(board.cite({"id": "x", "title": "t", "cite": "Powell 1905"}), "Powell 1905")

    def test_what_a_licence_lets_you_do(self):
        self.assertEqual(board.use_of("permitted", "CC BY-SA 4.0")["sa"], "yes")
        self.assertEqual(board.use_of("reference_only")["trace"], "no")
        self.assertEqual(board.use_of("public_domain")["commercial"], "yes")
        self.assertEqual(board.use_of("permitted", "ODbL 1.0")["sa"], "data")
        self.assertEqual(board.use_of(None, "")["trace"], "?")

    def test_a_fact_in_plain_words(self):
        r = board.fact_row({"key": "stylobate-width-stillwell-via-andrikou", "value": 21.58, "unit": "m",
                            "source": "andrikou", "quantity": "stylobate-width", "note": "reported by Andrikou"}, {})
        self.assertEqual(r["label"], "Stylobate width")
        self.assertIn("via", r["flags"])
        r = board.fact_row({"key": "x-andrikou", "value": 21.34, "unit": "m", "source": "andrikou", "grade": "analogy",
                            "note": "upper bound", "label": "Stylobate width"}, {})
        self.assertEqual((r["label"], r["how"]), ("Stylobate width", "reconstruction"))
        self.assertTrue({"rec", "ub"} <= set(r["flags"]))

    def test_where_a_photograph_was_taken(self):
        b = {"min": [-5, 0, -3], "max": [5, 6, 3]}
        w = board.stand("from the west, eye level", b)
        self.assertLess(w["pos"][0], -5)
        self.assertLess(w["pos"][1], 2)
        self.assertGreater(board.stand("looking SE", b)["pos"][0], -99)
        se = board.stand("looking SE", b)   # looking south-east: standing north-west
        self.assertTrue(se["pos"][0] < 0 and se["pos"][2] < 0)
        self.assertEqual(board.stand("Architectural floor plan (top)", b)["how"], "above")
        self.assertIsNone(board.stand("Annotated cross-section", b))
        self.assertIsNone(board.stand("", b))

    def test_keys_into_plain_words(self):
        self.assertEqual(board.plain_label("west-central-first-now", "disturbed axes"),
                         "Spacing, west central, first bay (today)")
        self.assertEqual(board.plain_label("front-interaxial-north-second-2007"),
                         "Spacing, front north, second bay (measured 2007)")
        self.assertEqual(board.plain_label("stylobate-width-andrikou-reconstruction", "", {"andrikou"}), "Stylobate width")
        self.assertEqual(board.plain_label("column-lower-diam"), "Column lower diameter")
        self.assertEqual(board.plain_label("cella-length-then"), "Cella length (as built)")

    def test_what_a_figure_is_about(self):
        self.assertEqual(board.group_of("stylobate-length"), "platform")
        self.assertEqual(board.group_of("krepis-steps"), "platform")
        self.assertEqual(board.group_of("column-shaft-height"), "columns")
        self.assertEqual(board.group_of("cella-wall-thickness"), "walls")
        self.assertEqual(board.group_of("architrave-height"), "entablature")
        self.assertEqual(board.group_of("roof-pitch"), "roof")
        self.assertEqual(board.group_of("construction-date", "date"), "dates")
        self.assertEqual(board.group_of("anything", None, "porch"), "porch")   # the research step's `about` wins
        self.assertIsNone(board.group_of("lower-ratio"))

    def test_a_lens_from_the_photographs_own_record(self):
        import struct
        exif_ifd = struct.pack("<H", 1) + struct.pack("<HHI", 0xA405, 3, 1) + struct.pack("<H", 28) + b"\0\0" + b"\0" * 4
        ifd0 = struct.pack("<H", 1) + struct.pack("<HHII", 0x8769, 4, 1, 8 + 18) + b"\0" * 4
        tiff = b"II*\0" + struct.pack("<I", 8) + ifd0 + exif_ifd
        app1 = b"Exif\0\0" + tiff
        jpeg = b"\xff\xd8\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + b"\xff\xd9"
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "x.jpg"
            f.write_bytes(jpeg)
            self.assertEqual(board.focal35(f), 28)
            f.write_bytes(b"\xff\xd8\xff\xd9")
            self.assertIsNone(board.focal35(f))

    def test_a_view_as_the_construct_page_fits_it(self):
        box = {"min": [-5, 0, -3], "max": [5, 6, 3]}
        cam = board._view_camera({"yaw": -90, "pitch": 0, "distance": 1}, box)
        self.assertEqual(cam["aim"], [0.0, 3.0, 0.0])
        self.assertLess(cam["pos"][0], -5)   # yaw -90: the eye on -x, as the construct page puts it
        self.assertAlmostEqual(cam["pos"][2], 0, 3)
        self.assertEqual(cam["ground"][1], 0)   # the marker on the ground, just outside the footprint
        self.assertLess(-cam["ground"][0], -cam["pos"][0])
        self.assertIsNone(board._view_camera({"yaw": 0, "pitch": 89, "distance": 1}, box)["ground"])

    def test_the_construct_pages_own_colours(self):
        pal = board.palette()
        js = (HERE / "viewer" / "hologram.js").read_text(encoding="utf-8")
        tpl = (HERE / "viewer" / "template.html").read_text(encoding="utf-8")
        for k in ("bright", "line", "violet", "dim", "sheet"):
            self.assertIn('"%s"' % pal[k], js)
        for k in ("ink", "mid", "accent", "bg"):
            self.assertIn(pal[k], tpl)
        page = (HERE / "viewer" / "board.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{6}\b", page), [])   # no colour of its own

    def test_the_period_a_photograph_shows(self):
        periods = [{"id": "then", "kind": "then", "date": "c. 540 BC"}, {"id": "now", "kind": "now"}]
        self.assertEqual(board._photo_period(1853, periods), "now")   # no photograph shows 540 BC
        self.assertEqual(board._photo_period(None, periods), "now")
        between = periods[:1] + [{"id": "war", "kind": "between", "date": "1940-1945"}] + periods[1:]
        self.assertEqual(board._photo_period(1943, between), "war")
        self.assertEqual(board._photo_period(2017, between), "war")   # the latest begun by its date
        self.assertEqual(board._photo_period(1900, between), "now")


class SolvedCamera(unittest.TestCase):
    """A photograph record's own camera, solved from points picked in it, stands exactly where it says."""

    def test_a_solved_camera_is_a_stand(self):
        cam = {"eye": [27.494, 2.037, 66.301], "aim": [7.215, 7.976, 31.229], "fov": 40.577,
               "note": "solved from 12 points picked in the photograph, average 0.27 % of its width"}
        st = board._solved_camera(cam, {"min": [-20, -3.5, -40]})
        self.assertEqual(st["pos"], [27.494, 2.037, 66.301])
        self.assertEqual(st["aim"], [7.215, 7.976, 31.229])
        self.assertEqual(st["fov"], 40.577)
        self.assertEqual(st["ground"], [27.494, -3.5, 66.301])
        self.assertTrue(st["solved"] and st["recorded"])
        self.assertIn("12 points", st["how"])

    def test_a_malformed_camera_is_no_stand(self):
        for cam in (None, "north-east", {"eye": [0, 0, 0]}, {"eye": [0, 0], "aim": [1, 1, 1], "fov": 40},
                    {"eye": [0, 0, 0], "aim": [0, 0, 0], "fov": 40}, {"eye": [0, 0, 0], "aim": [1, 0, 0], "fov": 0}):
            self.assertIsNone(board._solved_camera(cam, None))


class Collect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_a_historical_construct_with_its_dossier(self):
        d = project(self.tmp.name)
        data, blobs = board.collect(d)
        self.assertEqual(data["kind"], "construct")
        self.assertTrue(data["historical"])
        self.assertEqual([p["id"] for p in data["periods"]], ["then", "now"])
        self.assertEqual([h["id"] for h in data["hypotheses"]], ["open", "closed"])
        self.assertEqual([s["n"] for s in data["sources"]], [1, 2])
        self.assertEqual(data["sources"][0]["cite"], "Smith 2001")
        self.assertIn("survey", data["rests"]["platform"])
        self.assertEqual(set(data["measure"]), {"then", "now"})
        self.assertEqual([r["round"] for r in data["rounds"]], [1, 2])
        # one glTF export (gzipped) holds every period: its parts' extras say when each stands
        self.assertEqual(len(data["models"]), 1)
        self.assertIn(data["models"][0]["blob"], blobs)
        # the fact is drawn where the model has its span (the platform, along x)
        dim = next(x for x in data["dims"] if x["key"] == "platform-length")
        self.assertEqual((dim["axis"], dim["model"], dim["diff"]), ("x", 12.0, False))
        # the dossier: the photograph on disk is on the page, the other a link; questions in plain words
        ph = data["dossier"]["photos"]
        self.assertEqual(ph[0]["state"], "on the page")
        self.assertEqual(ph[1]["state"], "missing")
        self.assertEqual(ph[0]["period"], "now")
        # a camera only from the scene's own views: "from the west" names the view now-west; "looking SE" none
        self.assertEqual((ph[0]["stand"]["view"], ph[0]["stand"]["recorded"]), ("now-west", False))
        self.assertLess(ph[0]["stand"]["pos"][0], -6)
        self.assertIsNone(ph[1]["stand"])
        q = data["dossier"]["questions"]
        self.assertEqual((q[0]["about"], q[0]["question"]), ("roof", "How steep was the roof?"))
        self.assertIn("proposal", q[0]["sources"])
        self.assertIsNone(q[1]["question"])
        # the check is sealed: only the import report's count
        self.assertEqual(data["check"], {"state": "sealed", "held_out": 1, "truth_checks": 1, "no_holdout": None})

    def test_the_held_out_truth_never_reaches_the_board(self):
        d = project(self.tmp.name)
        res = board.write(d, Path(self.tmp.name) / "b.html")
        html = Path(res["page"]).read_text(encoding="utf-8")
        self.assertNotIn(str(SECRET), html)
        self.assertNotIn("secret", json.dumps(board_data(html)))
        # a dossier with no construct and a ground truth shows no figures until the import has split them
        bare = Path(self.tmp.name) / "bare"
        shutil.copytree(d / "dossier", bare / "dossier")
        data, _ = board.collect(bare)
        self.assertEqual((data["kind"], data["facts"]), ("dossier", []))
        self.assertTrue(any("import" in n for n in data["notes"]))

    def test_figures_by_part_and_the_dated_events(self):
        d = project(self.tmp.name)
        data, _ = board.collect(d)
        g = {x["id"]: x for x in data["part_groups"]}
        self.assertEqual((g["platform"]["letter"], g["platform"]["facts"], g["platform"]["disputed"]), ("A", 2, 1))
        self.assertIn("platform", g["platform"]["parts"])
        self.assertEqual(g["roof"]["unsettled"], 1)   # the open question about the roof
        self.assertEqual(g["columns"]["facts"], 1)
        years = [(e["year"], e["kind"]) for e in data["events"]]
        self.assertIn((-500.0, "built"), years)
        self.assertIn((2001.0, "source"), years)
        self.assertIn((2017.0, "photo"), years)

    def test_a_projects_one_construct_and_its_dossier_above_it(self):
        d = project(self.tmp.name)
        (d / "constructs" / "temple").mkdir(parents=True)
        (d / "scene.json").rename(d / "constructs" / "temple" / "scene.json")
        loc = board.locate(d)
        self.assertEqual((loc["kind"], loc["main"].name, loc["folder"]), ("construct", "scene.json", d.resolve()))
        self.assertEqual(loc["dossier"], d.resolve() / "dossier")
        self.assertEqual(board.locate(d / "constructs" / "temple" / "scene.json")["folder"], d.resolve())
        # every dossier source is listed; one the build input left out says so
        (d / "dossier" / "sources.json").write_text(json.dumps(temple()["sources"] + [
            {"id": "other", "kind": "report", "title": "Brown (1990), Another survey", "rights": "reference_only"}]))
        data, _ = board.collect(d)
        other = next(s for s in data["sources"] if s["id"] == "other")
        self.assertTrue(other["outside_build"])
        self.assertEqual(other["cite"], "Brown 1990")

    def test_a_recorded_match_and_the_timelines_stops(self):
        d = project(self.tmp.name)
        (d / "rounds").mkdir()
        (d / "rounds" / "state.json").write_text(json.dumps({"references": [
            "then=checkpoints/references/old.jpg"]}), encoding="utf-8")
        data, _ = board.collect(d)
        old = data["dossier"]["photos"][1]
        self.assertEqual((old["stand"]["view"], old["stand"]["recorded"]), ("then", True))
        st = data["stops"]
        # built c. 500 BC is the as-built stop itself, so it is not a stop again
        self.assertEqual([s["kind"] for s in st], ["period", "photo", "photo", "period"])
        self.assertEqual((st[0]["label"], st[0]["period"]), ("As built", "then"))
        self.assertEqual(st[-1]["label"], "Today")
        self.assertEqual((st[1]["year"], st[1]["photos"], st[1]["photo"], st[1]["period"]), (1853.0, [1], 1, "now"))

    def test_the_check_once_calibrate_reported(self):
        d = project(self.tmp.name, calibration=True)
        data, _ = board.collect(d)
        self.assertEqual(data["check"]["state"], "reported")
        self.assertEqual(data["check"]["rows"][0]["truth"], 6.02)
        self.assertEqual(data["check"]["file"], "ground-truth/calibration.json")
        self.assertEqual(data["check"]["others"], [])
        # one calibration per hypothesis: each is shown
        cal = d / "ground-truth" / "calibration.json"
        cal.rename(d / "ground-truth" / "calibration-open.json")
        (d / "ground-truth" / "calibration-closed.json").write_text(cal.parent.joinpath("calibration-open.json")
                                                                   .read_text().replace('"open"', '"closed"'))
        data, _ = board.collect(d)
        self.assertEqual([data["check"]["hypothesis"]] + [o["hypothesis"] for o in data["check"]["others"]],
                         ["closed", "open"])

    def test_a_page_that_fetches_nothing(self):
        d = project(self.tmp.name)
        res = board.write(d)
        self.assertEqual(Path(res["page"]).resolve(), (d / "board.html").resolve())
        html = Path(res["page"]).read_text(encoding="utf-8")
        self.assertTrue(html.startswith("<!doctype html>"))
        self.assertNotRegex(html, r"<script[^>]+src=|<link[^>]+href=|import\s*\(|importmap")
        self.assertIn("var THREE_BUNDLE=", html)
        self.assertIn("<title>Test temple, evidence board</title>", html)
        self.assertEqual(res["photos_on_page"], 1)
        self.assertEqual((res["check"], res["periods"]), ("sealed", ["then", "now"]))

    def test_pictures_off_the_page_and_off_the_disk(self):
        d = project(self.tmp.name)
        data, blobs = board.collect(d, images=False)
        self.assertFalse(any(k.startswith("img-") for k in blobs))
        self.assertIn("--no-images", data["dossier"]["photos"][0]["state"])
        res = board.remove_images(d)
        self.assertEqual((res["removed"], res["files"]), (1, ["west.png"]))
        self.assertTrue((d / "dossier" / "photos" / "credits.json").is_file())   # every link and credit stays
        data, _ = board.collect(d)
        ph = data["dossier"]["photos"][0]
        self.assertEqual((ph["state"], ph["img"], ph["author"]), ("missing", None, "A. Photographer"))
        self.assertEqual(ph["page"], "https://commons.wikimedia.org/wiki/File:West.png")

    def test_an_ordinary_construct_and_a_world(self):
        s = temple()
        del s["history"]
        for p in s["parts"]:
            p.pop("history", None)
        s["parts"] = [p for p in s["parts"] if not p["id"].startswith("porch")]
        w = Path(self.tmp.name) / "w"
        (w / "constructs" / "temple").mkdir(parents=True)
        (w / "constructs" / "temple" / "scene.json").write_text(json.dumps(s), encoding="utf-8")
        data, blobs = board.collect(w / "constructs" / "temple" / "scene.json")
        self.assertFalse(data["historical"])
        self.assertEqual(data["periods"], [])
        self.assertNotIn("dossier", data)
        self.assertEqual(data["check"], {"state": "none"})
        world = {"format": "construct-world", "version": 1, "id": "w", "title": "Two temples",
                 "placements": [{"id": "a", "construct": "constructs/temple/scene.json", "at": [0, 0, 0]},
                                {"id": "b", "construct": "constructs/temple/scene.json", "at": [20, 0, 0]}]}
        (w / "world.json").write_text(json.dumps(world), encoding="utf-8")
        data, blobs = board.collect(w)
        self.assertEqual(data["kind"], "world")
        self.assertEqual(len(data["groups"]), 1)   # one construct placed twice: one tag
        self.assertEqual(data["groups"][0]["placements"], ["a", "b"])
        self.assertEqual(data["groups"][0]["rests_on"], "records")
        self.assertEqual([m["period"] for m in data["models"]], [None])

    def test_a_world_with_periods_has_a_drawing_for_each(self):
        w = Path(self.tmp.name) / "w"
        (w / "constructs" / "temple").mkdir(parents=True)
        (w / "constructs" / "temple" / "scene.json").write_text(json.dumps(temple()), encoding="utf-8")
        world = {"format": "construct-world", "version": 1, "id": "w", "title": "A temple then and now",
                 "history": {"periods": [{"id": "then", "label": "As built", "date": "c. 500 BC", "kind": "then"},
                                         {"id": "now", "label": "Today", "kind": "now"}], "default": "then"},
                 "placements": [{"id": "t", "construct": "constructs/temple/scene.json", "at": [0, 0, 0]}]}
        (w / "world.json").write_text(json.dumps(world), encoding="utf-8")
        data, blobs = board.collect(w / "world.json")
        self.assertTrue(data["historical"])
        self.assertEqual([m["period"] for m in data["models"]], ["then", "now"])
        self.assertLess(data["models"][1]["bytes"], data["models"][0]["bytes"])   # the lost parts are gone NOW

    def test_the_research_steps_plain_words_are_part_of_a_scene(self):
        s = temple()
        self.assertEqual(scene_mod.validate(s), [])
        s["facts"][0]["label"] = "x" * 121
        self.assertTrue(any("label" in e for e in scene_mod.validate(s)))
        s = temple()
        s["sources"][0]["cite"] = "Smith 2001"
        self.assertEqual(scene_mod.validate(s), [])


class EveryShippedExample(unittest.TestCase):
    """Older constructs and worlds (1.2 and 1.3 era) make a board with what they have: sources and facts from the
    scene, no timeline without periods, no photograph or marker without a dossier, never an invented figure."""

    def test_every_example_and_world_makes_a_board(self):
        ex = ROOT / "examples"
        targets = [d / "scene.json" for d in sorted(ex.iterdir()) if (d / "scene.json").is_file()]
        targets += [d / "world.json" for d in sorted((ex / "worlds").iterdir()) if (d / "world.json").is_file()]
        self.assertGreater(len(targets), 40)
        for target in targets:
            with self.subTest(example=target.parent.name):
                data, blobs = board.collect(target, images=False, shrink=False)
                self.assertIn(data["kind"], ("construct", "world"))
                self.assertTrue(data["models"] and all(m["blob"] in blobs for m in data["models"]))
                if not data["periods"]:
                    self.assertEqual(data["stops"], [])
                photos = (data.get("dossier") or {}).get("photos") or []
                self.assertEqual(photos, [] if not (target.parent / "dossier").is_dir() else photos)
                scene = json.loads(target.read_text(encoding="utf-8"))
                if data["kind"] == "construct":   # every fact on the board is the scene's own
                    self.assertEqual({f["key"] for f in data["facts"]}, {f["key"] for f in scene.get("facts") or []})
                    self.assertEqual([s["id"] for s in data["sources"]], [s["id"] for s in scene.get("sources") or []])


class Command(unittest.TestCase):
    def test_construct_board(self):
        self.assertIn("board", studio.COMMANDS)
        with tempfile.TemporaryDirectory() as tmp:
            d = project(tmp)
            out = io.StringIO()
            args = build_parser().parse_args(["board", str(d), "--out", str(Path(tmp) / "x" / "b.html"),
                                                     "--json", "--no-shrink"])
            self.assertEqual(board.main(args, out), 0)
            res = json.loads(out.getvalue())
            self.assertTrue(Path(res["page"]).is_file())
            self.assertEqual(res["kind"], "construct")
            out = io.StringIO()
            args = build_parser().parse_args(["board", str(Path(tmp) / "nothing")])
            self.assertEqual(board.main(args, out), 2)

    def test_every_surface_names_it(self):
        from . import mcp_server
        self.assertIn("construct board", mcp_server.INSTRUCTIONS)
        self.assertIn("construct board", (HERE / "skill" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("board=true", (ROOT / "hosts" / "hermes" / "construct" / "skills" / "construct" / "SKILL.md")
                      .read_text(encoding="utf-8"))
        self.assertIn("`board <project folder>", (ROOT / "scripts" / "hermes_submission" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("construct board", (ROOT / "docs" / "HISTORICAL.md").read_text(encoding="utf-8"))
        self.assertTrue((ROOT / "docs" / "BOARD.md").is_file())
        from . import package
        self.assertIn("board.py", package.RUNTIME_MODULES)
        self.assertTrue({"board.html", "three-bundle.min.js"} <= set(package.VIEWER_FILES))

    def test_one_bundle_and_its_shipped_copies_are_the_same(self):
        """three.js is in the repository once (the core viewer folder); every shipped copy is those bytes: the Hermes
        plugin's runtime, its Desktop half (plugin.js) and the skill's runtime. The hologram viewer never loads it."""
        one = HERE / "viewer" / "three-bundle.min.js"
        text = one.read_text(encoding="utf-8")
        self.assertIn("three.js r180", text[:200])
        self.assertIn("MIT License", text[:2000])
        self.assertEqual([p for p in ROOT.rglob("three-bundle.min.js") if ".git" not in p.parts
                          and "_vendor" not in p.parts and "scripts" not in p.parts], [one])
        for copy in (ROOT / "hermes" / "construct" / "_vendor" / "construct_hologram" / "viewer" / "three-bundle.min.js",
                     ROOT / "skills" / "construct" / "scripts" / "construct_hologram" / "viewer" / "three-bundle.min.js"):
            self.assertEqual(copy.read_bytes(), one.read_bytes(), copy)
        self.assertIn(text.rstrip("\n"), (ROOT / "hermes" / "construct" / "desktop" / "plugin.js").read_text(encoding="utf-8"))
        for page in ("hologram.js", "template.html", "history.js", "reading.js"):
            self.assertNotIn("THREE", (HERE / "viewer" / page).read_text(encoding="utf-8"), page)


class AnnotationLayout(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node.js for the page's annotation layout")
    def test_labels_yield_to_the_silhouette_each_other_and_the_frame(self):
        """Run the actual annotation pass without WebGL: coincident dimension labels, named balloons,
        an exhausted sheet and a cropped model. No collision may fall through to drawing anyway."""
        src = (HERE / "viewer" / "board.html").read_text(encoding="utf-8")
        code = src[src.index("const ann ="):src.index("$('#ann').addEventListener")]
        harness = r'''const assert = require('node:assert/strict');
class Vector3 {
  constructor(x = 0, y = 0, z = 0) { Object.assign(this, { x, y, z }); }
  copy(p) { Object.assign(this, p); return this; }
  clone() { return new Vector3(this.x, this.y, this.z); }
  add(p) { this.x += p.x; this.y += p.y; this.z += p.z; return this; }
  project() { return this; }
  normalize() { const n = Math.hypot(this.x, this.y, this.z) || 1; this.x /= n; this.y /= n; this.z /= n; return this; }
  multiplyScalar(n) { this.x *= n; this.y *= n; this.z *= n; return this; }
}
const T = { Vector3 }, camera = {}, canvas = { clientWidth: 1000, clientHeight: 700,
  getBoundingClientRect: () => ({ width: 1000, height: 700, left: 0, top: 0 }) };
const svg = {}, $ = id => id === '#ann' ? svg : { offsetParent: null, getBoundingClientRect: () => ({}) };
const document = { createElement: () => ({ getContext: () => ({ measureText: t => ({ width: t.length * 7.5 }) }) }) };
const PAL = { bright: '', mid: '', ink: '', bg: '', line: '' }, esc = s => s;
'''
        checks = r'''
ann.box = { isEmpty: () => false, min: new Vector3(-.4, -.3, 0), max: new Vector3(.4, .3, 0) };
ann.centre = new Vector3();
ann.dims = [0, 1].map(i => ({ id: 'd' + i, priority: i, visible: () => true,
  a: new Vector3(-.64, -.2, 0), b: new Vector3(.64, -.2, 0), off: new Vector3(), m: 1, text: '59.05 m, Penrose 1888' }));
ann.balloons = Array.from({ length: 40 }, (_, i) => ({ id: 'b' + i, label: 'A', name: 'Platform', showName: true, at: new Vector3(.3, .1, 0) }));
drawAnn();
assert.equal((svg.innerHTML.match(/data-dim=/g) || []).length, 2);
assert.equal(new Set([...svg.innerHTML.matchAll(/data-dim="[^"]+" transform="([^"]+)"/g)].map(m => m[1])).size, 2); // coincident labels get different lanes
const balloons = [...svg.innerHTML.matchAll(/data-b="[^"]+"><circle cx="([^"]+)" cy="([^"]+)"/g)];
assert.ok(balloons.length > 0 && balloons.length < 40); // crowded balloons are omitted
for (const m of balloons) assert.ok(+m[1] < 286 || +m[1] > 714 || +m[2] < 231 || +m[2] > 469); // outside model
assert.ok(svg.innerHTML.includes('clip-path="url(#drawing-clip)"'));
assert.ok(svg.innerHTML.includes('rect x="13" y="13" width="974" height="674"'));
ann.box.min = new Vector3(-10, -10, 0); ann.box.max = new Vector3(10, 10, 0); // zoomed/cropped
ann.balloons[0].at = new Vector3(0, -.95, 0);
drawAnn(); assert.equal((svg.innerHTML.match(/data-b=|data-dim=/g) || []).length, 0);
ann.box.min.z = -2; ann.box.max.z = 2; // the bounds cross the camera plane
drawAnn(); assert.equal(svg.innerHTML, '');
const hull = annotationHull([{x: 300, y: 250}, {x: 700, y: 250}, {x: 700, y: 450}, {x: 300, y: 450}]);
const layout = annotationLayout(1000, 700, hull), centre = { x: 500, y: 350 };
const a = { x: 180, y: 420 }, b = { x: 820, y: 420 };
for (const tw of [180, 190, 210, 200]) assert.ok(dimensionLabel(a, b, tw, layout, centre));
assert.equal(layout.placed.length, 4);
for (let i = 0; i < layout.placed.length; i++) {
  const q = layout.placed[i]; assert.ok(layout.inside(q) && layout.outside(q));
  for (const p of layout.placed.slice(i + 1)) assert.ok(q[2] < p[0] - 4 || q[0] > p[2] + 4 || q[3] < p[1] - 4 || q[1] > p[3] + 4);
}
assert.equal(dimensionLabel(a, { x: 200, y: 420 }, 180, layout, centre), null); // foreshortened
assert.equal(dimensionLabel(a, { x: 300, y: 420 }, 180, layout, centre), null); // text cannot fit
assert.ok(dimensionLabel({ x: 750, y: 200 }, { x: 750, y: 500 }, 180, layout, centre)); // steep
assert.ok(dimensionLabel({ x: 800, y: 180 }, { x: 200, y: 100 }, 180, annotationLayout(1000, 700, hull), centre)); // reversed, rotated
const full = annotationLayout(1000, 700, hull); full.placed.push([0, 0, 1000, 700]);
assert.equal(dimensionLabel(a, b, 180, full, centre), null);
assert.equal(full.free([720, 200, 999, 225]), false); // whole name must fit inside frame

// Every parallel lane intersects the silhouette. The chosen dimension stays on its own line.
ann.box.min = new Vector3(-.98, -55 / 350, 0);
ann.box.max = new Vector3(.98, .5, 0);
const length = ann.dims[0];
length.a.y = length.b.y = -80 / 350;
const height = { ...length, id: 'height', priority: 9, text: '1.349 m documented, model 1.40',
  a: new Vector3(.1, -20 / 350, 0), b: new Vector3(.1, -84 / 350, 0) };
ann.dims = [length, height];
const balloon = { ...ann.balloons[0], at: new Vector3(.07, -30 / 350, 0) };
ann.balloons = [];
drawAnn();
assert.doesNotMatch(svg.innerHTML, /data-dim="height"/);
assert.match(svg.innerHTML, /data-dim="d0" transform="translate\([^,]+,430\)/);
height.on = height.selected = true;
drawAnn();
assert.match(svg.innerHTML, /data-dim="height"><text x="558" y="406" text-anchor="start"/);
assert.match(svg.innerHTML, /x1="550" y1="370" x2="550" y2="434" stroke="" stroke-width="1"/);
assert.ok(svg.innerHTML.indexOf('data-dim="height"') < svg.innerHTML.indexOf('data-dim="d0"'));
const chosen = [555, 391, 561 + 7.5 * height.text.length, 413];
assert.ok(layout.inside(chosen));
const other = svg.innerHTML.match(/data-dim="d0" transform="translate\(([^,]+),([^)]+)\)/);
assert.ok(other);
const hw = 7.5 * length.text.length / 2 + 3;
const separates = q => q[2] < chosen[0] - 4 || q[0] > chosen[2] + 4 || q[3] < chosen[1] - 4 || q[1] > chosen[3] + 4;
assert.ok(separates([+other[1] - hw, +other[2] - 20, +other[1] + hw, +other[2]]));
ann.dims = [height]; ann.balloons = [balloon];
const balloonBox = () => {
  const m = svg.innerHTML.match(/data-b="[^"]+"><circle cx="([^"]+)" cy="([^"]+)" r="11"[^]*?text-anchor="(start|end)" font-size="12.5"/);
  if (!m) return null;
  const x = +m[1], y = +m[2], extra = 7.5 * balloon.name.length + 10;
  return [x - 14 - (m[3] === 'end' ? extra : 0), y - 14, x + 14 + (m[3] === 'start' ? extra : 0), y + 14];
};
height.on = height.selected = false; drawAnn(); assert.ok(balloonBox() && !separates(balloonBox()));
height.on = height.selected = true; drawAnn(); assert.ok(!balloonBox() || separates(balloonBox()));
height.b.y = height.a.y - 20 / 350;
drawAnn(); assert.doesNotMatch(svg.innerHTML, /data-dim="height"/); // the original 28 px minimum
height.b = new Vector3(.28, height.a.y, 0);
drawAnn(); assert.match(svg.innerHTML, /data-dim="height"/); // 40 px is enough even with longer text
const narrow = annotationLayout(120, 200, []);
const fitted = dimensionLabel({ x: 80, y: 50 }, { x: 80, y: 100 }, 210, narrow, { x: 60, y: 100 }, true);
assert.equal(fitted.dx, 0);
assert.ok(fitted.scale < 1 && narrow.inside(fitted.box));
ann.box.min.z = -2; ann.box.max.z = 2;
drawAnn(); assert.match(svg.innerHTML, /data-dim="height"/); // the selected part still projects

'''
        r = subprocess.run(["node", "-e", harness + code + checks], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_dimensions_carry_the_preferred_reading_order(self):
        with tempfile.TemporaryDirectory() as d:
            data, _ = board.collect(project(d), images=False)
        dims = data["dims"]
        self.assertTrue(dims)
        self.assertEqual(sorted(d["priority"] for d in dims), list(range(len(dims))))


class PageSource(unittest.TestCase):
    """What the page's own source promises, checked without a browser: the drawing's own area, the stops' cue, a
    date figure's year, the hypothesis switch and a photograph marker's name (the owner's review in Hermes)."""

    def test_the_board_promises(self):
        src = (HERE / "viewer" / "board.html").read_text(encoding="utf-8")
        self.assertIn('<main id="sheet">', src)                         # the Hermes loader checks for it
        self.assertIn('<div id="view">', src)
        self.assertIn('<div id="band">', src)
        self.assertNotIn('#tb { position: absolute', src)                # never over the drawing again
        self.assertIn("e.textContent = a + ' earlier'", src)
        self.assertIn("`${Math.round(-f.value)} BC`", src)
        self.assertIn("function switchHyp(id)", src)
        self.assertIn("depthTest: !top", src)
        self.assertIn("label: `Photograph ${k + 1}", src)
        self.assertIn("click to stand where it was taken and see it", src)
        self.assertNotIn('content: " ◁"', src)                          # no glyph that does nothing
        self.assertIn("flex-wrap: wrap; gap: 0 2px", src)                # the tab row wraps, never clipped

    def test_the_board_draws_the_same_at_every_angle(self):
        """Owner: rotating the Parthenon, the roof shimmered at some angles. The renderer no longer leaves the roof's
        overlapping lines and surfaces to orders and depths that change with the view."""
        src = (HERE / "viewer" / "board.html").read_text(encoding="utf-8")
        self.assertIn("const order = (gone ? 9 : top ? 10 : 0) + (p.rank || 0) * 1e-6;", src)   # a fixed order per part
        self.assertIn("rank: parts.size", src)
        self.assertIn("function depthRange()", src)                                             # the range follows the camera
        self.assertIn("near = Math.max(d * 0.01, 0.001), far = d + R * 10", src)
        self.assertIn("const FILL = surface(opaqueOf(PAL.fill, .86)), FILL_ON = surface(opaqueOf(PAL.fillon, .9));", src)
        self.assertIn("gl_Position = projectionMatrix * vec4(mvPosition.xyz * ' + BEHIND.toFixed(3) + ', 1.0);", src)  # the same tolerance at every angle
        self.assertNotIn("transparent: true, opacity: .86", src)                                # no translucent surfaces
        self.assertIn("if (under) m.depthFunc = T.GreaterDepth;", src)       # a line behind a surface: faint, by depth alone
        self.assertIn("const SEEN_THROUGH = .14, BEHIND = 1.006;", src)

    def test_every_external_href_checks_its_url_scheme(self):
        src = (HERE / "viewer" / "board.html").read_text(encoding="utf-8")
        self.assertIn("const safeUrl = u => (typeof u === 'string' && /^https?:\\/\\//i.test(u.trim())) ? u.trim() : '';", src)
        hrefs = re.findall(r'href="([^"]+)"', src)
        self.assertTrue(hrefs)
        for h in hrefs:
            if h == "#":
                continue
            self.assertIn("safeUrl(", h, "board.html external href does not use safeUrl(): %r" % h)


@unittest.skipUnless(CAPTURE, "needs a Chromium-family browser")
class TurningTheParthenon(unittest.TestCase):
    """Owner: turning the Parthenon on its board, the roof shimmered at some angles, then stopped. Its tiles, ribs and
    slope overlap, and three.js draws translucent things in the order of their distance, an order that changes as the
    drawing turns: whether a tile's line showed through the tile over it flipped. The board must come out the same
    drawn in the reverse order (the old one changed some 130 000 pixels of 1.6 million, the new one none)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.page = Path(board.write(ROOT / "examples" / "parthenon-then-and-now", Path(cls.tmp.name) / "board.html")["page"])
        cls.b = render.Browser(1000, 700, 1.0)
        cls.b.call("Page.navigate", url=cls.page.as_uri())
        t0 = time.time()
        while time.time() - t0 < 90 and not cls.b.evaluate("!!(window.BOARD_STATE && BOARD_STATE.ready)"):
            time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.b.close()
        cls.tmp.cleanup()

    def drawn(self, flip):
        return self.b.evaluate("BOARD_SORT(%s), new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() =>"
                               " r(document.querySelector('#gl').toDataURL()))))" % ("true" if flip else "false"))

    def test_the_drawing_does_not_depend_on_the_order_things_are_drawn_in(self):
        d = self.b.evaluate("BOARD_ORBIT(4.4, 0.22)")
        for yaw, elev, k in ((4.40, 0.22, 0.45), (4.38, 0.16, 0.3), (4.29, 0.10, 0.4), (3.49, 0.35, 0.55)):
            with self.subTest(yaw=yaw, elevation=elev):
                self.b.evaluate("BOARD_ORBIT(%f, %f, %f)" % (yaw, elev, d * k))
                first, flipped, again = self.drawn(False), self.drawn(True), self.drawn(False)
                self.assertEqual(first, again)     # the same view twice: the same drawing
                self.assertEqual(first, flipped)   # and the same drawn in the reverse order
        self.drawn(False)

    def test_the_depth_range_follows_the_camera(self):
        d = self.b.evaluate("BOARD_ORBIT(0.8, 0.3)")
        self.drawn(False)
        near, far = json.loads(self.b.evaluate("JSON.stringify(BOARD_DEBUG().range)"))
        self.assertAlmostEqual(near, d * 0.01, delta=d * 0.0002)
        self.assertGreater(far, d)            # all of it in view; the precision is the near plane's (it was 0.05 m)


@unittest.skipUnless(CAPTURE, "needs a Chromium-family browser")
class Page(unittest.TestCase):
    """The board in a headless browser, as the mockup's shoot.py drove it: it loads, switches period, lights a
    source and stands where a photograph was taken; its stills are not blank."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = project(cls.tmp.name)
        cls.page = Path(board.write(cls.d, shrink=False)["page"])
        cls.b = render.Browser(1280, 800, 1.0)

    def setUp(self):   # each test opens the board afresh
        # the last test's page is marked: Page.navigate returns before the new page replaces it, and on a slow runner
        # the old page (ready, its photos tab open) answered the first questions of the next test
        self.b.evaluate("window.__lastTest = 1")
        self.b.call("Page.navigate", url=self.page.as_uri())
        t0 = time.time()
        while time.time() - t0 < 60:
            if self.b.evaluate("(!window.__lastTest && document.body && (document.body.dataset.ready || document.body.dataset.error)) || ''"):
                break
            time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.b.close()
        cls.tmp.cleanup()

    def state(self):
        return self.b.evaluate("JSON.stringify(window.BOARD_STATE)")

    def test_it_loads_on_the_default_period(self):
        st = json.loads(self.state())
        self.assertIsNone(st["error"])
        self.assertTrue(st["ready"])
        self.assertEqual((st["period"], st["hyp"], st["tab"]), ("then", "open", "facts"))
        tabs = self.b.evaluate("[...document.querySelectorAll('#tabs button')].map(b => b.dataset.id).join(' ')")
        self.assertEqual(tabs, "facts photos sources questions check parts revisions")
        time.sleep(1.2)   # the camera flies to its first view
        balloons = self.b.evaluate("document.querySelectorAll('#ann [data-b]').length")
        self.assertEqual(balloons, 3)   # the groups, lettered: Platform, Columns, Roof
        self.assertEqual(self.b.evaluate("[...document.querySelectorAll('#ann [data-b] text')].map(t => t.textContent).filter(s => s.length === 1).join('')"), "ABC")
        self.assertIn("Platform", self.b.evaluate("document.querySelector('#body').textContent"))
        self.assertIn("2 figures, 1 disputed", self.b.evaluate("document.querySelector('#body').textContent"))
        self.b.evaluate("document.querySelector('#body [data-grp=\"platform\"]').click(); 1")
        self.assertIn("Platform length", self.b.evaluate("document.querySelector('#body').textContent"))
        # every balloon's leader ends on the drawing, inside the sheet
        ends = json.loads(self.b.evaluate("JSON.stringify([...document.querySelectorAll('#ann line')].filter(l => l.nextElementSibling && l.nextElementSibling.tagName === 'circle').map(l => [+l.getAttribute('x1'), +l.getAttribute('y1')]))"))
        w, h = self.b.evaluate("document.querySelector('#gl').clientWidth"), self.b.evaluate("document.querySelector('#gl').clientHeight")
        self.assertTrue(ends and all(14 <= x <= w - 14 and 14 <= y <= h - 14 for x, y in ends), ends)

    def test_the_timeline_is_discrete_stops(self):
        self.assertIsNone(self.b.evaluate("document.querySelector('#tl')"))   # no continuous slider
        stops = json.loads(self.b.evaluate("JSON.stringify([...document.querySelectorAll('#stops .stop')].map(b => b.className))"))
        self.assertEqual(len(stops), 4)
        self.assertIn("on", stops[0])
        self.b.evaluate("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true})); 1")
        time.sleep(1.4)
        self.assertIn("on", self.b.evaluate("document.querySelectorAll('#stops .stop')[1].className"))
        self.assertEqual(self.b.evaluate("document.body.dataset.period"), "now")   # the 1853 photograph shows NOW
        self.assertIn("1853", self.b.evaluate("document.querySelector('#stopnote').textContent"))
        self.b.evaluate("document.querySelectorAll('#stops .stop')[3].click(); 1")
        time.sleep(0.3)
        self.assertEqual(self.b.evaluate("document.body.dataset.period"), "now")
        self.b.evaluate("document.querySelectorAll('#stops .stop')[0].click(); 1")
        self.assertEqual(self.b.evaluate("document.body.dataset.period"), "then")

    def test_photo_markers_follow_the_photos_tab_and_a_toggle(self):
        self.assertEqual(self.b.evaluate("BOARD_STATE.markers"), 1)   # only the photograph with a camera
        time.sleep(1.2)
        # on the Facts tab (the default, test_it_loads_on_the_default_period), said explicitly: twice on a CI runner
        # (py3.10 and 3.x macOS) one marker showed here, never reproduced locally (GPU, software WebGL, CPU slowed 25x);
        # the board's state goes in the message if it shows again
        self.b.evaluate("BOARD_API.tab('facts'); 1")
        time.sleep(0.2)
        self.assertEqual(self.b.evaluate("document.querySelectorAll('#ann [data-cam]').length"), 0,
                         self.b.evaluate("JSON.stringify({tab: BOARD_STATE.tab, standing: BOARD_STATE.standing, "
                                         "stop: BOARD_STATE.stop, body: document.body.className})"))
        self.b.evaluate("BOARD_API.tab('photos'); 1")
        time.sleep(0.2)
        self.assertEqual(self.b.evaluate("document.querySelectorAll('#ann [data-cam]').length"), 1)
        self.b.evaluate("document.querySelector('#marks').click(); 1")
        time.sleep(0.2)
        self.assertEqual(self.b.evaluate("document.querySelectorAll('#ann [data-cam]').length"), 0)

    def test_a_switch_of_hypothesis_shows_what_changes(self):
        """Owner (Corinth): switching hypotheses showed no difference, the competing parts being inside. The switch
        lights what it brings (over the walls), keeps what it takes away in the conflict colour, and says so."""
        self.b.evaluate("document.querySelector('#tb [data-h=\"closed\"]').click()")
        diff = json.loads(self.b.evaluate("JSON.stringify(BOARD_STATE.hypDiff)"))
        self.assertEqual((diff["added"], diff["removed"]), (["porch-closed"], ["porch-open"]))
        note = self.b.evaluate("document.querySelector('#hypnote').innerText")
        self.assertIn("Closed porch", note)
        self.assertIn("instead of Open porch: 1 part lit, 1 part taken away", note)
        self.assertEqual(self.b.evaluate("BOARD_STATE.lit"), 1)
        # the note sits in the band below the drawing, never on it; its detail opens on request
        self.assertTrue(self.b.evaluate("document.querySelector('#band').contains(document.querySelector('#hypnote'))"))
        self.b.evaluate("document.querySelector('#hypnote [data-more]').click()")
        self.assertIn("No longer shown", self.b.evaluate("document.querySelector('#hypnote').innerText"))
        self.b.evaluate("document.querySelector('#hypnote [data-x]').click()")
        self.assertEqual(self.b.evaluate("getComputedStyle(document.querySelector('#hypnote')).display"), "none")

    def test_the_drawing_has_its_own_area_and_the_band_is_below_it(self):
        """Owner: the title block covered the temple. It sits in a band below the drawing now; the drawing's area
        ends where the band begins, and fewer details keeps the band one row high."""
        view = json.loads(self.b.evaluate("JSON.stringify(document.querySelector('#view').getBoundingClientRect())"))
        band = json.loads(self.b.evaluate("JSON.stringify(document.querySelector('#band').getBoundingClientRect())"))
        self.assertLessEqual(view["bottom"], band["top"] + 0.5)
        canvas = json.loads(self.b.evaluate("JSON.stringify(document.querySelector('#gl').getBoundingClientRect())"))
        self.assertLessEqual(canvas["bottom"], band["top"] + 0.5)

    def test_a_dated_figure_and_the_stops_off_screen_are_said(self):
        self.assertIsInstance(json.loads(self.b.evaluate("JSON.stringify(BOARD_STATE.offscreen)")), list)
        # the off-screen counts have columns of their own beside the stops: never drawn over one
        box = json.loads(self.b.evaluate("JSON.stringify(document.querySelector('#stops').getBoundingClientRect())"))
        later = json.loads(self.b.evaluate("JSON.stringify(document.querySelector('#later').getBoundingClientRect())"))
        self.assertTrue(later["width"] == 0 or later["left"] >= box["right"] - 0.5)

    def test_the_period_buttons_switch_the_drawing(self):
        self.b.evaluate("document.querySelector('#tb [data-p=\"now\"]').click(); 1")
        time.sleep(0.2)
        self.assertEqual(self.b.evaluate("document.body.dataset.period"), "now")
        # NOW: the lost roof is hidden, and only the photograph of NOW stands on the drawing
        self.assertIn("Today", self.b.evaluate("document.querySelector('#tb').textContent"))
        self.b.evaluate("document.querySelector('#tb [data-p=\"then\"]').click(); 1")
        time.sleep(0.2)
        self.assertEqual(self.b.evaluate("document.body.dataset.period"), "then")

    def test_a_source_lights_what_rests_on_it_and_a_photograph_is_stood_in(self):
        self.b.evaluate("BOARD_API.tab('sources'); document.querySelector('#body [data-s=\"proposal\"]').click(); 1")
        time.sleep(0.2)
        self.assertEqual(self.b.evaluate("BOARD_STATE.lit"), 3)   # the roof and the open porch (and its hypothesis)
        self.b.evaluate("BOARD_API.photo(0); 1")
        time.sleep(1.4)
        self.assertTrue(self.b.evaluate("document.body.classList.contains('standing')"))
        self.assertEqual(self.b.evaluate("document.body.dataset.period"), "now")
        self.assertIn("A. Photographer", self.b.evaluate("document.querySelector('#body').textContent"))
        still = Path(self.tmp.name) / "photo.png"
        self.b.shot(still)
        self.assertGreater(still.stat().st_size, 20000)
        self.b.evaluate("document.querySelector('#leave').click(); 1")
        self.assertFalse(self.b.evaluate("document.body.classList.contains('standing')"))


if __name__ == "__main__":
    unittest.main()
