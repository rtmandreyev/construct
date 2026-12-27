"""Portable work (docs/PORTABLE.md): pack, resume and budgets."""

import contextlib
import hashlib
import io
import json
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from . import budget, portable, product, rounds, tiers
from .test_scene import _check_in, _round_answer, pitched_house


def _tree(folder):
    """{relative path: (sha256, mtime)} for every file under a folder."""
    out = {}
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file():
            out[p.relative_to(folder).as_posix()] = (hashlib.sha256(p.read_bytes()).hexdigest(), round(p.stat().st_mtime, 3))
    return out


def _cli(*argv):
    from .__main__ import main
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue() + err.getvalue()


def _project(root, name, gables=True):
    f = Path(root, name)
    f.mkdir(parents=True)
    h = pitched_house(gables=gables)
    h.update(id=name, title=name.replace("-", " ").title())
    (f / "scene.json").write_text(json.dumps(h))
    return f, h


def _one_round(folder, doc, n=1, scores=None):
    _check_in(folder, doc)
    return rounds.record(folder, _round_answer(folder, n, scores=scores), Path(folder, "scene.json"))


class Pack(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_round_trip_is_byte_identical_and_the_source_is_only_read(self):
        f, h = _project(self.d / "src", "house")
        rounds.start(str(f / "scene.json"), "masterpiece", f, max_rounds=2)
        _one_round(f, h, 1)
        _one_round(f, h, 2)   # the 2-round cap: the run stopped, as it stands
        self.assertEqual(rounds.state(f)["status"], "stopped")
        (f / "PRAGUE-STATE.md").write_text("# coordinator\nB waits on the roof\n")
        (f / "builds" / "20261117-101010-abcd").mkdir(parents=True)
        (f / "builds" / "20261117-101010-abcd" / "construct.html").write_text("<html>")
        (f / "metrics.html").write_text("<html>")
        before = _tree(f)
        notes = self.d / "COORDINATOR.md"
        notes.write_text("Ask before touching the roof. (never read by Construct)\n")
        for out in (self.d / "house.zip", self.d / "house-pack"):   # a zip, and a folder
            man = portable.pack(f, out, attach=[notes])
            self.assertEqual(_tree(f), before)   # packing only reads
            self.assertEqual(man["engine"]["version"], product.VERSION)
            self.assertIn("project/PRAGUE-STATE.md", man["attachments"])
            self.assertEqual({x["path"] for x in man["excluded"]}, {"project/builds/", "project/metrics.html"})
            self.assertEqual(man["state"]["status"], "finished")
            self.assertEqual(man["state"]["rounds"], 2)
            into = self.d / ("dst-" + out.name)
            rep = portable.resume(out, into)
            self.assertEqual(rep["paused"], [])
            got = _tree(into / "house")
            # the pack's handoff and attachments are written beside it, so the folder alone carries them
            handoff, attached = got.pop("HANDOFF.md"), got.pop("attachments/COORDINATOR.md")
            self.assertEqual(attached[0], hashlib.sha256(notes.read_bytes()).hexdigest())
            self.assertEqual(rep["handoff_file"], str(into.resolve() / "house" / "HANDOFF.md"))
            self.assertIn(str(into.resolve() / "house" / "attachments" / "COORDINATOR.md"), rep["attachments"])
            self.assertIn(str(into.resolve() / "house" / "PRAGUE-STATE.md"), rep["attachments"])
            text = portable.resume_text(rep)
            self.assertIn("handoff: ", text)
            self.assertIn("Construct does not read them", text)
            want = {k: v for k, v in before.items() if not k.startswith("builds/") and k != "metrics.html"}
            self.assertEqual(got, want)   # every other file, its bytes and its time
        restored = self.d / "dst-house.zip" / "house"
        with zipfile.ZipFile(self.d / "house.zip") as z:
            self.assertEqual((restored / "HANDOFF.md").read_bytes(), z.read("HANDOFF.md"))
        again = portable.pack(restored, self.d / "again.zip")   # handed on once more: a new handoff, the notes kept
        self.assertIn("project/HANDOFF.md", [x["path"] for x in again["excluded"]])
        self.assertIn("project/attachments/COORDINATOR.md", again["attachments"])
        with zipfile.ZipFile(self.d / "house.zip") as z:
            handoff = z.read("HANDOFF.md").decode()
            self.assertIn("# Handoff: House", handoff)
            self.assertIn("PRAGUE-STATE.md", handoff)
            self.assertIn("attachments/COORDINATOR.md", handoff)
            self.assertIn("Left out", handoff)
            man = json.loads(z.read("manifest.json"))
            self.assertEqual(set(man["files"]), set(z.namelist()) - {"manifest.json"})
        self.assertNotEqual(_cli("pack", str(f), "--out", str(self.d / "house.zip"))[0], 0)   # never overwritten
        code, said = _cli("pack", str(f), "--out", str(f / "inside.zip"))
        self.assertNotEqual(code, 0)
        self.assertIn("inside", said)

    def test_a_tampered_pack_is_refused_before_anything_is_written(self):
        f, _ = _project(self.d / "src", "house")
        portable.pack(f, self.d / "p")
        (self.d / "p" / "project" / "scene.json").write_text("{}")
        with self.assertRaises(portable.PackError) as e:
            portable.resume(self.d / "p", self.d / "dst")
        self.assertIn("changed: project/scene.json", str(e.exception))
        self.assertFalse((self.d / "dst" / "house").exists())
        portable.pack(f, self.d / "q")
        (self.d / "q" / "project" / "extra.json").write_text("{}")
        with self.assertRaises(portable.PackError) as e:
            portable.resume(self.d / "q", self.d / "dst")
        self.assertIn("not in the manifest: project/extra.json", str(e.exception))
        portable.pack(f, self.d / "r.zip")   # a zip with a byte changed
        with zipfile.ZipFile(self.d / "r.zip") as z:
            names = {n: z.read(n) for n in z.namelist()}
        names["project/scene.json"] = names["project/scene.json"].replace(b"House", b"Hovse")
        with zipfile.ZipFile(self.d / "s.zip", "w") as z:
            for n, b in names.items():
                z.writestr(n, b)
        code, said = _cli("resume", str(self.d / "s.zip"), "--into", str(self.d / "dst"))
        self.assertNotEqual(code, 0)
        self.assertIn("not as it was made", said)

    def _zip_with(self, src, out, manifest=None, extra=(), links=()):
        """src (a folder pack) as a zip, its manifest changed by `manifest` (a function), with `extra` entries (name,
        bytes) listed in the manifest and `links` (name, target) stored as symlinks."""
        man = json.loads((src / "manifest.json").read_text())
        files = {n: (src / n).read_bytes() for n in man["files"]}
        for n, b in extra:
            files[n] = b
            man["files"][n] = {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
        if manifest:
            manifest(man)
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("manifest.json", json.dumps(man))
            for n, b in files.items():
                z.writestr(n, b)
            for n, target in links:
                info = zipfile.ZipInfo(n)
                info.external_attr = (0o120777 << 16)
                z.writestr(info, target)
        return out

    def _nothing_outside(self, dst):
        """Nothing was written beside `dst` (the folder resumed into) or above it."""
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), sorted(self._before))
        if dst.exists():
            self.assertEqual([p.name for p in dst.iterdir()], [])

    def test_a_pack_naming_a_destination_outside_the_folder_is_refused(self):
        f, _ = _project(self.d / "src", "house")
        portable.pack(f, self.d / "p")
        dst = self.d / "dst"
        for name in ("../escaped", "/tmp/escaped-construct", "..", ".", "a/b", "a\\b", "", ".hidden", "C:x", " pad",
                     None, 7):
            zp = self._zip_with(self.d / "p", self.d / "bad-name.zip", manifest=lambda m: m.update(name=name))
            self._before = [p.name for p in self.d.iterdir()]
            with self.assertRaises(portable.PackError, msg=repr(name)) as e:
                portable.resume(zp, dst)
            self.assertIn("not a single safe folder name", str(e.exception))
            self._nothing_outside(dst)
            zp.unlink()
        self.assertFalse(Path("/tmp/escaped-construct").exists())
        # the destination is a link (even a dangling one): refused, never written through
        dst.mkdir(exist_ok=True)
        (dst / "house").symlink_to(self.d / "elsewhere")
        with self.assertRaises(portable.PackError) as e:
            portable.resume(self.d / "p", dst)
        self.assertIn("directly under", str(e.exception))
        self.assertFalse((self.d / "elsewhere").exists())

    def test_a_pack_whose_member_paths_escape_is_refused(self):
        f, _ = _project(self.d / "src", "house")
        portable.pack(f, self.d / "p")
        dst = self.d / "dst"
        for bad in ("project/../../escaped.txt", "../escaped.txt", "/tmp/escaped-construct.txt", "project//x",
                    "project/./x", "members/../x/y", "members/.x/y", "elsewhere/x", "C:/x", "project\\..\\x"):
            zp = self._zip_with(self.d / "p", self.d / "bad-member.zip", extra=[(bad, b"escaped")])
            self._before = [p.name for p in self.d.iterdir()]
            with self.assertRaises(portable.PackError, msg=bad) as e:
                portable.resume(zp, dst)
            self.assertIn("outside itself", str(e.exception))
            self._nothing_outside(dst)
            zp.unlink()
        self.assertFalse(Path("/tmp/escaped-construct.txt").exists())
        # a member's folder named by the manifest, not by a file: checked the same way
        zp = self._zip_with(self.d / "p", self.d / "bad-packed.zip", manifest=lambda m: m.update(
            members=[{"key": "x", "kind": "project", "packed": "members/../../x", "construct": "c/scene.json"}]))
        with self.assertRaises(portable.PackError) as e:
            portable.resume(zp, dst)
        self.assertIn("outside itself", str(e.exception))
        # a link stored in a zip, and a link inside a folder pack: refused, never followed
        zp = self._zip_with(self.d / "p", self.d / "link.zip", links=[("project/link", "/etc")])
        with self.assertRaises(portable.PackError) as e:
            portable.resume(zp, dst)
        self.assertIn("outside itself", str(e.exception))
        (self.d / "secret").mkdir()
        (self.d / "secret" / "key.txt").write_text("secret")
        (self.d / "p" / "project" / "notes").symlink_to(self.d / "secret")
        with self.assertRaises(portable.PackError):
            portable.resume(self.d / "p", dst)
        self.assertFalse((dst / "house").exists())
        # the same pack without the link resumes
        (self.d / "p" / "project" / "notes").unlink()
        report = portable.resume(self.d / "p", dst)
        self.assertEqual(Path(report["restored"]["project"]), (dst / "house").resolve())

    def test_a_newer_engines_pack_is_refused(self):
        f, _ = _project(self.d / "src", "house")
        portable.pack(f, self.d / "p")
        man = json.loads((self.d / "p" / "manifest.json").read_text())
        man["engine"]["version"] = "99.0.0"
        (self.d / "p" / "manifest.json").write_text(json.dumps(man))
        with self.assertRaises(portable.PackError) as e:
            portable.resume(self.d / "p", self.d / "dst")
        self.assertIn("newer than this one", str(e.exception))
        man["engine"]["version"], man["version"] = product.VERSION, portable.VERSION + 1
        (self.d / "p" / "manifest.json").write_text(json.dumps(man))
        with self.assertRaises(portable.PackError) as e:
            portable.resume(self.d / "p", self.d / "dst")
        self.assertIn("update Construct", str(e.exception))
        self.assertFalse((self.d / "dst").exists() and any((self.d / "dst").iterdir()))

    def test_an_older_pack_is_upgraded_after_a_verified_backup(self):
        f, h = _project(self.d / "src", "house")
        legacy = dict(h, format=product.LEGACY_SCENE_FORMAT)
        (f / "scene.json").write_text(json.dumps(legacy))
        rounds.start(str(f / "scene.json"), "masterpiece", f)
        st = json.loads((f / "state.json").read_text())
        st["version"] = 1
        st.pop("critic_seconds")
        st["status"], st["stop"] = "stopped", "the 12-round cap (best: round 1)"
        (f / "state.json").write_text(json.dumps(st))
        portable.pack(f, self.d / "p", audit_it=False)
        man = json.loads((self.d / "p" / "manifest.json").read_text())
        man["engine"]["version"] = "1.2.0"
        (self.d / "p" / "manifest.json").write_text(json.dumps(man))
        rep = portable.resume(self.d / "p", self.d / "dst")
        self.assertTrue(rep["backup"])
        backup = Path(rep["backup"])
        for n, rec in man["files"].items():   # the backup holds the files as packed
            if n != "HANDOFF.md":
                self.assertEqual(hashlib.sha256((backup / n).read_bytes()).hexdigest(), rec["sha256"], n)
        done = {x["file"]: x["migrations"] for x in rep["migrated"]}
        self.assertEqual(done["project/scene.json"], ["format-ids"])
        self.assertEqual(done["project/state.json"], ["rounds-state-v2"])
        self.assertEqual(json.loads((self.d / "dst" / "house" / "scene.json").read_text())["format"], product.SCENE_FORMAT)
        st = json.loads((self.d / "dst" / "house" / "state.json").read_text())
        self.assertEqual((st["version"], st["critic_seconds"]), (2, 0.0))
        self.assertIn("verified backup", portable.resume_text(rep))
        # the same pack from this engine: nothing to upgrade, no backup
        man["engine"]["version"] = product.VERSION
        (self.d / "p" / "manifest.json").write_text(json.dumps(man))
        rep = portable.resume(self.d / "p", self.d / "dst2")
        self.assertIsNone(rep["backup"])
        self.assertEqual(rep["migrated"], [])

    def test_a_round_in_progress_resumes_paused_never_finished(self):
        f, h = _project(self.d / "src", "house")
        rounds.start(str(f / "scene.json"), "masterpiece", f)
        _one_round(f, h, 1)
        _check_in(f, h)   # round 2's packet is out with a critic when the work is packed
        self.assertEqual(rounds.state(f)["step"], "packet")
        man = portable.pack(f, self.d / "p.zip", audit_it=False)
        self.assertEqual(man["state"]["status"], "in progress")
        self.assertIn("rounds record", man["state"]["next"])
        rep = portable.resume(self.d / "p.zip", self.d / "dst")
        g = (self.d / "dst" / "house").resolve()
        self.assertEqual(rep["paused"], [str(g)])
        self.assertEqual(rep["start"][0]["status"], "paused")
        self.assertIn("rounds status --dir %s" % g, rep["start"][0]["status_command"])
        self.assertTrue((g / portable.RESUMED).is_file())
        self.assertEqual(portable.state_of(g, audit_it=False)["status"], "paused")
        active = rounds.state(g)["active_seconds"]
        text = rounds.status(g, now=time.time() + 3 * 3600)   # taken up three hours later
        self.assertIn("Resumed from a pack", text)
        st = rounds.state(g)
        self.assertEqual((st["status"], st["step"], st["round"]), ("running", "packet", 2))   # not finished
        self.assertEqual(st["active_seconds"], active)   # the time since was not counted
        self.assertFalse((g / portable.RESUMED).exists())
        self.assertNotIn("resumed", json.loads((g / "state.json").read_text()))
        e = rounds.record(g, _round_answer(g, 2), g / "scene.json")   # the critic's answer is recorded there
        self.assertEqual(e["round"], 2)


class Budgets(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_budget_unless_set(self):
        f, h = _project(self.d, "house")
        rounds.start(str(f / "scene.json"), "masterpiece", f)
        self.assertIsNone(budget.check(f))
        self.assertEqual(budget.lines(f), [])
        self.assertNotIn("Budget", rounds.status(f))

    def test_the_run_pauses_at_its_budget_and_resumes_when_it_is_raised(self):
        f, h = _project(self.d, "house")
        rounds.start(str(f / "scene.json"), "masterpiece", f)
        self.assertEqual(_cli("budget", str(f), "--rounds", "1")[0], 0)
        self.assertIn("0 of 1 rounds", rounds.status(f))
        e = _one_round(f, h, 1)
        self.assertIsNone(e["stop"])   # paused, never stopped
        self.assertIn("budget of 1 rounds is spent", e["paused"])
        self.assertIn("Paused at the budget", rounds.summary(e))
        st = rounds.state(f)
        self.assertEqual(st["status"], "paused")
        self.assertEqual((st["pause"]["kind"], st["pause"]["round"]), ("budget", 2))
        self.assertIn("Paused at round 2", (f / "rounds.md").read_text())
        with self.assertRaises(rounds.RoundsError) as err:
            rounds.packet(f, f / "scene.json")
        self.assertIn("paused, not stopped", str(err.exception))
        self.assertIn("Resume point: round 2", str(err.exception))
        self.assertIn("Paused (not stopped)", rounds.status(f))
        self.assertEqual(portable.state_of(f, audit_it=False)["status"], "budget-blocked")
        budget.set_budget(f, rounds=3)   # the person raises it
        text = rounds.status(f)
        self.assertIn("1 of 3 rounds", text)
        self.assertEqual(rounds.state(f)["status"], "running")
        self.assertIn("Next:", text)

    def test_a_run_folder_inside_the_project_is_found_by_pack_budget_and_resume(self):
        """`construct rounds start scene.json --dir run` keeps state.json, ledger.json and rounds.md in run/ while
        budget.json and the scene stay at the project's top (Dresden's members): the pack's status, the budget's
        rounds and the next action all find the run where it is."""
        f, h = _project(self.d, "neumarkt-7")
        run = f / "run"
        self.assertEqual(_cli("rounds", "start", str(f / "scene.json"), "--mode", "masterpiece", "--dir", str(run))[0], 0)
        self.assertTrue((run / "state.json").is_file())
        self.assertFalse((f / "state.json").exists())
        _check_in(run, h)
        rounds.record(run, _round_answer(run, 1), f / "scene.json")
        from . import usage
        self.assertEqual(usage.run_dir(f), run)
        self.assertIsNone(usage.run_dir(self.d / "nowhere"))
        self.assertEqual(usage.time_of(f)["rounds"], 1)
        self.assertEqual(_cli("budget", str(f), "--rounds", "1")[0], 0)   # the budget at the project's top
        self.assertEqual(budget.summary(f)["spent"]["rounds"], 1)
        self.assertIn("budget of 1 rounds is spent", budget.check(run))  # the run answers to it
        st = portable.state_of(f, audit_it=False)
        self.assertNotEqual(st["status"], "not started")
        self.assertEqual((st["rounds"], st["run"]), (1, "run"))
        self.assertEqual(portable.scene_path(f).resolve(), (f / "scene.json").resolve())
        code, said = _cli("pack", str(f), "--out", str(self.d / "p.zip"), "--no-audit")
        self.assertEqual(code, 0, said)
        with zipfile.ZipFile(self.d / "p.zip") as z:
            man = json.loads(z.read("manifest.json"))
        self.assertEqual(man["state"]["rounds"], 1)
        self.assertIn("--dir neumarkt-7/run", man["state"]["next"])
        code, said = _cli("resume", str(self.d / "p.zip"), "--into", str(self.d / "back"))
        self.assertEqual(code, 0, said)
        self.assertIn("rounds status --dir %s" % (self.d / "back" / "neumarkt-7" / "run").resolve(), said)

    def test_a_token_budget_needs_the_usage_on(self):
        f, _ = _project(self.d, "house")
        old = os.environ.get("CONSTRUCT_USAGE")
        os.environ["CONSTRUCT_USAGE"] = "off"
        try:
            with self.assertRaises(budget.BudgetError) as e:
                budget.set_budget(f, tokens=1000)
            self.assertIn("usage", str(e.exception))
            code, said = _cli("budget", str(f), "--tokens", "1000")
            self.assertNotEqual(code, 0)
        finally:
            if old is None:
                os.environ.pop("CONSTRUCT_USAGE", None)
            else:
                os.environ["CONSTRUCT_USAGE"] = old
        self.assertIsNone(budget.read(f))
        budget.set_budget(f, rounds=4)
        self.assertEqual(budget.read(f), {"rounds": 4})
        budget.set_budget(f, clear=True)
        self.assertIsNone(budget.read(f))


class Worlds(unittest.TestCase):
    """A world with several members: each member's own project packed beside it, with its state; restored as a
    projects folder holds them; the world's budget counts its members."""

    def test_a_world_with_its_members_packs_and_resumes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            root = d / "projects"
            a, ha = _project(root, "house-a")
            b, hb = _project(root, "house-b")
            c, hc = _project(root, "house-c")
            rounds.start(str(a / "scene.json"), "masterpiece", a)
            _one_round(a, ha, 1)
            rounds.start(str(c / "scene.json"), "masterpiece", c)
            _one_round(c, hc, 1, scores={k: 3 for k in tiers.CRITERIA})
            st = json.loads((c / "state.json").read_text())   # confirmed by a critic of another family: accepted
            st.update(status="stopped", stop="every criterion at 3, confirmed by a critic of another model family")
            (c / "state.json").write_text(json.dumps(st))
            w = root / "street"
            self.assertEqual(_cli("world", "new", str(w), "--title", "Street", "--construct", str(a))[0], 0)
            self.assertEqual(_cli("world", "place", str(w), "--construct", str(b), "--at", "20,0,0")[0], 0)
            self.assertEqual(_cli("world", "place", str(w), "--construct", str(c), "--at=-20,0,0")[0], 0)
            (w / "PRAGUE-STATE.md").write_text("# coordinator\nhouse-b next\n")
            self.assertEqual(_cli("budget", str(w), "--rounds", "5")[0], 0)
            code, said = _cli("world", "list", str(w))
            self.assertIn("2 of 5 rounds", said)
            before = {n: _tree(p) for n, p in (("w", w), ("a", a), ("b", b), ("c", c))}
            code, said = _cli("pack", str(w), "--out", str(d / "street.zip"))
            self.assertEqual(code, 0, said)
            self.assertEqual({n: _tree(p) for n, p in (("w", w), ("a", a), ("b", b), ("c", c))}, before)
            with zipfile.ZipFile(d / "street.zip") as z:
                man = json.loads(z.read("manifest.json"))
                handoff = z.read("HANDOFF.md").decode()
            self.assertEqual(man["kind"], "world")
            got = {m["key"]: m for m in man["members"]}
            self.assertEqual({k: m["status"] for k, m in got.items()},
                             {"house-a": "in progress", "house-b": "not started", "house-c": "accepted"})
            self.assertEqual({k: m["packed"] for k, m in got.items()},
                             {"house-a": "members/house-a", "house-b": "members/house-b", "house-c": "members/house-c"})
            self.assertEqual(got["house-a"]["rounds"], 1)
            self.assertTrue(got["house-a"]["open_items"])
            self.assertIn("rounds start", got["house-b"]["next"])
            self.assertEqual(man["budget"]["budget"], {"rounds": 5})
            self.assertIn("project/PRAGUE-STATE.md", man["attachments"])
            self.assertIn("| House A (house-a) | in progress |", handoff)
            rep = portable.resume(d / "street.zip", d / "elsewhere")
            dst = (d / "elsewhere").resolve()
            self.assertEqual(sorted(p.name for p in dst.iterdir()), ["house-a", "house-b", "house-c", "street"])
            for name, src in (("house-a", a), ("house-b", b), ("house-c", c)):
                want = _tree(src)
                if name == "house-a":   # its run was going on: it resumes paused
                    want[portable.RESUMED] = _tree(dst / name)[portable.RESUMED]
                self.assertEqual(_tree(dst / name), want)
            rec = json.loads((dst / "street" / "constructs" / "house-b" / ".source.json").read_text())
            self.assertEqual(Path(rec["origin"]).parent, (dst / "house-b").resolve())   # refresh finds the member
            self.assertEqual(Path(rec["construct"]), (dst / "house-b").resolve())
            self.assertEqual([x["copy"] for x in rep["origins"]], ["house-a", "house-b", "house-c"])
            start = {r["what"]: r for r in rep["start"]}
            self.assertEqual(start["House A"]["status"], "paused")
            self.assertEqual(start["House C"]["status"], "accepted")
            self.assertIn(str(dst / "house-b"), start["House B"]["next"])
            # one member alone (resume --member): only its files, checked; the pack's handoff beside it
            code, said = _cli("resume", str(d / "street.zip"), "--into", str(d / "one"), "--member", "house-a")
            self.assertEqual(code, 0, said)
            one = (d / "one").resolve()
            self.assertEqual([p.name for p in one.iterdir()], ["house-a"])
            want = _tree(a)
            got = _tree(one / "house-a")
            self.assertIn(portable.RESUMED, got)          # its run was going on: it resumes paused
            self.assertIn("HANDOFF.md", got)
            self.assertEqual({k: v for k, v in got.items() if k not in (portable.RESUMED, "HANDOFF.md")}, want)
            self.assertIn("house-a", said)
            with self.assertRaises(portable.PackError) as e:
                portable.resume(d / "street.zip", d / "two", member="house-z")
            self.assertIn("house-a, house-b, house-c", str(e.exception))
            code, said = _cli("world", "refresh", str(dst / "street"))
            self.assertEqual(code, 0, said)
            # the world's budget governs its members where they are now
            self.assertEqual(budget.governing(dst / "house-a")[0][0], (dst / "street").resolve())
            budget.set_budget(dst / "street", rounds=2)
            e = _one_round(dst / "house-a", ha, 2)
            self.assertIn("the world street's budget of 2 rounds is spent", e["paused"])


    def test_unplaced_members_come_when_named_or_planned_and_related_ones_are_never_silent(self):
        """A world's members built for it but not placed yet (placeholders stand in): packed with it when the world
        plans them (authoring.members) or the pack names them (--with, --with-glob); projects that look related but
        are not named are listed in a warning, never taken in silently; resume restores them beside the world."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            root = d / "projects"
            a, ha = _project(root, "house-a")
            one, h1 = _project(root, "old-town-bd3-one")
            _project(root, "old-town-bd3-two")
            _project(root, "old-town-bd3-three")
            tower, _ = _project(root, "tower-x")
            (tower / "project.json").write_text(json.dumps({"slug": "tower-x", "scene": "scene.json",
                                                            "for_world": "Old Town Square"}))
            _project(root, "kitchen-chair")
            rounds.start(str(one / "scene.json"), "masterpiece", one)
            _one_round(one, h1, 1)
            w = root / "old-town-square"
            self.assertEqual(_cli("world", "new", str(w), "--title", "Old Town Square", "--construct", str(a))[0], 0)
            # nothing named: the related ones are listed, none packed
            code, said = _cli("pack", str(w), "--out", str(d / "p1.zip"), "--no-audit")
            self.assertEqual(code, 0, said)
            self.assertIn("WARNING: 4 projects beside the world look related", said)
            for name in ("old-town-bd3-one", "old-town-bd3-two", "old-town-bd3-three", "tower-x"):
                self.assertIn(name, said)
            self.assertNotIn("kitchen-chair", said)
            with zipfile.ZipFile(d / "p1.zip") as z:
                self.assertFalse([n for n in z.namelist() if n.startswith("members/old-town")])
                self.assertIn("Not in this pack, though they look related", z.read("HANDOFF.md").decode())
            # the world's own plan: carried without asking
            self.assertEqual(_cli("world", "record", str(w), "--members", "old-town-bd3-one")[0], 0)
            self.assertEqual(json.loads((w / "world.json").read_text())["authoring"]["members"], ["old-town-bd3-one"])
            self.assertEqual(budget.spent(w)["rounds"], 1)   # a planned member's rounds count toward the world
            man = portable.pack(w, d / "p2.zip", audit_it=False)
            got = {m["key"]: m for m in man["members"]}
            self.assertEqual((got["old-town-bd3-one"]["placed"], got["old-town-bd3-one"]["status"]), (False, "in progress"))
            self.assertIn("authoring.members", got["old-town-bd3-one"]["planned_by"])
            self.assertIn("not placed yet", got["old-town-bd3-one"]["next"])
            self.assertEqual(len(man["related_left_out"]), 3)
            # named at packing: every one, nothing left to warn about
            code, said = _cli("pack", str(w), "--out", str(d / "p3.zip"), "--with-glob", "old-town-bd3-*",
                              "--with", "tower-x")
            self.assertEqual(code, 0, said)
            self.assertNotIn("WARNING", said)
            self.assertIn("not placed yet, packed with it: 4", said)
            with zipfile.ZipFile(d / "p3.zip") as z:
                man = json.loads(z.read("manifest.json"))
                handoff = z.read("HANDOFF.md").decode()
            self.assertEqual(sorted(m["key"] for m in man["members"] if not m["placed"]),
                             ["old-town-bd3-one", "old-town-bd3-three", "old-town-bd3-two", "tower-x"])
            self.assertIn("| in progress, not placed yet |", handoff)
            self.assertIn("Not placed yet (a member by", handoff)
            rep = portable.resume(d / "p3.zip", d / "dst")
            dst = (d / "dst").resolve()
            self.assertEqual(sorted(p.name for p in dst.iterdir()),
                             ["house-a", "old-town-bd3-one", "old-town-bd3-three", "old-town-bd3-two", "old-town-square",
                              "tower-x"])
            self.assertEqual(_tree(dst / "old-town-bd3-two"), _tree(root / "old-town-bd3-two"))
            start = {r["what"]: r for r in rep["start"]}
            self.assertEqual(start["Old Town Bd3 One"]["status"], "paused")
            self.assertIn(str(dst / "old-town-bd3-two"), start["Old Town Bd3 Two"]["next"])
            # refused: a name that is no project, a pattern matching nothing, --with on a construct
            for argv in (["--with", "nowhere"], ["--with-glob", "nothing-*"]):
                code, said = _cli("pack", str(w), "--out", str(d / "x.zip"), *argv)
                self.assertNotEqual(code, 0, argv)
            with self.assertRaises(portable.PackError):
                portable.plan(a, with_=["tower-x"])
            # a world's plan that is not a list of names is refused by the world's own check
            from . import world as world_mod
            doc = json.loads((w / "world.json").read_text())
            doc["authoring"]["members"] = "old-town-bd3-one"
            self.assertTrue(any("authoring.members" in e for e in world_mod.validate(doc)))

    def test_resume_relinks_stale_packet_path(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            dst = Path(td) / "dst"
            proj, _ = _project(root, "lamp")
            pkt = proj / "packets" / "round-01"
            pkt.mkdir(parents=True)
            (pkt / "packet.md").write_text("# round 1\n", encoding="utf-8")
            st = {"format": "construct-rounds", "version": 2, "scene": "scene.json", "tier": "masterpiece",
                  "round": 1, "step": "packet", "status": "running", "packet": str(pkt),
                  "active_seconds": 10.0, "critic_seconds": 0.0, "last_step_at": 100.0, "history": [], "changes": []}
            (proj / "state.json").write_text(json.dumps(st), encoding="utf-8")
            (proj / "ledger.json").write_text(json.dumps({"format": "construct-ledger", "version": 1, "items": []}), encoding="utf-8")
            (proj / "rounds.md").write_text("# Rounds\n", encoding="utf-8")
            pack_path = Path(td) / "lamp.zip"
            portable.pack(proj, pack_path)
            import shutil
            shutil.rmtree(root)   # simulate resuming on another machine where the old packet path does not exist
            portable.resume(pack_path, dst)
            restored_st = json.loads((dst / "lamp" / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(Path(restored_st["packet"]).resolve(), (dst / "lamp" / "packets" / "round-01").resolve())


if __name__ == "__main__":
    unittest.main()
