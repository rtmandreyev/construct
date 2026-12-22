"""Shell closure (1.4, the owner's Frauenkirche slits of 4 Dec 2026): a gap in a construct's shell that the outside
sees into is found from the geometry, where it is; a declared opening passes, glass closes, a niche is no gap; check
lists it; a round with one is not kept; a world checks across the seams of a building in pieces; the critic's packet
has the all-around sheet and the gaps close up."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from . import diagnose, rounds, scene, shell, studio, world
from .test_scene import _check_in, _round_answer

CELLS = 160   # coarser than check's lattice, for speed: the gaps below are three to ten cells wide


def scene_of(*parts):
    sc = studio.starter("object", "A shell test")
    sc["parts"] = [dict({"role": "mass", "certainty": "inferred", "stage": 0}, **p) for p in parts]
    sc["authoring"] = {"tier": "standard", "research": "off"}   # check and the rounds need research recorded (1.4.6)
    return sc


def box(pid, size, at, **kw):
    return dict({"id": pid, "shape": {"type": "box", "size": size}, "at": at}, **kw)


def house(east, x0=-5.0, x1=5.0, west=True):
    """A hall 10 x 5 x 8 m (walls 0.3 m, a roof slab, pews inside); `east`: its east wall's parts."""
    w, mid = x1 - x0, (x0 + x1) / 2
    r0, r1 = x0 - (0.2 if west else 0.0), x1 + (0.2 if east else 0.0)   # the roof overhangs the end walls only
    parts = [box("wall-south", [w, 5, 0.3], [mid, 2.5, -3.85]), box("wall-north", [w, 5, 0.3], [mid, 2.5, 3.85]),
             box("roof", [r1 - r0, 0.3, 8.4], [(r0 + r1) / 2, 5.15, 0]), box("pews", [min(4, w - 1), 1, 2], [mid, 0.5, 0])]
    if west:
        parts.append(box("wall-west", [0.3, 5, 8], [x0 + 0.15, 2.5, 0]))
    return parts + east


CLOSED = [box("wall-east", [0.3, 5, 8], [4.85, 2.5, 0])]
SLIT = [box("wall-east-a", [0.3, 5, 3.85], [4.85, 2.5, -2.075]), box("wall-east-b", [0.3, 5, 3.85], [4.85, 2.5, 2.075])]
DOORWAY = [box("wall-east-a", [0.3, 5, 3.5], [4.85, 2.5, -2.25]), box("wall-east-b", [0.3, 5, 3.5], [4.85, 2.5, 2.25]),
           box("lintel", [0.3, 2.5, 1.0], [4.85, 3.75, 0])]
JAMBS = [box("door-jamb-s", [0.4, 2.5, 0.1], [4.85, 1.25, -0.45], opening="door"),
         box("door-jamb-n", [0.4, 2.5, 0.1], [4.85, 1.25, 0.45], opening="door")]
WINDOW = [box("wall-east-a", [0.3, 5, 3.5], [4.85, 2.5, -2.25]), box("wall-east-b", [0.3, 5, 3.5], [4.85, 2.5, 2.25]),
          box("sill-wall", [0.3, 1.5, 1.0], [4.85, 0.75, 0]), box("lintel", [0.3, 1.5, 1.0], [4.85, 4.25, 0]),
          box("window-glass", [0.02, 2.0, 1.0], [4.85, 2.5, 0], role="detail")]
# a niche: a thick east wall (1 m) with a 0.5 m wide recess 0.5 m deep, closed at its back
NICHE = [box("wall-east-a", [1.0, 5, 3.75], [4.5, 2.5, -2.125]), box("wall-east-b", [1.0, 5, 3.75], [4.5, 2.5, 2.125]),
         box("niche-back", [0.5, 5, 0.5], [4.25, 2.5, 0])]


class Gaps(unittest.TestCase):
    def check(self, east):
        return shell.check(scene_of(*house(east)), cells=CELLS)

    def test_a_closed_hall_has_no_gap(self):
        r = self.check(CLOSED)
        self.assertEqual((r["leaks"], r["declared"], r["more"]), ([], [], 0))
        self.assertAlmostEqual(r["cell_m"], 10.4 / CELLS, places=3)

    def test_a_slit_is_found_where_it_is_with_the_parts_on_each_side(self):
        r = self.check(SLIT)
        self.assertEqual(len(r["leaks"]), 1, [shell.describe(s) for s in r["leaks"]])
        s = r["leaks"][0]
        self.assertEqual({s["left"], s["right"]}, {"wall-east-a", "wall-east-b"})
        self.assertLess(abs(s["width_m"] - 0.3), 2 * r["cell_m"])
        self.assertAlmostEqual(s["at"][2], 0.0, delta=0.3)
        self.assertLess(s["height_m"][0], 1.0)
        self.assertGreater(s["height_m"][1], 4.0)
        frm, to = s["yaw"]
        self.assertTrue(frm <= 90 <= to, s["yaw"])   # seen from the right side (+x), as the page's yaw 90
        self.assertEqual(shell.side_name(s["best"]["yaw"]), "right")
        self.assertIn("between wall-east-a | wall-east-b", shell.describe(s))

    def test_a_declared_door_passes_and_an_undeclared_doorway_does_not(self):
        r = self.check(DOORWAY)
        self.assertEqual(len(r["leaks"]), 1)
        r = self.check(DOORWAY + JAMBS)
        self.assertEqual(r["leaks"], [])
        self.assertEqual(len(r["declared"]), 1)
        self.assertIn(r["declared"][0]["opening"], ("door-jamb-s", "door-jamb-n"))

    def test_glass_closes_a_window(self):
        self.assertEqual(self.check(WINDOW)["leaks"], [])

    def test_a_niche_closed_at_its_back_is_no_gap(self):
        self.assertEqual(self.check(NICHE)["leaks"], [])

    def test_opening_is_a_part_key_with_its_kinds(self):
        sc = scene_of(*house(DOORWAY + [dict(JAMBS[0], opening="portal")]))
        rep = diagnose.diagnose(sc)
        self.assertIn("parts[8].opening", " ".join(d["path"] + d["message"] for d in rep["diagnostics"]
                                                   if d["severity"] == "error").replace("$.", ""))
        self.assertTrue(diagnose.diagnose(scene_of(*house(DOORWAY + JAMBS)))["ok"])


# the Kyoto machiya fault test (6 Dec 2026): the east wall holds a declared window (jambs, sill and head, all "window"),
# and right beside it a corner slit 0.2 m wide and an undeclared opening above the head. 1.4.0 as first built merged the
# three mouths and excused them all through the declared window's box
MACHIYA = [box("wall-east-n", [0.3, 5, 2.8], [4.85, 2.5, 2.6]),                  # z 1.2 .. 4.0
           box("wall-east-s", [0.3, 5, 2.7], [4.85, 2.5, -2.15]),                # z -3.5 .. -0.8: a slit to the south wall
           box("wall-east-sill", [0.3, 1.0, 2.0], [4.85, 0.5, 0.2]),
           box("wall-east-lintel", [0.3, 0.6, 2.0], [4.85, 3.3, 0.2]),           # y 3.0 .. 3.6
           box("wall-east-top", [0.3, 0.8, 2.0], [4.85, 4.6, 0.2]),              # y 4.2 .. 5.0: open between, undeclared
           box("window-jamb-s", [0.3, 1.6, 0.1], [4.85, 1.8, -0.75], opening="window"),
           box("window-jamb-n", [0.3, 1.6, 0.1], [4.85, 1.8, 1.15], opening="window"),
           box("window-sill", [0.3, 0.1, 2.0], [4.85, 1.05, 0.2], opening="window"),
           box("window-head", [0.3, 0.1, 2.0], [4.85, 2.55, 0.2], opening="window")]


class Declared(unittest.TestCase):
    """A declared opening excuses only the rays it frames: a gap beside it is a leak of its own."""

    def test_gaps_beside_a_declared_window_are_leaks_and_the_window_is_declared(self):
        r = shell.check(scene_of(*house(MACHIYA)), cells=CELLS)
        self.assertEqual(len(r["declared"]), 1, [shell.describe(s) for s in r["declared"]])
        self.assertTrue(r["declared"][0]["opening"].startswith("window-"))
        self.assertLess(r["declared"][0]["at"][1], 2.6)
        rows = [(s["at"][1], s["at"][2], s["width_m"]) for s in r["leaks"]]
        self.assertTrue(any(z < -3.3 and abs(w - 0.2) < 2 * r["cell_m"] for _, z, w in rows), rows)   # the corner slit
        self.assertTrue(any(3.5 < y < 4.3 and -0.8 < z < 1.2 for y, z, _ in rows), rows)          # the opening above
        self.assertEqual(len(r["leaks"]), 2, [shell.describe(s) for s in r["leaks"]])

    def test_a_declared_window_alone_is_closed(self):
        east = [dict(p) for p in MACHIYA if p["id"] != "wall-east-top"]
        east[0] = box("wall-east-n", [0.3, 5, 2.8], [4.85, 2.5, 2.6])
        east[1] = box("wall-east-s", [0.3, 5, 3.2], [4.85, 2.5, -2.4])   # to the corner: no slit
        east.append(box("wall-east-top", [0.3, 1.4, 2.0], [4.85, 4.3, 0.2]))
        r = shell.check(scene_of(*house(east)), cells=CELLS)
        self.assertEqual(r["leaks"], [], [shell.describe(s) for s in r["leaks"]])
        self.assertEqual(len(r["declared"]), 1)


class Resolution(unittest.TestCase):
    """The check finds the gaps it says it finds (from shell.SMALLEST cells), and a gap's size is its real size."""

    def test_a_slit_of_the_smallest_size_is_found_wherever_it_falls_and_measured(self):
        h = 10.4 / CELLS
        w = shell.SMALLEST * h
        for off in (0.0, 0.25, 0.5, 0.75):
            east = [box("wall-east-a", [0.3, 5, 4 + off * h - w / 2], [4.85, 2.5, -2 + (off * h - w / 2) / 2]),
                    box("wall-east-b", [0.3, 5, 4 - off * h - w / 2], [4.85, 2.5, 2 + (off * h + w / 2) / 2])]
            r = shell.check(scene_of(*house(east)), cells=CELLS)
            self.assertEqual(len(r["leaks"]), 1, off)
            self.assertLess(abs(r["leaks"][0]["width_m"] - w), 0.5 * h, (off, r["leaks"][0]["width_m"]))
        self.assertAlmostEqual(r["smallest_m"], w, places=3)

    def test_a_wide_slot_is_reported_at_its_real_size(self):
        east = [box("wall-east-a", [0.3, 5, 3.4], [4.85, 2.5, -2.3]), box("wall-east-b", [0.3, 5, 3.4], [4.85, 2.5, 2.3]),
                box("wall-east-top", [0.3, 1.0, 1.2], [4.85, 4.5, 0])]   # a slot 1.2 m wide, 4 m tall
        s = shell.check(scene_of(*house(east)), cells=CELLS)["leaks"][0]
        self.assertAlmostEqual(s["width_m"], 1.2, delta=0.05)
        self.assertAlmostEqual(s["length_m"], 4.0, delta=0.1)
        self.assertIn("a gap about 1.2 m wide and 4 m long", shell.describe(s))

    def test_a_slot_between_two_roofs_seen_from_just_below(self):
        """Hydrogen's pagoda (6 Dec 2026): its top roof slid 0.6 m east leaves a 0.23 m slot over the roof below, 2.3
        cells at its 0.1 m lattice; a viewer a little below the eaves sees into the attic. 1.4.0 as first built missed
        it."""
        roof = lambda pid, size, height, at: {"id": pid, "shape": {"type": "roof", "size": [size, size], "height": height,
                                                                     "style": "hip", "ridge": "x", "overhang": 0.0},
                                              "at": at}
        parts = [box("core", [3.1, 3.8, 3.1], [0, 1.9, 0]), box("soffit", [5.952, 0.1, 5.952], [0, 3.27, 0]),
                 roof("roof", 6.2, 0.416, [0, 3.35, 0]), roof("roof-mid", 4.836, 0.832, [0, 3.51, 0]),
                 roof("roof-upper", 3.472, 1.184, [0.6, 3.766, 0])]
        sc = scene_of(*parts)
        r = shell.check(sc, cells=int(round(6.2 / 0.1014)))
        self.assertGreaterEqual(len(r["leaks"]), 1, r["cell_m"])
        s = r["leaks"][0]
        self.assertGreater(s["at"][0], 1.5)   # the east rim
        self.assertLess(abs(s["width_m"] - 0.23), 0.08)


class Check(unittest.TestCase):
    """`construct check` reports the gaps at once (cached by what the surfaces are made of)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name, "scene.json")
        self.path.write_text(json.dumps(scene_of(*house(SLIT))), encoding="utf-8")

    def run_check(self, *extra):
        from .__main__ import main
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["check", str(self.path), *extra])
        return code, buf.getvalue()

    def test_check_lists_the_gap_and_summary_asks_for_an_answer(self):
        code, text = self.run_check()
        self.assertIn("shell closure (finds gaps from ", text)
        self.assertIn("1 gap the outside sees into", text)
        self.assertIn("between wall-east-a | wall-east-b", text)
        _, js = self.run_check("--summary")
        summary = json.loads(js)
        self.assertEqual([r["code"] for r in summary["answer"]], ["shell-leak"])
        self.assertEqual(summary["shell"]["leaks"], 1)
        _, js = self.run_check("--json")
        rep = json.loads(js)
        leak = next(d for d in rep["diagnostics"] if d["code"] == "shell-leak")
        self.assertEqual(leak["severity"], "warning")
        self.assertEqual({leak["measured"]["left"], leak["measured"]["right"]}, {"wall-east-a", "wall-east-b"})
        _, text = self.run_check("--no-shell")
        self.assertNotIn("shell closure", text)

    def test_a_reason_in_defects_md_does_not_answer_it(self):
        Path(self.tmp.name, "defects.md").write_text("- wall-east-a (shell-leak): it is meant\n- $: meant\n")
        _, js = self.run_check("--summary")
        self.assertEqual([r["code"] for r in json.loads(js)["answer"]], ["shell-leak"])


class Rounds(unittest.TestCase):
    """`rounds record` never keeps a version the outside sees into: the gap goes into the ledger, the best stays."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.closed, self.slit = scene_of(*house(CLOSED)), scene_of(*house(SLIT))
        self.path.write_text(json.dumps(self.closed), encoding="utf-8")
        rounds.start(self.path, folder=self.folder, now=100)

    def record(self, doc, **kw):
        n = rounds.state(self.folder)["round"]
        _check_in(self.folder, doc)
        return rounds.record(self.folder, _round_answer(self.folder, n, **kw), self.path, compact=False,
                             critic_model="claude-opus-5-5")

    def test_a_round_with_a_gap_is_not_kept_and_the_repair_is(self):
        self.record(self.closed)
        e = self.record(self.slit, scores=dict.fromkeys(rounds.tiers.CRITERIA, 3), defects=[])   # the critic prefers it: shell closure does not
        self.assertFalse(e["kept"])
        self.assertTrue(e["shell_held"])
        self.assertIn("1 gap in the shell the outside sees into", e["shell"])
        self.assertIn("not kept: the outside sees in through gaps in its shell", rounds.summary(e))
        self.assertEqual(rounds.state(self.folder)["best_round"], 1)
        item = next(i for i in rounds.ledger(self.folder)["items"] if i.get("source") == "shell")
        self.assertEqual((item["status"], item["severity"]), ("open", "critical"))
        self.assertIn("wall-east-a", item["parts"])
        self.assertIn("not kept: gaps in its shell", (self.folder / rounds.LOG).read_text())
        e = self.record(self.closed, fixed=(item["id"],))
        self.assertTrue(e["kept"])
        item = next(i for i in rounds.ledger(self.folder)["items"] if i.get("source") == "shell")
        self.assertEqual(item["status"], "fixed")

    def test_no_quality_stop_while_the_first_version_has_a_gap(self):
        self.path.write_text(json.dumps(self.slit), encoding="utf-8")
        e = self.record(self.slit, scores=dict.fromkeys(rounds.tiers.CRITERIA, 3), defects=[])
        self.assertTrue(e["kept"] and e["baseline"])   # the first version stands: there is nothing to go back to
        self.assertIsNone(e.get("stop"))
        self.assertIn("the first version stands, the gaps lead the ledger", e["shell"])
        self.assertIn("not a quality stop yet", e["gate"])


def terrain(pid, size, at, heights=((0.0, 0.0), (0.0, 0.0)), **kw):
    return dict({"id": pid, "shape": {"type": "terrain", "size": size, "heights": [list(r) for r in heights]},
                 "at": at}, **kw)


class Checks(unittest.TestCase):
    """The false alarms the triage of 7 Dec 2026 found (TRIAGE.md, class CHECK): each from its case."""

    def test_a_terrain_shaped_roof_is_a_surface_and_a_terrain_ground_is_the_ground(self):
        # the Volkswagen Samba builds its roof and rear of `terrain` panels: the check dropped them all
        roofless = [p for p in house(CLOSED) if p["id"] != "roof"]
        r = shell.check(scene_of(*(roofless + [terrain("roof", [10.4, 8.4], [0, 5.3, 0])])), cells=CELLS)
        self.assertEqual(r["leaks"] + r["courts"], [], [shell.describe(s) for s in r["leaks"] + r["courts"]])
        # a terrain under the hall, spanning it and lowest, stays the ground (nothing encloses the air under the hall)
        ground = terrain("site", [30, 30], [0, -0.01, 0], heights=((0, 0.5), (0.3, 0)))
        r = shell.check(scene_of(*(house(CLOSED) + [ground])), cells=CELLS)
        self.assertEqual(r["leaks"] + r["courts"], [])
        parts = scene.compile_scene(scene_of(*(house(CLOSED) + [ground])), solid=True)["parts"]
        self.assertEqual({parts[n]["id"] for n in shell._site_parts(parts)}, {"site"})

    def test_air_open_to_the_sky_is_a_court_listed_apart_and_a_declared_court_passes(self):
        # Sagrada's trench and Villa Savoye's terrace read as insides; a deep well with no roof has the same signature
        def well(east):
            return [box("well-s", [3.3, 15, 0.3], [0, 7.5, -1.65]), box("well-n", [3.3, 15, 0.3], [0, 7.5, 1.65]),
                    box("well-w", [0.3, 15, 3.0], [-1.5, 7.5, 0])] + east + \
                [box("ledge", [1.2, 0.2, 2.7], [-0.75, 3, 0])]   # a gallery: air under it no view sees
        roofless = well([box("well-e", [0.3, 15, 3.0], [1.5, 7.5, 0])])
        r = shell.check(scene_of(*roofless), cells=CELLS)
        self.assertEqual(r["leaks"], [], [shell.describe(s) for s in r["leaks"]])
        self.assertTrue(r["courts"], "a roof missing is never passed silently")
        self.assertIn("open to the sky (a court, or a roof missing)", shell.describe(r["courts"][0]))
        rep = diagnose.diagnose(scene_of(*roofless), shell=True)
        self.assertIn("shell-court", [d["code"] for d in rep["diagnostics"]])
        floor = box("court-floor", [2.7, 0.1, 3.0], [0, 0.05, 0], opening="court")
        r = shell.check(scene_of(*(roofless + [floor])), cells=CELLS)
        self.assertEqual((r["leaks"], r["courts"]), ([], []))
        self.assertTrue(r["declared"])
        # a court excuses the sky only: a slit in its wall is still a leak
        slit = well([box("well-e-a", [0.3, 15, 1.35], [1.5, 7.5, -0.825]),
                     box("well-e-b", [0.3, 15, 1.35], [1.5, 7.5, 0.825])]) + [floor]
        r = shell.check(scene_of(*slit), cells=CELLS)
        self.assertTrue(any(abs(s["at"][2]) < 0.4 and s["at"][0] > 1.0 for s in r["leaks"]),
                        [shell.describe(s) for s in r["leaks"]])

    def test_an_open_tube_declares_its_own_mouth(self):
        # the tube worms: 36 open tubes into the chimney; an open tube's end is its mouth, not a gap (only what comes
        # in through it into the tube; and only a tube: an open lathe or cylinder is a tyre or a rim as often)
        inner = [box("floor", [3.4, 0.2, 3.4], [0, 0.1, 0]), box("ledge", [1.2, 0.2, 2.0], [-0.7, 3, 0])]
        tube = {"id": "worm-tube", "shape": {"type": "tube", "path": [[0, 0.0, 0], [0, 15.0, 0]], "radius": 1.6,
                                              "sides": 24, "caps": False}, "at": [0, 0, 0]}
        r = shell.check(scene_of(*(inner + [tube])), cells=CELLS)
        self.assertEqual((r["leaks"], r["courts"]), ([], []), [shell.describe(s) for s in r["leaks"] + r["courts"]])
        self.assertEqual({s["opening"] for s in r["declared"]}, {"worm-tube"})
        # the same as a lathe (a tyre, a rim, a hood as often as a pipe): its open end frames nothing
        lathe = {"id": "worm-lathe", "shape": {"type": "lathe", "profile": [[1.6, 0.0], [1.6, 15.0]], "segments": 24},
                 "at": [0, 0, 0]}
        r = shell.check(scene_of(*(inner + [lathe])), cells=CELLS)
        self.assertTrue(r["leaks"] or r["courts"])
        self.assertEqual(r["declared"], [])

    def test_eye_height_is_measured_from_the_ground_not_the_foundations(self):
        # end-station: a foundation 1.3 m under its floor let rising rays see under a door leaf from below the floor
        lat = shell._Lattice([((0, -1.3, 0), (10, -1.3, 0), (0, 12, 10))], [0, -1.3, 0], [10, 12, 10], 0.1)
        self.assertEqual(shell._ground(([0, -1.3, 0], [10, 12, 10])), 0.0)
        self.assertEqual(shell._ground(([0, -5, 0], [10, 5, 10])), -5)    # a body hung round its middle: its foot
        lat.ground = 0.0
        k = (lat.low(1).bit_length())
        self.assertAlmostEqual(lat.o[1] + k * lat.h, 1.0, delta=0.11)   # eye height 1 m over y 0, not over -1.3


class Gate(unittest.TestCase):
    """The round gate holes the machiya and pagoda tests found (6 Dec 2026): a hand-made packet was recorded, a dry run
    said a leaky round would be accepted, and a first round with its roof floating and leaks open was kept as a clean
    baseline."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.closed, self.slit = scene_of(*house(CLOSED)), scene_of(*house(SLIT))
        # the machiya's front house: its roof stands clear of the walls (the audit's `floating`) and the eaves are open
        self.lifted = scene_of(*([p for p in house(CLOSED) if p["id"] != "roof"] +
                                 [box("roof", [10.4, 0.3, 8.4], [0, 6.5, 0])]))
        self.path.write_text(json.dumps(self.closed), encoding="utf-8")
        rounds.start(self.path, folder=self.folder, now=100)

    def answer(self, **kw):
        return _round_answer(self.folder, rounds.state(self.folder)["round"], **kw)

    def record(self, doc, **kw):
        _check_in(self.folder, doc)
        return rounds.record(self.folder, self.answer(**kw), self.path, compact=False, critic_model="claude-opus-5-5")

    def test_a_packet_not_made_by_rounds_packet_is_refused(self):
        _check_in(self.folder, self.closed)
        st = rounds.state(self.folder)
        for k in ("packet_sha256", "packet"):   # a hand-made packet: the checkpoint and the step, no seal
            st.pop(k)
        rounds._save(self.folder, "state.json", st)
        answer = self.answer()
        for call in (rounds.check, rounds.record):
            with self.assertRaises(rounds.RoundsError) as cm:
                call(self.folder, answer)
            self.assertIn("no packet made by `construct rounds packet`", str(cm.exception))
        self.assertEqual(rounds.state(self.folder)["history"], [])

    def test_the_dry_run_runs_the_gates_record_runs(self):
        self.record(self.closed)
        _check_in(self.folder, self.slit)
        text = rounds.check(self.folder, self.answer(scores=dict.fromkeys(rounds.tiers.CRITERIA, 3), defects=[]))
        self.assertIn("would NOT keep this version, whatever the critic picked", text)
        self.assertIn("1 gap in its shell", text)
        self.assertNotIn("accept", text)

    def test_a_dirty_baseline_is_kept_but_said_plainly_and_no_later_round_is_kept_until_it_is_clean(self):
        _check_in(self.folder, self.lifted)
        text = rounds.check(self.folder, self.answer())
        self.assertIn("the baseline is NOT CLEAN: 1 audit error (floating", text)
        e = rounds.record(self.folder, self.answer(), self.path, compact=False, critic_model="claude-opus-5-5")
        self.assertTrue(e["kept"] and e["baseline"])   # by design: there is nothing to go back to
        self.assertIn("the baseline is not clean: 1 audit error (floating", e["unclean"])
        self.assertIn("gap", e["unclean"])
        self.assertIn("The baseline is not clean", rounds.summary(e))
        self.assertIn("(NOT CLEAN)", (self.folder / rounds.LOG).read_text())
        items = {i.get("source"): i for i in rounds.ledger(self.folder)["items"]}
        for src in ("audit", "shell"):
            self.assertEqual((items[src]["status"], items[src]["severity"]), ("open", "critical"), src)
        self.assertIn("roof", items["audit"]["parts"])
        # the critic prefers a later version that still floats: not kept
        e = self.record(self.lifted, scores=dict.fromkeys(rounds.tiers.CRITERIA, 3), defects=[])
        self.assertFalse(e["kept"])
        self.assertTrue(e["audit_held"])
        self.assertIsNone(e["stop"])
        # a version with the roof set down but a slit: still not kept
        e = self.record(self.slit)
        self.assertFalse(e["kept"])
        self.assertTrue(e["shell_held"])
        e = self.record(self.closed, fixed=(items["audit"]["id"], items["shell"]["id"]))
        self.assertTrue(e["kept"])
        items = {i.get("source"): i for i in rounds.ledger(self.folder)["items"]}
        self.assertEqual((items["audit"]["status"], items["shell"]["status"]), ("fixed", "fixed"))


class Worlds(unittest.TestCase):
    """A building in pieces: each half is open at its seam; together they are closed, or not."""

    def make(self, gap=0.0, building=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        for name, parts in (("west", house([], -5.0, 0.0)), ("east", house(CLOSED, 0.0, 5.0, west=False))):
            (d / name).mkdir()
            (d / name / "scene.json").write_text(json.dumps(scene_of(*parts)))
        pl = [{"id": "west", "construct": "west/scene.json"},
              {"id": "east", "construct": "east/scene.json", "at": [gap, 0, 0]}]
        if building:
            for p in pl:
                p["building"] = building
        doc = {"format": "construct-world", "version": 1, "id": "w", "title": "Halves", "placements": pl}
        (d / "world.json").write_text(json.dumps(doc))
        return d / "world.json"

    def test_two_halves_that_meet_are_one_closed_shell(self):
        rep = world.check(str(self.make()), shell=True)
        self.assertEqual(rep["shell"]["seams"], 1)
        self.assertEqual(rep["shell"]["leaks"], 0, [d["message"] for d in rep["diagnostics"]])

    def test_a_gap_between_one_members_own_parts_is_that_members(self):
        # Stortorget: a stall's own gable gap was reported as a seam with the Christmas tree whose box covers it (and
        # Villa Savoye lived-in: a slit between two of the Braun's own ribs, only in the coarser pair lattice); a
        # member with an inside of its own, whose own check looks much closer than the pair's (here 2.7 times),
        # answers for its own gaps, under its own name
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        table = [box("top", [28, 0.2, 12], [0, 8, 0])] + [box("leg-%d" % k, [0.3, 7.9, 0.3], [x, 3.95, z])
                                                          for k, (x, z) in enumerate(((-13.8, -5.8), (13.8, -5.8),
                                                                                      (-13.8, 5.8), (13.8, 5.8)))]
        for name, parts in (("hall", house(SLIT)), ("table", table)):
            (d / name).mkdir()
            (d / name / "scene.json").write_text(json.dumps(scene_of(*parts)))
        doc = {"format": "construct-world", "version": 1, "id": "w", "title": "Under a table",
               "placements": [{"id": "hall", "construct": "hall/scene.json"},
                              {"id": "table", "construct": "table/scene.json"}]}
        (d / "world.json").write_text(json.dumps(doc))
        rep = world.check(str(d / "world.json"), shell=True)
        msgs = [x["message"] for x in rep["diagnostics"] if x["code"] == "shell-leak"]
        self.assertEqual([m for m in msgs if m.startswith("the seam of")], [], msgs)
        self.assertTrue(any(m.startswith("hall (") and "wall-east-a" in m for m in msgs), msgs)

    def test_a_slit_at_the_seam_is_found_across_the_two(self):
        rep = world.check(str(self.make(gap=0.3, building="hall")), shell=True)
        rows = [d for d in rep["diagnostics"] if d["code"] == "shell-leak"]
        self.assertTrue(any(r["message"].startswith("the seam of west and east") for r in rows), rows)
        self.assertNotIn("building", " ".join(d["message"] for d in rep["diagnostics"] if d["severity"] == "error"))


class Packet(unittest.TestCase):
    """The critic sees the construct from all around in one picture and each gap close up in another: two files."""

    def test_the_packet_text_names_the_two_sheets(self):
        from . import critic
        pk = {"title": "t", "scene_sha256": "0" * 64, "request": "", "identity": [], "pairs": [],
              "renders": ["renders/around.png", "renders/hero.png", "renders/shell.png"],
              "shell": {"around": "renders/around.png", "leaks": "renders/shell.png", "gaps": ["a gap"], "more": 0,
                        "declared": 0, "earlier": 1}}
        text = critic.packet_text(pk)
        self.assertIn("renders/around.png: the solid view from all around", text)
        self.assertIn("renders/shell.png: shell closure measured gaps the outside sees into (1 now, 1 before, closed now)",
                      text)
        self.assertIn("  - gap 1: a gap", text)
        self.assertEqual(rounds.ONE_ONLY, {"around.png", "shell.png"})

    def test_a_leak_close_up_frames_the_gap_from_where_it_shows(self):
        from . import critic
        s = shell.check(scene_of(*house(SLIT)), cells=CELLS)["leaks"][0]
        row = critic.leak_row(s, "gap-01", "gap 1", 10.4)
        self.assertEqual((row["yaw"], row["pitch"]), (s["best"]["yaw"], s["best"]["pitch"]))
        self.assertEqual(set(row["parts"]), {"wall-east-a", "wall-east-b"})
        self.assertGreaterEqual(row["dist"], 0.15 * 10.4)
        self.assertTrue(shell.same_site(s, [s]))
        far = dict(s, at=[s["at"][0] + 5, s["at"][1], s["at"][2]])
        self.assertFalse(shell.same_site(far, [s]))


if __name__ == "__main__":
    unittest.main()
