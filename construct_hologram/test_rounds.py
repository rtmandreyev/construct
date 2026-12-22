"""Focused regressions for legacy floor stops and generator-safe round timelines."""

import json
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path

from . import critic, diagnose, render, rounds, scene, tiers
from .test_scene import _check_in, _round_answer, researched as base


class RoundRegression(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")
        rounds.start(self.path, folder=self.folder, now=100)

    def record(self, win=True, critic_model=None, **kwargs):
        n = rounds.state(self.folder)["round"]
        _check_in(self.folder, self.doc)
        return rounds.record(self.folder, _round_answer(self.folder, n, win=win, **kwargs),
                             self.path, compact=False, critic_model=critic_model)

    def legacy_stop(self, **over):
        st = rounds.state(self.folder)
        st.update(status="stopped", stop="2 rounds in a row did not beat round 1", no_gain=2,
                  round=4, active_seconds=600, critic_seconds=1200)
        st.update(over)
        rounds._save(self.folder, rounds.STATE, st)
        return st

    def test_extend_legacy_no_gain_below_axis_floor_preserves_history_and_counters(self):
        self.record()
        led = rounds.ledger(self.folder)
        for item in led["items"]:
            if not item.get("medium"):
                item["status"] = "fixed"  # the score alone, not an open major defect, holds the floor
        rounds._save(self.folder, rounds.LEDGER, led)
        before = self.legacy_stop()
        after = rounds.extend(self.folder, 30, now=99999)
        self.assertEqual((after["status"], after["round"], after["best_round"], after["no_gain"]),
                         ("running", 4, 1, 2))
        self.assertNotIn("stop", after)
        self.assertEqual(after["limit_seconds"], 9000)
        self.assertEqual(after["active_seconds"], 600)
        self.assertEqual(after["last_step_at"], 99999)
        self.assertEqual(after["history"], before["history"])
        self.assertIn("Resumed legacy no-gain stop below the masterpiece floor", after["extension_reason"])
        self.assertIn("proportions", after["extension_reason"])
        self.assertIn("Resumed legacy", rounds.status(self.folder, now=99999))
        self.assertIn("round cap and time ceiling still apply", (self.folder / rounds.LOG).read_text())
        e = self.record(win=False)
        self.assertIsNone(e["stop"])  # no-gain stays >= 2, but the floor still prevents that stop
        self.assertTrue(e["floor_continues"])

    def test_extend_legacy_no_gain_with_major_defect_but_no_low_major_axis(self):
        scores = dict.fromkeys(tiers.CRITERIA, 3)
        scores["composition"] = 2
        defects = [{"rank": 1, "severity": "major", "criterion": "composition", "parts": ["body"],
                    "problem": "important feature clipped", "fix": "frame the whole feature"}]
        self.record(scores=scores, defects=defects)
        self.legacy_stop(tier="timeboxed")
        st = rounds.extend(self.folder, 10)
        self.assertEqual(st["status"], "running")
        self.assertIn("open major defects: D1", st["extension_reason"])

    def test_extend_refuses_correct_no_gain_stop_and_all_three_stop(self):
        fine = dict(scores=dict({k: 3 for k in tiers.CRITERIA}, composition=2), defects=[
            {"rank": 1, "severity": "minor", "criterion": "composition", "parts": ["body"],
             "problem": "slightly off centre", "fix": "frame it"}])
        self.record(scores=fine["scores"], defects=fine["defects"])
        self.record(win=False, scores=fine["scores"], defects=fine["defects"])
        e = self.record(win=False, scores=fine["scores"], defects=fine["defects"])
        self.assertIn("did not beat", e["stop"])
        self.assertIn("Masterpiece floor: met", rounds.report(self.folder))
        before = (self.folder / rounds.STATE).read_bytes()
        with self.assertRaisesRegex(rounds.RoundsError, "more time does not change"):
            rounds.extend(self.folder, 30)
        self.assertEqual((self.folder / rounds.STATE).read_bytes(), before)
        st = rounds.state(self.folder)
        st.update(status="running", no_gain=0)
        rounds._save(self.folder, rounds.STATE, st)
        done = tuple(i["id"] for i in rounds.ledger(self.folder)["items"] if not i.get("medium"))
        e = self.record(scores=dict.fromkeys(tiers.CRITERIA, 3), fixed=done, critic_model="gemini-4-hydrogen")
        self.assertEqual(e["stop"], "every criterion at 3 (critic: gemini-4-hydrogen)")   # one critic, one family
        with self.assertRaisesRegex(rounds.RoundsError, "more time does not change"):
            rounds.extend(self.folder, 30)

    def test_extend_legacy_no_gain_does_not_override_unbounded_stop_or_cap(self):
        self.record()
        for over, message in [({"tier": "unbounded"}, "more time does not change"),
                              ({"max_rounds": 3}, "round cap is already reached")]:
            with self.subTest(over=over):
                st = self.legacy_stop()
                st.update(tier="masterpiece", max_rounds=12)
                st.update(over)
                rounds._save(self.folder, rounds.STATE, st)
                before = (self.folder / rounds.STATE).read_bytes()
                with self.assertRaisesRegex(rounds.RoundsError, message):
                    rounds.extend(self.folder, 30)
                self.assertEqual((self.folder / rounds.STATE).read_bytes(), before)

    def test_extend_requires_enough_time_and_counts_critic_only_in_timeboxed(self):
        self.record()
        self.legacy_stop(tier="timeboxed", active_seconds=7000, critic_seconds=1000)
        with self.assertRaisesRegex(rounds.RoundsError, "still exhausted"):
            rounds.extend(self.folder, 1)
        st = rounds.extend(self.folder, 20)
        self.assertEqual(st["limit_seconds"], 8400)
        self.legacy_stop(tier="masterpiece", active_seconds=7000, critic_seconds=100000, limit_seconds=7200)
        self.assertEqual(rounds.extend(self.folder, 1)["status"], "running")

    def test_below_floor_cap_reports_budget_not_completion_even_without_no_gain(self):
        st = rounds.state(self.folder)
        st["max_rounds"] = 2
        rounds._save(self.folder, rounds.STATE, st)
        self.record()
        e = self.record()  # pairwise wins throughout: the cap must still report the low score
        self.assertIn("2-round cap", e["stop"])
        self.assertFalse(e["floor_continues"])
        for text in (rounds.summary(e), rounds.report(self.folder), rounds.status(self.folder),
                     (self.folder / rounds.LOG).read_text()):
            self.assertIn("Masterpiece floor: NOT MET", text)
            self.assertIn("Budget exhausted, not masterpiece completion", text)
            self.assertIn("proportions", text)
            self.assertNotIn("rounds and time remain", text)
        with self.assertRaises(rounds.RoundsError):
            rounds.extend(self.folder, 60)

    def test_a_winning_all_three_stops_even_with_an_open_major_defect_as_in_13(self):
        # the owner's decision (1 Dec 2026): the quality stop is fully 1.3's; the floor holds back only the
        # two-rounds-without-a-win stop
        st = rounds.state(self.folder)
        st["max_rounds"] = 2
        rounds._save(self.folder, rounds.STATE, st)
        defects = [{"rank": 1, "severity": "major", "criterion": "assembly", "parts": ["body"],
                    "problem": "A major assembly defect remains", "fix": "Repair the support order"}]
        first = self.record(scores=dict.fromkeys(tiers.CRITERIA, 3), defects=defects)
        self.assertEqual(first["stop"], "every criterion at 3 (critic: not recorded)")
        self.assertEqual(rounds.state(self.folder)["status"], "stopped")
        text = rounds.summary(first)
        self.assertIn("Masterpiece floor: NOT MET — open major defects: ", text)
        self.assertNotIn("Budget exhausted", text)
        self.assertNotIn("no major axis", text)

    def test_the_floor_is_named_once_and_the_report_keeps_its_blank_lines(self):
        st = rounds.state(self.folder)
        st["max_rounds"] = 2
        rounds._save(self.folder, rounds.STATE, st)
        self.record()
        self.record()
        for text in (rounds.status(self.folder), rounds.report(self.folder), (self.folder / rounds.LOG).read_text()):
            self.assertIn("Masterpiece floor: NOT MET — round 2 is below 3 on proportions; open major defects: D1", text)
            self.assertNotIn("NOT MET — the masterpiece floor", text)
        lines = rounds.report(self.folder).splitlines()
        at = next(i for i, x in enumerate(lines) if x.startswith("Masterpiece floor:"))
        self.assertTrue(lines[at - 2].startswith("Best: round"))
        self.assertEqual((lines[at - 1], lines[at + 1]), ("", ""))
        self.assertTrue(lines[at + 2].startswith("| round |"))

    def test_report_survives_a_missing_checkpoint(self):
        self.record()
        self.record()
        kept = rounds._round_dir(self.folder, 1) / "round.json"
        os.chmod(kept, stat.S_IWRITE | stat.S_IREAD)   # recorded read-only: Windows deletes it only when writable
        kept.unlink()
        text = rounds.report(self.folder)
        self.assertIn("Missing since recording (the run kept the answer as recorded): round 1's round.json", text)

    def test_the_summary_says_why_the_floor_holds_the_no_gain_stop(self):
        self.record()
        e = None
        for _ in range(2):
            e = self.record(win=False)
        self.assertIsNone(e["stop"])
        self.assertTrue(e["floor_continues"])
        self.assertIn("Not stopped: the masterpiece floor: round 1 is below 3 on", rounds.summary(e))

    def test_no_gain_floor_does_not_override_either_time_ceiling(self):
        for tier in ("masterpiece", "timeboxed"):
            with self.subTest(tier=tier):
                st = rounds.state(self.folder)
                st.update(tier=tier, status="running", active_seconds=7200 if tier == "masterpiece" else 100,
                          critic_seconds=7200, no_gain=0)
                rounds._save(self.folder, rounds.STATE, st)
                e = self.record()
                self.assertIn("ceiling", e["stop"])
                self.assertIn("Masterpiece floor: NOT MET", rounds.summary(e))
                self.assertNotIn("rounds and time remain", e["floor"])

    def test_record_persists_sidecar_and_regeneration_keeps_timeline(self):
        self.record()
        self.record(win=False)
        full = rounds.state(self.folder)
        sidecar = rounds.history_path(self.path)
        saved = json.loads(sidecar.read_text())
        expected = rounds.timeline(full)
        self.assertEqual(saved, {"format": "construct-round-history", "version": 1,
                                 "tier": "masterpiece", "rounds": expected, "run": "."})   # the run's folder, for the gate
        self.doc = {k: v for k, v in self.doc.items() if k != "authoring"}
        self.path.write_text(json.dumps(self.doc))  # a generator removes all authoring metadata
        before = self.path.read_bytes()
        loaded = rounds.with_history(self.doc, self.path)
        self.assertEqual(loaded["authoring"]["rounds"], expected)
        self.assertNotIn("authoring", self.doc)  # the overlay is in-memory only
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(rounds.state(self.folder)["history"], full["history"])
        self.assertEqual(loaded["authoring"]["tier"], "masterpiece")
        errors = [d["code"] for d in diagnose.diagnose(loaded)["diagnostics"] if d["severity"] == "error"]
        self.assertEqual(errors, ["research"])   # the overlay says "skipped": a generator keeps its research record
        geo = scene.compile_scene(loaded)
        self.assertEqual(geo["provenance"]["authoring"]["rounds"], expected)
        html, _ = render.build_html(geo)
        self.assertIn(expected[0]["summary"], html)
        self.assertNotIn("rounds", critic.blind_scene(loaded)["authoring"])

    def test_sidecar_wins_over_stale_embedded_history_but_preserves_other_authoring(self):
        self.record()
        doc = dict(self.doc, authoring={"tier": "masterpiece", "research": "not_needed",
                                      "next": ["keep this"], "rounds": []})
        loaded = rounds.with_history(doc, self.path)
        self.assertEqual(loaded["authoring"]["rounds"], rounds.timeline(rounds.state(self.folder)))
        self.assertEqual(loaded["authoring"]["next"], ["keep this"])
        self.assertEqual(loaded["authoring"]["research"], "not_needed")
        self.assertEqual(doc["authoring"]["rounds"], [])

    def test_legacy_state_recovers_history_only_for_its_exact_scene(self):
        self.record()
        rounds.history_path(self.path).unlink()
        st = rounds.state(self.folder)
        # Early records may lack optional timeline details.
        st["history"][0].pop("baseline")
        st["history"][0].pop("changes")
        st["history"][0].pop("minutes")
        rounds._save(self.folder, rounds.STATE, st)
        self.assertEqual(rounds.with_history(self.doc, self.path)["authoring"]["rounds"], rounds.timeline(st))
        self.assertIs(rounds.with_history(self.doc, self.folder / "unrelated.json"), self.doc)
        self.assertIs(rounds.with_history(self.doc, self.folder / "checkpoints" / "round-01" / "scene.json"), self.doc)
        self.assertFalse(rounds.history_path(self.path).exists())  # reading a legacy run does not write it

    def test_embedded_only_legacy_scene_is_unchanged_and_sidecar_is_portable(self):
        self.record()
        dest = self.folder / "copied"
        dest.mkdir()
        target = dest / "renamed.json"
        target.write_text(json.dumps(self.doc))
        embedded = json.loads(self.path.read_text())
        self.assertIs(rounds.with_history(embedded, target), embedded)
        shutil.copyfile(rounds.history_path(self.path), rounds.history_path(target))
        self.assertEqual(rounds.with_history(self.doc, target)["authoring"]["rounds"],
                         rounds.timeline(rounds.state(self.folder)))

    def test_separate_run_folder_and_record_without_scene_rewrite_still_save_sidecar(self):
        run = self.folder / "separate-run"
        source = self.folder / "generated" / "other.json"
        source.parent.mkdir()
        source.write_text(json.dumps(self.doc))
        rounds.start(source, folder=run)
        before = source.read_bytes()
        _check_in(run, self.doc)
        rounds.record(run, _round_answer(run, 1), compact=False)
        self.assertEqual(source.read_bytes(), before)
        self.assertTrue(rounds.history_path(source).is_file())
        self.assertEqual(rounds.with_history(self.doc, source)["authoring"]["rounds"],
                         rounds.timeline(rounds.state(run)))

    def test_invalid_sidecar_fails_with_diagnostic_instead_of_silently_losing_history(self):
        path = rounds.history_path(self.path)
        for value in ([1], {"format": "wrong", "version": 1},
                      {"format": "construct-round-history", "version": 1, "rounds": [{"round": 1, "result": "invented"}]}):
            with self.subTest(value=value):
                path.write_text(json.dumps(value))
                with self.assertRaisesRegex(rounds.RoundsError, "round history"):
                    rounds.with_history(self.doc, self.path)
        path.write_text("{broken")
        with self.assertRaisesRegex(rounds.RoundsError, "cannot read round history"):
            rounds.with_history(self.doc, self.path)

    def test_full_state_history_is_not_truncated_to_page_limit(self):
        st = rounds.state(self.folder)
        st["history"] = [{"round": i, "kept": True, "baseline": i == 1, "minutes": 1, "changes": [],
                          "requests": ["round %d" % i]} for i in range(1, 46)]
        rounds._save(self.folder, rounds.STATE, st)
        rounds._save_history(self.folder, st)
        self.assertEqual(len(rounds.state(self.folder)["history"]), 45)
        compact = rounds.with_history(self.doc, self.path)["authoring"]["rounds"]
        self.assertEqual(len(compact), 40)
        self.assertEqual((compact[0]["round"], compact[-1]["round"]), (6, 45))


if __name__ == "__main__":
    unittest.main()


class LeanRound(unittest.TestCase):
    """Finding 52: a member's round starts a fresh builder session from a short brief (what the round must fix, the
    ledger items, the paths and the steps; never the history), reads the scene in slices and check in summary. The
    rules are the run's: at most four items, a fresh blind critic, the stop rules."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")
        rounds.start(self.path, folder=self.folder, now=100)
        _check_in(self.folder, self.doc)
        rounds.record(self.folder, _round_answer(self.folder, 1, win=True), self.path, compact=False)

    def test_the_brief_names_at_most_four_items_the_paths_and_the_steps_and_no_history(self):
        from . import brief
        led = rounds.ledger(self.folder)
        ids = [i["id"] for i in led["items"]]
        for k in range(6):   # more open items than a round may take
            led["items"].append({"id": "D%d" % (90 + k), "title": "item %d" % k, "criterion": "depth", "severity": "minor",
                                 "parts": [self.doc["parts"][0]["id"]], "fix": "fix %d" % k, "first_round": 1,
                                 "status": "open", "rounds_attempted": 0, "history": ["r01 new: item %d" % k]})
        rounds._save(self.folder, rounds.LEDGER, led)
        text = brief.write(self.folder).read_text()
        work = brief.items(rounds.ledger(self.folder))
        self.assertEqual(len(work), rounds.MAX_ITEMS)
        for i in work:
            self.assertIn("**%s**" % i["id"], text)
        self.assertEqual(sum(text.count("- **%s**" % i["id"]) for i in rounds.ledger(self.folder)["items"]), rounds.MAX_ITEMS)
        self.assertIn("rounds parts", text)
        self.assertIn("check %s --summary" % self.path.resolve(), text)
        self.assertIn("ONE fresh critic", text)
        self.assertIn("never open a render in this session", text)
        self.assertNotIn("r01 new", text)              # the items' history stays in the ledger
        self.assertLess(len(text), 6000)               # short: a page, not a history
        self.assertTrue(ids)

    def test_record_writes_the_next_rounds_brief_and_status_points_to_it(self):
        import contextlib, io
        from .__main__ import main
        _check_in(self.folder, self.doc)
        ans = self.folder.parent / (self.folder.name + "-answer.json")
        self.addCleanup(lambda: ans.unlink(missing_ok=True))
        ans.write_text(json.dumps(_round_answer(self.folder, 2, win=True)), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["rounds", "record", str(ans), "--dir", str(self.folder), "--keep-renders"])
        self.assertIn("brief: ", out.getvalue())
        self.assertTrue((self.folder / "brief.md").read_text().startswith("# Round 3 brief"))
        self.assertIn("brief.md", rounds.status(self.folder))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["rounds", "parts", "--dir", str(self.folder), "--index"])
        self.assertEqual(len(out.getvalue().splitlines()), len(self.doc["parts"]))

    def test_parts_reads_the_scene_in_slices(self):
        from . import brief
        first = self.doc["parts"][0]["id"]
        rows = brief.parts(self.folder, ids=[first])
        self.assertEqual(json.loads(rows[0])["id"], first)
        self.assertEqual(len(brief.parts(self.folder, index=True)), len(self.doc["parts"]))
        self.assertIn("not in the scene: nope", brief.parts(self.folder, ids=["nope"])[-1])
        with self.assertRaises(rounds.RoundsError):
            brief.parts(self.folder, item="D999")

    def test_check_summary_keeps_errors_and_solid_view_warnings_whole_and_counts_the_rest(self):
        from . import audit, studio
        report = {"ok": True, "stats": {"lines": 1, "triangles": 2, "instances": 3, "points": 0}, "diagnostics":
                  [{"severity": "warning", "code": "tiny", "path": "$.parts[%d]" % k, "message": "p%d is tiny" % k,
                    "hint": "make it bigger"} for k in range(40)] +
                  [{"severity": "warning", "code": "open-roof", "path": "$.parts[1]", "message": "roof is open", "hint": "close it"},
                   {"severity": "error", "code": "bad", "path": "$.parts[2]", "message": "broken"}]}
        s = studio.check_summary(report)
        self.assertEqual(s["counted"]["tiny"]["count"], 40)
        self.assertEqual(len(s["counted"]["tiny"]["examples"]), 3)
        self.assertEqual([a["code"] for a in s["answer"]], ["open-roof"])
        self.assertIn("open-roof", audit.SOLID_VIEW_CODES)
        self.assertEqual(s["errors"][0]["message"], "broken")
        self.assertEqual(s["hints"]["tiny"], "make it bigger")
        self.assertLess(len(json.dumps(s)), len(json.dumps(report)) / 4)


class LeanRoundOutputs(unittest.TestCase):
    def test_check_summary_counts_the_warnings_defects_md_answers(self):
        from . import studio
        report = {"ok": True, "stats": None, "diagnostics": [
            {"severity": "warning", "code": "tiny", "path": "$.parts[1]", "message": "knob: is 1% of the object's size"},
            {"severity": "warning", "code": "open-roof", "path": "$.parts[2]", "message": "roof-north: open to the side"},
            {"severity": "warning", "code": "tiny", "path": "$.parts[3]", "message": "screw: is 0.5% of the object's size"}]}
        s = studio.check_summary(report, reasons={"knob": "small on purpose", "roof-north (open-roof)": "a loggia"})
        self.assertEqual(s["answered"], {"tiny": 1, "open-roof": 1})
        self.assertEqual(s["answer"], [])
        self.assertEqual(s["counted"]["tiny"]["count"], 1)   # the screw has no reason yet

    def test_the_brief_maps_its_items_parts_and_steers_the_edit(self):
        from . import brief
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name); path = folder / "scene.json"
        doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
        path.write_text(json.dumps(doc), encoding="utf-8")
        rounds.start(path, folder=folder, now=100)
        _check_in(folder, doc)
        rounds.record(folder, _round_answer(folder, 1, win=True), path, compact=False)
        led = rounds.ledger(folder)
        led["items"].append({"id": "D90", "title": "t", "criterion": "depth", "severity": "major", "parts": [doc["parts"][0]["id"]],
                             "fix": "f", "first_round": 1, "status": "open", "rounds_attempted": 0, "history": []})
        rounds._save(folder, rounds.LEDGER, led)
        text = brief.text(folder)
        self.assertIn("## Where the items' parts sit", text)
        self.assertIn("`%s` (D90;" % doc["parts"][0]["id"], text)
        self.assertIn("construct_edit", text)
        self.assertIn("Never rewrite scene.json with a script", text)
        self.assertIn('toolsets ["vision"]', text)
        self.assertIn("do not read the engine's source", text)
        self.assertIn("--summary`, then look", text)


class LikenessGate(unittest.TestCase):
    """Stage 2, part 2: compare each round for each traced view; the outline lock; the masterpiece mark (not set
    until derived from tests)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")
        rounds.start(self.path, folder=self.folder, now=100)
        # the shipped mark and lock are None until derived from tests; these tests set example values to test the
        # mechanism (test_uncalibrated_measures_and_gates_nothing covers the shipped state)
        from unittest import mock
        from . import compare
        for name, value in (("MASTERPIECE_MARK", (0.92, 0.010)), ("LOCK_IOU", 0.01), ("LOCK_EDGE", 0.002)):
            p = mock.patch.object(compare, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_uncalibrated_measures_and_gates_nothing(self):
        from unittest import mock
        from . import compare
        with mock.patch.object(compare, "MASTERPIECE_MARK", None), mock.patch.object(compare, "LOCK_IOU", None), \
                mock.patch.object(compare, "LOCK_EDGE", None):
            side = lambda iou: [{"view": "side", "trace": "t.json", "iou": iou, "edge": 0.012, "edge_p95": 0.02,
                                 "mark": None}]
            self.record(side(0.95))
            e = self.record(side(0.80))   # a big loss of shape: measured, but no lock until calibrated
            self.assertTrue(e["kept"])
            self.assertEqual(rounds.state(self.folder)["history"][-1]["likeness"][0]["iou"], 0.80)
            done = tuple(i["id"] for i in rounds.ledger(self.folder)["items"] if not i.get("medium"))
            e = self.record(side(0.80), scores=dict.fromkeys(tiers.CRITERIA, 3), fixed=done)
            self.assertIsNone(e.get("likeness_gate"))
            self.assertIn("not set yet", compare.mark_text())

    def record(self, views, win=True, **kwargs):
        st = rounds.state(self.folder)
        _check_in(self.folder, self.doc)
        rd = Path(self.folder, "checkpoints", "round-%02d" % st["round"])
        rounds._save(rd, "likeness.json", {"views": views, "skipped": [], "mark": [0.92, 0.01], "provisional": True})
        return rounds.record(self.folder, _round_answer(self.folder, st["round"], win=win, **kwargs), self.path,
                             compact=False)

    def test_a_round_that_undoes_the_shape_is_not_accepted_as_best(self):
        side = lambda iou, edge, mark=True: [{"view": "side", "trace": "traces/side.json", "iou": iou, "edge": edge,
                                              "edge_p95": edge * 2, "mark": mark}]
        e = self.record(side(0.95, 0.008))
        self.assertTrue(e["kept"])
        st = rounds.state(self.folder)
        self.assertEqual(st["likeness_lock"]["side"]["iou"], 0.95)
        self.assertEqual(st["history"][-1]["likeness"][0]["iou"], 0.95)   # in state.json, each round
        e = self.record(side(0.945, 0.009))   # within the lock: kept
        self.assertTrue(e["kept"])
        e = self.record(side(0.93, 0.008))    # 0.02 IoU lost: the critic's pick is recorded, the best stays
        self.assertFalse(e["kept"])
        self.assertIn("outline lock", e["outline_lock"])
        self.assertEqual(rounds.state(self.folder)["best_round"], 2)
        self.assertIn("Not accepted as best", rounds.summary(e))
        self.assertIn("reverted by the outline lock", (self.folder / rounds.LOG).read_text())
        e = self.record(side(0.95, 0.0105))   # outline distance up 0.25 points: also locked
        self.assertFalse(e["kept"])
        from . import metrics
        self.assertEqual([r["round"] for r in metrics.measure(self.folder)["likeness"]], [1, 2, 3, 4])

    def test_a_masterpiece_meets_the_mark_before_it_stops(self):
        below = [{"view": "side", "trace": "t.json", "iou": 0.90, "edge": 0.012, "edge_p95": 0.02, "mark": False}]
        self.record(below)
        done = tuple(i["id"] for i in rounds.ledger(self.folder)["items"] if not i.get("medium"))
        e = self.record(below, scores=dict.fromkeys(tiers.CRITERIA, 3), fixed=done)
        self.assertIsNone(e["stop"])
        self.assertIn("likeness mark", e["likeness_gate"])

    def test_compare_measures_each_traced_view(self):
        from . import compare, tracephoto
        from .test_evidence import body_png
        with tempfile.TemporaryDirectory() as t:
            proj = Path(t)
            (proj / "dossier" / "photos").mkdir(parents=True)
            (proj / "dossier" / "photos" / "body.png").write_bytes(body_png())
            doc, _ = tracephoto.trace(proj / "dossier" / "photos" / "body.png", reference={"view": "front"},
                                      photo_name="dossier/photos/body.png")
            (proj / "traces").mkdir()
            (proj / "traces" / "body.json").write_text(json.dumps(doc))
            from . import trace as trace_mod
            fitted = trace_mod.fit(doc, "height=0.5", trace_file="traces/body.json", points=120)
            s = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
            s["parts"] = [dict(s["parts"][0], id="body", shape={"type": "extrude", "profile": fitted["profile"],
                                                               "height": 0.05, "axis": "z"},
                               basis=fitted["part"]["basis"])]
            rows, skipped = compare.likeness(s, proj)
            self.assertEqual(skipped, [])
            self.assertEqual(rows[0]["view"], "front")
            self.assertGreater(rows[0]["iou"], 0.92)
            self.assertTrue(rows[0]["mark"])
            self.assertTrue(rows[0]["overlay"].startswith(b"\x89PNG"))
            self.assertEqual(rows[0]["photo"].name, "body.png")
            one, rd = proj / "pk", proj / "rd"
            one.mkdir(), rd.mkdir()
            (one / "packet.md").write_text("# part 1\n")
            out = rounds._likeness(s, proj, one, rd)
            self.assertTrue((one / "likeness" / "front-overlay.png").is_file())
            self.assertTrue((one / "likeness" / "front-reference.png").is_file())
            text = (one / "packet.md").read_text()
            self.assertIn("silhouette defect", text)
            self.assertIn("The masterpiece mark", text)
            self.assertEqual(json.loads((rd / "likeness.json").read_text())["views"][0]["view"], out["views"][0]["view"])
            # a coarse outline (a few dozen of the trace's points) is warned; the fit's 120 is not
            from . import audit as audit_mod
            warn = lambda sc: [w["code"] for w in audit_mod.audit(sc, scene.compile_scene(sc), base=proj)["warnings"]]
            self.assertNotIn("outline-coarse", warn(s))
            coarse = trace_mod.fit(doc, "height=0.5", points=24)["profile"]
            s["parts"][0]["shape"]["profile"] = coarse
            self.assertIn("outline-coarse", warn(s))
            self.assertEqual(compare.THRESHOLDS["object"], (0.80, 0.025))   # check's own thresholds stay


class CriticStrength(unittest.TestCase):
    """A weak or unrecorded critic is a warning only (owner, 30 Nov): its winning all-3 stops the run, named; the
    round, its summary and `check` say it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")
        rounds.start(self.path, folder=self.folder, now=100)

    def record(self, model, **kw):
        n = rounds.state(self.folder)["round"]
        _check_in(self.folder, self.doc)
        return rounds.record(self.folder, _round_answer(self.folder, n, **kw), self.path, compact=False,
                             critic_model=model)

    def test_the_weak_list_is_one_configurable_list_of_words(self):
        from unittest import mock
        self.assertEqual([tiers.critic_strength(m) for m in ("gemini-2.5-flash", "GPT-4o-Mini", "vendor/m:free",
                                                             "claude-haiku-4-5", "gemini-4-hydrogen", "claude-opus-5-5", "")],
                         ["weak", "weak", "weak", "weak", "strong", "strong", "unknown"])
        with mock.patch.dict("os.environ", {tiers.WEAK_CRITICS_ENV: "hydrogen"}):
            self.assertEqual(tiers.critic_strength("gemini-4-hydrogen"), "weak")
            self.assertEqual(tiers.critic_strength("gpt-4o-mini"), "strong")

    def all3(self):
        done = tuple(i["id"] for i in rounds.ledger(self.folder)["items"] if not i.get("medium"))
        return dict(scores=dict.fromkeys(tiers.CRITERIA, 3), fixed=done)

    def test_a_single_family_run_stops_on_a_winning_all_3(self):
        self.record("claude-opus-5-5")
        e = self.record("claude-opus-5-5", **self.all3())
        self.assertEqual(e["stop"], "every criterion at 3 (critic: claude-opus-5-5)")
        self.assertNotIn("critic_note", e)
        self.assertNotIn("awaiting_confirmation", rounds.state(self.folder))
        self.assertIn("STOP: every criterion at 3 (critic: claude-opus-5-5)", rounds.summary(e))
        self.assertIn("The critic (claude-opus-5-5) asks", rounds.summary(e))
        log = (self.folder / rounds.LOG).read_text()
        self.assertIn("Critic: claude-opus-5-5.", log)
        self.assertIn("**Stopped: every criterion at 3 (critic: claude-opus-5-5).**", log)

    def test_a_weak_critics_winning_all_3_stops_with_the_warning_recorded(self):
        self.record("claude-opus-5-5")
        e = self.record("gemini-2.5-flash", **self.all3())
        self.assertEqual(e["stop"], "every criterion at 3 (critic: gemini-2.5-flash)")
        self.assertEqual(e["critic_strength"], "weak")
        self.assertIn("small or free model, on the weak list: a warning only", e["critic_note"])
        self.assertIn("Note: the critic (gemini-2.5-flash) is a small or free model", rounds.summary(e))
        self.assertIn("Critic: gemini-2.5-flash (the critic (gemini-2.5-flash) is a small or free model",
                      (self.folder / rounds.LOG).read_text())
        # the scene carries the model the round recorded; check warns on a weak or unrecorded one, never blocks
        from . import audit as audit_mod
        sc = json.loads(self.path.read_text())
        self.assertEqual(sc["authoring"]["critic"]["model"], "gemini-2.5-flash")
        codes = lambda s: [w["code"] for w in audit_mod.audit(s, scene.compile_scene(s))["warnings"]]
        self.assertIn("critic-weak", codes(sc))
        sc["authoring"]["critic"]["model"] = "claude-opus-5-5"
        self.assertNotIn("critic-weak", codes(sc))
        del sc["authoring"]["critic"]["model"]
        self.assertIn("critic-unknown", codes(sc))

    def test_an_unrecorded_critics_all_3_stops_and_says_so(self):
        self.record(None)
        e = self.record(None, **self.all3())
        self.assertEqual(e["stop"], "every criterion at 3 (critic: not recorded)")
        self.assertEqual(e["critic_strength"], "unknown")
        self.assertIn("Note: the critic's model is not recorded", rounds.summary(e))

    def test_a_wait_saved_by_an_earlier_build_is_released(self):
        self.record("claude-opus-5-5")
        st = rounds.state(self.folder)   # what the old rule saved after an all-3, in a run that never asked for it
        st["awaiting_confirmation"] = {"round": 1, "families": ["anthropic"]}
        rounds._save(self.folder, rounds.STATE, st)
        self.assertIn("the next recorded round settles it", rounds.status(self.folder))
        e = self.record("claude-opus-5-5", **self.all3())   # the same family again: under the old rule, a wait
        self.assertEqual(e["stop"], "every criterion at 3 (critic: claude-opus-5-5)")
        self.assertTrue(e["released"])
        self.assertNotIn("awaiting_confirmation", rounds.state(self.folder))
        self.assertIn("was released", rounds.summary(e))


class RoundStop(unittest.TestCase):
    """`rounds stop` closes a run its budget ran out on mid-round (the critic never judged the round), or one the
    person ends; the best round stays the result and the round in flight is not judged."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")
        rounds.start(self.path, folder=self.folder, now=100)
        _check_in(self.folder, self.doc)
        rounds.record(self.folder, _round_answer(self.folder, 1), self.path, compact=False)   # round 1, the best

    def edit(self, **st_over):
        """Round 2 in flight: the scene edited and its packet issued, then the clocks set as the test needs."""
        doc = json.loads(json.dumps(self.doc))
        doc["title"] = "Test, edited"
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        rounds.change(self.folder, "D1", "lowered it")
        _check_in(self.folder, doc)
        return self.set(**st_over)

    def set(self, **over):
        st = rounds.state(self.folder)
        st.update(over)
        rounds._save(self.folder, rounds.STATE, st)
        return st

    def log(self):
        return (self.folder / rounds.LOG).read_text(encoding="utf-8")

    def test_an_exhausted_ceiling_closes_the_run_and_reverts_the_round_in_flight(self):
        before = self.edit(active_seconds=7300.0, critic_seconds=50.0)
        led = rounds.ledger(self.folder)
        self.assertNotEqual(tiers.critic_hash(json.loads(self.path.read_text())),
                            tiers.critic_hash(json.loads((self.folder / "checkpoints/round-01/scene.json").read_text())))
        st, msg = rounds.stop(self.folder)
        self.assertEqual((st["status"], st["stop"]), ("stopped", "the 120-minute ceiling on active time"))
        self.assertEqual(st["stop_command"]["kind"], "budget")
        # the best round stays; the working scene is round 1 again, as a lost round is reverted
        self.assertEqual(st["best_round"], 1)
        self.assertEqual(tiers.critic_hash(json.loads(self.path.read_text())),
                         tiers.critic_hash(json.loads((self.folder / "checkpoints/round-01/scene.json").read_text())))
        # not judged, never a loss or a win: caps, clocks, ledger and history as they were
        for k in ("round", "max_rounds", "limit_seconds", "active_seconds", "critic_seconds", "no_gain", "history"):
            self.assertEqual(st[k], before[k], k)
        self.assertEqual(rounds.ledger(self.folder), led)
        self.assertEqual(st["unjudged"][0]["round"], 2)
        self.assertEqual(st["unjudged"][0]["changes"][0]["ledger"], "D1")
        self.assertIn("Round 2 was in flight (step packet) and was not judged: not a loss or a win; the working "
                      "scene is round 1 again.", msg)
        self.assertIn("STOP: the 120-minute ceiling on active time.", msg)
        self.assertTrue(self.log().rstrip().endswith("**Stopped: the 120-minute ceiling on active time.**"))
        self.assertIn("## Stopped with `rounds stop` (round 02, step packet)", self.log())
        self.assertIn("not judged", rounds.status(self.folder, now=st["last_step_at"]))
        rep = rounds.report(self.folder)
        self.assertIn("Stopped: the 120-minute ceiling on active time.", rep)
        self.assertIn("Round 2 was in flight (step packet) and was not judged", rep)
        self.assertIn("| 1 | baseline |", rep)
        self.assertNotIn("\n| 2 |", rep)
        # a ceiling stop made by `stop` is extended as one made by record; the closed packet is not answered after
        st = rounds.extend(self.folder, 30, now=99999)
        self.assertEqual((st["status"], st["round"], st["step"]), ("running", 2, "authoring"))
        self.assertNotIn("stop_command", st)
        with self.assertRaisesRegex(rounds.RoundsError, "closed unjudged by `rounds stop`"):
            rounds.record(self.folder, _round_answer(self.folder, 2), self.path, compact=False)

    def test_the_timeboxed_ceiling_counts_the_critic_as_record_does(self):
        self.edit(active_seconds=7000.0, critic_seconds=300.0)
        self.assertIsNone(rounds.exhausted(rounds.state(self.folder)))   # masterpiece: active time only
        with self.assertRaisesRegex(rounds.RoundsError, "no budget is exhausted"):
            rounds.stop(self.folder)
        self.set(tier="timeboxed")
        st, _ = rounds.stop(self.folder)
        self.assertEqual(st["stop"], "the 120-minute ceiling on working time, the critic's included")

    def test_the_round_cap_closes_the_run_and_extend_rounds_reopens_it(self):
        self.set(max_rounds=1)
        st, msg = rounds.stop(self.folder)
        self.assertEqual(st["stop"], "the 1-round cap (best: round 1)")
        self.assertNotIn("unjudged", st)   # nothing was in flight: the scene is the best round's, untouched
        self.assertNotIn("not judged", msg)
        self.assertIn("extend --rounds N", msg)
        st = rounds.extend_rounds(self.folder, 2)
        self.assertEqual((st["status"], st["max_rounds"]), ("running", 3))

    def test_without_an_exhausted_budget_it_needs_a_reason(self):
        self.edit()
        before = self.path.read_text()
        with self.assertRaisesRegex(rounds.RoundsError, r"no budget is exhausted.*--reason"):
            rounds.stop(self.folder)
        self.assertEqual(rounds.state(self.folder)["status"], "running")
        self.assertEqual(self.path.read_text(), before)
        self.assertNotIn("Stopped", self.log())

    def test_the_person_may_end_their_run_and_extend_does_not_reopen_it(self):
        self.edit()
        st, msg = rounds.stop(self.folder, "  past the ceiling by my own accounting  ")
        self.assertEqual(st["stop"], "stopped at the person's request: past the ceiling by my own accounting")
        self.assertEqual(st["stop_command"]["kind"], "request")
        self.assertEqual(st["best_round"], 1)
        self.assertIn("the working scene is round 1 again", msg)
        self.assertNotIn("Budget exhausted", rounds.report(self.folder))   # "ceiling" in the reason is not a budget
        with self.assertRaisesRegex(rounds.RoundsError, "do not reopen it"):
            rounds.extend(self.folder, 30)
        with self.assertRaisesRegex(rounds.RoundsError, "do not reopen it"):
            rounds.extend_rounds(self.folder, 2)
        self.assertEqual(rounds.state(self.folder)["status"], "stopped")

    def test_a_paused_run_can_be_stopped(self):
        self.set(status="paused", pause={"kind": "budget", "why": "the 3-round budget", "round": 2, "step": "recorded"})
        st, _ = rounds.stop(self.folder, "done for now")
        self.assertEqual(st["status"], "stopped")
        self.assertNotIn("pause", st)

    def test_status_names_the_stop_when_the_budget_is_exhausted(self):
        st = self.edit(active_seconds=7300.0)
        out = rounds.status(self.folder, now=st["last_step_at"])
        self.assertIn("Budget spent, not stopped: the 120-minute ceiling on active time.", out)
        self.assertIn("stop it with `construct rounds stop`", out)
        self.assertIn("the round in flight is recorded as not judged", out)   # its packet is issued
        self.assertNotIn("Next:", out)
        self.set(active_seconds=60.0)
        self.assertNotIn("exhausted", rounds.status(self.folder, now=st["last_step_at"]))

    # Dresden's neumarkt-13 (7 Dec): left `running` at step `recorded`, its project's budget.json spent, its own round
    # cap and time ceiling not. Here the same shape in small: one judged round, a budget of 1 round, a cap of 12.
    def neumarkt_13(self, changed=False):
        from . import budget
        budget.set_budget(self.folder, rounds=1)
        st = self.set(max_rounds=12)
        self.assertEqual((st["status"], st["step"], st["round"]), ("running", "recorded", 2))
        if changed:   # the working scene changed since round 1 was judged, no change tagged, no packet issued
            doc = json.loads(json.dumps(self.doc))
            doc["title"] = "Test, edited after the round"
            self.path.write_text(json.dumps(doc), encoding="utf-8")
        return st

    def test_a_read_never_changes_a_run_whose_budget_is_spent(self):
        self.neumarkt_13()
        state, log = (self.folder / rounds.STATE).read_bytes(), self.log()
        out = rounds.status(self.folder)
        self.assertIn("Budget spent, not stopped: the round budget of 1 rounds was spent. No round is left to judge; "
                      "stop it with `construct rounds stop` (the best round, 1, stays the result).", out)
        self.assertNotIn("Paused", out)
        self.assertNotIn("Next:", out)
        self.assertEqual((self.folder / rounds.STATE).read_bytes(), state)   # status wrote nothing
        self.assertEqual(self.log(), log)
        rep = rounds.report(self.folder)
        self.assertIn("Best: round 1. Not stopped (running).", rep)
        self.assertNotIn("Stopped:", rep)
        self.assertIn("Budget spent, not stopped: the round budget of 1 rounds was spent.", rep)
        self.assertEqual((self.folder / rounds.STATE).read_bytes(), state)   # report appends to the log only
        self.assertEqual(rounds.state(self.folder)["status"], "running")
        # a run paused at its budget by an earlier engine is not reported as stopped either
        self.set(status="paused", pause={"kind": "budget", "why": "the budget", "round": 2, "step": "recorded"})
        self.assertIn("Not stopped (paused).", rounds.report(self.folder))
        self.assertIn("stop it with `construct rounds stop`", rounds.status(self.folder))

    def test_stop_counts_the_projects_round_budget_as_spent(self):
        self.neumarkt_13()
        st, msg = rounds.stop(self.folder)   # no --reason needed: the budget the person set is spent
        self.assertEqual((st["status"], st["stop"]), ("stopped", "the round budget of 1 rounds was spent"))
        self.assertEqual(st["stop_command"]["kind"], "budget")
        self.assertIn("STOP: the round budget of 1 rounds was spent.", msg)
        self.assertNotIn("person's request", msg)
        self.assertNotIn("extend", msg)   # neither extend reopens a budget.json stop
        self.assertNotIn("unjudged", st)   # nothing was in flight and the scene is the best round's
        self.assertIn("stopped (the round budget of 1 rounds was spent)", rounds.status(self.folder))
        self.assertIn("Stopped: the round budget of 1 rounds was spent.", rounds.report(self.folder))

    def test_a_stop_at_step_recorded_says_the_last_judged_round_stands(self):
        self.neumarkt_13(changed=True)
        st, msg = rounds.stop(self.folder)
        said = ("No round was in flight: round 2 had not begun (step recorded, no packet issued), and the last judged "
                "round, round 1, stands; the working scene, changed since, is round 1 again.")
        self.assertIn(said, msg)
        self.assertNotIn("Round 2 was in flight", msg)
        self.assertEqual(tiers.critic_hash(json.loads(self.path.read_text())),
                         tiers.critic_hash(json.loads((self.folder / "checkpoints/round-01/scene.json").read_text())))
        self.assertIn(said[:-1] + " (closed by `rounds stop`).", rounds.status(self.folder))
        self.assertIn(said[:-1] + " (closed by `rounds stop`).", rounds.report(self.folder))

    def test_a_stopped_run_does_not_offer_its_extension_again(self):
        """The Frauenkirche: extended by a round on its cap, then stopped on the raised cap."""
        self.set(max_rounds=1)
        rounds.stop(self.folder)
        rounds.extend_rounds(self.folder, 1)
        self.assertIn("1 more round at the person's request", rounds.status(self.folder))
        self.set(round=3)
        st, _ = rounds.stop(self.folder)
        self.assertEqual(st["stop"], "the 2-round cap (best: round 1)")
        out = rounds.status(self.folder)
        self.assertNotIn("more round at the person's request", out)
        self.assertIn("active minutes of 120, critic", out)   # the 120 is the author's ceiling, not the critic's
        (self.folder / "build.txt").write_text("written after the stop")   # a build: not a round, not counted
        later = rounds.status(self.folder, now=st["last_step_at"] + 600)
        self.assertIn("; %.1f active minutes of 120," % (st["active_seconds"] / 60), later)   # a stopped clock stands

    def test_a_stopped_run_is_left_as_it_is(self):
        self.edit(active_seconds=7300.0)
        rounds.stop(self.folder)
        st, log = rounds.state(self.folder), self.log()
        again, msg = rounds.stop(self.folder, "once more")
        self.assertEqual(msg, "the run has already stopped (the 120-minute ceiling on active time): nothing to do")
        self.assertEqual(again, st)
        self.assertEqual(self.log(), log)

    def test_stop_over_mcp_and_the_command_line(self):
        from .test_scene import EXAMPLES, McpV2
        doc = json.loads((EXAMPLES / "cd.json").read_text())
        doc.setdefault("authoring", {"tier": "standard", "research": "off"})   # a rounds run needs its research (1.4.6)
        with tempfile.TemporaryDirectory() as d:
            out = McpV2.session(self, [("construct_rounds", {"action": "start", "project": "disc", "document": doc}),
                                       ("construct_rounds", {"action": "stop", "project": "disc"}),
                                       ("construct_rounds", {"action": "stop", "project": "disc",
                                                             "reason": "the owner ends it"}),
                                       ("construct_rounds", {"action": "extend", "project": "disc", "minutes": 30}),
                                       ("construct_rounds", {"action": "stop", "project": "disc"})], workdir=d)
            res = [o["result"]["structuredContent"] for o in out]
            self.assertEqual(res[0]["exit"], 0, res[0])
            self.assertNotEqual(res[1]["exit"], 0)
            self.assertIn("--reason", res[1]["error"])
            self.assertEqual(res[2]["exit"], 0, res[2])
            self.assertTrue(res[2]["stopped"])
            self.assertIn("No round was judged", res[2]["output"])
            self.assertNotEqual(res[3]["exit"], 0)
            self.assertIn("do not reopen it", res[3]["error"])
            self.assertIn("already stopped", res[4]["output"])
            st = json.loads(Path(d, "disc", "state.json").read_text())
            self.assertEqual(st["stop"], "stopped at the person's request: the owner ends it")
        from . import mcp_server
        tool = {x["name"]: x for x in mcp_server.TOOLS}["construct_rounds"]
        self.assertIn("stop", tool["inputSchema"]["properties"]["action"]["enum"])
        self.assertIn("reason", tool["inputSchema"]["properties"])
