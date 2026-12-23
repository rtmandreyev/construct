"""Findings 19-26 from the Corinth run on Gemini 4 Hydrogen: the A/B pictures and a vote that contradicts its own
lines, a compact packet, an empty held-out set said at the start, more rounds past a cap, calibrate on a list,
sources counted through a basis, --dir before the action's words, a critic with no workspace, buried parts in
explain."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from . import dossier, history, render, rounds, scene
from .test_history import ruin
from .test_scene import _check_in, _round_answer, researched as base

HERE = Path(__file__).resolve().parent
CAPTURE = bool(render.find_browser()) and os.environ.get("HOLOGRAM_SKIP_CAPTURE") != "1"


def cli(*argv):
    from .__main__ import main
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.scene = self.d / "s.json"
        self.doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
        self.scene.write_text(json.dumps(self.doc))

    def tearDown(self):
        self.tmp.cleanup()

    def start(self, **kw):
        rounds.start(str(self.scene), "masterpiece", self.d, **kw)


class Vote(Run):
    """19: a vote its own criteria and differences do not support is sent back once, then kept as given."""

    def test_the_contradiction_rule_is_blind(self):
        crit = {k: "same" for k in ("silhouette", "proportions", "identity")}
        def pw(winner, crit_, diffs):
            return {"pairwise": {"winner": winner, "criteria": crit_, "differences": diffs}}
        self.assertIn("favours B", rounds.vote_contradiction(pw("A", dict(crit, identity="B"), [{"better": "B"}])))
        self.assertIsNone(rounds.vote_contradiction(pw("A", dict(crit, identity="A"), [{"better": "B"}])))
        self.assertIsNone(rounds.vote_contradiction(pw("same", crit, [{"better": "B"}])))
        self.assertIsNone(rounds.vote_contradiction(pw("B", crit, [])))   # nothing named either way: not a contradiction
        self.assertIsNone(rounds.vote_contradiction({}))

    def test_record_sends_it_back_once_then_keeps_it_with_a_note(self):
        self.start()
        _check_in(self.d, self.doc)
        rounds.record(self.d, _round_answer(self.d, 1), self.scene)
        doc = dict(self.doc, parts=[dict(self.doc["parts"][0], shape=dict(self.doc["parts"][0]["shape"], size=[1, 0.9, 1]))]
                   + self.doc["parts"][1:])
        self.scene.write_text(json.dumps(doc))
        _check_in(self.d, doc, seed=0)
        ans = _round_answer(self.d, 2, win=True)
        new = ans["pairwise"]["winner"]
        ans["pairwise"]["winner"] = "B" if new == "A" else "A"   # praises the new one in every line, votes the other
        with self.assertRaisesRegex(rounds.RoundsError, "would send this answer back once"):
            rounds.check(self.d, ans)
        with self.assertRaisesRegex(rounds.RoundsError, "sent back once: the vote is"):
            rounds.record(self.d, ans, self.scene)
        e = rounds.record(self.d, ans, self.scene)   # the same vote again: recorded as given
        self.assertFalse(e["kept"])
        self.assertIn("favours", e["vote_contradiction"])
        self.assertIn("kept after being sent back once", (self.d / "rounds.md").read_text())


class Extend(Run):
    """21: more rounds past the cap, only when asked for and only for a cap stop; time alone never raises it."""

    def test_a_cap_stop_takes_more_rounds_and_nothing_else_does(self):
        self.start(max_rounds=2)
        st = rounds.state(self.d)
        st.update(status="stopped", stop="the 2-round cap (best: round 1)", round=3)
        rounds._save(self.d, rounds.STATE, st)
        with self.assertRaisesRegex(rounds.RoundsError, "more time does not"):
            rounds.extend(self.d, 30)
        st = rounds.extend_rounds(self.d, 1)
        self.assertEqual((st["status"], st["max_rounds"]), ("running", 3))
        self.assertIn("1 more round at the person's request", (self.d / "rounds.md").read_text())
        st.update(status="stopped", stop="every criterion is 3")
        rounds._save(self.d, rounds.STATE, st)
        with self.assertRaisesRegex(rounds.RoundsError, "only a run stopped on its round cap"):
            rounds.extend_rounds(self.d, 2)
        with self.assertRaises(rounds.RoundsError):
            rounds.extend_rounds(self.d, 0)

    def test_the_cli_takes_extend_rounds(self):
        self.start(max_rounds=2)
        st = rounds.state(self.d)
        st.update(status="stopped", stop="the 2-round cap (best: round 1)", round=3)
        rounds._save(self.d, rounds.STATE, st)
        code, out, err = cli("rounds", "extend", "--rounds", 2, "--dir", self.d)
        self.assertEqual(code, 0, err)
        self.assertIn("the cap is now 4", out)


class DirFirst(Run):
    """24: `rounds change --dir run D3 "..."` as well as `rounds change D3 "..." --dir run`."""

    def test_either_order(self):
        self.start()
        for argv in (("rounds", "change", "--dir", self.d, "draft", "first pass"),
                     ("rounds", "change", "draft", "second pass", "--dir", self.d)):
            code, out, err = cli(*argv)
            self.assertEqual(code, 0, (argv, err))
        self.assertEqual(len(rounds.state(self.d)["changes"]), 2)
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):   # an unknown flag is still refused
            cli("check", self.scene, "--no-such-flag")


class HeldOut(unittest.TestCase):
    """20: nothing to calibrate against is said at import and at `rounds start`, not first at `calibrate`."""

    def test_rounds_start_and_import_say_it(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "scene.json").write_text(json.dumps(dict(ruin(), authoring={"tier": "masterpiece", "research": "off"})))
            self.assertIn("no heldout/holdout.json", rounds.holdout_note(d / "scene.json"))
            (d / "heldout").mkdir()
            (d / "heldout" / "holdout.json").write_text(json.dumps({"checks": []}))
            self.assertIn("holds no checks", rounds.holdout_note(d / "scene.json"))
            (d / "heldout" / "holdout.json").write_text(json.dumps({"checks": [{"key": "x", "value": 1}]}))
            self.assertIsNone(rounds.holdout_note(d / "scene.json"))
            (d / "plain.json").write_text(json.dumps(base()))
            self.assertIsNone(rounds.holdout_note(d / "plain.json"))   # not a then-and-now scene
            (d / "heldout" / "holdout.json").unlink()
            code, out, err = cli("rounds", "start", d / "scene.json", "--dir", d / "run")
            self.assertEqual(code, 0, err)
            self.assertIn("WARNING: nothing to calibrate against", out)
        lines = dossier.summary({"report": {"facts": 3, "imported": 3, "held_out": 0, "truth_checks": 0,
                                            "dossier_verified": 3, "grades": {"verified": 3}, "warnings": [],
                                            "no_holdout": "the sources share their scholarship"}})
        self.assertTrue(any("NOTHING TO CALIBRATE AGAINST" in x and "share their scholarship" in x for x in lines), lines)


class Calibrate(unittest.TestCase):
    """22: dossier/facts.json (a list) given as the held-out file: a diagnostic, never a traceback."""

    def test_a_list_is_diagnosed(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "s.json").write_text(json.dumps(ruin()))
            (d / "facts.json").write_text(json.dumps([{"key": "x", "value": 1, "unit": "m"}]))
            (d / "map.json").write_text(json.dumps({"x": {"measure": "extent", "parts": "stylobate", "axis": "x",
                                                          "endpoints": "end to end"}}))
            code, out, err = cli("calibrate", d / "s.json", "--holdout", d / "facts.json", "--map", d / "map.json")
            self.assertEqual(code, 1)
            self.assertIn("expected an object containing a checks array", err)
            self.assertNotIn("Traceback", err)


class BasisSources(unittest.TestCase):
    """23: a source counted only through a basis fact is listed with the part, never hidden in its rank."""

    def test_listed_in_the_compiled_part(self):
        s = ruin()
        s["facts"].append({"key": "tile-relief", "value": 0.4, "unit": "m", "certainty": "verified", "source": "doric"})
        roof = next(p for p in s["parts"] if p["id"] == "roof-steep")
        roof["basis"] = ["tile-relief"]
        self.assertEqual(history.basis_sources(s, roof), [{"source": "doric", "fact": "tile-relief"}])
        self.assertIn("doric", history.sources_of(s, roof))   # it still counts
        g = scene.compile_scene(s)
        self.assertEqual(g["history"]["parts"]["roof-steep"]["via_basis"], [{"source": "doric", "fact": "tile-relief"}])
        self.assertNotIn("via_basis", g["history"]["parts"]["stylobate"])   # its basis source is its own
        self.assertIn("via_basis", (HERE / "skill" / "references" / "historical.md").read_text())


class Buried(unittest.TestCase):
    """26: a part almost wholly inside another is reported as hidden, not as a defect, so explain and check agree."""

    def test_explain_lists_hidden_parts(self):
        s = ruin()
        s["parts"].append({"id": "core-block", "role": "structure", "shape": {"type": "box", "size": [4, 0.4, 2]},
                           "at": [0, 0.5, 0], "certainty": "inferred", "stage": 0, "history": {"state": "surviving"}})
        hidden = []
        defects = history.fit_defects(s, hidden=hidden)
        self.assertFalse([d for d in defects if "core-block" in d[1]["parts"]])
        self.assertEqual([i["parts"][0] for _, i in hidden], ["core-block"])   # once, though it is in both periods
        text = history.explain(s, scene.compile_scene(s), defects=defects, reasons={}, hidden=hidden)
        self.assertIn("None: nothing pokes through another part", text)
        self.assertIn("Hidden inside another part (not a defect", text)
        self.assertIn("core-block inside stylobate", text)


class Skills(unittest.TestCase):
    """25: a critic with no workspace returns its JSON in its reply (or writes inside the project)."""

    def test_the_skills_say_it(self):
        for path in (HERE / "skill" / "references" / "rounds.md", HERE / "skill" / "SKILL.md",
                     HERE.parent / "hosts" / "hermes" / "construct" / "skills" / "construct" / "SKILL.md"):
            text = " ".join(path.read_text().split())
            self.assertRegex(text, r"returns? (the|its) JSON in its reply", path)
        ref = " ".join((HERE / "skill" / "references" / "rounds.md").read_text().split())
        self.assertIn("rounds packet --compact", ref)
        self.assertIn("A always in the left column", ref)


class BigSheets(unittest.TestCase):
    """1.4.6: Golden Lane's compact sheet-1 (about 55 panels, about 12,000 px tall) never drew in a GPU-off browser;
    each call waited out 900 s and the packet lost sheet-1. Part 1's pictures now go on several sheets within the
    limits, part 1's text names the sheet each picture is on, and a capture that never answers fails fast, named."""

    def test_a_big_panel_count_splits_into_sheets_within_the_limits(self):
        for n, cols, box in ((55, 3, (640, 400)), (200, 3, (640, 400)), (40, 2, (480, 300)), (5, 3, (640, 400))):
            counts = rounds.sheet_split(n, cols, box)
            self.assertEqual(sum(counts), n)
            self.assertEqual(len(counts), -(-n // min(rounds.SHEET_PANELS, cols * ((rounds.SHEET_HEIGHT - 8) //
                                                                                   (box[1] + 34)))))
            for c in counts:
                self.assertLessEqual(c, rounds.SHEET_PANELS)
                self.assertLessEqual(-(-c // cols) * (box[1] + 34) + 8, rounds.SHEET_HEIGHT)
            self.assertLessEqual(max(counts) - min(counts), 1)   # spread evenly, no thin last sheet
        self.assertEqual(rounds.sheet_split(5, 3), [5])          # a small set stays one sheet, sheet-1.png
        self.assertEqual(rounds.sheet_split(0, 3), [])
        self.assertEqual([rounds.sheet_name("p/sheet-1.png", k).name for k in range(3)],
                         ["sheet-1.png", "sheet-1b.png", "sheet-1c.png"])

    def big_packet(self, fail=()):
        """A compact packet of a world's size: 22 renders, 30 references and a likeness overlay, drawn by a stand-in
        for the browser (a sheet named in `fail` is not drawn)."""
        from unittest import mock
        from . import png as png_mod
        d = Path(self.tmp.name)
        one = d / "pk" / "step-1"
        for sub, names in (("renders", ["view-%02d.png" % k for k in range(20)] + ["hero.png", "solid.png"]),
                           ("references", ["photo-%02d.jpg" % k for k in range(30)]),
                           ("likeness", ["front-overlay.png"])):
            (one / sub).mkdir(parents=True)
            for name in names:
                (one / sub / name).write_bytes(png_mod.encode(4, 4, lambda x, y: (9, 9, 9)))
        (one / "packet.md").write_text("- hero: renders/hero.png against references/photo-00.jpg.\n"
                                       "- side: renders/view-19.png; likeness `likeness/front-overlay.png`\n"
                                       "- Renders: renders/hero.png, renders/solid.png\n", encoding="utf-8")
        drawn = []

        def sheet(out, panels, cols=2, browser=None, box=(640, 400)):
            drawn.append((Path(out).name, len(panels), cols, box))
            if Path(out).name in fail:
                return False
            Path(out).write_bytes(b"\x89PNG")
            return True
        with mock.patch.object(rounds, "contact_sheet", sheet):
            rounds._compact_packet(d / "pk", "0" * 64, [], [])
        return d / "pk", drawn

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_a_worlds_compact_packet_draws_several_sheet_1s_and_names_them_all(self):
        pk, drawn = self.big_packet()
        self.assertEqual([x[0] for x in drawn], ["sheet-1.png", "sheet-1b.png", "sheet-1c.png"])   # 53 panels
        self.assertEqual(sum(x[1] for x in drawn), 53)
        for name, count, cols, box in drawn:
            self.assertLessEqual(count, rounds.SHEET_PANELS)
            self.assertLessEqual(-(-count // cols) * (box[1] + 34) + 8, rounds.SHEET_HEIGHT)
        text = (pk / "packet.md").read_text()
        head = text.split("## Part 1")[0]
        self.assertIn("`sheet-1.png`, `sheet-1b.png` and `sheet-1c.png` hold part 1's pictures", head)
        part1 = text.split("## Part 1: this version's packet")[1]
        self.assertIn("sheet-1.png: hero.png against sheet-1b.png: reference photo-00.jpg.", part1)   # sorted order
        self.assertIn("sheet-1b.png: view-19.png", part1)   # hero, solid, view-00 to view-15 fill sheet-1
        self.assertIn("sheet-1c.png: likeness front-overlay.png", part1)
        self.assertNotIn("renders/", part1.replace("step-1/renders/", ""))
        self.assertNotIn("step-1/", part1)   # every picture is on a sheet that was drawn

    def test_a_sheet_not_drawn_points_its_pictures_at_their_files(self):
        pk, _ = self.big_packet(fail=("sheet-1b.png",))
        text = (pk / "packet.md").read_text()
        self.assertIn("`sheet-1b.png` could not be drawn here", text)
        self.assertIn("this file and `sheet-1.png` and `sheet-1c.png` only", text)
        self.assertIn("- side: step-1/renders/view-19.png;", text)   # its sheet was not drawn: its own file
        self.assertIn("sheet-1.png: hero.png against step-1/references/photo-00.jpg.", text)

    def test_a_capture_that_never_answers_fails_fast_and_names_its_sheet(self):
        import socket
        import time
        from unittest import mock

        class Silent(render.Browser):   # a browser that takes every command and never answers one (no Chrome here)
            def __init__(self, *a, **k):
                self.peer, mine = socket.socketpair()
                self.ws = render._WebSocket.__new__(render._WebSocket)
                self.ws.sock, self.ws.buf = mine, b""
                self.ws.sock.settimeout(900)   # the GPU-off patience that each call waited out
                self.next_id, self.patience = 0, 900

            def close(self):
                self.ws.close()
                self.peer.close()

        b = Silent()
        t0 = time.time()
        with self.assertRaisesRegex(render.CaptureError, r"^sheet-1c\.png: the browser did not answer "
                                                          r"Runtime\.evaluate within 0\.2 s"):
            b.shot(Path(self.tmp.name, "x.png"), timeout=0.2, what="sheet-1c.png")
        self.assertEqual(b.ws.sock.gettimeout(), 900)   # the patience is put back for the next call
        b.close()
        with mock.patch.object(render, "Browser", Silent), mock.patch.object(rounds, "SHEET_WAIT", 0.2):
            err = io.StringIO()
            with redirect_stderr(err):
                made = rounds.contact_sheet(Path(self.tmp.name, "sheet-1b.png"), [("hero", "hero.png")] * 4, 3)
        self.assertFalse(made)
        self.assertLess(time.time() - t0, 10)
        self.assertIn("construct: sheet-1b.png was not drawn (4 panels, 876 px tall): sheet-1b.png: the browser did "
                      "not answer Page.navigate within 0.2 s", err.getvalue())


@unittest.skipUnless(CAPTURE, "no Chromium-family browser (or HOLOGRAM_SKIP_CAPTURE=1)")
class Pictures(unittest.TestCase):
    """19: the A/B sheet (A left, B right, labelled) and the three-file compact packet, rendered for real."""

    def test_a_contact_sheet(self):
        from . import png as png_mod
        with tempfile.TemporaryDirectory() as t:
            a, b = Path(t, "a.png"), Path(t, "b.png")
            a.write_bytes(png_mod.encode(64, 40, lambda x, y: (200, 40, 40)))
            b.write_bytes(png_mod.encode(64, 40, lambda x, y: (40, 40, 200)))
            out = Path(t, "sheet.png")
            self.assertTrue(rounds.contact_sheet(out, [("A · hero", a), ("B · hero", b)], 2))
            self.assertTrue(out.read_bytes().startswith(b"\x89PNG"))
            self.assertFalse(rounds.contact_sheet(Path(t, "none.png"), [], 2))

    def test_a_compact_packet_reads_in_three_files(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            src = json.loads((HERE / "examples" / "v2" / "cd.json").read_text()) if (HERE / "examples" / "v2" / "cd.json").exists() \
                else json.loads((HERE.parent / "examples" / "cd.json").read_text())
            scene_path = d / "cd.json"
            src.setdefault("authoring", {"tier": "masterpiece", "research": "off"})   # a run needs its research (1.4.6)
            scene_path.write_text(json.dumps(src))
            rounds.start(str(scene_path), "masterpiece", d)
            pk, key = rounds.packet(d, scene_path, out=str(d / "pk1"), compact=True)
            first = Path(pk, "packet.md").read_text()
            self.assertIn("This packet, in few files", first)
            self.assertIn("before you open `part2.md`", first)          # 32: part 1 is written blind
            self.assertNotIn("## Part 3: the ledger", first)
            self.assertTrue(Path(pk, "part2.md").is_file())
            self.assertTrue(Path(pk, "sheet-1.png").is_file())
            self.assertFalse(Path(pk, "sheet-2-AB.png").exists())   # the first version has no pair
            rounds.record(d, _round_answer(d, 1), scene_path)
            src["parts"][0]["shape"]["size"][1] *= 1.1
            scene_path.write_text(json.dumps(dict(json.loads(scene_path.read_text()), parts=src["parts"])))
            pk, key = rounds.packet(d, scene_path, out=str(d / "pk2"), seed=3, compact=True)
            self.assertTrue(Path(pk, "sheet-2-AB.png").is_file())
            self.assertTrue(Path(pk, "step-2", "sheet-AB.png").is_file())
            second = Path(pk, "part2.md").read_text()
            self.assertIn("A in the left column, B in the right", second)
            self.assertIn("## Part 3: the ledger", second)
            self.assertNotIn("A in the left column", Path(pk, "packet.md").read_text().split("## Part 1")[0].split(
                "Then open")[0])   # part 1's instructions say nothing of the pair before it is written


if __name__ == "__main__":
    unittest.main()
