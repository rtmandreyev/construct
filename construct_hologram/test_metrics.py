"""Per-project metrics: the engine's time record, Hermes's token and cost attribution, its labels, and the Desktop
half's routes and hidden panel. HOME is a temporary folder throughout: no test reads this machine's own records."""

import importlib.util
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from . import metrics, rounds, usage

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent / "hosts" / "hermes" / "construct"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class HomeAway(unittest.TestCase):
    """HOME (where the hosts keep their records) and the off switch, set aside for each test. On Windows the home
    folder is USERPROFILE (Python's `~` ignores HOME there), so both are set aside."""

    def setUp(self):
        self._home = tempfile.TemporaryDirectory()
        self._env = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "CONSTRUCT_USAGE", "XDG_CONFIG_HOME",
                                                    "APPDATA", "HERMES_HOME")}
        os.environ["HOME"] = os.environ["USERPROFILE"] = self._home.name
        for k in ("CONSTRUCT_USAGE", "XDG_CONFIG_HOME", "APPDATA", "HERMES_HOME"):
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._home.cleanup()

SESSIONS = ("create table sessions (id text primary key, parent_session_id text, model text, billing_provider text, "
            "cost_status text, estimated_cost_usd real, actual_cost_usd real, input_tokens integer, output_tokens "
            "integer, cache_read_tokens integer, cache_write_tokens integer, reasoning_tokens integer, started_at real, "
            "last_activity_at real)")
MESSAGES = "create table messages (id integer primary key, session_id text, tool_calls text)"


def direct(name, **args):
    return {"id": "c", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def wrapped(*calls):
    """A model that sends its calls through Hermes's wrapper call (seen in real sessions)."""
    inner = {"calls": [{"name": n, "arguments": a} for n, a in calls]}
    return {"id": "w", "type": "function", "function": {"name": "tool_call", "arguments": json.dumps(inner)}}


def session(db, sid, parent=None, model="gpt-6.1-sol", provider="openai-codex", status="included", est=0.0,
            new=1_000_000, cached=10_000_000, output=100_000):
    db.execute("insert into sessions values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (sid, parent, model, provider, status, est, None, new, output, cached, 0, 0, 0.0, 0.0))


def message(db, sid, *calls):
    db.execute("insert into messages (session_id, tool_calls) values (?,?)", (sid, json.dumps(list(calls))))


class EngineRecord(unittest.TestCase):
    def test_rounds_write_their_time_beside_the_state_and_keep_a_hosts_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "builds" / "20261114-101500-ab12").mkdir(parents=True)
            (folder / "builds" / "20261114-121500-cd34").mkdir()
            (folder / "metrics.json").write_text(json.dumps({"tokens": {"new": 5}, "time": {"rounds": 99}}))
            st = {"format": "construct-rounds", "tier": "masterpiece", "active_seconds": 1830.0, "critic_seconds": 600.0,
                  "best_round": 3, "status": "stopped", "history": [{}, {}, {}, {}]}
            rounds._save(folder, rounds.STATE, st)
            doc = json.loads((folder / "metrics.json").read_text())
            self.assertEqual(doc["format"], "construct-metrics")
            self.assertEqual(doc["tokens"], {"new": 5})               # a host's numbers are kept
            t = doc["time"]
            self.assertEqual((t["rounds"], t["best_round"], t["builds"]), (4, 3, 2))   # the engine's are replaced
            self.assertEqual((t["active_seconds"], t["critic_seconds"]), (1830.0, 600.0))
            self.assertEqual(t["first_build"], "2026-11-14T10:15:00")
            self.assertEqual(metrics.lines(doc)[:2], ["Rounds: 4 (best: round 3)", "Time: 31 min active, 10 min critic"])
            # the plugin reads the folder the same way the engine does
            self.assertEqual(usage.time_of(folder), {k: v for k, v in metrics.measure(folder).items()})

    def test_other_files_never_write_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            rounds._save(tmp, rounds.LEDGER, {"items": []})
            self.assertFalse((Path(tmp) / "metrics.json").exists())


class Attribution(HomeAway):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "state.db"
        self.prices = Path(self.tmp.name) / "prices.json"
        self.prices.write_text(json.dumps({"date": "2026-09", "models": {
            "gpt-6.1-sol": {"input": 2.0, "cached_input": 0.1, "output": 10.0, "date": "2026-09"}}}))
        db = sqlite3.connect(self.db_path)
        db.execute(SESSIONS)
        db.execute(MESSAGES)
        # the coordinator: two calls on the lamp (one direct, one wrapped) and one on the harbour world
        session(db, "a")
        message(db, "a", direct("construct_build", project="lamp"))
        message(db, "a", wrapped(("construct_edit", {"project": "lamp"}), ("construct_world", {"world": "harbour", "op": "list"})))
        session(db, "a-critic", parent="a")                  # a delegated critic: no Construct call of its own
        session(db, "b", model="deepseek-flash", provider="deepseek", status="estimated", est=1.5)
        message(db, "b", direct("construct_check", project="lamp"))
        session(db, "c", model="grok-4.7", provider="xai-oauth", status="unknown")
        message(db, "c", direct("construct_review", project="harbour"))
        session(db, "d", model="gpt-6.1-sol", provider=None, status=None)   # an older record: no cost status
        message(db, "d", direct("construct_inspect", project="harbour"))
        session(db, "e")                                       # never used Construct
        message(db, "e", direct("write_file", path="x"))
        session(db, "f", model="mystery-model", provider="somewhere")
        message(db, "f", direct("construct_build", project="kettle"))
        db.commit()
        db.close()

    def tearDown(self):
        usage._scans.clear()
        self.tmp.cleanup()
        super().tearDown()

    def recs(self, project):
        return [usage._hermes_record(row, share) for row, share in usage.hermes_attribute(self.db_path).get(project, [])]

    def summary(self, project):
        return usage.summarise(self.recs(project), prices=self.prices)

    def test_sessions_belong_to_the_projects_their_calls_named(self):
        owned = usage.hermes_attribute(self.db_path)
        self.assertEqual(set(owned), {"lamp", "harbour", "kettle"})
        lamp = {row["id"]: round(share, 3) for row, share in owned["lamp"]}
        harbour = {row["id"]: round(share, 3) for row, share in owned["harbour"]}
        self.assertEqual(lamp, {"a": 0.667, "a-critic": 0.667, "b": 1.0})          # the critic counts with its parent
        self.assertEqual(harbour, {"a": 0.333, "a-critic": 0.333, "c": 1.0, "d": 1.0})
        self.assertNotIn("e", {row["id"] for rows in owned.values() for row, _ in rows})

    def test_a_split_never_counts_tokens_twice(self):
        lamp, harbour = self.summary("lamp"), self.summary("harbour")
        # a and its critic: 2M new tokens in all, split 2/3 and 1/3
        self.assertEqual(lamp["tokens"]["new"] + harbour["tokens"]["new"], 2_000_000 + 1_000_000 * 3)
        self.assertEqual(lamp["tokens"]["shared_sessions"], 2)
        both = usage.summarise(self.recs("lamp") + self.recs("harbour"), prices=self.prices)
        self.assertEqual(both["tokens"]["new"], 5_000_000)
        self.assertEqual(both["tokens"]["sessions"], 5)          # a session in both is counted once

    def test_included_shows_a_dated_api_equivalent_and_paid_shows_dollars(self):
        cost = self.summary("lamp")["cost"]
        self.assertEqual(cost["paid_usd"], 1.5)
        self.assertEqual(cost["included_sessions"], 2)
        # 1M new at $2, 10M cached at $0.10, 100k output at $10 = $4.00 a session; two sessions at 2/3
        self.assertAlmostEqual(cost["api_equivalent_usd"], 8.0 * 2 / 3, places=3)
        words = usage.cost_lines(cost)
        self.assertEqual(words[0], "Paid: $1.50 (Hermes's own estimated figure)")
        self.assertEqual(words[1], "Cost: $5.33, estimate at API list prices (2026-09), not a bill (2 included in a subscription)")

    def test_unknown_stays_unknown(self):
        cost = self.summary("harbour")["cost"]
        self.assertEqual(cost["unknown_sessions"], 2)            # grok's "unknown" and the record with no status
        self.assertEqual(sorted(cost["unknown_models"]), ["gpt-6.1-sol", "grok-4.7"])
        self.assertIsNone(cost["paid_usd"])
        line = usage.cost_lines(cost)[-1]
        self.assertTrue(line.startswith("Unknown for 2 sessions"), line)
        self.assertNotIn("$", line)

    def test_no_list_price_means_no_figure(self):
        cost = self.summary("kettle")["cost"]
        self.assertEqual((cost["included_sessions"], cost["api_equivalent_usd"]), (1, None))
        self.assertEqual(usage.cost_lines(cost), ["Included in your subscription (1 session); no list price known for an estimate",
                                                  "Tokens only for 1 session (mystery-model: no public list price)"])

    def test_the_shipped_price_list_is_dated_and_sourced(self):
        doc = json.loads((HERE / "prices.json").read_text())
        self.assertEqual((PLUGIN / "prices.json").read_text(), (HERE / "prices.json").read_text())   # the plugin's copy
        self.assertTrue(doc["models"])
        for model, row in doc["models"].items():
            self.assertRegex(row["date"], r"^\d{4}-\d{2}", model)
            self.assertTrue(row["source"].startswith("https://"), model)
        self.assertEqual(usage.price("gpt-6.1-sol")["date"], "2026-09")
        self.assertEqual(usage.price("claude-opus-5-5")["cache_write_1h"], 8.0)
        self.assertIsNone(usage.price("gemini-4-hydrogen"))   # a subscription quota, no public price

    def test_no_hermes_internal_is_imported(self):
        # `hermes plugins validate` warned on agent.usage_pricing, which is not a documented plugin API: prices come
        # only from state.db's own columns and the plugin's price list
        import ast
        self.assertEqual((PLUGIN / "usage.py").read_text(), (HERE / "usage.py").read_text())   # the plugin's copy
        tree = ast.parse((PLUGIN / "usage.py").read_text(encoding="utf-8"))
        names = {a.name.split(".")[0] for n_ in ast.walk(tree) if isinstance(n_, ast.Import) for a in n_.names}
        names |= {(n_.module or "").split(".")[0] for n_ in ast.walk(tree) if isinstance(n_, ast.ImportFrom)}
        self.assertEqual(names - {"json", "os", "re", "sqlite3", "threading", "time", "collections", "pathlib"}, set())
        self.assertNotIn("usage_pricing", (PLUGIN / "usage.py").read_text(encoding="utf-8"))

    def test_later_reads_take_only_new_messages(self):
        usage.hermes_attribute(self.db_path)
        first = usage._scans[str(self.db_path.resolve())]["last"]
        db = sqlite3.connect(self.db_path)
        session(db, "g")
        message(db, "g", direct("construct_build", project="kettle"))
        db.commit()
        db.close()
        owned = usage.hermes_attribute(self.db_path)
        self.assertGreater(usage._scans[str(self.db_path.resolve())]["last"], first)
        self.assertEqual(sorted(row["id"] for row, _ in owned["kettle"]), ["f", "g"])

    def test_no_hermes_records_says_so(self):
        out = usage.lines({"rounds": 2, "active_seconds": 600}, usage.summarise([]))
        self.assertEqual(out[-1], "Tokens: none found (no host session is recorded for this project)")
        self.assertEqual(usage.hermes_attribute(Path(self.tmp.name) / "missing.db"), {})


class DesktopRoutes(HomeAway):
    """The backend's /metrics and /metrics-table on a data folder like Hermes's, and the panel staying hidden."""

    def setUp(self):
        super().setUp()
        os.environ["CONSTRUCT_USAGE"] = "on"   # the user agreed (in a test, for every host)
        self.tmp = tempfile.TemporaryDirectory()
        root = self.root = Path(self.tmp.name) / "plugin-data" / "construct"
        for name, title, scene, kind in (("harbour", "Harbour", "world.json", "world"), ("lamp", "Lamp", "scene.json", "construct")):
            proj = root / "projects" / name
            (proj / "builds" / "20261114-101500-ab12").mkdir(parents=True)
            build = root / "shown" / name / "20261114-101500-ab12"
            build.mkdir(parents=True)
            (build / "card.json").write_text(json.dumps({"title": title, "kind": kind, "scene": str(proj / scene),
                                                         "created": "2026-11-14T10:15:00"}))
        (root / "projects" / "lamp" / "project.json").write_text(json.dumps({"for_world": "harbour"}))
        (root / "projects" / "lamp" / "state.json").write_text(json.dumps({
            "format": "construct-rounds", "active_seconds": 1200, "critic_seconds": 300, "best_round": 2,
            "history": [{}, {}, {}]}))
        db = sqlite3.connect(Path(self.tmp.name) / "state.db")   # <home>/state.db beside <home>/plugin-data
        db.execute(SESSIONS)
        db.execute(MESSAGES)
        session(db, "a", model="unpriced-model")
        message(db, "a", direct("construct_build", project="lamp"))
        session(db, "b", model="grok-4.7", provider="xai-oauth", status="unknown", new=10)
        message(db, "b", direct("construct_world", world="harbour", op="place"))
        db.commit()
        db.close()
        self.api = _load(PLUGIN / "dashboard" / "plugin_api.py", "construct_api_metrics_under_test")

    def tearDown(self):
        self.api._usage()._scans.clear()
        self.tmp.cleanup()
        super().tearDown()

    def test_a_world_shows_its_own_numbers_and_the_sum_with_its_constructs(self):
        self.assertEqual(self.api._usage().state_db(self.root), (Path(self.tmp.name) / "state.db").resolve())
        m = self.api.metrics(self.root, "harbour")
        self.assertEqual(m["usage"]["tokens"]["sessions"], 1)
        self.assertEqual(m["world"]["constructs"], 1)
        self.assertEqual(m["world"]["time"]["rounds"], 3)
        self.assertEqual(m["world"]["usage"]["tokens"]["new"], 1_000_010)
        self.assertIn("Rounds: 3", m["world"]["lines"])
        lamp = self.api.metrics(self.root, "lamp")
        self.assertNotIn("world", lamp)
        self.assertIn("Time: 20 min active, 5 min critic", lamp["lines"])

    def test_the_table_has_a_row_for_each_project(self):
        rows = {r["project"]: r for r in self.api.metrics_table(self.root)}
        self.assertEqual(set(rows), {"harbour", "lamp"})
        self.assertEqual((rows["harbour"]["constructs"], rows["harbour"]["sessions"]), (1, 2))
        self.assertEqual(rows["lamp"]["unknown_sessions"], 0)
        self.assertEqual(rows["harbour"]["unknown_sessions"], 1)
        self.assertNotIn("$", json.dumps(self.api.metrics(self.root, "harbour")["lines"]))   # no dollars by default

    def test_an_unknown_project_is_refused(self):
        with self.assertRaises(self.api.NotFound):
            self.api.metrics(self.root, "../etc")

    def test_the_panel_is_hidden_behind_a_button(self):
        js = (PLUGIN / "desktop" / "plugin.js").read_text(encoding="utf-8")
        self.assertIn("const [metricsOpen, setMetricsOpen] = useState(false)", js)      # closed by default
        self.assertIn("metricsOpen ? jsx(MetricsPanel, { project }, 'metrics') : null", js)
        self.assertIn("jsx(Folded, { title: 'Metrics', children: jsx(MetricsTable", js)  # the table is folded
        self.assertIn("rest('/made?' + query({ project }))", js)                      # How it was made
        api = (PLUGIN / "dashboard" / "plugin_api.py").read_text(encoding="utf-8")
        self.assertNotIn("@router.post", api)                                            # reading only


class HermesConsentByProfile(HomeAway):
    """Hermes's records are read only with Hermes's own yes, for the profile the request acts for: another host's
    yes, or a yes given in another Hermes profile, opens no Hermes database (review of the Metrics routes)."""

    def setUp(self):
        super().setUp()
        self.cfg = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = self.cfg.name   # Construct's config: empty, no yes
        self.roots = {}
        for name in ("work", "personal"):
            home = Path(self._home.name) / ".hermes" / "profiles" / name
            root = self.roots[name] = home / "plugin-data" / "construct"
            proj = root / "projects" / "lamp"
            (proj / "builds" / "20261114-101500-ab12").mkdir(parents=True)
            build = root / "shown" / "lamp" / "20261114-101500-ab12"
            build.mkdir(parents=True)
            (build / "card.json").write_text(json.dumps({"title": "Lamp", "kind": "construct", "scene": str(proj / "scene.json"),
                                                         "created": "2026-11-14T10:15:00"}))
            db = sqlite3.connect(home / "state.db")
            db.execute(SESSIONS)
            db.execute(MESSAGES)
            session(db, "s-" + name, new=7)
            message(db, "s-" + name, direct("construct_build", project="lamp"))
            db.commit()
            db.close()
        self.api = _load(PLUGIN / "dashboard" / "plugin_api.py", "construct_api_consent_under_test")
        self.u = self.api._usage()

    def tearDown(self):
        self.u._scans.clear()
        self.cfg.cleanup()
        super().tearDown()

    def every_route(self, root):
        """Every Metrics and How-it-was-made route on one profile's data, and the databases they opened."""
        from unittest import mock
        real = sqlite3.connect
        with mock.patch.object(self.u.sqlite3, "connect", side_effect=real) as opened, \
                mock.patch.object(self.u, "hermes_attribute", wraps=self.u.hermes_attribute) as attributed:
            out = (self.api.metrics(root, "lamp"), self.api.metrics_table(root), self.api.made(root, "lamp"))
        return out, [str(c.args[0]) for c in opened.call_args_list], attributed.call_count

    def test_another_hosts_yes_opens_no_hermes_database(self):
        self.u.set_consent(True, ["claude-code"])
        self.assertTrue(self.u.enabled())
        self.assertFalse(self.u.enabled("hermes"))
        for root in self.roots.values():
            (m, table, made), opened, attributed = self.every_route(root)
            self.assertEqual((opened, attributed), ([], 0))   # neither read: no open, no connect
            self.assertEqual(m["usage"]["tokens"]["sessions"], 0)
            self.assertEqual(table[0]["sessions"], 0)
            self.assertEqual([o["host"] for o in made["usage"]["off"]], ["hermes"])
            self.assertNotIn("s-work", json.dumps([m, table, made]))

    def test_a_yes_in_one_profile_reads_that_profiles_database_only(self):
        work_db = self.u.state_db(self.roots["work"])
        self.u.set_consent(True, ["hermes"], hermes_db=work_db)   # /construct usage on hermes, in the work profile
        (m, table, made), opened, attributed = self.every_route(self.roots["personal"])
        self.assertEqual((opened, attributed), ([], 0))
        self.assertEqual(made["usage"]["state"], "off")
        (m, table, made), opened, attributed = self.every_route(self.roots["work"])
        self.assertTrue(opened)
        self.assertTrue(all(o.endswith(str(work_db)) or str(work_db) in o for o in opened), opened)
        self.assertEqual(m["usage"]["tokens"]["sessions"], 1)
        self.assertEqual(made["usage"]["state"], "on")
        self.assertNotIn("s-personal", json.dumps([m, table, made]))
        self.u.set_consent(False, ["hermes"], hermes_db=work_db)   # taken back
        self.u._scans.clear()
        _, opened, attributed = self.every_route(self.roots["work"])
        self.assertEqual((opened, attributed), ([], 0))

    def test_a_yes_that_named_no_profile_counts_for_the_default_database_only(self):
        self.u.config_path().parent.mkdir(parents=True)
        self.u._write(self.u.config_path(), {"usage": {"hermes": True}})   # stored by 1.4.4 and earlier
        self.assertTrue(self.u.hermes_allowed(Path(self._home.name) / ".hermes" / "state.db"))
        for root in self.roots.values():
            self.assertFalse(self.u.hermes_allowed(self.u.state_db(root)))
            _, opened, attributed = self.every_route(root)
            self.assertEqual((opened, attributed), ([], 0))

    def test_the_off_switch_wins_over_a_stored_yes(self):
        self.u.set_consent(True, ["hermes"], hermes_db=self.u.state_db(self.roots["work"]))
        os.environ["CONSTRUCT_USAGE"] = "off"
        _, opened, attributed = self.every_route(self.roots["work"])
        self.assertEqual((opened, attributed), ([], 0))


if __name__ == "__main__":
    unittest.main()
