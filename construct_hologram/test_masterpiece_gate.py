"""The masterpiece gate (rounds.gate): a construct or world asked for in masterpiece mode never reads as finished
until its rounds, judged through `rounds record` and closed by a stop rule, cover the very version delivered.

Two agents asked for "a measured world, in masterpiece mode" delivered whole worlds with no critic round, recorded
as self-reviewed, with round reports written by hand (December 2026); these tests hold the rule that stops it."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from . import rounds, tiers, worldcli
from .__main__ import main as cli
from .test_scene import _check_in, _round_answer, researched as base

HERE = Path(__file__).resolve().parent


def _cli(*argv):
    """(exit code, stdout) of the command line, quietly."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli([str(a) for a in argv])
    return code, out.getvalue() + err.getvalue()


def _stop_by_rule(folder):
    """The run stops as a stop rule stops it (`rounds record` sets this): a stop by request never finishes a
    masterpiece (owner, 2026-12-17)."""
    st = rounds.state(folder)
    st.update(status="stopped", stop="2 rounds in a row did not beat round %s" % st["best_round"])
    rounds._save(folder, rounds.STATE, st)


def _masterpiece(**over):
    doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
    doc["authoring"] = {"tier": "masterpiece", "research": "off", "review_rounds": 0, "outcome": "self-reviewed"}
    doc.update(over)
    return doc


class ConstructGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.doc = _masterpiece()
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")

    def judge(self):
        """One round judged through `rounds record` (round 1, the best)."""
        rounds.start(self.path, folder=self.folder, now=100)
        _check_in(self.folder, self.doc)
        rounds.record(self.folder, _round_answer(self.folder, 1), self.path, compact=False)

    def test_self_reviewed_masterpiece_is_not_finished_and_the_build_says_so(self):
        g = rounds.gate(self.path)
        self.assertTrue(g["required"])
        self.assertFalse(g["finished"])
        self.assertIn("no rounds run", g["missing"][0])
        self.assertIn("rounds start", g["next"][0])
        out = self.folder / "out"
        code, text = _cli("build", self.path, "--out", out)
        self.assertEqual(code, rounds.GATE_EXIT)
        self.assertIn("NOT FINISHED (masterpiece mode)", text)
        self.assertFalse(json.loads((out / "masterpiece.json").read_text())["finished"])
        geo = json.loads((out / "geometry.json").read_text())
        self.assertEqual(geo["provenance"]["authoring"]["outcome"], "unfinished")   # never self-reviewed
        code, text = _cli("check", self.path, "--no-shell")
        self.assertEqual(code, rounds.GATE_EXIT)
        self.assertIn("NOT FINISHED", text)
        code, text = _cli("check", self.path, "--no-shell", "--json")
        self.assertEqual(code, rounds.GATE_EXIT)
        self.assertFalse(json.loads(text)["masterpiece"]["finished"])

    def test_a_rounds_builder_check_summary_is_not_gated(self):
        code, text = _cli("check", self.path, "--no-shell", "--summary")
        self.assertEqual(code, 0)
        self.assertNotIn("NOT FINISHED", text)

    def test_fast_mode_is_not_gated(self):
        self.doc["authoring"]["tier"] = "standard"
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")
        self.assertFalse(rounds.gate(self.path)["required"])
        code, _ = _cli("build", self.path, "--out", self.folder / "out")
        self.assertEqual(code, 0)
        self.assertFalse((self.folder / "out" / "masterpiece.json").exists())

    def test_rounds_start_records_the_mode_in_the_scene(self):
        self.doc["authoring"]["tier"] = "standard"
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")
        before = tiers.critic_hash(self.doc)
        rounds.start(self.path, folder=self.folder, now=100)
        doc = json.loads(self.path.read_text())
        self.assertEqual(doc["authoring"]["tier"], "masterpiece")
        self.assertEqual(tiers.critic_hash(doc), before)   # only the authoring block changed
        self.assertEqual(rounds.gate(self.path)["mode"], "masterpiece")

    def test_a_running_run_is_not_finished(self):
        self.judge()
        g = rounds.gate(self.path)
        self.assertFalse(g["finished"])
        self.assertIn("still running", g["missing"][0])
        self.assertIn("rounds status", g["next"][0])

    def test_a_stopped_run_with_a_judged_round_on_this_version_finishes_it(self):
        self.judge()
        _stop_by_rule(self.folder)
        g = rounds.gate(self.path)
        self.assertTrue(g["finished"], g["missing"])
        self.assertIn("1 judged round", g["subjects"][0]["stop"])
        code, text = _cli("build", self.path, "--out", self.folder / "out")
        self.assertEqual(code, 0)
        self.assertIn("FINISHED (masterpiece)", text)
        geo = json.loads((self.folder / "out" / "geometry.json").read_text())
        self.assertNotEqual(geo["provenance"]["authoring"].get("outcome"), "unfinished")

    def test_a_version_changed_after_the_run_is_not_finished(self):
        self.judge()
        _stop_by_rule(self.folder)
        doc = json.loads(self.path.read_text())
        doc["parts"][0]["shape"]["size"] = [2, 1, 1]
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        g = rounds.gate(self.path)
        self.assertFalse(g["finished"])
        self.assertIn("not the run's best judged round", g["missing"][0])

    def test_a_run_stopped_before_any_judged_round_does_not_count(self):
        rounds.start(self.path, folder=self.folder, now=100)
        rounds.stop(self.folder, reason="ended before a critic")
        g = rounds.gate(self.path)
        self.assertFalse(g["finished"])
        self.assertIn("no round judged", g["missing"][0])

    def test_a_hand_written_history_is_no_round(self):
        self.judge()
        _stop_by_rule(self.folder)
        st = json.loads((self.folder / rounds.STATE).read_text())
        st["history"][0]["answer_sha256"] = "0" * 64   # a verdict nobody recorded
        (self.folder / rounds.STATE).write_text(json.dumps(st), encoding="utf-8")
        self.assertFalse(rounds.gate(self.path)["finished"])

    def test_a_hand_written_round_report_is_named(self):
        (self.folder / "ROUNDS.md").write_text("# Rounds\n\nRound 1: outstanding.\n", encoding="utf-8")
        g = rounds.gate(self.path)
        self.assertEqual(len(g["handwritten"]), 1)
        self.assertTrue(any("written by hand" in m for m in g["missing"]))


class ShippedExamples(unittest.TestCase):
    """A shipped example is finished work, not new work: an unchanged copy checks clean (owner, 2026-12-16); an edit
    changes its critic hash and makes it a new masterpiece, which its own rounds must finish."""

    def test_an_unchanged_copy_of_a_shipped_example_is_finished_and_an_edit_is_not(self):
        src = HERE.parent / "examples" / "braun-sk4-knob" / "scene.json"
        if not src.is_file():
            src = HERE / "examples" / "v2" / "porsche-911-964.json"
        doc = json.loads(src.read_text(encoding="utf-8"))
        self.assertIn(doc["authoring"]["tier"], tiers.ROUNDS)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "scene.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            g = rounds.gate(path)
            self.assertTrue(g["finished"], g["missing"])
            self.assertIn("shipped example", rounds.gate_text(g))
            doc["parts"][0]["at"] = [p + 0.01 for p in doc["parts"][0].get("at", [0, 0, 0])]
            path.write_text(json.dumps(doc), encoding="utf-8")
            g = rounds.gate(path)
            self.assertFalse(g["finished"])
            self.assertIn("NOT FINISHED", rounds.gate_text(g))


class WorldGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.prop = self.root / "prop" / "scene.json"
        self.prop.parent.mkdir()
        self.prop.write_text(json.dumps(base(id="prop", title="Prop")), encoding="utf-8")
        self.world = self.root / "w"

    def test_new_records_the_mode_and_record_says_not_finished(self):
        code, text = _cli("world", "new", self.world, "--title", "A square", "--construct", self.prop,
                          "--mode", "masterpiece")
        self.assertEqual(code, 0)
        self.assertIn("NOT FINISHED (masterpiece mode)", text)
        doc = json.loads((self.world / "world.json").read_text())
        self.assertEqual(doc["authoring"]["mode"], "masterpiece")
        g = rounds.gate(self.world / "world.json")
        self.assertEqual([r["subject"].split(" (")[0] for r in g["subjects"]], ["the world"])   # a generic prop: the world's critic
        self.assertIn("--dir", g["next"][0])
        code, text = _cli("world", "record", self.world, "--judged", "all")
        self.assertEqual(code, rounds.GATE_EXIT)
        self.assertEqual(len(rounds.gate(self.world / "world.json")["subjects"]), 2)   # the world and its one member
        code, text = _cli("world", "record", self.world, "--json", "--judged", "all")
        self.assertEqual(code, rounds.GATE_EXIT)
        self.assertFalse(json.loads(text)["masterpiece"]["finished"])
        code, text = _cli("check", self.world / "world.json", "--no-shell")
        self.assertEqual(code, rounds.GATE_EXIT)
        code, text = _cli("build", self.world / "world.json", "--out", self.world / "out")
        self.assertEqual(code, rounds.GATE_EXIT)
        geo = json.loads((self.world / "out" / "geometry.json").read_text())
        self.assertEqual(geo["provenance"]["authoring"]["outcome"], "unfinished")

    def test_a_member_judged_where_it_was_made_counts_and_the_world_still_needs_its_own(self):
        doc = json.loads(self.prop.read_text())
        rounds.start(self.prop, folder=self.prop.parent, now=100)
        _check_in(self.prop.parent, doc)
        rounds.record(self.prop.parent, _round_answer(self.prop.parent, 1), self.prop, compact=False)
        _stop_by_rule(self.prop.parent)
        _cli("world", "new", self.world, "--title", "A square", "--construct", self.prop, "--mode", "masterpiece",
             "--judged", "all")
        g = rounds.gate(self.world / "world.json")
        self.assertEqual([r["finished"] for r in g["subjects"]], [False, True])
        self.assertEqual(len(g["missing"]), 1)
        self.assertIn("the world", g["missing"][0])

    def _judged_run(self, scene, folder, stop=True):
        """One round judged on `scene` through `rounds record`, the run kept in `folder` (`rounds start --dir`)."""
        doc = json.loads(Path(scene).read_text())
        rounds.start(scene, folder=folder, now=100)
        _check_in(folder, doc)
        rounds.record(folder, _round_answer(folder, 1), scene, compact=False)
        if stop:
            _stop_by_rule(folder)

    def test_member_runs_kept_in_the_worlds_rounds_folder_are_found(self):
        # Golden Lane (December 2026): every member's run in <world>/rounds/<member>/, from `rounds start --dir`
        _cli("world", "new", self.world, "--title", "A square", "--construct", self.prop, "--mode", "masterpiece",
             "--judged", "all")
        copy = self.world / "constructs" / "prop" / "scene.json"
        self._judged_run(copy, self.world / "rounds" / "prop")
        g = rounds.gate(self.world / "world.json")
        self.assertEqual([r["finished"] for r in g["subjects"]], [False, True], g["missing"])
        self.assertEqual(g["subjects"][1]["run"], str(Path("rounds", "prop")))
        self.assertEqual(json.loads(rounds.history_path(copy).read_text())["run"], "../../rounds/prop")

    def test_a_member_run_anywhere_in_the_world_is_followed_from_its_scene(self):
        _cli("world", "new", self.world, "--title", "A square", "--construct", self.prop, "--mode", "masterpiece",
             "--judged", "all")
        copy = self.world / "constructs" / "prop" / "scene.json"
        self._judged_run(copy, self.world / "work" / "judging" / "prop-1", stop=False)
        g = rounds.gate(self.world / "world.json")
        self.assertIn("still running", g["missing"][1])   # found, and named for what it lacks
        self.assertNotIn("no rounds run", g["missing"][1])   # (the world itself has none yet: right)
        _stop_by_rule(self.world / "work" / "judging" / "prop-1")
        self.assertTrue(rounds.gate(self.world / "world.json")["subjects"][1]["finished"])

    def test_a_placed_copy_edited_after_its_run_says_so(self):
        # Sedlec (December 2026): world rounds edited the placed copies; the gate said "no rounds run judged"
        self._judged_run(self.prop, self.prop.parent)
        _cli("world", "new", self.world, "--title", "A square", "--construct", self.prop, "--mode", "masterpiece",
             "--judged", "all")
        copy = self.world / "constructs" / "prop" / "scene.json"
        self.assertTrue(rounds.gate(self.world / "world.json")["subjects"][1]["finished"])
        doc = json.loads(copy.read_text())
        doc["parts"][0]["shape"]["size"] = [2, 1, 1]
        copy.write_text(json.dumps(doc), encoding="utf-8")
        g = rounds.gate(self.world / "world.json")
        row = g["subjects"][1]
        self.assertFalse(row["finished"])
        self.assertNotIn("no rounds run", row["missing"])
        self.assertIn("differs from round 1's best", row["missing"])
        self.assertIn("world refresh", row["next"])
        self.assertIn("--id prop", row["next"])

    def test_only_the_owner_lowers_the_mode(self):
        _cli("world", "new", self.world, "--title", "A square", "--construct", self.prop, "--mode", "masterpiece")
        code, text = _cli("world", "record", self.world, "--mode", "fast")
        self.assertEqual(code, 1)
        self.assertIn("only the owner", text)
        code, text = _cli("world", "record", self.world, "--mode", "fast", "--accept-mode-change",
                          "the owner chose a quick draft today")
        self.assertEqual(code, 0)
        doc = json.loads((self.world / "world.json").read_text())
        self.assertEqual(doc["authoring"]["mode"], "fast")
        self.assertEqual(doc["authoring"]["mode_changes"][0]["from"], "masterpiece")
        self.assertFalse(rounds.gate(self.world / "world.json")["required"])

    def test_a_member_that_carries_likeness_needs_its_own_rounds(self):
        house = base(id="house", title="House", subject={"category": "architecture", "accuracy": "approximate",
                                                          "synthetic": False})
        doc = {"format": "construct-world", "version": 1, "id": "w", "title": "W", "authoring": {"mode": "masterpiece"},
               "placements": [{"id": "prop", "construct": "constructs/prop/scene.json"},
                              {"id": "house", "construct": "constructs/house/scene.json", "at": [3, 0, 0]},
                              {"id": "prop-2", "construct": "constructs/prop/scene.json", "at": [-3, 0, 0]}]}
        for name, sc in (("prop", base(id="prop")), ("house", house)):
            (self.world / "constructs" / name).mkdir(parents=True)
            (self.world / "constructs" / name / "scene.json").write_text(json.dumps(sc), encoding="utf-8")
        (self.world / "world.json").write_text(json.dumps(doc), encoding="utf-8")
        req = rounds.world_required(doc, self.world)
        self.assertEqual([(pid, why.split(" (")[0]) for pid, _, why in req], [("house", "it carries likeness")])
        doc["authoring"]["judged"] = ["prop"]   # named once, placed twice: judged once
        self.assertEqual([pid for pid, _, _ in rounds.world_required(doc, self.world)], ["prop", "house"])

    def test_invalid_mode_and_judged_are_refused(self):
        from . import world
        doc = {"format": "construct-world", "version": 1, "id": "w", "title": "W", "placements": [],
               "authoring": {"mode": "best", "judged": 3}}
        errs = "\n".join(world.validate(doc))
        self.assertIn("world.authoring.mode", errs)
        self.assertIn("world.authoring.judged", errs)


class HermesGate(unittest.TestCase):
    """The Hermes plugin: a job that exits 3 reads NOT FINISHED, never failed or done; its world tool keeps the mode."""

    def setUp(self):
        sys.path.insert(0, str(HERE.parent / "hermes"))
        self.addCleanup(sys.path.remove, str(HERE.parent / "hermes"))

    def test_exit_three_is_unfinished(self):
        from construct import jobs
        self.assertEqual(jobs.outcome({"code": 3}, "wrote x"), "unfinished")
        self.assertIn("NOT FINISHED", jobs.STATE_WORDS["unfinished"])

    def test_the_world_tool_never_lowers_a_masterpiece(self):
        from construct import world_tools
        from construct.runtime import ConstructError
        doc = {"authoring": {"mode": "masterpiece"}}
        with self.assertRaises(ConstructError):
            world_tools._record(doc, {"mode": "fast"})
        world_tools._record(doc, {"judged": ["all"]})
        self.assertEqual(doc["authoring"]["judged"], "all")
        res = world_tools._gated({"world": "w"}, {"masterpiece": {"mode": "masterpiece", "finished": False,
                                                                  "missing": ["the world has no run"], "next": ["x"]}})
        self.assertEqual(res["status"], "NOT FINISHED")
        self.assertIn("the world has no run", res["next"])


if __name__ == "__main__":
    unittest.main()


class ResearchFirst(unittest.TestCase):
    """Research is the core of a construct, in every mode (owner, 2026-12-21). An original eight-wheeled car "in the
    language of" real cars went from the brief to 627 parts with one source (the request) and no facts: these tests
    hold the rule that stops it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"

    def write(self, research=None, **subject):
        doc = base(subject=dict({"category": "vehicle", "accuracy": "original", "synthetic": False}, **subject))
        if research is None:
            doc.pop("authoring", None)
        else:
            doc["authoring"] = {"tier": "standard", "research": research}
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        return doc

    def test_the_gap_names_every_unaccepted_record(self):
        for research in (None, "not_needed", "skipped"):
            doc = self.write(research)
            self.assertIn("researches first", tiers.research_gap(doc), research)
        for research in ("done", "off", "unavailable"):
            self.assertIsNone(tiers.research_gap(self.write(research)), research)
        self.assertIsNone(tiers.research_gap({"format": "construct-world"}))   # worlds research per building

    def test_check_refuses_an_unresearched_construct_in_fast_mode(self):
        for research in (None, "not_needed", "skipped"):
            self.write(research)
            code, text = _cli("check", self.path, "--no-shell", "--json")
            self.assertNotEqual(code, 0, research)
            report = json.loads(text)
            self.assertFalse(report["ok"])
            self.assertIn("research", [d["code"] for d in report["diagnostics"]])
        self.write("off")
        code, text = _cli("check", self.path, "--no-shell", "--json")
        self.assertNotIn("research", [d["code"] for d in json.loads(text)["diagnostics"]])

    def test_a_generic_subject_researches_too(self):
        self.write("not_needed", accuracy="generic", synthetic=True)
        code, text = _cli("check", self.path, "--no-shell", "--json")
        self.assertIn("research", [d["code"] for d in json.loads(text)["diagnostics"]])

    def test_rounds_start_refuses_before_writing_anything(self):
        for research in (None, "not_needed", "skipped"):
            self.write(research)
            with self.assertRaises(rounds.RoundsError) as cm:
                rounds.start(self.path, folder=self.folder / "run", now=100)
            self.assertIn("cannot start its rounds yet", str(cm.exception))
            self.assertFalse((self.folder / "run").exists())
        self.write("off")
        rounds.start(self.path, folder=self.folder / "run", now=100)
        self.assertTrue((self.folder / "run" / rounds.STATE).is_file())

    def test_the_gate_does_not_finish_a_run_whose_best_round_skipped_research(self):
        doc = self.write("off")
        doc["authoring"]["tier"] = "masterpiece"
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        rounds.start(self.path, folder=self.folder, now=100)
        _check_in(self.folder, doc)
        rounds.record(self.folder, _round_answer(self.folder, 1), self.path, compact=False)
        _stop_by_rule(self.folder)
        best = rounds._round_dir(self.folder, 1) / "scene.json"
        sc = json.loads(best.read_text())
        sc["authoring"]["research"] = "skipped"   # as if the run had never researched
        best.write_text(json.dumps(sc))
        done, why = rounds.run_verdict(self.folder, rounds.state(self.folder))
        self.assertFalse(done)
        self.assertIn("without research", why)

    def test_an_unchanged_shipped_example_passes_and_an_edited_copy_does_not(self):
        from . import diagnose
        shipped = None
        for f in sorted((HERE.parent / "examples").glob("*/scene.json")):
            doc = json.loads(f.read_text())
            if tiers.research_gap(doc):
                shipped = doc
                break
        if shipped is None:
            self.skipTest("every shipped example records its research")
        codes = [d["code"] for d in diagnose.diagnose(shipped)["diagnostics"]]
        self.assertNotIn("research", codes)
        edited = dict(shipped, title=shipped.get("title", "") + " (my copy)")
        codes = [d["code"] for d in diagnose.diagnose(edited)["diagnostics"]]
        self.assertIn("research", codes)

    def test_unavailable_needs_the_fetch_tools_own_record_of_a_refusal(self):
        from . import fetch
        doc = self.write("unavailable")
        self.assertIsNone(tiers.research_gap(doc))   # no folder: nothing to verify against
        self.assertIn("no fetch was ever refused", tiers.research_gap(doc, self.folder))
        code, text = _cli("check", self.path, "--no-shell", "--json")
        self.assertIn("research", [d["code"] for d in json.loads(text)["diagnostics"]])
        with self.assertRaises(rounds.RoundsError):
            rounds.start(self.path, folder=self.folder / "run", now=100)
        fetch.refused(self.folder, ["https://example.org/plan"], "no route to host")   # what `fetch` writes offline
        self.assertIsNone(tiers.research_gap(doc, self.folder))
        code, text = _cli("check", self.path, "--no-shell", "--json")
        self.assertNotIn("research", [d["code"] for d in json.loads(text)["diagnostics"]])
        rounds.start(self.path, folder=self.folder / "run", now=100)

    def test_nearest_run_prefers_more_progressed_newer_run(self):
        old_run = self.folder / "run-a"
        new_run = self.folder / "run-b"
        doc = self.write("done")
        doc["sources"].append({"id": "ref", "kind": "document", "title": "Ref", "rights": "synthetic"})
        doc["facts"].append({"key": "len", "value": 1.0, "unit": "m", "certainty": "verified", "source": "ref"})
        doc["authoring"]["sources"] = ["ref"]
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        rounds.start(self.path, folder=old_run, now=100)
        _check_in(old_run, doc)
        rounds.record(old_run, _round_answer(old_run, 1), self.path, compact=False, now=110)
        rounds.start(self.path, folder=new_run, now=200)
        _check_in(new_run, doc)
        rounds.record(new_run, _round_answer(new_run, 1), self.path, compact=False, now=210)
        _check_in(new_run, doc)
        rounds.record(new_run, _round_answer(new_run, 2), self.path, compact=False, now=220)
        # edit the scene slightly so neither run finishes it; gate should pick run-b (2 judged rounds, newer)
        doc2 = dict(doc, title="Edited")
        self.path.write_text(json.dumps(doc2), encoding="utf-8")
        g = rounds.gate(self.path)
        self.assertEqual(g["subjects"][0]["run"], "run-b")

    def test_research_done_without_cited_non_user_source_warns(self):
        from . import diagnose
        doc = self.write("done")
        doc["sources"].append({"id": "ref", "kind": "document", "title": "Ref", "rights": "synthetic"})
        doc["authoring"]["sources"] = ["ref"]
        rep = diagnose.diagnose(doc)
        self.assertTrue(rep["ok"])
        self.assertIn("research-uncited", [d["code"] for d in rep["diagnostics"] if d["severity"] == "warning"])
        # citing the non-user source on a fact clears the warning
        doc_fact = json.loads(json.dumps(doc))
        doc_fact["facts"].append({"key": "len", "value": 1.0, "unit": "m", "certainty": "verified", "source": "ref"})
        rep_fact = diagnose.diagnose(doc_fact)
        self.assertNotIn("research-uncited", [d["code"] for d in rep_fact["diagnostics"]])
        # citing it on a part clears the warning
        doc_part = json.loads(json.dumps(doc))
        doc_part["parts"][0]["source"] = "ref"
        rep_part = diagnose.diagnose(doc_part)
        self.assertNotIn("research-uncited", [d["code"] for d in rep_part["diagnostics"]])
        # worlds are exempt
        self.assertIsNone(tiers.research_uncited({"format": "construct-world", "authoring": {"research": "done"}}))
