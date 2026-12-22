"""Worlds: constructs placed together, each kept whole (world.py), and what reads a world: the page, the viewer,
the exports and the Blender and Godot sides."""

import json
import math
import os
import struct
import subprocess
import tempfile
import re
import unittest
import unittest.mock
from pathlib import Path

from construct_hologram import audit as audit_mod, export, render, scene, studio, world

HERE = Path(__file__).resolve().parent
V2 = HERE / "examples" / "v2"


def place(*rows, **top):
    doc = {"format": "construct-world", "version": 1, "id": "test-world", "title": "Test world", "placements": []}
    for r in rows:
        doc["placements"].append(dict(r))
    doc.update(top)
    return doc


def lit(name):
    return str(V2 / name)


class Format(unittest.TestCase):
    """The world document is checked as strictly as a scene."""

    def test_a_valid_world(self):
        self.assertEqual(world.validate(place({"id": "a", "construct": lit("cd.json")})), [])

    def test_a_view_may_say_whether_it_cuts_away(self):
        ok = place({"id": "a", "construct": lit("cd.json")},
                   presentation={"views": [{"id": "v", "target": "a", "cutaway": False}]})
        self.assertEqual(world.validate(ok), [])
        ok["presentation"]["views"][0]["cutaway"] = "no"
        self.assertTrue(any("cutaway" in e for e in world.validate(ok)))
        s = json.loads((V2 / "cd.json").read_text())
        s["presentation"]["views"] = [{"id": "v", "yaw": 0, "pitch": 10, "cutaway": False}]
        self.assertEqual(scene.validate(s), [])
        self.assertFalse(scene.compile_scene(s)["presentation"]["views"][0]["cutaway"])
        s["presentation"]["views"][0]["cutaway"] = 0
        self.assertTrue(any("cutaway" in e for e in scene.validate(s)))

    def test_problems_are_named(self):
        bad = place({"id": "a", "construct": lit("cd.json"), "colour": "red"},
                    {"id": "a", "construct": lit("book.json")},
                    {"id": "B", "construct": ""},
                    {"id": "c", "construct": lit("book.json"), "on": "zz"},
                    {"id": "d", "construct": lit("book.json"), "scale": 0},
                    {"id": "e", "construct": lit("book.json"), "at": [2e6, 0, 0]},
                    {"id": "f", "construct": lit("book.json"), "sky": {"diameter_m": 10, "distance_m": 5}})
        errs = "\n".join(world.validate(bad))
        for want in ("placements[0].colour", "placed twice", "placements[2].id", "placements[2].construct",
                     "placements[3].on", "placements[4].scale", "placements[5].at", "placements[6].sky.distance_m"):
            self.assertIn(want, errs)

    def test_a_placement_cannot_stand_on_a_later_one(self):
        errs = world.validate(place({"id": "a", "construct": lit("cd.json"), "on": "b"},
                                    {"id": "b", "construct": lit("book.json")}))
        self.assertTrue(any("placements[0].on" in e for e in errs))

    def test_a_world_that_places_itself_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "w.json")
            p.write_text(json.dumps(place({"id": "me", "construct": "w.json"})))
            with self.assertRaises(world.WorldError) as cm:
                world.compile_world(world.load(p), d)
            self.assertIn("places itself", str(cm.exception))


class Compile(unittest.TestCase):
    """A world compiles to a construct's geometry, every placed construct whole under its placement's id."""

    @classmethod
    def setUpClass(cls):
        cls.cd = scene.compile_scene(json.loads(Path(lit("cd.json")).read_text()))
        cls.reel = scene.compile_scene(json.loads(Path(lit("open-reel.json")).read_text()))

    def test_parts_sources_facts_and_joints_keep_their_construct(self):
        g = world.compile_world(place({"id": "one", "construct": lit("cd.json")},
                                      {"id": "two", "construct": lit("cd.json"), "at": [1, 0, 0]}))
        ids = [p["id"] for p in g["parts"]]
        self.assertEqual(len(ids), 2 * len(self.cd["parts"]))
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(i.startswith(("one/", "two/")) for i in ids))
        self.assertEqual({s["id"].split("/")[0] for s in g["provenance"]["sources"]}, {"one", "two"})
        self.assertEqual({f["key"].split("/")[0] for f in g["provenance"]["facts"]}, {"one", "two"})
        self.assertEqual(len(g["articulations"]), 2 * len(self.cd["articulations"]))
        self.assertEqual(len(g["joints"]), 2 * len(self.cd["joints"]))
        # each placement's basis still names its own facts and sources
        keys = {f["key"] for f in g["provenance"]["facts"]} | {s["id"] for s in g["provenance"]["sources"]}
        for p in g["parts"]:
            for b in p["basis"]:
                self.assertTrue(b.split(".")[0] in keys or b in keys or "/" in b, b)
        self.assertEqual([r["id"] for r in g["world"]["placements"]], ["one", "two"])

    def test_styles_point_at_the_right_part_motion_and_joint(self):
        g = world.compile_world(place({"id": "a", "construct": lit("open-reel.json")},
                                      {"id": "b", "construct": lit("cd.json"), "at": [2, 0, 0]}))
        n = len(self.reel["parts"])
        for st in g["styles"]:
            if st[6] >= n:   # a style of the second placement
                self.assertTrue(g["parts"][int(st[6])]["id"].startswith("b/"))
                if len(st) > 9 and st[9] >= 0:
                    self.assertGreaterEqual(st[9], len(self.reel["joints"]))
        self.assertEqual(len(g["motions"]), len(self.reel["motions"]))

    def test_placement_moves_and_turns_the_geometry(self):
        g = world.compile_world(place({"id": "a", "construct": lit("cd.json"), "at": [10, 2, -3], "yaw": 90}))
        b0, b1 = self.cd["bounds"], g["bounds"]
        # a quarter turn about up: width becomes depth
        w0 = [b0["max"][k] - b0["min"][k] for k in range(3)]
        w1 = [b1["max"][k] - b1["min"][k] for k in range(3)]
        self.assertAlmostEqual(w1[0], w0[2], places=3)
        self.assertAlmostEqual(w1[2], w0[0], places=3)
        self.assertAlmostEqual(w1[1], w0[1], places=3)
        self.assertAlmostEqual(b1["center"][0], 10 + b0["center"][2], places=2)
        # lines and fills moved with it
        xs = g["lines"][0::9]
        self.assertTrue(all(b1["min"][0] - 1e-3 <= x <= b1["max"][0] + 1e-3 for x in xs))

    def test_on_stands_it_on_the_hosts_top(self):
        g = world.compile_world(place({"id": "base", "construct": lit("book.json")},
                                      {"id": "disc", "construct": lit("cd.json"), "on": "base/" + self._top_part()}))
        base = [p for p in g["parts"] if p["placement"] == "base"]
        disc = [p for p in g["parts"] if p["placement"] == "disc"]
        part = next(p for p in base if p["id"] == "base/" + self._top_part())
        top = max(b["max"][1] for b in part["instances"])
        low = min(b["min"][1] for p in disc for b in p["instances"])
        self.assertAlmostEqual(low, top, places=3)

    def _top_part(self):
        g = scene.compile_scene(json.loads(Path(lit("book.json")).read_text()))
        return max(g["parts"], key=lambda p: max(b["max"][1] for b in p["instances"]))["id"]

    def test_more_joints_than_a_construct_may_have(self):
        rows = [{"id": "cd-%d" % i, "construct": lit("cd.json"), "at": [i * 0.3, 0, 0]} for i in range(8)]
        g = world.compile_world(place(*rows))
        self.assertGreater(len(g["joints"]), scene.MAX_JOINTS)
        self.assertGreater(len(g["articulations"]), scene.MAX_ARTICULATIONS)
        self.assertEqual(max(j for p in g["parts"] for j in [p["joint"]]), len(g["joints"]) - 1)

    def test_sky_is_drawn_at_its_real_angular_size_and_never_framed(self):
        g = world.compile_world(place({"id": "here", "construct": lit("book.json")},
                                      {"id": "moon", "construct": lit("cd.json"),
                                       "sky": {"diameter_m": 3.4748e6, "distance_m": 3.844e8, "elevation": 30}}))
        rec = g["world"]["placements"][1]
        self.assertAlmostEqual(rec["angular_deg"], math.degrees(2 * math.atan(3.4748e6 / (2 * 3.844e8))), places=3)
        sky = [p for p in g["parts"] if p.get("sky")]
        self.assertTrue(sky and all(p["placement"] == "moon" for p in sky))
        here = [p for p in g["parts"] if p["placement"] == "here"]
        hi = max(b["max"][1] for p in here for b in p["instances"])
        self.assertLessEqual(g["bounds"]["max"][1], hi + 1e-6)   # the frame is the world, not the sky
        self.assertIn("sky_far", g["bounds"])
        # its angular size, measured from the middle of the world
        c = g["bounds"]["center"]
        lo = [min(b["min"][k] for p in sky for b in p["instances"]) for k in range(3)]
        top = [max(b["max"][k] for p in sky for b in p["instances"]) for k in range(3)]
        mid = [(lo[k] + top[k]) / 2 for k in range(3)]
        dist = math.dist(mid, c)
        self.assertLess(abs(math.degrees(2 * math.atan(max(top[k] - lo[k] for k in range(3)) / 2 / dist))
                            - rec["angular_deg"]) / rec["angular_deg"], 0.6)

    def test_sky_of_sizes_it_by_one_part(self):
        """diameter_m is the disc's (a planet's globe), so the whole is larger by what surrounds it (rings, moons)."""
        sky = {"diameter_m": 3.4748e6, "distance_m": 3.844e8, "elevation": 30}
        whole = world.compile_world(place({"id": "here", "construct": lit("book.json")},
                                          {"id": "moon", "construct": lit("cd.json"), "sky": dict(sky)}))
        by_disc = world.compile_world(place({"id": "here", "construct": lit("book.json")},
                                            {"id": "moon", "construct": lit("cd.json"), "sky": dict(sky, of="disc")}))
        size = lambda g, pid: max(max(b["max"][k] for b in p["instances"]) - min(b["min"][k] for b in p["instances"])
                                  for p in g["parts"] if p["id"] == pid for k in range(3))
        self.assertAlmostEqual(size(by_disc, "moon/disc") / size(whole, "moon/disc"),
                               size(whole, "moon/tray") / size(whole, "moon/disc"), delta=0.35)
        self.assertGreater(size(by_disc, "moon/disc"), size(whole, "moon/disc"))
        with self.assertRaises(world.WorldError):
            world.compile_world(place({"id": "here", "construct": lit("book.json")},
                                      {"id": "moon", "construct": lit("cd.json"), "sky": dict(sky, of="nothing")}))

    def test_views_are_checked_and_shown(self):
        good = place({"id": "a", "construct": lit("book.json")}, {"id": "b", "construct": lit("cd.json"), "at": [1, 0, 0]},
                     presentation={"views": [{"id": "desk", "label": "Desk", "target": "a", "yaw": 20, "distance": 0.8}]})
        self.assertEqual(world.validate(good), [])
        views = world.compile_world(good)["presentation"]["views"]
        self.assertEqual([v["id"] for v in views], ["desk", "a", "b"])   # the world's own, then each placement's
        for bad in ({"id": "x", "target": "nowhere"}, {"id": "Bad Id"}, {"id": "x", "pitch": 120}, {"id": "x", "zoom": 2}):
            doc = place({"id": "a", "construct": lit("book.json")}, presentation={"views": [bad]})
            self.assertTrue(world.validate(doc), bad)

    def test_worlds_inside_worlds(self):
        with tempfile.TemporaryDirectory() as d:
            inner = place({"id": "disc", "construct": lit("cd.json")}, id="inner", title="Inner")
            Path(d, "inner.world.json").write_text(json.dumps(inner))
            outer = place({"id": "a", "construct": "inner.world.json"},
                          {"id": "b", "construct": "inner.world.json", "at": [5, 0, 0]})
            g = world.compile_world(outer, d)
            self.assertTrue(all(p["id"].startswith(("a/disc/", "b/disc/")) for p in g["parts"]))
            self.assertEqual(g["world"]["placements"][0]["kind"], "world")

    def test_budgets_are_a_worlds_own(self):
        self.assertGreater(world.WORLD_MAX_SOLID_TRIS, scene.MAX_SOLID_TRIS)
        self.assertGreater(world.WORLD_EXTENT, scene.MAX_EXTENT)
        self.assertFalse(hasattr(world, "WORLD_MAX_LINES"))   # a page draws what is on screen: no cap throws detail away

    def test_a_world_over_the_budget_is_refused_unless_asked_whole(self):
        # the owner, 8 Dec: pieces by default, but a person may still have a big world whole (build/export --whole)
        doc = place({"id": "a", "construct": lit("cd.json")}, {"id": "b", "construct": lit("cd.json"), "at": [5, 0, 0]})
        with unittest.mock.patch.object(world, "WORLD_MAX_SOLID_TRIS", 1):
            with self.assertRaises(world.WorldError) as e:
                world.compile_world(doc, solid=True)
            self.assertIn("--whole", str(e.exception))
            self.assertIn("--world-detail overview", str(e.exception))
            try:
                world.WHOLE[0] = True
                g = world.compile_world(doc, solid=True)
            finally:
                world.WHOLE[0] = False
            self.assertEqual(len(g["world"]["placements"]), 2)
        self.assertEqual(world.compile_world(doc, solid=True)["world"]["placements"][1]["id"], "b")   # in budget: as before


class Audit(unittest.TestCase):
    def test_overlap_unsupported_and_scale_are_said(self):
        doc = place({"id": "a", "construct": lit("book.json")},
                    {"id": "b", "construct": lit("book.json")},
                    {"id": "c", "construct": lit("cd.json"), "at": [3, 2, 0]},
                    {"id": "d", "construct": lit("cd.json"), "at": [-3, 0, 0], "scale": 2})
        rep = world.audit(doc, world.compile_world(doc))
        codes = {(w["code"], w["part"]) for w in rep["warnings"]}
        self.assertIn(("overlap", "a"), codes)
        self.assertIn(("unsupported", "c"), codes)
        self.assertIn(("scaled", "d"), codes)

    def test_a_building_seated_on_its_ground_does_not_overlap_it(self):
        """Dresden: buildings seated by `construct footprints --ground` name their terrain in ground.on, not on; the
        overlap check takes that terrain as what they stand on (as the floating check does), so no false overlap."""
        seated = place({"id": "terrain", "construct": lit("book.json")},
                       {"id": "house", "construct": lit("book.json"), "ground": {"on": "terrain", "height_m": 0.0}})
        codes = {(w["code"], w["part"]) for w in world.audit(seated, world.compile_world(seated))["warnings"]}
        self.assertNotIn(("overlap", "terrain"), codes)
        self.assertNotIn(("overlap", "house"), codes)
        loose = place({"id": "terrain", "construct": lit("book.json")}, {"id": "house", "construct": lit("book.json")})
        self.assertIn("overlap", {w["code"] for w in world.audit(loose, world.compile_world(loose))["warnings"]})

    def test_a_thing_must_clear_the_parts_of_what_it_stands_in(self):
        """On a whole placement it shares that placement's space by design, but not its parts' (a car and a column)."""
        top = Compile._top_part(self)
        clear = place({"id": "a", "construct": lit("book.json")}, {"id": "c", "construct": lit("cd.json"), "on": "a/" + top})
        self.assertFalse([w for w in world.audit(clear, world.compile_world(clear))["warnings"] if w["code"] == "collides"])
        inside = place({"id": "a", "construct": lit("book.json")}, {"id": "c", "construct": lit("book.json"), "on": "a"})
        hits = [w for w in world.audit(inside, world.compile_world(inside))["warnings"] if w["code"] == "collides"]
        self.assertEqual([w["part"] for w in hits], ["c"])

    def test_a_turned_lane_part_is_tried_as_it_is_turned(self):
        """A house on a lane turned 16.8 degrees (Golden Lane) clears the lane's long kerb by 0.3 m: the kerb's square
        world box reaches over the house, its turned box does not, so no collides. On the kerb, it still collides."""
        def one_box(pid, size, at):
            d = json.loads((V2 / "book.json").read_text(encoding="utf-8"))
            d["parts"] = [{"id": pid, "role": "structure", "certainty": "inferred", "stage": 0, "basis": ["book.size"],
                           "shape": {"type": "box", "size": size}, "at": at}]
            d["articulations"], d["labels"], d["annotations"], d["anchors"] = [], [], [], {}
            d["presentation"]["views"] = [v for v in d["presentation"].get("views", []) if not v.get("target")]
            d.pop("animation", None)
            return d
        yaw = 16.8
        a = math.radians(yaw)
        with tempfile.TemporaryDirectory() as d:
            lane, house = Path(d, "lane.json"), Path(d, "house.json")
            lane.write_text(json.dumps(one_box("kerb", [10, 0.2, 0.3], [0, 0.1, 0])))
            house.write_text(json.dumps(one_box("wall", [1, 2, 1], [0, 1, 0])))

            def collides(off):   # the house 3 m along the kerb and `off` metres beside it, in the lane's own frame
                at = [3 * math.cos(a) + off * math.sin(a), 0, -3 * math.sin(a) + off * math.cos(a)]
                doc = place({"id": "lane", "construct": str(lane), "yaw": yaw},
                            {"id": "house", "construct": str(house), "on": "lane", "at": at, "yaw": yaw})
                g = world.compile_world(doc)
                kerb = next(b for p in g["parts"] if p["id"] == "lane/kerb" for b in p["instances"])
                wall = next(b for p in g["parts"] if p["id"] == "house/wall" for b in p["instances"])
                square = all(min(kerb["max"][k], wall["max"][k]) - max(kerb["min"][k], wall["min"][k]) > 0.01 for k in range(3))
                return square, [w["part"] for w in world.audit(doc, g)["warnings"] if w["code"] == "collides"]

            self.assertEqual(collides(0.8), (True, []))          # the square boxes cross; the parts are 0.3 m apart
            self.assertEqual(collides(0.0), (True, ["house"]))   # standing on the kerb: a real meeting, still said

    def test_what_opens_needs_room(self):
        """A CD's lid opens up and back: a book standing where it opens is in its way, though nothing touches shut."""
        cd = world.compile_world(place({"id": "cd", "construct": lit("cd.json")}))
        lid = next(b for p in cd["parts"] if p["id"] == "cd/lid" for b in p["instances"])
        shut, opened = (lid["min"], lid["max"]), (lid["open_min"], lid["open_max"])
        # the book just past the shut case, where the open lid reaches
        k = max(range(3), key=lambda i: (opened[1][i] - shut[1][i]) + (shut[0][i] - opened[0][i]) if i != 1 else -1)
        gap = opened[1][k] - shut[1][k] >= shut[0][k] - opened[0][k]
        at = [0, 0, 0]
        at[k] = (shut[1][k] + 0.08) if gap else (shut[0][k] - 0.08)
        doc = place({"id": "cd", "construct": lit("cd.json")}, {"id": "book", "construct": lit("book.json"), "at": at})
        codes = [(w["code"], w["part"]) for w in world.audit(doc, world.compile_world(doc))["warnings"]]
        self.assertIn(("blocks", "book"), codes)
        self.assertNotIn("collides", [c for c, _ in codes])

    def test_check_reads_a_world(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(place({"id": "a", "construct": lit("book.json")},
                                          {"id": "c", "construct": lit("book.json"), "on": "a"})))
            rep = world.check(str(w))
            self.assertTrue(rep["ok"] and rep["world"])
            self.assertEqual([d["code"] for d in rep["diagnostics"]], ["collides"])
            self.assertEqual(rep["stats"]["placements"], 2)
            w.write_text(json.dumps(place({"id": "a", "construct": "no-such-construct.json"})))
            self.assertFalse(world.check(str(w))["ok"])

    def test_the_grid_says_what_every_pair_says(self):
        """Placements' parts are tried against those near them on a grid; the warnings are those of trying every pair."""
        top = Compile._top_part(self)
        rows = [{"id": "a", "construct": lit("book.json")}, {"id": "b", "construct": lit("book.json")},
                {"id": "c", "construct": lit("cd.json"), "on": "a/" + top}, {"id": "d", "construct": lit("book.json"), "on": "a"},
                {"id": "e", "construct": lit("cd.json"), "at": [3, 2, 0]}]
        rows += [{"id": "cd-%d" % i, "construct": lit("cd.json"), "at": [0.06 * i, 0, 0.3 + 0.01 * i]} for i in range(12)]
        cd = world.compile_world(place({"id": "cd", "construct": lit("cd.json")}))
        lid = next(b for p in cd["parts"] if p["id"] == "cd/lid" for b in p["instances"])
        rows += [{"id": "f", "construct": lit("cd.json"), "at": [-3, 0, 0]},   # a CD standing where another's lid opens
                 {"id": "g", "construct": lit("book.json"), "at": [-3 + (lid["open_min"][0] + lid["open_max"][0]) / 2, 0,
                                                                    (lid["open_min"][2] + lid["open_max"][2]) / 2 + 0.03]}]
        doc = place(*rows)
        g = world.compile_world(doc)
        fast = world.audit(doc, g)
        with unittest.mock.patch.object(audit_mod, "_BRUTE", True):
            slow = world.audit(doc, g)
        self.assertEqual(json.dumps(fast), json.dumps(slow))
        self.assertEqual({"overlap", "collides", "blocks", "unsupported"} - {w["code"] for w in fast["warnings"]}, set())

    def test_floating_and_on_are_not_unsupported(self):
        doc = place({"id": "a", "construct": lit("book.json")},
                    {"id": "c", "construct": lit("cd.json"), "at": [3, 2, 0], "floating": True})
        rep = world.audit(doc, world.compile_world(doc))
        self.assertFalse([w for w in rep["warnings"] if w["code"] == "unsupported"])


class Arrange(unittest.TestCase):
    """Moved and turned by hand on the page: the world written back so that it compiles to what the page showed."""

    def centre(self, g, pid):
        bs = [b for p in g["parts"] if p.get("placement") == pid for b in p["instances"]]
        return [(min(b["min"][k] for b in bs) + max(b["max"][k] for b in bs)) / 2 for k in range(3)]

    def test_moves_turns_and_carries_what_stands_on_it(self):
        doc = place({"id": "deck", "construct": lit("book.json")},
                    {"id": "cd", "construct": lit("cd.json"), "on": "deck", "at": [0.02, 0, 0.01]},
                    {"id": "far", "construct": lit("cd.json"), "at": [2, 0, 0]})
        g = world.compile_world(doc, ".")
        c = self.centre(g, "deck")
        new, moved = world.arrange(doc, g, [{"id": "deck", "move": [0.5, 0.1, -0.25], "turn": 90, "pivot": [c[0], c[2]]}])
        self.assertEqual(moved, ["deck", "cd"])          # what stands on it goes with it; the rest stays
        g2 = world.compile_world(new, ".")
        a = math.radians(90)
        for pid in ("deck", "cd"):
            o, n = self.centre(g, pid), self.centre(g2, pid)
            x, z = o[0] - c[0], o[2] - c[2]
            want = [math.cos(a) * x + math.sin(a) * z + c[0] + 0.5, o[1] + 0.1, -math.sin(a) * x + math.cos(a) * z + c[2] - 0.25]
            for k in range(3):
                self.assertAlmostEqual(n[k], want[k], places=2)
        self.assertEqual(self.centre(g, "far"), self.centre(g2, "far"))
        self.assertEqual([p.get("yaw") for p in new["placements"]][:2], [90.0, 90.0])
        self.assertNotIn("yaw", doc["placements"][0])   # the document given is never changed

    def test_set_down_by_hand_it_lands_on_what_is_under_it(self):
        doc = place({"id": "deck", "construct": lit("cd.json"), "rotate": [-90, 0, 0]}, {"id": "cd", "construct": lit("book.json"), "on": "deck"})
        g = world.compile_world(doc, ".")
        deck_top = max(b["max"][1] for p in g["parts"] if p.get("placement") == "deck" for b in p["instances"])
        new, landed = world.settle(doc, g, {"cd"})
        self.assertEqual(landed, ["cd"])
        self.assertTrue(new["placements"][1]["on"].startswith("deck/"))
        g2 = world.compile_world(new, ".")
        bottom = min(b["min"][1] for p in g2["parts"] if p.get("placement") == "cd" for b in p["instances"])
        self.assertLess(abs(bottom - deck_top), 0.01)
        self.assertEqual(world.settle(new, g2, {"cd"})[1], [])   # already there: nothing changes
        high = place({"id": "deck", "construct": lit("cd.json"), "rotate": [-90, 0, 0]}, {"id": "cd", "construct": lit("book.json"), "on": "deck"})
        self.assertEqual(world.settle(high, g, {"cd"}, step=0.0)[1], [])   # out of reach: it stays

    def test_a_big_thing_is_not_set_on_a_small_top(self):
        samba = str(Path(__file__).resolve().parent.parent / "examples" / "volkswagen-t1-samba" / "scene.json")
        doc = place({"id": "ground", "construct": lit("cd.json")},
                    {"id": "cd", "construct": lit("cd.json"), "rotate": [-90, 0, 0], "at": [0, 0, 0.12]},   # under the van's middle
                    {"id": "van", "construct": samba})
        g = world.compile_world(doc, ".")
        self.assertEqual(world.settle(doc, g, {"van"})[1], [])   # a jewel case under its middle does not carry a van

    def test_a_dropped_construct_finds_a_clear_spot_on_the_floor(self):
        shed = str(Path(__file__).resolve().parent.parent / "examples" / "garden-shed" / "scene.json")
        doc = place({"id": "shed", "construct": shed}, {"id": "a", "construct": lit("cd.json")})
        doc = world.drop_spot(doc, world.compile_world(doc, "."), "a")
        doc["placements"].append({"id": "b", "construct": lit("cd.json")})
        doc = world.drop_spot(doc, world.compile_world(doc, "."), "b")
        g = world.compile_world(doc, ".")
        boxes = {pid: world._wbox(g, pid) for pid in ("a", "b")}
        self.assertEqual(doc["placements"][1]["on"].split("/")[0], doc["placements"][2]["on"].split("/")[0])
        self.assertFalse(world._meets(boxes["a"], boxes["b"], 0.0))   # the second is not put inside the first

    def test_what_it_cannot_do_is_refused(self):
        doc = place({"id": "a", "construct": lit("cd.json")},
                    {"id": "moon", "construct": lit("cd.json"), "sky": {"diameter_m": 3.4e6, "distance_m": 3.8e8}})
        g = world.compile_world(doc, ".")
        for bad in ([], [{"id": "nope", "move": [0, 0, 0], "turn": 0, "pivot": [0, 0]}],
                    [{"id": "moon", "move": [1, 0, 0], "turn": 0, "pivot": [0, 0]}],
                    [{"id": "a", "move": [float("nan"), 0, 0], "turn": 0, "pivot": [0, 0]}],
                    [{"id": "a", "move": [1, 0, 0], "turn": 0}], [{"id": "a", "move": [1, 0, 0], "turn": 0, "pivot": [0, 0], "x": 1}]):
            with self.assertRaises(world.WorldError):
                world.arrange(doc, g, bad)


class Build(unittest.TestCase):
    """`construct build` and `construct export` take a world as they take a scene."""

    def test_build_and_export(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(place({"id": "deck", "construct": lit("cd.json")},
                                          {"id": "reel", "construct": lit("open-reel.json"), "at": [0.6, 0, 0]})))
            g, rep, text = studio.build(str(w), Path(d, "out"))
            html = Path(d, "out", "construct.html").read_text()
            self.assertIn("construct-world", html)
            self.assertIn("world:", text)
            self.assertTrue(rep["ok"])
            geo = json.loads(Path(d, "out", "geometry.json").read_text())
            self.assertEqual(len(geo["world"]["placements"]), 2)
            s = world.export(w, Path(d, "w.glb"), pieces="glued")
            self.assertEqual(s["placements"], 2)
            data = Path(d, "w.glb").read_bytes()
            n = struct.unpack("<I", data[12:16])[0]
            doc = json.loads(data[20:20 + n])
            names = [x.get("name", "") for x in doc["nodes"]]
            self.assertIn("deck", names)
            self.assertIn("reel", names)
            root = next(x for x in doc["nodes"] if x.get("extras", {}).get("construct", {}).get("scene_sha256"))
            self.assertEqual([p["id"] for p in root["extras"]["construct"]["world"]["placements"]], ["deck", "reel"])
            static = [x for x in doc["nodes"] if x.get("extensions", {}).get("OMI_physics_body", {}).get("motion", {})
                      .get("type") == "static"]
            self.assertEqual(len(static), 1)   # a world's fixed body is a map's: it stays put
            self.assertTrue(any(a["name"].startswith("open:deck/") for a in doc.get("animations", [])))

    def test_material_maps_are_merged_under_each_placement(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d, "c")
            c.mkdir()
            Path(c, "scene.json").write_text(Path(lit("cd.json")).read_text())
            Path(c, "scene.materials.json").write_text(json.dumps({"materials": [{"parts": "*", "color": "#ff0000"}]}))
            m = world.materials(place({"id": "x", "construct": "c/scene.json"}), d)
            self.assertEqual(m["materials"][0]["parts"], ["x/*"])

    def test_the_solid_view_paints_each_construct_from_its_own_map(self):
        with tempfile.TemporaryDirectory() as d:
            for name, colour in (("a", "#ff0000"), ("b", "#0000ff"), ("c", None)):
                Path(d, name).mkdir()
                Path(d, name, "scene.json").write_text(Path(lit("cd.json")).read_text())
                if colour:
                    Path(d, name, "scene.materials.json").write_text(
                        json.dumps({"materials": [{"parts": "*", "color": colour}]}))
            w = Path(d, "w.json")
            w.write_text(json.dumps(place({"id": "x", "construct": "a/scene.json"},
                                          {"id": "y", "construct": "b/scene.json", "at": [1, 0, 0]},
                                          {"id": "z", "construct": "c/scene.json", "at": [2, 0, 0]})))
            g, _, _ = world.build(str(w), Path(d, "out"))
            html = Path(d, "out", "construct.html").read_text(encoding="utf-8")
            pg = json.loads(re.search(r'<script id="hologram-geometry" type="application/json">(.*?)</script>',
                                      html, re.S).group(1))
            seen = {}
            for st, c, lit_ in zip(pg["styles"], pg["style_colors"], pg["style_light"]):
                seen.setdefault(pg["parts"][st[6]]["id"].split("/")[0], set()).add((c, lit_))
            self.assertEqual(seen, {"x": {("#ff0000", False)}, "y": {("#0000ff", False)}, "z": {(None, False)}})
            self.assertEqual(pg["styles"], g["styles"])           # the light view: the same styles as before
            self.assertNotIn("style_colors", g)                   # and geometry.json keeps only own colours


def detailed_house(rows=56):
    """A synthetic house in full detail: a mass and a roof that carry it, a window drawn in the identity tone, and
    `rows` rows of 64 detail elements (about 43,000 lines): ten of them come to more than a world's 400,000."""
    part = lambda pid, role, shape, at, **kw: dict({"id": pid, "role": role, "certainty": "inferred", "stage": 1,
                                                    "shape": shape, "at": at}, **kw)
    parts = [part("body", "mass", {"type": "box", "size": [12, 9, 8], "anchor": "base"}, [0, 0, 0], stage=0),
             part("roof", "structure", {"type": "box", "size": [12.4, 0.4, 8.4], "anchor": "base"}, [0, 9, 0]),
             part("oriel", "detail", {"type": "box", "size": [2, 2.5, 0.6], "anchor": "base"}, [0, 3, 4.3],
                  look={"tone": "identity"})]
    for r in range(rows):
        parts.append(part("row-%d" % r, "detail", {"type": "box", "size": [0.15, 0.3, 0.1], "anchor": "base"},
                          [-5.6 + (r % 7) * 0.01, 0.4 + (r // 7) * 1.05 + (r % 7) * 0.15, 4.05],
                          repeat={"count": 64, "step": {"at": [0.175, 0, 0]}}))
    return {"format": "construct-scene", "version": 2, "id": "house", "title": "Detailed house", "units": "m", "seed": 1,
            "subject": {"category": "architecture", "accuracy": "generic", "synthetic": True},
            "sources": [{"id": "req", "kind": "user_request", "title": "test", "rights": "synthetic"}],
            "facts": [{"key": "h", "value": 9.4, "certainty": "inferred", "source": "req"}], "parts": parts}


class Overview(unittest.TestCase):
    """A world of full-detail constructs is drawn whole: no cap switches it to an overview any more (the page draws
    what is on screen). An overview (each construct without its detail parts, each one whole on its own page) is
    drawn when asked; a world that fits is drawn as before."""

    def street(self, d, n=10, **top):
        Path(d, "house").mkdir()
        Path(d, "house", "scene.json").write_text(json.dumps(detailed_house()))
        doc = place(*[{"id": "house-%d" % i, "construct": "house/scene.json", "at": [i * 14.0, 0, 0]} for i in range(n)],
                    **top)
        w = Path(d, "world.json")
        w.write_text(json.dumps(doc))
        return w, doc

    def test_a_street_of_full_detail_houses_is_drawn_whole_and_an_overview_when_asked(self):
        with tempfile.TemporaryDirectory() as d:
            w, doc = self.street(d)
            whole = scene.compile_scene(detailed_house())["counts"]["lines"]
            self.assertGreater(10 * whole, 400000)   # over the page cap that used to force an overview
            g = world.compile_world(doc, d)
            self.assertNotIn("detail", g["world"])   # whole, as asked by auto: nothing thrown away
            self.assertEqual(g["counts"]["lines"], 10 * whole)
            self.assertEqual(json.dumps(g, sort_keys=True), json.dumps(world.compile_world(doc, d, detail="full"),
                                                                       sort_keys=True))
            g = world.compile_world(doc, d, detail="overview")
            self.assertEqual(g["world"]["detail"], "overview")
            self.assertNotIn("detail_asked", g["world"])
            self.assertEqual(g["whole_counts"]["lines"], 10 * whole)
            ids = {p["id"] for p in g["parts"]}
            self.assertIn("house-3/body", ids)
            self.assertIn("house-3/oriel", ids)   # a detail part in the identity tone stays
            self.assertNotIn("house-3/row-0", ids)
            rec = g["world"]["placements"][3]
            self.assertEqual(rec["detail"]["page"], "members/house/construct.html")
            self.assertEqual(rec["detail"]["whole"]["lines"], whole)
            self.assertLess(rec["detail"]["drawn"]["lines"], whole)
            # every style, line and fill names a part that is there
            n = len(g["parts"])
            self.assertTrue(all(row[6] < n for row in g["styles"]))
            self.assertTrue(all(int(g["lines"][i + 6]) < len(g["styles"]) for i in range(0, len(g["lines"]), 9)))
            self.assertTrue(world.audit(doc, g)["ok"])   # the world's audit takes what the world draws

    def test_a_world_that_fits_is_drawn_whole_as_before(self):
        with tempfile.TemporaryDirectory() as d:
            w, doc = self.street(d, n=2)
            g = world.compile_world(doc, d)
            self.assertNotIn("detail", g["world"])   # written as it always was
            self.assertNotIn("detail", g["world"]["placements"][0])
            self.assertEqual(json.dumps(g, sort_keys=True), json.dumps(world.compile_world(doc, d, detail="full"),
                                                                       sort_keys=True))
            asked = dict(doc, presentation={"world_detail": "overview"})
            self.assertEqual(world.validate(asked), [])
            self.assertEqual(world.compile_world(asked, d)["world"]["detail"], "overview")
            self.assertIn("world_detail", " ".join(world.validate(dict(doc, presentation={"world_detail": "some"}))))

    def test_the_build_writes_each_member_whole_beside_the_world(self):
        with tempfile.TemporaryDirectory() as d:
            w, doc = self.street(d, presentation={"world_detail": "overview"})
            g, rep, text = studio.build(str(w), Path(d, "out"))
            self.assertTrue(rep["ok"], text)
            self.assertIn("drawn as an overview", text)
            member = Path(d, "out", "members", "house", "construct.html")
            self.assertTrue(member.exists())
            mg = json.loads(Path(d, "out", "members", "house", "geometry.json").read_text())
            self.assertEqual(mg["counts"]["lines"], scene.compile_scene(detailed_house())["counts"]["lines"])
            # the export is whole: an overview is the page's, never the model's
            s = world.export(w, Path(d, "w.glb"), pieces="glued")
            self.assertEqual(s["placements"], 10)

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_double_click_opens_a_member_whole_over_the_world(self):
        with tempfile.TemporaryDirectory() as d:
            w, doc = self.street(d, n=10, presentation={"world_detail": "overview"})
            studio.build(str(w), Path(d, "out"))
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), tour=0), 640, 400, 1.0)
            try:
                caption = b.evaluate("document.querySelector('.caption').innerText")
                hit = b.evaluate("(() => { const c = HOLO.project([14 * 3, 4.5, 4]); return c; })()")
                b.call("Input.dispatchMouseEvent", type="mousePressed", x=hit[0], y=hit[1], button="left", clickCount=2)
                b.call("Input.dispatchMouseEvent", type="mouseReleased", x=hit[0], y=hit[1], button="left", clickCount=2)
                opened = b.evaluate("new Promise((r) => setTimeout(() => r(HOLO.memberOpen()), 300))")
                src = b.evaluate("(document.querySelector('.member iframe') || {}).src || ''")
                back = b.evaluate("HOLO.member(null)")
                after = b.evaluate("HOLO.memberOpen()")
            finally:
                b.close()
            self.assertIn("OVERVIEW", caption)
            self.assertTrue(opened and opened.startswith("house-"), opened)
            self.assertTrue(src.endswith("members/house/construct.html?tour=0"), src)
            self.assertTrue(back)
            self.assertIsNone(after)


class OnScreen(unittest.TestCase):
    """A world's page carries every part and draws what the camera needs: a placement wholly off screen is not drawn,
    and nothing on screen changes (step 17); ?lod=0 draws every piece."""

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_placement_off_screen_is_not_drawn_and_no_pixel_changes(self):
        with tempfile.TemporaryDirectory() as d:
            w, doc = Overview().street(d, n=4)   # four houses 14 m apart, each its own placement (not instanced)
            studio.build(str(w), Path(d, "out"))
            page = Path(d, "out", "construct.html")
            js = """(() => { const H = HOLO, h = H.hologram, c = h.cameraFor('hero');
              h.userCamera = Object.assign({}, c, { target: [0, 4, 0], dist: 9, yaw: 0, pitch: 5 });
              H.renderAt(H.timeline().settled + 1); return h.drawnInfo ? h.drawnInfo() : null; })()"""
            got = {}
            for q in ("", "lod=0"):
                b = render.open_browser(render._url(page, tour=0) + ("&" + q if q else ""), 640, 400, 1.0)
                try:
                    drawn = b.evaluate(js)
                    shot = b.call("Page.captureScreenshot", format="png")["data"]
                finally:
                    b.close()
                got[q] = (drawn, shot)
            lines = len(json.loads(Path(d, "out", "geometry.json").read_text())["lines"]) // 9
            self.assertLess(got[""][0]["line"], got["lod=0"][0]["line"])   # the far houses' lines are skipped
            self.assertGreaterEqual(got["lod=0"][0]["line"], lines)           # lod=0: every line, as before
            self.assertEqual(got[""][1], got["lod=0"][1])                      # and not a pixel differs


class Packed(unittest.TestCase):
    """A world's page carries its lines, fills and points as Float32 in base64, one chunk per placement run, not as
    JSON numbers (item E); the viewer turns them back into the same arrays. A single construct's page is unchanged."""

    def page(self, d, n=4):
        w, _ = Overview().street(d, n=n)
        studio.build(str(w), Path(d, "out"))
        html = Path(d, "out", "construct.html").read_text(encoding="utf-8")
        pg = json.loads(re.search(r'<script id="hologram-geometry" type="application/json">(.*?)</script>', html, re.S).group(1))
        return pg, json.loads(Path(d, "out", "geometry.json").read_text())

    def test_each_chunk_holds_one_placements_records_and_the_numbers_survive_as_float32(self):
        with tempfile.TemporaryDirectory() as d:
            pg, g = self.page(d)
        place_ix = {r["id"]: i for i, r in enumerate(pg["world"]["placements"])}
        for k, n, si in (("lines", 9, 6), ("fills", 5, 3), ("points", 7, 4)):
            self.assertEqual(pg[k], [])
            flat = []
            for owner, b64 in pg["packed"][k]:
                raw = __import__("base64").b64decode(b64)
                vals = struct.unpack("<%df" % (len(raw) // 4), raw)
                self.assertEqual(len(vals) % n, 0)
                for i in range(0, len(vals), n):   # every record in the chunk belongs to the chunk's placement
                    part = pg["parts"][int(pg["styles"][int(vals[i + si])][6])]
                    self.assertEqual(place_ix.get(part.get("placement"), -1), owner)
                flat.extend(vals)
            want = g[k]   # the street is not instanced: the page holds the geometry's own records, in order
            self.assertEqual(flat, list(struct.unpack("<%df" % len(want), struct.pack("<%df" % len(want), *want))))
        self.assertEqual(len(pg["packed"]["lines"]), 4)   # four houses, four runs

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_the_viewer_unpacks_them_and_draws(self):
        with tempfile.TemporaryDirectory() as d:
            _, g = self.page(d, n=2)
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), capture=1, ui=0), 320, 200, 1.0)
            try:
                got = b.evaluate("(() => { const g = HOLOGRAM_GEOMETRY; return [g.packed === undefined,"
                                 " g.lines instanceof Float32Array, g.lines.length, g.fills.length, g.points.length,"
                                 " document.body.getAttribute('data-error')]; })()")
            finally:
                b.close()
        self.assertEqual(got, [True, True, len(g["lines"]), len(g["fills"]), len(g["points"]), None])

    def test_a_single_constructs_page_is_not_packed(self):
        with tempfile.TemporaryDirectory() as d:
            studio.build(lit("cd.json"), Path(d, "out"))
            html = Path(d, "out", "construct.html").read_text(encoding="utf-8")
        self.assertNotIn('"packed":', html)


class Pieces(unittest.TestCase):
    """A world written as a folder for a static web host (build --pieces, render.write_pieces): the page without the
    bytes its placements own, and one gzip piece a placement; the viewer puts every byte back where the single page
    holds it, nearest first, so once all are in it is the single page."""

    def site(self, d, n=4):
        w, _ = Overview().street(d, n=n)
        studio.build(str(w), Path(d, "out"), pieces=True)
        return Path(d, "out")

    @staticmethod
    def script(html, name):
        return json.loads(re.search(r'<script id="hologram-%s" type="application/json">(.*?)</script>' % name, html,
                                    re.S).group(1))

    def test_every_byte_goes_back_where_the_single_page_holds_it(self):
        import base64
        import gzip
        with tempfile.TemporaryDirectory() as d:
            out = self.site(d)
            one, site = (out / "construct.html").read_text(encoding="utf-8"), (out / "site" / "index.html").read_text(encoding="utf-8")
            self.assertEqual(re.search(
                r'<script id="hologram-geometry" type="application/json">(.*?)</script>', site, re.S).group(1), "")
            # the page's JSON comes first, in its own file; then the placements' pieces
            pg, sd = (json.loads(gzip.decompress((out / "site" / "pieces" / ("%s.json.gz" % n)).read_bytes()))
                      for n in ("geometry", "solid"))
            whole, whole_sd = self.script(one, "geometry"), self.script(one, "solid")
            arrays = {}
            for k in ("lines", "fills", "points"):   # what the page keeps, in place; a moved chunk's room left empty
                buf = bytearray()
                for c in pg["packed"][k]:
                    buf += bytes(c[2]) if c[1] is None else base64.b64decode(c[1])
                arrays[k] = buf
            for f in ("pos", "nrm", "sty", "pha", "idx"):
                buf = bytearray(sd[f]["bytes"])
                for off, b64 in sd[f]["inline"]:
                    raw = base64.b64decode(b64)
                    buf[off:off + len(raw)] = raw
                arrays[f] = buf
            files = pg["pieces"]["files"]
            self.assertEqual(sorted(f["placement"] for f in files), list(range(4)))   # one piece a house
            for f in files:
                path = out / "site" / pg["pieces"]["base"] / f["file"]
                self.assertLess(path.stat().st_size, 25 * 1024 * 1024)
                raw, p = gzip.decompress(path.read_bytes()), 0
                for arr, off, n in f["runs"]:
                    arrays[arr][off:off + n] = raw[p:p + n]
                    p += n
                self.assertEqual(p, len(raw))
            for k in ("lines", "fills", "points"):
                self.assertEqual(bytes(arrays[k]), b"".join(base64.b64decode(c[1]) for c in whole["packed"][k]), k)
            for f in ("pos", "nrm", "sty", "pha", "idx"):
                self.assertEqual(bytes(arrays[f]), base64.b64decode(whole_sd[f]), f)
            self.assertTrue(sd["pieces"])
            self.assertIn("written in pieces for a web host", (out / "audit.txt").read_text(encoding="utf-8"))
        with self.assertRaises(scene.SceneError):   # a construct's page is one file
            studio.build(lit("cd.json"), Path(d, "x"), pieces=True)

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_the_folder_served_over_http_draws_the_single_page_once_all_are_in(self):
        import functools
        import http.server
        import threading

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

        with tempfile.TemporaryDirectory() as d:
            out = self.site(d)
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(out / "site")))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            js = """(async () => { await HOLO.loaded; const H = HOLO, h = H.hologram, c = h.cameraFor('hero');
              h.userCamera = Object.assign({}, c, { target: [0, 4, 0], dist: 30, yaw: 20, pitch: 15 });
              const out = [document.body.getAttribute('data-loaded'), document.body.getAttribute('data-error'), !!h.solid];
              H.renderAt(H.timeline().settled + 1, { solid: %s }); return out; })()"""
            shots = {}
            try:
                for solid in ("false", "true"):
                    for name, url in (("one", render._url(out / "construct.html", tour=0)),
                                      ("site", "http://127.0.0.1:%d/index.html?tour=0" % srv.server_address[1])):
                        b = render.open_browser(url, 640, 400, 1.0)
                        try:
                            state = b.evaluate(js % solid)
                            shots[name, solid] = b.call("Page.captureScreenshot", format="png")["data"]
                        finally:
                            b.close()
                        self.assertEqual(state, ["1", None, True], name)
            finally:
                srv.shutdown()
            self.assertEqual(shots["one", "false"], shots["site", "false"])   # light: not a pixel differs
            self.assertEqual(shots["one", "true"], shots["site", "true"])     # solid: not a pixel differs


class Viewer(unittest.TestCase):
    """The viewer carries any number of joints and motions (a texture, not 16 fixed slots)."""

    def test_no_fixed_joint_or_motion_arrays(self):
        js = (HERE / "viewer" / "hologram.js").read_text()
        self.assertNotIn("uJoint[16]", js)
        self.assertNotIn("uMotion[32]", js)
        self.assertIn("uPose", js)

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_world_with_many_joints_draws_opened(self):
        rows = [{"id": "cd-%d" % i, "construct": lit("cd.json"), "at": [i * 0.3, 0, 0]} for i in range(8)]
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(place(*rows)))
            studio.build(str(w), Path(d, "out"))
            page = Path(d, "out", "construct.html")
            b = render.open_browser(render._url(page, capture=1, ui=0), 320, 200, 1.0)
            try:
                errs = b.evaluate("(window.__errors || []).length")
                ok = b.evaluate("(() => { HOLO.renderAt(60, { open: 1 }); const g = HOLO.hologram.geo;"
                                " return [g.joints.length, HOLO.hologram.poseJointBase, HOLO.hologram.lastJoints.length / 16]; })()")
            finally:
                b.close()
            self.assertGreater(ok[0], 16)
            self.assertEqual(ok[2], ok[0])

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_worlds_views_are_buttons(self):
        doc = place({"id": "a", "construct": lit("book.json")}, {"id": "b", "construct": lit("cd.json"), "at": [1, 0, 0]},
                    presentation={"views": [{"id": "desk", "label": "Desk", "target": "a"}]})
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(doc))
            studio.build(str(w), Path(d, "out"))
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), ui=1), 480, 300, 1.0)
            try:
                labels = b.evaluate("[...document.querySelectorAll('.viewsbar button')].map((x) => x.textContent)")
                pressed = b.evaluate("(() => { const x = [...document.querySelectorAll('.viewsbar button')][1]; x.click();"
                                     " return [...document.querySelectorAll('.viewsbar button')]"
                                     ".map((y) => y.getAttribute('aria-pressed')); })()")
                errs = b.evaluate("document.body.getAttribute('data-error')")
            finally:
                b.close()
        self.assertEqual(labels[:2], ["WHOLE", "DESK"])
        self.assertEqual(len(labels), 4)   # the whole, the world's own, one for each placement
        self.assertEqual(pressed[:2], ["false", "true"])
        self.assertIsNone(errs)

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_many_placements_fold_their_views(self):
        rows = [{"id": "cd-%d" % i, "construct": lit("cd.json"), "at": [i * 0.3, 0, 0]} for i in range(6)]
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(place(*rows)))
            studio.build(str(w), Path(d, "out"))
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), ui=1), 480, 300, 1.0)
            try:
                got = b.evaluate("(() => { const bs = [...document.querySelectorAll('.viewsbar button')];"
                                 " const shown = () => bs.filter((x) => !x.hidden).length; const before = shown();"
                                 " document.querySelector('.viewsbar .fold').click(); return [bs.length, before, shown()]; })()")
            finally:
                b.close()
        self.assertEqual(got, [8, 2, 8])   # the whole and the fold; then the six placements too

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_world_is_arranged_by_hand(self):
        doc = place({"id": "a", "construct": lit("book.json")}, {"id": "b", "construct": lit("cd.json"), "at": [1, 0, 0]})
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(doc))
            studio.build(str(w), Path(d, "out"))
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), ui=1, t=30), 480, 300, 1.0)
            try:
                got = b.evaluate("""(() => {
                  const A = HOLO.arrange, h = HOLO.hologram, heard = [];
                  HOLO.onArrange = (s) => heard.push(s.changes.length);
                  const off = A.changes().length;
                  A.set(true);
                  const at = HOLO.project(h.targetOf("b").c), r = document.querySelector("canvas").getBoundingClientRect();
                  const hit = h.pickPlacements(at[0], at[1], r.width, r.height).map((x) => x.id);
                  A.select("b"); A.edit("b", { move: [0.5, 0, 0], turn: 30 });
                  HOLO.renderAt(30);
                  const rows = [h.placeBase, h._poseRows];
                  const box = document.querySelector(".arrange").textContent;
                  const ch = A.changes();
                  A.reset(); A.set(false);
                  return { off, hit, rows, box, ch, heard, after: A.changes().length, base: (HOLO.renderAt(30), h.placeBase) };
                })()""")
                errs = b.evaluate("document.body.getAttribute('data-error')")
            finally:
                b.close()
        self.assertEqual(got["off"], 0)
        self.assertEqual(got["hit"][0], "b")
        self.assertGreaterEqual(got["rows"][0], 0)
        self.assertEqual(got["rows"][1] - got["rows"][0], 2)   # one row for each placement, after the chains
        self.assertIn("MOVED 0.50 M", got["box"])
        self.assertEqual(got["ch"][0]["id"], "b")
        self.assertEqual(got["ch"][0]["move"], [0.5, 0, 0])
        self.assertEqual(got["ch"][0]["turn"], 30)
        self.assertIn(1, got["heard"])
        self.assertEqual((got["after"], got["base"]), (0, -1))
        self.assertIsNone(errs)

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_arranging_undoes_snaps_chooses_several_and_warns(self):
        doc = place({"id": "a", "construct": lit("book.json")}, {"id": "b", "construct": lit("cd.json"), "at": [1, 0, 0]},
                    {"id": "c", "construct": lit("cd.json"), "at": [2, 0, 0]})
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(doc))
            studio.build(str(w), Path(d, "out"))
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), ui=1, t=30), 480, 300, 1.0)
            try:
                got = b.evaluate("""(() => {
                  const A = HOLO.arrange, h = HOLO.hologram;
                  A.set(true); A.select("b"); A.turn(90); A.turn(90);
                  const turned = A.changes()[0].turn;
                  A.undo(); const back = A.changes()[0].turn; A.redo(); const again = A.changes()[0].turn;
                  const snap = A.snap();
                  A.edit("b", { move: [1, 0, 0] });   // onto c: it runs into it
                  const hits = h.runsInto("b", new Set());
                  return { turned, back, again, snap, hits, keys: !!document.querySelector(".keys") };
                })()""")
            finally:
                b.close()
        self.assertEqual((got["turned"], got["back"], got["again"]), (180, 90, 180))
        self.assertTrue(got["snap"])
        self.assertEqual(len(got["hits"]), 1)
        self.assertTrue(got["keys"])

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_view_from_outside_keeps_its_foreground(self):
        """The solid view's cutaway: in a world only a view into something (its target under another placement's part,
        or its camera) cuts away what stands in front; a view across open ground keeps it; a view may say either."""
        rows = [{"id": "low", "construct": lit("cd.json")},
                {"id": "lid", "construct": lit("cd.json"), "at": [0, 0.1, 0], "floating": True},   # a roof over low
                {"id": "open", "construct": lit("cd.json"), "at": [2, 0, 0]}]
        views = [{"id": "under", "target": "low"}, {"id": "out", "target": "open"},
                 {"id": "under-off", "target": "low", "cutaway": False}, {"id": "out-on", "target": "open", "cutaway": True},
                 {"id": "saved-out", "target": [2, 0, 0], "yaw": 0, "pitch": 10, "distance_m": 1},
                 {"id": "saved-in", "target": [0, 0.02, -0.01], "yaw": 0, "pitch": 0, "distance_m": 0.01}]   # its eye under lid
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(place(*rows, presentation={"views": views})))
            studio.build(str(w), Path(d, "out"))
            s = json.loads((V2 / "cd.json").read_text())
            s["presentation"]["views"] = [{"id": "near", "yaw": 0, "pitch": 10, "target": s["parts"][0]["id"]},
                                          {"id": "kept", "yaw": 0, "pitch": 10, "target": s["parts"][0]["id"], "cutaway": False}]
            Path(d, "cd.json").write_text(json.dumps(s))
            studio.build(str(Path(d, "cd.json")), Path(d, "cd"))
            probe = "(() => { const h = HOLO.hologram; return Object.fromEntries(%s.map((v) => [v, h.cameraFor(v).cut])); })()"
            got = {}
            for page, ids in ((Path(d, "out"), [v["id"] for v in views]), (Path(d, "cd"), ["hero", "near", "kept"])):
                b = render.open_browser(render._url(page / "construct.html", ui=1), 480, 300, 1.0)
                try:
                    got.update(b.evaluate(probe % json.dumps(ids)))
                finally:
                    b.close()
        self.assertEqual(got, {"under": True, "out": False, "under-off": False, "out-on": True, "saved-out": False,
                               "saved-in": True, "hero": True, "near": True, "kept": False})

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_far_off_placement_does_not_pull_the_whole_view_away(self):
        rows = [{"id": "cd-%d" % i, "construct": lit("cd.json"), "at": [i * 0.3, 0, 0]} for i in range(4)]
        rows.append({"id": "far", "construct": lit("cd.json"), "at": [1500, 0, 0]})   # a planet set down a kilometre off
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(place(*rows)))
            studio.build(str(w), Path(d, "out"))
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), ui=1), 480, 300, 1.0)
            try:
                got = b.evaluate("(() => { const h = HOLO.hologram; return { far: [...h.farPlacements()], whole: h.cameraFor('hero').target[0],"
                                 " own: h.cameraFor('far').target[0] }; })()")
            finally:
                b.close()
        self.assertEqual(got["far"], ["far"])
        self.assertLess(got["whole"], 5)        # the whole view stays on the four cases
        self.assertGreater(got["own"], 1000)    # the far one keeps its own view

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_van_roof_is_somewhere_to_stand(self):
        # the Samba's drawn body lines have a box as big as the van: they must not stop the pointer as a wall
        samba = str(Path(__file__).resolve().parent.parent / "examples" / "volkswagen-t1-samba" / "scene.json")
        doc = place({"id": "van", "construct": samba}, {"id": "cd", "construct": lit("cd.json"), "at": [4, 0, 0]})
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(doc))
            studio.build(str(w), Path(d, "out"))
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), ui=1, t=60), 480, 300, 1.0)
            try:
                got = b.evaluate("""(() => {
                  const h = HOLO.hologram, r = document.querySelector("canvas").getBoundingClientRect(), t = h.targetOf("van");
                  HOLO.renderAt(60, { view: "van" });
                  let top = -Infinity;
                  for (const p of h.geo.parts) if (p.placement === "van" && p.shape !== "paths" && p.shape !== "points")
                    for (const x of p.instances) top = Math.max(top, x.max[1]);
                  HOLO.arrange.set(true);
                  const at = HOLO.project([t.c[0], top, t.c[2]]);
                  const s = h.surfaceAt(at[0], at[1], r.width, r.height, new Set(["cd"]));
                  return { side: s.side, y: s.point[1], top };
                })()""")
            finally:
                b.close()
        self.assertFalse(got["side"])
        self.assertGreater(got["y"], got["top"] - 0.3)   # on the roof, not the ground beside the van


if __name__ == "__main__":
    unittest.main()


class Rounds(unittest.TestCase):
    """A world goes through masterpiece rounds like a construct: its checkpoints carry its constructs, and a round
    that loses puts them back."""

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_world_runs_rounds_with_its_constructs(self):
        import shutil
        from construct_hologram import rounds
        from construct_hologram.test_scene import _round_answer
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for name in ("cd", "book"):
                (d / "constructs" / name).mkdir(parents=True)
                shutil.copyfile(lit(name + ".json"), d / "constructs" / name / "scene.json")
            w = d / "world.json"
            w.write_text(json.dumps(place({"id": "book", "construct": "constructs/book/scene.json"},
                                          {"id": "cd", "construct": "constructs/cd/scene.json", "at": [0.4, 0, 0]})))
            run = d / "run"
            rounds.start(str(w), "masterpiece", run)
            rounds.packet(run, str(w), out=str(d / "pk1"))
            self.assertTrue((run / "checkpoints" / "round-01" / "constructs" / "cd" / "scene.json").is_file())
            rounds.record(run, _round_answer(run, 1), str(w))
            # round 2 edits a construct, and loses: the construct goes back to round 1's
            cd = json.loads((d / "constructs" / "cd" / "scene.json").read_text())
            cd["title"] = "an edit that loses"
            (d / "constructs" / "cd" / "scene.json").write_text(json.dumps(cd))
            rounds.packet(run, str(w), out=str(d / "pk2"))
            e = rounds.record(run, _round_answer(run, 2, win=False), str(w))
            self.assertFalse(e["kept"])
            self.assertNotEqual(json.loads((d / "constructs" / "cd" / "scene.json").read_text())["title"], "an edit that loses")
            self.assertTrue(world.is_world(json.loads(w.read_text())))


def _wall_with_a_window(colour_wall="#c03020", colour_window="#2040d0"):
    """A wall and a detail laid on it, their fronts in one plane (a window pane flush with its wall)."""
    return {"format": "construct-scene", "version": 2, "id": "wall", "title": "A wall and its window", "units": "m",
            "seed": 1, "subject": {"category": "architecture", "accuracy": "approximate", "synthetic": True},
            "sources": [{"id": "sketch", "kind": "reference_image", "title": "A sketch", "rights": "permitted"}],
            "facts": [], "parts": [
                {"id": "wall", "role": "mass", "shape": {"type": "box", "size": [8, 6, 0.4]}, "at": [0, 3, 0],
                 "certainty": "inferred", "source": "sketch", "stage": 0, "look": {"fill": "dark", "color": colour_wall}},
                {"id": "pane", "role": "detail", "shape": {"type": "box", "size": [3, 2, 0.2]}, "at": [0.37, 3.11, 0.1],
                 "certainty": "inferred", "source": "sketch", "stage": 0, "look": {"fill": "dark", "color": colour_window}}]}


class Glitter(unittest.TestCase):
    """What shimmered as the view moved (Dresden, 3 Dec 2026): the solid view draws multisampled (into a framebuffer
    of its own, resolved onto the canvas; the light view as before: multisampling its lines tripled Dresden's frame
    time), and a detail laid on a main part sits a few depth steps toward the eye, so their shared faces never fight."""

    def test_the_solid_view_is_multisampled_and_offsets_details(self):
        js = (HERE / "viewer" / "hologram.js").read_text(encoding="utf-8")
        self.assertIn("gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, gl.RGBA8, w, h);", js)
        self.assertIn("gl.blitFramebuffer(x, y, x + w, y + h, x, y, x + w, y + h, gl.COLOR_BUFFER_BIT, gl.NEAREST);", js)
        self.assertIn("gl_Position.z -= fract(sc.z) * 64.0 * uDepthUnit * gl_Position.w;", js)

    def test_each_part_sits_whole_depth_steps_forward_by_what_it_is_under_half_a_role_code(self):
        """Terrain, then the ground laid on it, then the rest, then a detail; among parts of one kind a tie by their
        place in the list. The steps ride in the role code's fraction (64ths), which must stay under a half."""
        js = (HERE / "viewer" / "hologram.js").read_text(encoding="utf-8")
        m = re.search(r"const DEPTH_STEPS = \{ terrain: (\d+), ground: (\d+), part: (\d+), detail: (\d+) \}, "
                      r"DEPTH_TIE = (\d+), DEPTH_TIE_STEP = (\d+);", js)
        terrain, ground, part, detail, tie, step = map(int, m.groups())
        top = part + step * (tie - 1)
        self.assertLess(terrain, ground)
        self.assertLess(ground, part)
        self.assertGreaterEqual(detail - top, 4)          # a detail stays in front of any main part it is laid on
        self.assertGreaterEqual(min(ground - terrain, part - ground, step), 3)   # a step or two is within rounding
        self.assertLess(detail + step * (tie - 1), 32)    # the role's whole number is never changed

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_faces_flush_in_one_plane_never_fight_in_the_solid_view(self):
        """Sedlec, Golden Lane, the Pagoda (owner, 22 Dec): a building's floor flush with the ground of another
        placement, and two parts of one construct in one plane, flickered in stripes as the view moved. Seen at many
        turns and distances, the ground never shows through the floor or the deck, and the two flush parts of one
        kind resolve the same way every time."""
        def box(id, role, size, at, colour):
            return {"id": id, "role": role, "shape": {"type": "box", "size": size}, "at": at, "certainty": "inferred",
                    "source": "sketch", "stage": 0, "look": {"fill": "dark", "color": colour}}
        def con(id, parts):
            sc = _wall_with_a_window()
            sc.update(id=id, title=id, parts=parts)
            return sc
        with tempfile.TemporaryDirectory() as d:
            Path(d, "ground.json").write_text(json.dumps(con("ground", [
                box("slab", "ground", [120, 1, 120], [0, -0.5, 0], "#20c020"),           # green, its top y = 0
                box("deck", "mass", [30, 0.6, 30], [-30, -0.3, 0], "#2040d0"),            # blue, flush
                box("terrace", "mass", [30, 0.6, 30], [-30, -0.3, 0], "#d0d020")])))      # yellow, the same box
            Path(d, "house.json").write_text(json.dumps(con("house", [
                box("floor", "mass", [30, 0.4, 30], [0, -0.2, 0], "#d02020")])))          # red, flush
            Path(d, "w.json").write_text(json.dumps(place({"id": "ground", "construct": "ground.json"},
                                                          {"id": "house", "construct": "house.json", "at": [30, 0, 0]})))
            studio.build(str(Path(d, "w.json")), Path(d, "out"))
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), capture=1, ui=0), 400, 300, 1.0)
            try:
                got = b.evaluate("""(() => {
                  const H = HOLO, h = H.hologram, gl = h.gl, end = H.timeline().settled + 1, out = [];
                  const W = gl.drawingBufferWidth, Hh = gl.drawingBufferHeight, px = new Uint8Array(4 * 60 * 30);
                  H.renderAt(end, {solid: true, reduced: true});
                  for (const tx of [30, -30]) for (let i = 0; i < 24; i++) {
                    h.userCamera = Object.assign({}, h.cameraFor('hero'), {target: [tx, 0, 0], yaw: 20 + i * 3.1,
                                                 pitch: 20 + (i % 6) * 6, dist: 40 + (i % 5) * 20, cut: false});
                    H.renderAt(end, {solid: true, reduced: true});
                    gl.readPixels((W >> 1) - 30, (Hh >> 1) - 15, 60, 30, gl.RGBA, gl.UNSIGNED_BYTE, px);
                    let green = 0, blue = 0, yellow = 0;
                    for (let k = 0; k < px.length; k += 4) {
                      const r = px[k], g = px[k + 1], bl = px[k + 2];
                      if (g > r && g > bl) green++; else if (bl > r && bl > g) blue++; else if (r > bl && g > bl) yellow++;
                    }
                    out.push([tx, green, blue, yellow]);
                  }
                  return out; })()""")
            finally:
                b.close()
        self.assertEqual(len(got), 48)
        self.assertEqual([g for _, g, _, _ in got], [0] * 48)   # not one pixel of the ground through what lies on it
        deck = [(bl, y) for tx, _, bl, y in got if tx < 0]
        self.assertTrue(all(bl == 0 for bl, _ in deck) or all(y == 0 for _, y in deck), deck)   # one winner, always

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_the_construct_page_and_the_world_pages_solid_views_are_multisampled(self):
        with tempfile.TemporaryDirectory() as d:
            sc = Path(d, "wall.json")
            sc.write_text(json.dumps(_wall_with_a_window()))
            studio.build(str(sc), Path(d, "one"))
            w = Path(d, "w.json")
            w.write_text(json.dumps(place({"id": "a", "construct": lit("cd.json")})))
            studio.build(str(w), Path(d, "two"))
            got = []
            for page in (Path(d, "one", "construct.html"), Path(d, "two", "construct.html")):
                b = render.open_browser(render._url(page, capture=1, ui=0), 320, 200, 1.0)
                try:
                    got.append(b.evaluate("(() => { const h = HOLO.hologram, end = HOLO.timeline().settled + 1;"
                                          " HOLO.renderAt(end, {solid: false}); const light = !!h.msaa;"
                                          " HOLO.renderAt(end, {solid: true}); return [light, h.msaa ? h.msaa.samples : 0,"
                                          " document.body.getAttribute('data-error')]; })()"))
                finally:
                    b.close()
        self.assertEqual(got, [[False, 4, None], [False, 4, None]])   # none for the light view; 4 samples for the solid

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_a_window_flush_with_its_wall_never_fights_in_the_solid_view(self):
        """Seen from in front at many small turns, every pixel inside the pane is the pane's, never the wall's."""
        with tempfile.TemporaryDirectory() as d:
            sc = Path(d, "wall.json")
            sc.write_text(json.dumps(_wall_with_a_window()))
            studio.build(str(sc), Path(d, "out"))
            b = render.open_browser(render._url(Path(d, "out", "construct.html"), capture=1, ui=0), 400, 300, 1.0)
            try:
                got = b.evaluate("""(() => {
                  const H = HOLO, h = H.hologram, gl = h.gl, end = H.timeline().settled + 1, out = [];
                  const W = gl.drawingBufferWidth, Hh = gl.drawingBufferHeight, px = new Uint8Array(4 * 40 * 20);
                  H.renderAt(end, {solid: true, reduced: true});
                  for (let i = 0; i < 24; i++) {
                    const c = h.cameraFor('hero');
                    h.userCamera = Object.assign({}, c, {target: [0.37, 3.11, 0.2], yaw: -8 + i * 0.7, pitch: 3 + (i % 5) * 0.9,
                                                         dist: 9 + (i % 7) * 1.3, cut: false});
                    H.renderAt(end, {solid: true, reduced: true});
                    gl.readPixels((W >> 1) - 20, (Hh >> 1) - 10, 40, 20, gl.RGBA, gl.UNSIGNED_BYTE, px);
                    let wall = 0, pane = 0;
                    for (let k = 0; k < px.length; k += 4) { if (px[k] > px[k + 2]) wall++; else pane++; }
                    out.push([wall, pane]);
                  }
                  return out; })()""")
            finally:
                b.close()
        self.assertEqual(len(got), 24)
        self.assertEqual([w for w, _ in got], [0] * 24)   # not one pixel of the wall shows through the pane


class ViewerTextures(unittest.TestCase):
    def test_style_and_pose_records_never_make_a_texture_taller_than_a_gpu_allows(self):
        # Stortorget: 15,663 styles. One row per style made a texture taller than software WebGL (8,192) and some
        # GPUs allow; it failed to upload and every own colour read as black or grey. Records sit 256 to a row.
        js = (Path(__file__).resolve().parent / "viewer" / "hologram.js").read_text(encoding="utf-8")
        self.assertIn("ivec2 rec(int i, int k) { return ivec2((i % 256) * 5 + k, i / 256); }", js)
        self.assertNotRegex(js, r"texelFetch\(u(Styles|Pose), ivec2\(\d")
        for line in re.findall(r"gl\.tex(?:Sub)?Image2D\(gl\.TEXTURE_2D, 0, [^;]*gl\.FLOAT[^;]*;", js):
            self.assertIn("1280", line, line)


class WorldArtwork(unittest.TestCase):
    def test_a_construct_placed_twice_embeds_its_artwork_once(self):
        import hashlib
        from construct_hologram import png
        from construct_hologram.test_scene import base
        with tempfile.TemporaryDirectory() as d:
            data = png.book_cover(32, 48)
            Path(d, "art.png").write_bytes(data)
            s = base(assets=[{"id": "art", "path": "art.png", "sha256": hashlib.sha256(data).hexdigest(),
                              "media_type": "image/png", "rights": "synthetic", "provenance": "generated-decorative"}])
            s["parts"].append({"id": "face", "role": "artwork", "certainty": "decorative", "stage": 1,
                               "shape": {"type": "plane", "size": [0.5, 0.75]}, "at": [0, 0.5, 0.51],
                               "artwork": {"slot": "cover-front", "asset": "art"}})
            Path(d, "scene.json").write_text(json.dumps(s), encoding="utf-8")
            w = {"format": "construct-world", "version": 1, "id": "twice", "title": "Twice",
                 "placements": [{"id": "a", "construct": "scene.json"}, {"id": "b", "construct": "scene.json", "at": [3, 0, 0]}]}
            Path(d, "world.json").write_text(json.dumps(w), encoding="utf-8")
            g, report, _ = world.build(Path(d, "world.json"), Path(d, "out"))
            html = Path(d, "out", "construct.html").read_text(encoding="utf-8")
        self.assertEqual([a["asset_id"] for a in g["artwork"]], ["a/art", "a/art"])   # both copies show the first's
        self.assertEqual(sorted(a["part"] for a in g["artwork"]), ["a/face", "b/face"])
        self.assertIn('"a/art":"data:image/png', html)
        self.assertNotIn('"b/art":"data:', html)

    def test_an_export_embeds_a_construct_placed_twice_once_with_a_face_for_each(self):
        from construct_hologram import test_export
        with tempfile.TemporaryDirectory() as d:
            Path(d, "c").mkdir()
            s = test_export.art_scene(Path(d, "c"), glow=0.6, joint=True)
            Path(d, "c", "scene.json").write_text(json.dumps(s), encoding="utf-8")
            w = {"format": "construct-world", "version": 1, "id": "twice", "title": "Twice",
                 "placements": [{"id": "a", "construct": "c/scene.json"},
                                {"id": "b", "construct": "c/scene.json", "at": [3, 0, 0]}]}
            Path(d, "world.json").write_text(json.dumps(w), encoding="utf-8")
            summary = world.export(Path(d, "world.json"), Path(d, "w.glb"))
            doc, binary = export.read_glb(Path(d, "w.glb").read_bytes())
            obj = world.export(Path(d, "world.json"), Path(d, "w.obj"))
            self.assertEqual(sorted(Path(f).name for f in obj["files"]), ["w.a-art.png", "w.mtl", "w.obj"])
        self.assertEqual((len(doc["images"]), len(doc["textures"]), summary["images"], summary["artwork"]), (1, 1, 1, 2))
        self.assertEqual(doc["images"][0]["name"], "a/art")
        for pid in ("a/face", "b/face"):   # each in its own part's joint, lit
            q = next(i for i, n in enumerate(doc["nodes"]) if n.get("name") == pid + ".artwork")
            pivot = next(i for i, n in enumerate(doc["nodes"]) if n.get("name") == "%s:%s/lid" % (pid, pid[0]))
            self.assertIn(q, doc["nodes"][pivot]["children"])
            mat = doc["materials"][doc["meshes"][doc["nodes"][q]["mesh"]]["primitives"][0]["material"]]
            self.assertEqual(mat["emissiveTexture"]["index"], 0)
            if pid == "b/face":
                pts = test_export.world_points(doc, binary, q, {})
                self.assertAlmostEqual(min(p[0] for p in pts), 2.75, places=4)


class Instancing(unittest.TestCase):
    """A construct placed many times is drawn by the GPU once, many times: its own lines, fills and points once, and
    a copy a placement (the rotation times the scale, the offset, its first style, its assembly span). Every
    placement keeps its parts, styles, audit and provenance; the geometry the audit and exports read is untouched."""

    def rows(self, n=9):
        return [{"id": "cd-%d" % i, "construct": lit("cd.json"), "at": [i * 0.3, 0, 0.1 * i], "yaw": 30 * i,
                 "scale": 1 + 0.1 * i} for i in range(n)] + [{"id": "book", "construct": lit("book.json"), "at": [0, 0, 1]}]

    def test_the_copies_reproduce_every_placement_exactly(self):
        inst = []
        g = world.compile_world(place(*self.rows()), instances=inst)
        page = world.instanced(g, inst)
        self.assertEqual(len(page["instanced"]), 1)                  # the cd, nine times; the book once stays as it was
        grp = page["instanced"][0]
        self.assertEqual(len(grp["copies"]), 9)
        n = len(grp["lines"]) // 9
        self.assertEqual(len(page["lines"]) // 9 + n * 9, len(g["lines"]) // 9)
        few = []
        world.compile_world(place(*self.rows(world.INSTANCE_MIN - 1)), instances=few)
        self.assertNotIn("instanced", world.instanced(g, few))       # too few copies to pay for their draws
        for r, c in zip([x for x in inst if x["key"] == inst[0]["key"]], grp["copies"]):
            L, W = grp["lines"], g["lines"][r["at"][0] * 9:r["end"][0] * 9]
            for i in range(0, len(L), 9):
                for j in (0, 3):
                    x, y, z = L[i + j:i + j + 3]
                    p = [c[3 * k] * x + c[3 * k + 1] * y + c[3 * k + 2] * z + c[9 + k] for k in range(3)]
                    for k in range(3):
                        self.assertAlmostEqual(p[k], W[i + j + k], delta=2e-4)
                self.assertEqual(L[i + 6] + c[12], W[i + 6])                       # its own styles, so its own parts
                self.assertAlmostEqual(c[13] + c[14] * min(1, max(0, L[i + 7])), W[i + 7], delta=2e-5)
        self.assertNotIn("instanced", g)                                  # the audit's and the exports' geometry

    def test_off_writes_every_copy_out_and_a_bad_value_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "w.json")
            w.write_text(json.dumps(place(*self.rows(), presentation={"instancing": False})))
            studio.build(str(w), Path(d, "out"))
            self.assertNotIn('"instanced"', Path(d, "out", "construct.html").read_text())
        self.assertTrue(any("instancing" in e for e in world.validate(place(*self.rows(2), presentation={"instancing": "yes"}))))

    @unittest.skipUnless(render.find_browser(), "no browser")
    def test_it_draws_the_same_on_and_off_opened_and_mid_assembly(self):
        import base64
        shots = {}
        with tempfile.TemporaryDirectory() as d:
            for on in (True, False):
                w = Path(d, "w%d.json" % on)
                w.write_text(json.dumps(place(*self.rows(), presentation={"instancing": on})))
                studio.build(str(w), Path(d, "out%d" % on))
                html = Path(d, "out%d" % on, "construct.html")
                self.assertEqual(html.read_text().count('"instanced"'), 2 if on else 0)   # the light's and the solid's
                b = render.open_browser(render._url(html, capture=1, ui=0), 480, 300, 1.0)
                try:
                    # the projector's motes are scattered from the world's hash, and the two worlds differ in their
                    # instancing flag: leave them out of the comparison
                    b.evaluate("HOLO.hologram.geo.presentation.atmosphere.motes = 0")
                    # likewise the idle life's events (its schedule is seeded from the scene's hash, which holds the
                    # folder the test runs in): none, so the comparison is the same from any folder
                    b.evaluate("HOLO.hologram.schedule = []")
                    shots[on] = []
                    for t, o in ((60, "{open: 1}"), (60, "{open: 0, mode: 'provenance'}"), (1.5, "{open: 0, mode: 'light'}"),
                                 (60, "{solid: true}"), (60, "{solid: true, open: 1, mode: 'provenance'}")):
                        shots[on].append(base64.b64decode(b.evaluate(
                            "(() => { HOLO.renderAt(%s, %s); const gl = HOLO.hologram.gl;"
                            " const a = new Uint8Array(gl.drawingBufferWidth * gl.drawingBufferHeight * 4);"
                            " gl.readPixels(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight, gl.RGBA, gl.UNSIGNED_BYTE, a);"
                            " let out = ''; for (let i = 0; i < a.length; i += 8192) out += String.fromCharCode(...a.subarray(i, i + 8192));"
                            " return btoa(out); })()" % (t, o))))
                    self.assertEqual(b.evaluate("(window.__errors || []).length"), 0)
                finally:
                    b.close()
        # what may differ: since 54e9d975 every copy of a construct is drawn in one draw a kind, not in the world's
        # placement order, so where translucent lines of two copies cross, they blend in another order (a brighter or
        # dimmer pixel), and a copy's vertices are placed on the GPU (an edge a pixel over). Measured 11 Dec, values
        # over 24 of 576,000 per shot: a Mac's GPU 14/26/0/7/0, software WebGL 21/30/0/0/0 (each differing pixel a
        # one-pixel shift, or lit in both at another brightness: none missing); CI's macOS 70 and Windows 72 to 75
        # runners in one shot; d393f270, drawing in placement order, 18/3/0/0/0. A copy missing or misplaced differs by
        # thousands.
        for k, (a, c) in enumerate(zip(shots[True], shots[False])):
            self.assertEqual(len(a), len(c))
            diff = sum(1 for x, y in zip(a, c) if abs(x - y) > 24)
            self.assertLess(diff, 150, "shot %d" % k)  # crossings blended in another order and rounding, no more
            self.assertGreater(len(set(a)), 20)         # and something is drawn
