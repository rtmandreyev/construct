"""Findings from real masterpiece world runs (December 2026: Golden Lane, 21 constructs; Sedlec Ossuary), each
reproduced here before its fix:

1. a round's checkpoint did not carry a standalone construct's finish map, so its solid renders came out monochrome;
2. `rounds record` overwrote the working scene with the judged checkpoint, so edits made while the critic judged were
   lost (houses 19 to 27's first round-2 packets held pre-fix scenes); a world's lost round put back member
   constructs their own runs had improved since;
3. "the pick contradicts the scores" was said of a round the critic picked but the audit held (house-19 round 2),
   and a genuine contradiction did not say what to do next;
4. a run below the masterpiece floor that stopped winning ground on to the round cap (Sedlec: the pillar's best
   stayed round 3 through round 12): the stuck rule stops it after 5 rounds in a row without a win;
5. a reverted round put back the scene and its artwork but not the construct's finish map, so the lost round's
   colour edits stayed in the working copy, unjudged (Sedlec's pillar: round 10 lost, its crown colour carried into
   round 11);
6. a manual `rounds stop --reason` finished a masterpiece; it never does, whoever asked (owner, 2026-12-17)."""

import json
import tempfile
import time
import unittest
from pathlib import Path

from . import rounds, tiers
from .test_scene import _check_in, _round_answer, researched as base


def _cited(scores):
    """Scores with a defect cited for every criterion below 3, as a valid answer has."""
    return {"scores": scores, "defects": [{"rank": i + 1, "severity": "major" if k in rounds.FLOOR_AXES else "minor",
                                           "criterion": k, "parts": ["body"],
                                           "problem": "weak %s" % k, "fix": "improve it"}
                                          for i, k in enumerate(k for k in tiers.CRITERIA if scores[k] < 3)]}


def _doc(**over):
    return base(subject={"category": "object", "accuracy": "approximate", "synthetic": True}, **over)


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.doc = _doc()
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")

    def start(self, **kw):
        rounds.start(self.path, folder=self.folder, now=100, **kw)

    def round(self, doc, win=True, **kw):
        n = rounds.state(self.folder)["round"]
        _check_in(self.folder, doc, seed=n)
        return rounds.record(self.folder, _round_answer(self.folder, n, win=win, **kw), self.path, compact=False)


class FinishMapInCheckpoint(Run):
    def test_a_constructs_finish_map_goes_into_the_checkpoint(self):
        (self.folder / "scene.materials.json").write_text(json.dumps(
            {"about": "test", "materials": [{"parts": ["body"], "name": "red", "color": "#aa2222", "finish": "paint"}]}),
            encoding="utf-8")
        rd = self.folder / "checkpoints" / "round-01"
        rd.mkdir(parents=True)
        rounds._world_files(self.doc, self.folder, rd, scene_name=self.path.name)   # what `rounds packet` copies
        self.assertTrue((rd / "scene.materials.json").is_file())

    def test_a_map_named_after_the_scene_goes_in_as_the_checkpoints_own(self):
        path = self.folder / "house.json"
        path.write_text(json.dumps(self.doc), encoding="utf-8")
        (self.folder / "house.materials.json").write_text('{"materials": []}', encoding="utf-8")
        rd = self.folder / "ck"
        rd.mkdir()
        rounds._world_files(self.doc, self.folder, rd, scene_name=path.name)
        self.assertEqual((rd / "scene.materials.json").read_text(), '{"materials": []}')


class EditsWhileTheCriticJudges(Run):
    def test_edits_made_after_the_packet_survive_a_won_round(self):
        self.start()
        _check_in(self.folder, self.doc)
        later = _doc(title="Test, fixed while the critic judged")
        self.path.write_text(json.dumps(later), encoding="utf-8")
        e = rounds.record(self.folder, _round_answer(self.folder, 1), self.path, compact=False)
        now = json.loads(self.path.read_text())
        self.assertEqual(now["title"], "Test, fixed while the critic judged")   # never thrown away
        self.assertIn("after the packet", e["after_packet"])
        self.assertTrue((self.folder / "checkpoints" / "round-01" / "after-packet.json").is_file())

    def test_edits_on_a_version_that_lost_are_saved_beside_it(self):
        self.start()
        self.round(self.doc)
        v2 = _doc(title="Test v2")
        _check_in(self.folder, v2, seed=2)
        v3 = _doc(title="Test v3 on top of v2")
        self.path.write_text(json.dumps(v3), encoding="utf-8")
        e = rounds.record(self.folder, _round_answer(self.folder, 2, win=False), self.path, compact=False)
        self.assertEqual(json.loads(self.path.read_text())["title"], "Test")   # the best, as a lost round is reverted
        kept = json.loads((self.folder / "checkpoints" / "round-02" / "after-packet.json").read_text())
        self.assertEqual(kept["title"], "Test v3 on top of v2")
        self.assertIn("after-packet.json", e["after_packet"])

    def test_tags_made_while_the_critic_judges_count_for_the_next_round(self):
        self.start()
        self.round(self.doc)
        _check_in(self.folder, _doc(title="v2"), seed=2)
        rounds.change(self.folder, "D1", "lowered it while the critic judged")
        self.assertEqual(rounds.state(self.folder)["step"], "packet")   # the round in judgement is left as it is
        e = rounds.record(self.folder, _round_answer(self.folder, 2), self.path, compact=False)
        self.assertEqual(e["changes"], [])
        st = rounds.state(self.folder)
        self.assertEqual([c["ledger"] for c in st["changes"]], ["D1"])   # round 3's


class WorldRevertKeepsMembersImproved(unittest.TestCase):
    def test_a_lost_world_round_leaves_a_member_its_own_run_changed(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d)
            member = w / "constructs" / "a" / "scene.json"
            member.parent.mkdir(parents=True)
            member.write_text(json.dumps(_doc(id="a", title="A")), encoding="utf-8")
            world = {"format": "construct-world", "version": 1, "id": "w", "title": "W",
                     "placements": [{"id": "a", "construct": "constructs/a/scene.json"}]}
            path = w / "world.json"
            path.write_text(json.dumps(world), encoding="utf-8")
            run = w / "rounds"
            rounds.start(path, folder=run, now=100)
            _check_in(run, world)
            rounds._world_files(world, w, run / "checkpoints" / "round-01")
            rounds.record(run, _round_answer(run, 1), path, compact=False)
            w2 = dict(world, title="W, moved")
            path.write_text(json.dumps(w2), encoding="utf-8")
            _check_in(run, w2, seed=2)
            rounds._world_files(w2, w, run / "checkpoints" / "round-02")
            member.write_text(json.dumps(_doc(id="a", title="A, improved by its own run")), encoding="utf-8")
            e = rounds.record(run, _round_answer(run, 2, win=False), path, compact=False)
            self.assertEqual(json.loads(member.read_text())["title"], "A, improved by its own run")
            self.assertEqual(json.loads(path.read_text())["title"], "W")   # the world itself went back
            self.assertIn("constructs/a", " ".join(e.get("kept_members") or []))


class StopKeepsUnjudgedWork(Run):
    """1.4.6: canticle-2's world.json grew by 92 placements through `world place` after its best round (round 2), never
    judged; `rounds stop` reset it from 116 placements to 24 without a word. The revert stands (the result is a judged
    round), but what it replaces is kept beside the file first and said."""

    def stop_and_backup(self, path, run, before):
        st, msg = rounds.stop(run, reason="the person ends it", scene_path=path, now=1_800_000_000)
        backups = sorted(path.parent.glob(path.name + ".before-stop-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), before)   # the unjudged file, byte for byte
        self.assertIn(str(backups[0]), msg)
        self.assertEqual(st["stop_command"]["kept_work"]["backup"], str(backups[0]))
        self.assertIn(str(backups[0]), (run / rounds.LOG).read_text())
        return st, msg, backups[0]

    def test_a_world_grown_after_its_best_round_is_kept_and_said(self):
        w = self.folder / "w"
        member = w / "constructs" / "a" / "scene.json"
        member.parent.mkdir(parents=True)
        member.write_text(json.dumps(_doc(id="a", title="A")), encoding="utf-8")
        place = lambda k: {"id": "p%03d" % k, "construct": "constructs/a/scene.json", "at": [k, 0, 0]}
        world = {"format": "construct-world", "version": 1, "id": "w", "title": "W",
                 "placements": [place(k) for k in range(24)]}
        path = w / "world.json"
        path.write_text(json.dumps(world), encoding="utf-8")
        run = w / "rounds"
        rounds.start(path, folder=run, now=100)
        _check_in(run, world)
        rounds._world_files(world, w, run / "checkpoints" / "round-01")
        rounds.record(run, _round_answer(run, 1), path, compact=False)   # round 1, the best: 24 placements
        grown = dict(world, placements=world["placements"] + [place(k) for k in range(24, 116)])   # `world place`
        grown["placements"][0] = dict(grown["placements"][0], at=[0, 0, 5])
        path.write_text(json.dumps(grown), encoding="utf-8")
        member.write_text(json.dumps(_doc(id="a", title="A, edited after the round")), encoding="utf-8")
        before, member_before = path.read_bytes(), member.read_bytes()
        st, msg, backup = self.stop_and_backup(path, run, before)
        self.assertEqual(len(json.loads(path.read_text())["placements"]), 24)   # the best round is the result
        self.assertTrue(st["stop_command"]["restored"])
        self.assertEqual(len(json.loads(backup.read_text())["placements"]), 116)
        self.assertIn("The working world.json had changes no round judged (116 placements where round 1 has 24: "
                      "92 added, 0 removed, 1 changed)", msg)
        self.assertIn("copy it back to carry that work on", msg)
        kept = sorted(member.parent.glob("scene.json.before-stop-*"))   # the member the revert overwrote, kept too
        self.assertEqual([k.read_bytes() for k in kept], [member_before])
        self.assertIn("constructs/a/scene.json as %s" % kept[0].name, msg)
        self.assertEqual(st["stop_command"]["kept_work"]["members"], ["constructs/a/scene.json"])

    def test_a_construct_changed_after_its_best_round_is_kept_and_said(self):
        self.start()
        self.round(self.doc)   # round 1, the best
        later = json.loads(json.dumps(self.doc))
        later["parts"] += [dict(later["parts"][0], id="extra-%d" % k) for k in range(3)]
        self.path.write_text(json.dumps(later), encoding="utf-8")
        before = self.path.read_bytes()
        st, msg, backup = self.stop_and_backup(self.path, self.folder, before)
        self.assertEqual(len(json.loads(self.path.read_text())["parts"]), len(self.doc["parts"]))
        self.assertIn("(%d parts where round 1 has %d: 3 added, 0 removed, 0 changed)" % (
            len(later["parts"]), len(self.doc["parts"])), msg)
        self.assertEqual(backup.name, "scene.json.before-stop-" + time.strftime("%Y%m%d-%H%M%S",
                                                                                time.localtime(1_800_000_000)))

    def test_a_stop_with_nothing_unjudged_keeps_no_copy(self):
        self.start()
        self.round(self.doc)
        st, msg = rounds.stop(self.folder, reason="done", scene_path=self.path)
        self.assertEqual(list(self.folder.glob("*.before-stop-*")), [])
        self.assertNotIn("kept_work", st["stop_command"])
        self.assertNotIn("no round judged", msg)


class PickAndScores(Run):
    def test_a_round_the_audit_held_did_not_lose_the_pick(self):
        self.start()
        self.round(self.doc, **_cited(dict.fromkeys(tiers.CRITERIA, 1)))
        floating = _doc(title="v2")
        floating["parts"].append(dict(floating["parts"][0], id="hover", at=[0, 3, 0]))   # touches nothing: an audit error
        _check_in(self.folder, floating, seed=2)
        e = rounds.record(self.folder, _round_answer(self.folder, 2, win=True, **_cited(dict.fromkeys(tiers.CRITERIA, 2))),
                          self.path, compact=False)
        self.assertTrue(e.get("audit_held"))
        self.assertNotIn("contradiction", e)

    def test_a_genuine_contradiction_says_the_pick_stands_and_what_to_do(self):
        self.start()
        self.round(self.doc, **_cited(dict.fromkeys(tiers.CRITERIA, 1)))
        e = self.round(_doc(title="v2"), win=False, **_cited(dict.fromkeys(tiers.CRITERIA, 2)))
        self.assertIn("lost the pick", e["contradiction"])
        log = (self.folder / rounds.LOG).read_text()
        self.assertIn("The pick stands", log)
        self.assertIn("round 1", log.split("The pick stands")[1].split("\n")[0])


class Stuck(Run):
    def test_five_rounds_without_a_win_below_the_floor_stop_as_stuck(self):
        self.start()
        self.round(self.doc)   # proportions 2: below the floor
        e = None
        for n in range(2, 7):
            e = self.round(_doc(title="try %d" % n), win=False)
            if n < 6:
                self.assertIsNone(e["stop"], "round %d" % n)
        self.assertTrue(e["stop"].startswith("stuck"), e["stop"])
        st = rounds.state(self.folder)
        self.assertEqual((st["status"], st["best_round"]), ("stopped", 1))
        log = (self.folder / rounds.LOG).read_text()
        self.assertIn("not masterpiece completion", log)
        self.assertIn("stronger model", log)
        self.assertIn("stronger model", rounds.report(self.folder))

    def test_the_person_can_reopen_a_stuck_run(self):
        self.start()
        self.round(self.doc)
        for n in range(2, 7):
            self.round(_doc(title="try %d" % n), win=False)
        st = rounds.extend_rounds(self.folder, 3)
        self.assertEqual((st["status"], st["no_gain"]), ("running", 0))
        self.assertGreaterEqual(st["max_rounds"], st["round"] - 1 + 3)

    def test_above_the_floor_two_rounds_without_a_win_still_stop(self):
        self.start()
        top = dict.fromkeys(tiers.CRITERIA, 3)
        top["motion"] = 2   # every major axis at 3: the floor is met (motion is not one)
        self.round(self.doc, **_cited(top))
        self.round(_doc(title="v2"), win=False, **_cited(top))
        e = self.round(_doc(title="v3"), win=False, **_cited(top))
        self.assertEqual(e["stop"], "2 rounds in a row did not beat round 1")


def _map(color):
    return json.dumps({"about": "test", "materials": [{"parts": ["body"], "name": "c", "color": color, "finish": "paint"}]})


class FinishMapOnRevert(Run):
    def packet(self, doc, seed):
        _check_in(self.folder, doc, seed=seed)
        rd = self.folder / "checkpoints" / ("round-%02d" % rounds.state(self.folder)["round"])
        rounds._world_files(doc, self.folder, rd, scene_name=self.path.name)   # what `rounds packet` copies
        return rd

    def test_a_lost_round_puts_the_best_rounds_finish_map_back_and_keeps_the_lost_one(self):
        m = self.folder / "scene.materials.json"
        m.write_text(_map("#c8fbff"), encoding="utf-8")
        self.start()
        self.packet(self.doc, 1)
        rounds.record(self.folder, _round_answer(self.folder, 1), self.path, compact=False)
        m.write_text(_map("#ff00ff"), encoding="utf-8")   # the round-2 colour fix
        rd = self.packet(_doc(title="v2"), 2)
        e = rounds.record(self.folder, _round_answer(self.folder, 2, win=False), self.path, compact=False)
        self.assertEqual(m.read_text(), _map("#c8fbff"))   # round 1's map, as the scene is round 1's
        self.assertEqual((rd / rounds.REVERTED_MAP).read_text(), _map("#ff00ff"))
        self.assertIn(rounds.REVERTED_MAP, e["reverted_map"])

    def test_a_map_named_after_the_scene_is_restored_in_place(self):
        path = self.folder / "house.json"
        path.write_text(json.dumps(self.doc), encoding="utf-8")
        self.path = path
        m = self.folder / "house.materials.json"
        m.write_text(_map("#112233"), encoding="utf-8")
        rounds.start(path, folder=self.folder, now=100)
        self.packet(self.doc, 1)
        rounds.record(self.folder, _round_answer(self.folder, 1), path, compact=False)
        m.write_text(_map("#445566"), encoding="utf-8")
        self.packet(_doc(title="v2"), 2)
        rounds.record(self.folder, _round_answer(self.folder, 2, win=False), path, compact=False)
        self.assertEqual(m.read_text(), _map("#112233"))
        self.assertFalse((self.folder / "scene.materials.json").exists())

    def test_a_won_round_keeps_its_map(self):
        m = self.folder / "scene.materials.json"
        m.write_text(_map("#c8fbff"), encoding="utf-8")
        self.start()
        self.packet(self.doc, 1)
        rounds.record(self.folder, _round_answer(self.folder, 1), self.path, compact=False)
        m.write_text(_map("#00ff00"), encoding="utf-8")
        self.packet(_doc(title="v2"), 2)
        e = rounds.record(self.folder, _round_answer(self.folder, 2), self.path, compact=False)
        self.assertEqual(m.read_text(), _map("#00ff00"))
        self.assertNotIn("reverted_map", e)


class ManualStopIsUnfinished(Run):
    def test_a_stop_at_the_persons_request_never_finishes_a_masterpiece(self):
        self.start()
        self.round(self.doc)
        rounds.stop(self.folder, reason="the person wants it now", scene_path=self.path)
        st = rounds.state(self.folder)
        done, why = rounds.run_verdict(self.folder, st)
        self.assertFalse(done)
        self.assertIn("stopped by request, unfinished", why)
        g = rounds.gate(self.path)
        self.assertFalse(g["finished"])
        self.assertIn("NOT FINISHED", rounds.gate_text(g))


class WorldCheckpointExcludes(Run):
    def test_world_files_deduplicates_and_excludes_artifacts(self):
        member = self.folder / "constructs" / "a"
        (member / "builds" / "old").mkdir(parents=True)
        (member / "review").mkdir(parents=True)
        (member / "checkpoints" / "round-01").mkdir(parents=True)
        (member / "scene.json").write_text(json.dumps(_doc()), encoding="utf-8")
        (member / "builds" / "old" / "construct.html").write_text("x", encoding="utf-8")
        (member / "review" / "hero.png").write_text("x", encoding="utf-8")
        (member / "checkpoints" / "round-01" / "scene.json").write_text("{}", encoding="utf-8")
        (member / "scene.json.before-stop-20261201-000000").write_text("{}", encoding="utf-8")
        wdoc = {"format": "construct-world", "version": 1, "id": "w", "title": "W",
                "placements": [{"id": "p1", "construct": "constructs/a/scene.json"},
                               {"id": "p2", "construct": "constructs/a/scene.json"}]}
        dst = self.folder / "cp"
        dst.mkdir()
        rounds._world_files(wdoc, self.folder, dst, materials=False)
        self.assertTrue((dst / "constructs" / "a" / "scene.json").is_file())
        self.assertFalse((dst / "constructs" / "a" / "builds").exists())
        self.assertFalse((dst / "constructs" / "a" / "review").exists())
        self.assertFalse((dst / "constructs" / "a" / "checkpoints").exists())
        self.assertFalse((dst / "constructs" / "a" / "scene.json.before-stop-20261201-000000").exists())


if __name__ == "__main__":
    unittest.main()
