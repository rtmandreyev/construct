"""The Hermes Desktop half for historical and researched constructs (hosts/hermes/construct/dashboard/plugin_api.py):
the gallery's then-and-now marks, the project view's periods, check, report and evidence board, and "how it was
made" (Construct's own record always; the hosts' usage records only with the user's yes, host by host).

Everything is read from SYNTHETIC folders and host records written here; nothing real is opened."""

import importlib.util
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from .test_board import temple
from .test_metrics import HomeAway
from .test_usage import claude_message, jsonl

HERE = Path(__file__).resolve().parent
API = HERE.parent / "hosts" / "hermes" / "construct" / "dashboard" / "plugin_api.py"
B1, B2, BOARD = "20261110-101500-aa11", "20261112-121500-bb22", "20261113-090000-cc33"


def load_api():
    spec = importlib.util.spec_from_file_location("construct_plugin_api_history_test", API)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write(path, doc):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc) if not isinstance(doc, str) else doc, encoding="utf-8")
    return path


class Data(HomeAway):
    """A plugin data folder: projects/<name>/ (scene, dossier, rounds) and shown/<name>/<build>/ (what was shown)."""

    def setUp(self):
        super().setUp()
        self.api = load_api()
        self.api._usage_mod.clear()
        self.root = Path(self._home.name) / "plugin-data" / "construct"
        self.db = Path(self._home.name) / "state.db"

    def tearDown(self):
        if self.api._usage_mod:
            self.api._usage_mod[0]._scans.clear()
        super().tearDown()

    def project(self, name, doc, builds=(B1,), measure=None, kind="construct", engine="1.3.2"):
        folder = self.root / "projects" / name
        scene = write(folder / ("world.json" if kind == "world" else "scene.json"), doc)
        for b in builds:
            out = folder / "builds" / b
            write(out / "construct.html", "<!doctype html><html><body>page</body></html>")
            write(out / "audit.json", {"ok": True, "info": {"parts": len(doc.get("parts", [])),
                                                           **({"history": measure} if measure else {})}})
            shown = self.root / "shown" / name / b
            write(shown / "construct.html", (out / "construct.html").read_text())
            write(shown / "loader.html", '<title>x</title><html data-page="construct.html">')
            write(shown / "card.json", {"project": name, "build": b, "title": doc.get("title"), "kind": kind,
                                        "parts": len(doc.get("parts", [])), "created": "%s-%s-%sT10:00:00" % (b[:4], b[4:6], b[6:8]),
                                        "page": str(out / "construct.html"), "scene": str(scene), "audit_ok": True,
                                        **({"engine": engine} if engine else {})})
        return folder, scene

    def board_build(self, name, scene, inputs):
        shown = self.root / "shown" / name / BOARD
        write(shown / "construct.html", "<!doctype html><html><head><title>t</title></head><body><main id=\"sheet\"></main>"
                                        "<aside id=\"notes\"></aside><script>window.BOARD = {};</script></body></html>")
        write(shown / "loader.html", '<title>x</title><html data-page="construct.html">')
        st = Path(scene).stat()
        write(shown / "card.json", {"project": name, "build": BOARD, "title": "Test temple", "kind": "board",
                                    "created": "2026-11-13T09:00:00", "page": str(shown / "construct.html"),
                                    "scene": str(scene), "inputs": inputs, "scene_mtime_ns": st.st_mtime_ns,
                                    "scene_bytes": st.st_size})


MEASURE = {"default": "then", "measure": {"then": {"grade": "Mostly documented", "value": 0.6},
                                          "now": {"grade": "Well documented", "value": 0.8}}}


class Gallery(Data):
    def test_a_historical_construct_is_marked_with_its_periods_and_the_audits_grade(self):
        folder, scene = self.project("temple", temple(), measure=MEASURE)
        plain = dict(temple(), history=None, sources=[], facts=[], id="lamp", title="Lamp")
        plain.pop("history")
        self.project("lamp", plain)
        rows = {r["project"]: r for r in self.api.projects(self.root)}
        t = rows["temple"]
        self.assertTrue(t["historical"])
        self.assertEqual([p["id"] for p in t["history"]["periods"]], ["then", "now"])
        self.assertEqual((t["history"]["default"], t["history"]["grade"]), ("then", "Mostly documented"))
        self.assertEqual(t["history"]["grades"]["now"], "Well documented")
        self.assertIsNone(t["board"])
        # a draft with no sources, facts or dossier: neither historical nor researched (no board action)
        self.assertEqual((rows["lamp"]["historical"], rows["lamp"]["researched"]), (False, False))

    def test_the_grade_is_the_audits_never_the_scenes_claim(self):
        doc = dict(temple())
        doc["history"] = dict(doc["history"], claim="Well documented")
        self.project("temple", doc)   # an audit with no measure (an older build): no grade shown, nothing guessed
        row = self.api.projects(self.root)[0]
        self.assertTrue(row["historical"])
        self.assertIsNone(row["history"]["grade"])

    def test_a_researched_construct_without_periods_gets_the_board_but_not_the_badge(self):
        doc = temple()
        doc.pop("history")
        for p in doc["parts"]:
            p.pop("history", None)
        self.project("survey", doc)
        row = self.api.projects(self.root)[0]
        self.assertEqual((row["historical"], row["researched"], row["history"]), (False, True, None))


class ProjectActions(Data):
    def test_check_says_what_calibrate_reported_or_that_there_is_none(self):
        folder, scene = self.project("temple", temple(), measure=MEASURE)
        h = self.api.history(self.root, "temple")
        self.assertEqual(h["check"], {"state": "none", "line": "No independent check"})
        write(folder / "build" / "import-report.json", {"held_out": 2, "truth_checks": 2})
        self.assertEqual(self.api.history(self.root, "temple")["check"]["state"], "sealed")
        write(folder / "ground-truth" / "calibration.json", {"hypothesis": "open", "checked": 3, "inside": 1,
                                                             "checks": [], "unmapped": []})
        c = self.api.history(self.root, "temple")["check"]
        self.assertEqual((c["state"], c["line"]), ("reported", "1 of 3 within band"))
        write(folder / "build" / "import-report.json", {"no_holdout": "the only survey is the build's own"})
        (folder / "ground-truth" / "calibration.json").unlink()
        c = self.api.history(self.root, "temple")["check"]
        self.assertEqual((c["line"], c["why"]), ("No independent check", "the only survey is the build's own"))

    def test_the_report_and_the_board_go_stale_when_the_scene_or_the_dossier_changes(self):
        folder, scene = self.project("temple", temple(), measure=MEASURE)
        self.assertIsNone(self.api.history(self.root, "temple")["report"])
        inputs = self.api.board_inputs(scene)
        write(self.root / "shown" / "temple" / "explain.json", {"text": "Test temple: then and now.\n", "inputs": inputs,
                                                               "created": "2026-11-13T09:00:00"})
        self.board_build("temple", scene, inputs)
        h = self.api.history(self.root, "temple")
        self.assertEqual((h["report"]["stale"], h["board"]["stale"], h["board"]["build"]), (False, False, BOARD))
        # the board is not a construct page: the project's builds and its page stay the construct's
        self.assertEqual([b["build"] for b in self.api.project(self.root, "temple")["builds"]], [B1])
        self.assertEqual(self.api.view(self.root, "temple")["kind"], "construct")
        b = self.api.board(self.root, "temple")
        self.assertEqual((b["kind"], b["stale"], b["card"]["kind"]), ("board", False, "board"))
        self.assertEqual(self.api.view(self.root, "temple", BOARD)["kind"], "board")   # in the chat: shown as a board
        write(folder / "ground-truth" / "calibration.json", {"checked": 1, "inside": 1})   # the check arrives
        h = self.api.history(self.root, "temple")
        self.assertTrue(h["report"]["stale"])
        self.assertTrue(h["board"]["stale"])
        self.assertTrue(self.api.board(self.root, "temple")["stale"])

    def test_a_board_being_made_is_said_so(self):
        import time as _t
        folder, scene = self.project("temple", temple(), measure=MEASURE)
        write(self.root / "jobs" / "abcdef012345" / "job.json", {"id": "abcdef012345", "kind": "board", "project": "temple",
                                                                 "created": _t.time()})
        self.assertTrue(self.api.history(self.root, "temple")["board_making"])
        write(self.root / "jobs" / "abcdef012345" / "exit.json", {"code": 0})   # ended: no longer being made
        self.assertFalse(self.api.history(self.root, "temple")["board_making"])

    def test_no_board_yet_and_a_construct_build_is_not_a_board(self):
        self.project("temple", temple(), measure=MEASURE)
        with self.assertRaises(self.api.NotFound):
            self.api.board(self.root, "temple")
        with self.assertRaises(self.api.NotFound):
            self.api.board(self.root, "temple", B1)
        with self.assertRaises(self.api.NotFound):
            self.api.board(self.root, "../temple")


class Made(Data):
    def rounds(self, folder, **extra):
        st = {"format": "construct-rounds", "version": 2, "tier": "masterpiece", "status": "stopped",
              "stop": "every criterion at 3, confirmed by a critic of another model family (gemini-4-hydrogen-high)",
              "best_round": 2, "active_seconds": 3720.0, "critic_seconds": 900.0, "builder_model": "claude-opus-5-5",
              "last_step_at": 1763200000.0,
              "history": [{"round": 1, "baseline": True, "scores": {"likeness": 2, "finish": 2}, "critic_model": "gpt-6.1-sol"},
                          {"round": 2, "kept": True, "scores": {"likeness": 3, "finish": 3}, "verdict": "kept: the cella reads",
                           "critic_model": "gemini-4-hydrogen-high"}]}
        st.update(extra)
        write(folder / "state.json", st)
        write(folder / "metrics.json", {"format": "construct-metrics", "engine": {"version": "1.4.0", "first": "1.3.2"}})

    def hermes_db(self, folder, api_calls=True, tool_names=True):
        db = sqlite3.connect(self.db)
        db.execute("create table sessions (id text primary key, parent_session_id text, model text, billing_provider "
                   "text, cost_status text, estimated_cost_usd real, actual_cost_usd real, input_tokens integer, "
                   "output_tokens integer, cache_read_tokens integer, cache_write_tokens integer, reasoning_tokens "
                   "integer, started_at real, last_activity_at real, cwd text%s)" % (", api_call_count integer" if api_calls else ""))
        db.execute("create table messages (id integer primary key, session_id text, role text, tool_calls text%s)"
                   % (", tool_name text" if tool_names else ""))
        rows = [("h-build", None, "claude-opus-5-5", "anthropic", "estimated", 2.5, None, 1000, 400, 9000, 600, 50,
                 1763100000.0, 1763200000.0, str(folder), 12),
                ("h-critic", "h-build", "gpt-6.1-sol", "openai-codex", "included", 0.0, None, 300, 80, 2000, 0, 20,
                 1763100500.0, 1763101000.0, str(folder), 4)]
        for r in rows:
            db.execute("insert into sessions values (%s)" % ",".join("?" * (len(r) if api_calls else len(r) - 1)),
                       r if api_calls else r[:-1])
        for sid, name in (("h-build", "construct_build"), ("h-build", "construct_build"), ("h-build", "terminal"),
                          ("h-critic", "construct_review")):
            if tool_names:
                db.execute("insert into messages (session_id, role, tool_calls, tool_name) values (?, 'tool', null, ?)", (sid, name))
            else:
                db.execute("insert into messages (session_id, role, tool_calls) values (?, 'tool', null)", (sid,))
        db.commit()
        db.close()

    def test_without_consent_only_constructs_own_record_and_what_it_would_read(self):
        folder, scene = self.project("temple", temple(), measure=MEASURE)
        self.rounds(folder)
        self.hermes_db(folder)
        m = self.api.made(self.root, "temple", self.db)
        own = m["own"]
        self.assertEqual((own["mode"], own["rounds"], own["best_round"]), ("masterpiece", 2, 2))
        self.assertEqual(own["best_scores"], {"likeness": 3, "finish": 3})
        self.assertIn("confirmed by a critic", own["stop"])
        self.assertEqual((own["active_seconds"], own["critic_seconds"]), (3720.0, 900.0))
        self.assertEqual((own["engine"], own["engine_first"]), ("1.4.0", "1.3.2"))
        self.assertEqual({(x["role"], x["model"]) for x in own["models"]},
                         {("builder", "claude-opus-5-5"), ("critic", "gpt-6.1-sol"), ("critic", "gemini-4-hydrogen-high")})
        self.assertTrue(own["first_activity"] and own["last_activity"])
        u = m["usage"]
        self.assertEqual((u["state"], u["hosts"]), ("off", []))
        self.assertEqual([o["host"] for o in u["off"]], ["hermes"])
        self.assertIn("state.db", u["off"][0]["would_read"])
        self.assertIn("no conversation text is kept", u["off"][0]["ask"])
        self.assertNotIn("claude-opus-5-5", json.dumps(u))   # nothing was read

    def test_with_consent_per_model_and_role_with_hermess_own_cost(self):
        folder, scene = self.project("temple", temple(), measure=MEASURE)
        self.rounds(folder)
        self.hermes_db(folder)
        self.api._usage().set_consent(True, ["hermes"], hermes_db=self.db)   # the panel's Turn on, after its question
        usage = self.api.made(self.root, "temple", self.db)["usage"]
        self.assertEqual(usage["state"], "on")
        hermes = usage["hosts"][0]
        self.assertEqual((hermes["host"], hermes["sessions"], hermes["share"]), ("hermes", 2, 1.0))
        rows = {r["model"]: r for r in hermes["rows"]}
        b = rows["claude-opus-5-5"]
        self.assertEqual((b["new"], b["cached"], b["output"], b["reasoning"], b["cache_write"]), (1000, 9000, 400, 50, 600))
        self.assertEqual((b["api_calls"], b["tool_calls"]), (12, 3))
        self.assertEqual(b["tools"], [["construct_build", 2], ["terminal", 1]])
        self.assertAlmostEqual(b["cache_hit"], 9000 / 10600, 4)
        self.assertEqual(b["cost"], [{"usd": 2.5, "label": "Hermes's own estimated cost"}])
        c = rows["gpt-6.1-sol"]
        self.assertEqual(c["cost"], [{"usd": None, "label": "included in a subscription (1 session)"}])
        self.assertEqual((c["subagents"], hermes["subagents"]), (1, 1))   # through parent_session_id
        self.assertEqual(hermes["critic_subagents"], 0)                    # its role was not recorded: never guessed
        self.api._usage().add_session(folder, "hermes", "h-critic", role="critic")
        hermes = self.api.made(self.root, "temple", self.db)["usage"]["hosts"][0]
        self.assertEqual(hermes["critic_subagents"], 1)

    def test_an_older_hermes_database_says_not_recorded(self):
        folder, scene = self.project("temple", temple())
        self.hermes_db(folder, api_calls=False, tool_names=False)
        self.api._usage().set_consent(True, ["hermes"], hermes_db=self.db)
        row = self.api.made(self.root, "temple", self.db)["usage"]["hosts"][0]["rows"][0]
        self.assertIsNone(row["api_calls"])
        self.assertEqual((row["tools"], row["tools_unnamed"]), ([], row["tool_calls"]))

    def test_a_build_spanning_hosts_lists_each_hosts_share(self):
        folder, scene = self.project("parthenon", temple())
        self.rounds(folder)
        self.hermes_db(folder)
        home = Path(self._home.name)
        jsonl(home / ".claude" / "projects" / "x" / "cc-1.jsonl",
              [claude_message("cc-1", "/elsewhere", "m1", out=5000, tools=("t1",))])
        f = home / ".gemini" / "antigravity" / "brain" / "ag-1" / ".system_generated" / "logs" / "transcript_full.jsonl"
        jsonl(f, [{"type": "PLANNER_RESPONSE", "input_tokens": 4000, "cache_read_tokens": 20000, "output_tokens": 900,
                   "tool_calls": [{"name": "view_file"}, {"name": "run_command"}]}])
        usage = self.api._usage()
        usage.add_session(folder, "antigravity", "ag-1", "gemini-4-hydrogen-high", "builder")
        usage.add_session(folder, "claude-code", "cc-1", role="critic")
        usage.set_consent(True, ["hermes", "antigravity"], hermes_db=self.db)   # Claude Code: no yes yet
        u = self.api.made(self.root, "parthenon", self.db)["usage"]
        self.assertEqual(u["state"], "partial")
        self.assertEqual([h["host"] for h in u["hosts"]], ["hermes", "antigravity"])
        self.assertEqual([o["host"] for o in u["off"]], ["claude-code"])
        self.assertAlmostEqual(sum(h["share"] for h in u["hosts"]), 1.0, 3)
        ag = u["hosts"][1]["rows"][0]
        self.assertEqual((ag["model"], ag["new"], ag["reasoning"], ag["cache_write"], ag["api_calls"]),
                         ("gemini-4-hydrogen-high", 4000, None, None, None))   # not in Antigravity's records
        self.assertEqual(ag["tools"], [["run_command", 1], ["view_file", 1]])
        self.assertEqual(ag["cost"][0]["label"], "no public list price: tokens only")
        self.assertIsNone(u["hosts"][1]["subagents"])

    def test_a_build_from_before_usage_and_rounds_says_not_recorded(self):
        folder, scene = self.project("lamp", dict(temple(), authoring={}), engine=None)
        own = self.api.made(self.root, "lamp", self.db)["own"]
        self.assertEqual((own["mode"], own["rounds"], own["best_round"], own["best_scores"], own["stop"], own["engine"],
                          own["active_seconds"], own["models"]), (None, None, None, None, None, None, None, []))
        self.assertTrue(own["first_activity"])   # its build's own time is a record
        # the empty case explains itself: what is missing, and why, never a near-blank panel
        self.assertEqual(len(own["gaps"]), 3)
        self.assertIn("No rounds were recorded here", own["gaps"][0])
        self.assertIn("before Construct kept it", own["gaps"][1])
        js = (HERE.parent / "hosts" / "hermes" / "construct" / "desktop" / "plugin.js").read_text(encoding="utf-8")
        self.assertIn("Construct kept almost no record of how this was made.", js)
        self.assertIn("['Not recorded', missing.join(', ')]", js)

    def test_rounds_kept_in_a_run_folder_are_found(self):
        folder, scene = self.project("neumarkt-7", temple())
        run = folder / "run"
        run.mkdir()
        self.rounds(run)   # rounds start --dir run: state.json and metrics.json there, the project's top without them
        own = self.api.made(self.root, "neumarkt-7", self.db)["own"]
        self.assertEqual((own["mode"], own["rounds"], own["best_round"], own["engine"]), ("masterpiece", 2, 2, "1.4.0"))
        self.assertNotIn("No rounds were recorded here", " ".join(own["gaps"]))

    def test_a_world_adds_its_constructs_records(self):
        wfolder, world = self.project("harbour", {"format": "construct-world", "version": 1, "id": "harbour",
                                                  "title": "Harbour", "placements": []}, kind="world")
        write(self.root / "projects" / "harbour" / "constructs" / "lamp" / "scene.json", {"id": "lamp"})
        folder, scene = self.project("lamp", dict(temple(), id="lamp", title="Lamp"))
        self.rounds(folder)
        m = self.api.made(self.root, "harbour", self.db)
        self.assertTrue(m["world"])
        self.assertEqual([(x["project"], x["mode"], x["rounds"]) for x in m["members"]], [("lamp", "masterpiece", 2)])
        self.assertEqual(m["usage"]["state"], "off")


class Commands(unittest.TestCase):
    def test_the_desktop_commands_are_listed(self):
        text = (HERE.parent / "hosts" / "hermes" / "construct" / "commands.py").read_text(encoding="utf-8")
        for verb in ("/construct board <project>", "/construct explain <project>", "/construct usage on|off <host>"):
            self.assertIn(verb, text)
        self.assertNotIn("@router.post", API.read_text(encoding="utf-8"))   # the backend never writes

    def test_the_usage_turn_on_shows_its_progress_at_once_and_counts_one_click(self):
        """Owner: the turn-on "initially did nothing so I clicked it twice"; and new, cached and output must say
        they are tokens, in the panel and in the metrics table."""
        js = (HERE.parent / "hosts" / "hermes" / "construct" / "desktop" / "plugin.js").read_text(encoding="utf-8")
        start = js.index("function TurnOn(")
        turn_on = js[start:js.index("function MadeView(", start)]
        self.assertIn("if (once.current) return", turn_on)                   # a second click changes nothing
        self.assertIn("setBusy('Turning on usage reading for '", turn_on)     # at once, before the gateway answers
        self.assertIn("jsx(BusyBar, {})", turn_on)
        self.assertIn("scrollIntoView", turn_on)                               # the question is brought into view
        self.assertIn("children: 'Tokens' }", js)
        for label in ("'New input'", "'Cached input'", "['new', 'New input tokens']", "['cached', 'Cached input tokens']",
                      "['output', 'Output tokens']"):
            self.assertIn(label, js)
        self.assertNotIn("label: 'New', value", js)


if __name__ == "__main__":
    unittest.main()
