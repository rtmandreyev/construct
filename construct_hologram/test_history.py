"""Historical mode (history.py, footprints.py): periods and states, competing hypotheses, certainty by analogy,
error bands, the seven-step epistemic order, the evidence measure and its claimed grade, placement provenance in
worlds, and the footprint importer. Historical constructs stay ordinary constructs: every export reads one period."""

import copy
import json
import math
import re
import tempfile
import unittest
from pathlib import Path

from construct_hologram import audit as audit_mod, export, footprints, history, scene, studio, world

HERE = Path(__file__).resolve().parent


def ruin():
    """A small temple in two periods: three columns stand, seven are lost (by analogy, same building), and two
    scholars disagree about the roof."""
    return {
        "format": "construct-scene", "version": 2, "id": "test-ruin", "title": "A test ruin", "units": "m", "seed": 3,
        "subject": {"category": "architecture", "accuracy": "documented", "synthetic": False},
        "sources": [
            {"id": "plan", "kind": "drawing", "title": "Excavation plan, 1900", "rights": "public_domain", "date": "1900"},
            {"id": "report", "kind": "report", "title": "Excavation report", "rights": "reference_only"},
            {"id": "photo", "kind": "reference_image", "title": "Photograph, 2019", "rights": "permitted",
             "licence": "CC BY-SA 4.0", "credit": "A photographer, CC BY-SA 4.0, via Wikimedia Commons"},
            {"id": "doric", "kind": "analogy", "title": "A comparable Doric temple", "rights": "reference_only"},
            {"id": "alt", "kind": "reconstruction", "title": "Another scholar's reconstruction", "rights": "reference_only"}],
        "facts": [
            {"key": "stylobate-length", "value": 20.0, "unit": "m", "tolerance": 0.05, "certainty": "verified", "source": "report"},
            {"key": "column-height", "value": 6.0, "unit": "m", "tolerance": 0.1, "certainty": "verified", "source": "report"}],
        "history": {
            "periods": [{"id": "then", "label": "As built", "date": "c. 540 BC", "kind": "then"},
                        {"id": "now", "label": "Now", "date": "2026", "kind": "now"}],
            "built": "c. 570-540 BC",
            "hypotheses": [{"id": "flat", "label": "Low roof", "sources": ["report"], "confidence": "high"},
                           {"id": "steep", "label": "Steep roof", "sources": ["alt"], "confidence": "low"}],
            "claim": {"then": "Well documented", "now": "Well documented"}},
        "parts": [
            {"id": "stylobate", "role": "mass", "shape": {"type": "box", "size": [20, 1, 8]}, "at": [0, 0.5, 0],
             "certainty": "verified", "source": "report", "stage": 0, "history": {"state": "surviving"}},
            {"id": "col-standing", "role": "identity", "shape": {"type": "cylinder", "radius": 0.6, "height": 6},
             "at": [-9, 1, 3.4], "certainty": "verified", "basis": ["column-height"], "source": "report", "stage": 1,
             "history": {"state": "surviving"}, "repeat": {"count": 3, "step": {"at": [2, 0, 0]}}},
            {"id": "col-lost", "role": "structure", "shape": {"type": "cylinder", "radius": 0.6, "height": 6},
             "at": [-3, 1, 3.4], "certainty": {"size": "analogy", "shape": "analogy"},
             "analogy": {"of": "col-standing", "strength": "same_building"}, "stage": 1,
             "history": {"state": "lost", "band_m": 0.05}, "repeat": {"count": 7, "step": {"at": [2, 0, 0]}}},
            {"id": "roof-flat", "role": "structure", "shape": {"type": "box", "size": [20, 1.5, 8]}, "at": [0, 7.75, 0],
             "certainty": {"size": "traced", "shape": "analogy"}, "source": "plan",
             "analogy": {"of": "doric", "strength": "type"}, "stage": 2,
             "history": {"state": "lost", "band_m": 0.4, "hypothesis": "flat"}},
            {"id": "roof-steep", "role": "structure", "shape": {"type": "box", "size": [20, 3, 8]}, "at": [0, 8.5, 0],
             "certainty": "inferred", "source": "alt", "stage": 2,
             "history": {"state": "lost", "band_m": 1.0, "hypothesis": "steep",
                         "alternatives": [{"source": "report", "note": "a lower pitch from the cornice blocks"}]}}]}


def errs(s):
    return "\n".join(scene.validate(s))


class Format(unittest.TestCase):
    def test_a_valid_historical_construct(self):
        self.assertEqual(scene.validate(ruin()), [])

    def test_an_ordinary_construct_is_unchanged(self):
        s = ruin()
        del s["history"]
        for p in s["parts"]:
            p.pop("history")
            p.pop("analogy", None)
            if "analogy" in json.dumps(p["certainty"]):
                p["certainty"] = "inferred"
        self.assertEqual(scene.validate(s), [])
        self.assertNotIn("history", scene.compile_scene(s))

    def test_every_part_says_how_it_stands_in_time(self):
        s = ruin()
        s["parts"][0].pop("history")
        self.assertIn("how it stands in time", errs(s))

    def test_states_agree_with_periods(self):
        s = ruin()
        s["parts"][2]["history"]["periods"] = ["then", "now"]
        self.assertIn("a lost part is not present NOW", errs(s))
        s = ruin()
        s["parts"][0]["history"]["periods"] = ["then"]
        self.assertIn("a surviving part is present NOW", errs(s))
        s = ruin()
        s["parts"][0]["history"] = {"state": "later", "periods": ["then", "now"]}
        self.assertIn("not in the first period", errs(s))

    def test_periods_run_earliest_first_and_now_is_last(self):
        s = ruin()
        s["history"]["periods"].reverse()
        e = errs(s)
        self.assertIn("NOW is the last period", e)
        s = ruin()
        s["history"]["periods"].insert(1, {"id": "roman", "label": "Roman", "date": "1000 BC", "kind": "between"})
        self.assertIn("earliest first", errs(s))
        s["history"]["periods"][1]["date"] = "after 44 BC"
        self.assertEqual(errs(s), "")
        del s["history"]["periods"][1]["date"]
        self.assertIn("names its date", errs(s))

    def test_a_lost_part_carries_its_band(self):
        s = ruin()
        del s["parts"][2]["history"]["band_m"]
        self.assertIn("error band", errs(s))

    def test_hypotheses(self):
        s = ruin()
        s["parts"][0]["history"]["hypothesis"] = "flat"
        self.assertIn("common evidence of every hypothesis", errs(s))
        s = ruin()
        s["history"]["hypotheses"] = s["history"]["hypotheses"][:1]
        s["parts"][4]["history"].pop("hypothesis")
        self.assertIn("one hypothesis is no competition", errs(s))
        s = ruin()
        s["history"]["hypotheses"].append({"id": "dome", "label": "A dome", "sources": ["alt"], "confidence": "low"})
        self.assertIn("has no part of its own", errs(s))
        s = ruin()
        s["history"]["hypotheses"][0]["sources"] = ["nowhere"]
        self.assertIn("unknown source", errs(s))

    def test_analogy_names_its_comparable(self):
        s = ruin()
        del s["parts"][2]["analogy"]
        self.assertIn("names its comparable", errs(s))
        s = ruin()
        s["parts"][2]["analogy"]["of"] = "roof-flat"
        self.assertIn("itself reconstructed", errs(s))
        s = ruin()
        s["parts"][2]["analogy"]["strength"] = "similar"
        self.assertIn("same_building", errs(s))
        s = ruin()
        s["parts"][2]["certainty"] = "inferred"
        self.assertIn("neither axis of its certainty", errs(s))

    def test_analogy_works_in_any_construct(self):
        s = ruin()
        del s["history"]
        for p in s["parts"]:
            p.pop("history")
        s["parts"] = [p for p in s["parts"] if p["id"] != "roof-steep"]
        self.assertEqual(scene.validate(s), [])
        g = scene.compile_scene(s)
        lost = next(p for p in g["parts"] if p["id"] == "col-lost")
        self.assertEqual(lost["certainty"], "analogy")
        self.assertEqual(lost["analogy"], {"of": "col-standing", "strength": "same_building"})

    def test_a_lost_part_is_never_verified_by_a_photograph(self):
        s = ruin()
        s["parts"][2].update(certainty="verified", source="photo")
        s["parts"][2].pop("analogy")
        self.assertIn("never verified by a photograph", errs(s))

    def test_sources_and_facts_carry_dates_licences_and_tolerances(self):
        s = ruin()
        s["facts"][0]["tolerance"] = "small"
        self.assertIn("tolerance", errs(s))
        s = ruin()
        s["facts"].append({"key": "dedication", "value": "Apollo", "tolerance": 1, "certainty": "inferred"})
        self.assertIn("only a number has a tolerance", errs(s))

    def test_a_period_before_it_was_built_is_flagged(self):
        s = ruin()
        s["history"]["built"] = "1726-1743"
        self.assertIn("dated before the construct was begun", errs(s))

    def test_grading_by_rule(self):
        from construct_hologram import dossier
        g = lambda kind, note, unit="m", key="x", cert="verified": dossier.grade(
            {"key": key, "value": 1.0, "unit": unit, "certainty": cert, "note": note}, kind)[0]
        self.assertEqual(g("measurement", "survey 2019"), "verified")
        self.assertEqual(g("report", "p. 57; printed greatest diameter"), "verified")
        self.assertEqual(g("report", "excavation-plan reconstruction"), "traced")
        self.assertEqual(g("drawing", "plate III"), "traced")
        self.assertEqual(g("reconstruction", "printed reconstruction"), "analogy")
        self.assertEqual(g("reconstruction", "secondary report of Stillwell", key="w-stillwell-via-andrikou"), "traced")
        self.assertEqual(g("reconstruction", "measured in 2007"), "verified")
        self.assertEqual(g("reconstruction", "Doric proportions; not a surviving measurement"), "analogy")
        self.assertEqual(g("document", "legacy page"), "traced")
        self.assertEqual(g("report", "rounded; just below nine metres"), "traced")
        self.assertEqual(g("report", "p. 51", unit="date"), "verified")
        self.assertEqual(g("reconstruction", "restorations reported from conservation history", unit="date"), "traced")
        self.assertEqual(g("document", "dated parish entry", unit="date"), "verified")
        self.assertEqual(g("document", "basilica: three aisles", unit="count"), "verified")
        self.assertEqual(g("document", "printed reconstruction of the cella", unit="count"), "analogy")
        self.assertEqual(g("report", "authors associate removal with this interval", unit="date"), "inferred")
        self.assertEqual(g("report", "computed", cert="inferred"), "inferred")

    def test_years(self):
        self.assertEqual(history.year_of("c. 540 BC"), -540)
        self.assertEqual(history.year_of("c. 570-540 BC"), -540)
        self.assertEqual(history.year_of("c. 570-540 BC", last=False), -570)
        self.assertEqual(history.year_of("1726-1743"), 1743)
        self.assertEqual(history.year_of("1773"), 1773)
        self.assertIsNone(history.year_of("antiquity"))


class Compiled(unittest.TestCase):
    def setUp(self):
        self.s = ruin()
        self.g = scene.compile_scene(self.s)
        self.h = self.g["history"]

    def test_parts_carry_their_state_and_periods(self):
        by = {p["id"]: p for p in self.g["parts"]}
        self.assertEqual(by["stylobate"]["history"], {"state": "surviving", "periods": ["then", "now"]})
        self.assertEqual(by["col-lost"]["history"]["periods"], ["then"])
        self.assertEqual(by["roof-flat"]["history"]["hypothesis"], "flat")
        self.assertEqual(by["roof-steep"]["history"]["alternatives"][0]["source"], "report")

    def test_the_seven_step_order(self):
        ranks = {k: v["rank"] for k, v in self.h["parts"].items()}
        self.assertEqual(ranks["stylobate"], 1)       # surviving
        self.assertEqual(ranks["col-standing"], 1)
        self.assertEqual(ranks["col-lost"], 5)        # by analogy
        self.assertEqual(ranks["roof-flat"], 5)       # traced size, shape by analogy: the weaker axis
        self.assertEqual(ranks["roof-steep"], 6)      # inferred, read from one source
        s = ruin()
        s["parts"][2]["certainty"] = "verified"
        s["parts"][2]["source"] = "report"
        s["parts"][2].pop("analogy")
        self.assertEqual(scene.compile_scene(s)["history"]["parts"]["col-lost"]["rank"], 2)
        s["parts"][2]["certainty"] = {"size": "verified", "shape": "traced"}
        s["parts"][2]["source"] = "plan"
        self.assertEqual(scene.compile_scene(s)["history"]["parts"]["col-lost"]["rank"], 3)   # 0.05 m of 6 m: tight
        s["parts"][2]["history"]["band_m"] = 1.0
        self.assertEqual(scene.compile_scene(s)["history"]["parts"]["col-lost"]["rank"], 4)
        s["parts"][2]["certainty"] = "inferred"
        s["parts"][2]["source"] = "alt"
        s["parts"][2]["history"]["sources"] = ["report"]
        self.assertEqual(scene.compile_scene(s)["history"]["parts"]["col-lost"]["rank"], 4)  # several indirect sources
        s["parts"][2]["certainty"] = "decorative"
        self.assertEqual(scene.compile_scene(s)["history"]["parts"]["col-lost"]["rank"], 7)

    def test_a_measure_per_period(self):
        m = self.h["measure"]
        self.assertEqual(set(m), {"then", "now"})
        self.assertEqual(m["now"]["axes"], {"identity": 1.0, "size": 1.0, "shape": 1.0})
        self.assertLess(m["then"]["value"], m["now"]["value"])
        self.assertEqual(m["then"]["grade"], "Well documented")
        for a in ("identity", "size", "shape"):
            self.assertTrue(0 <= m["then"]["axes"][a] <= 1)

    def test_a_lost_part_traced_on_a_drawing_is_documented(self):
        part = {"certainty": {"size": "traced", "shape": "traced"}, "source": "plan", "history": {"state": "lost"}}
        self.assertEqual(history.axis_scores(ruin(), part, evidence=1)[0], 0.85)   # it was there: the drawing shows it
        mixed = {"certainty": {"size": "traced", "shape": "inferred"}, "source": "plan", "history": {"state": "lost", "band_m": 1}}
        s = ruin()
        s["parts"].append(dict(mixed, id="cornice", role="structure", shape={"type": "box", "size": [20, 0.5, 8]},
                               at=[0, 9.5, 0], stage=2))
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertFalse(any(e["code"] == "underclaim" and e["part"] == "cornice" for e in r["errors"]), r["errors"])

    def test_the_measure_is_weighted_by_built_volume(self):
        s = ruin()
        s["parts"][0]["shape"]["size"] = [20, 0.1, 8]   # a thin stylobate weighs less against the lost columns
        thin = scene.compile_scene(s)["history"]["measure"]["then"]["value"]
        self.assertLess(thin, self.h["measure"]["then"]["value"])

    def test_the_audit_checks_the_claim_both_ways(self):
        r = audit_mod.audit(self.s, self.g)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["info"]["history"]["ranks"], {"1": 2, "5": 2, "6": 1})
        s = ruin()
        s["history"]["claim"]["then"] = "Partly reconstructed"
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertIn("underclaim", [e["code"] for e in r["errors"]])
        s["history"]["claim"]["now"] = "Well documented"
        s["parts"][0]["certainty"] = "inferred"
        s["parts"][0]["source"] = None
        s["parts"][1]["certainty"] = "inferred"
        s["history"]["claim"]["then"] = "Well documented"
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertTrue(any(e["code"] == "overclaim" and "then claims" in e["message"] for e in r["errors"]), r["errors"])

    def test_a_part_that_claims_less_than_its_source(self):
        s = ruin()
        s["parts"][3]["certainty"] = {"size": "inferred", "shape": "analogy"}
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertTrue(any(e["code"] == "underclaim" and e["part"] == "roof-flat" for e in r["errors"]), r["errors"])

    def test_a_lost_copy_of_a_surviving_part_is_known_by_analogy(self):
        s = ruin()
        s["parts"][2]["certainty"] = "inferred"
        s["parts"][2].pop("analogy")
        s["parts"][2]["role"] = "identity"
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertTrue(any(w["code"] == "underclaim" and w["part"] == "col-lost" for w in r["warnings"]), r["warnings"])

    def test_the_report_names_the_measure(self):
        text = audit_mod.format_report(audit_mod.audit(self.s, self.g))
        self.assertIn("evidence measure, then: Well documented", text)


class States(unittest.TestCase):
    def test_now_is_what_survives(self):
        now = history.select(ruin(), "now")
        self.assertEqual([p["id"] for p in now["parts"]], ["stylobate", "col-standing"])
        self.assertEqual(scene.validate(now), [])
        self.assertIn("(Now)", now["title"])

    def test_then_under_each_hypothesis_keeps_the_common_evidence(self):
        flat = history.select(ruin(), "then", "flat")
        steep = history.select(ruin(), "then", "steep")
        common = lambda s: [p for p in s["parts"] if p["id"] not in ("roof-flat", "roof-steep")]
        self.assertEqual(common(flat), common(steep))
        self.assertIn("roof-flat", [p["id"] for p in flat["parts"]])
        self.assertIn("roof-steep", [p["id"] for p in steep["parts"]])
        for s in (flat, steep):
            self.assertEqual(scene.validate(s), [])

    def test_the_default_state(self):
        d = history.select(ruin())
        self.assertEqual(len(d["parts"]), 4)          # then, under the first hypothesis
        plain = ruin()
        del plain["history"]
        self.assertIs(history.select(plain), plain)     # an ordinary construct comes back as it is

    def test_a_comparable_outside_the_period(self):
        s = ruin()
        s["parts"].append({"id": "steps-restored", "role": "structure", "shape": {"type": "box", "size": [4, 0.4, 2]},
                           "at": [-8, 0.2, 5], "certainty": "inferred", "source": "photo", "stage": 0,
                           "history": {"state": "restored", "periods": ["now"], "band_m": 0.3}})
        s["parts"].append({"id": "steps-lost", "role": "structure", "shape": {"type": "box", "size": [20, 0.4, 10]},
                           "at": [0, 0.2, 0], "certainty": "analogy", "stage": 0,
                           "analogy": {"of": "steps-restored", "strength": "same_building"},
                           "history": {"state": "lost", "band_m": 0.1}})
        self.assertEqual(scene.validate(s), [])
        then = history.select(s, "then")
        lost = next(p for p in then["parts"] if p["id"] == "steps-lost")
        self.assertEqual(lost["analogy"]["of"], "photo")
        self.assertIn("steps-restored", lost["analogy"]["note"])
        self.assertEqual(scene.validate(then), [])

    def test_unknown_period_or_hypothesis(self):
        with self.assertRaises(ValueError):
            history.select(ruin(), "middle")
        with self.assertRaises(ValueError):
            history.select(ruin(), "then", "dome")
        plain = ruin()
        del plain["history"]
        with self.assertRaises(ValueError):
            history.select(plain, "now")

    def test_every_export_reads_one_period(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "ruin.json"
            src.write_text(json.dumps(ruin()))
            for period, n in (("then", 4), ("now", 2)):
                out = Path(d) / ("%s.glb" % period)
                code = studio.run(studio_args("export", str(src), out=str(out), period=period))
                self.assertEqual(code, 0)
                self.assertTrue(out.exists())
            import struct as st
            raw = (Path(d) / "then.glb").read_bytes()
            n = st.unpack("<I", raw[12:16])[0]
            gl = json.loads(raw[20:20 + n])
            root = next(x for x in gl["nodes"] if "history" in x.get("extras", {}).get("construct", {}))
            self.assertEqual(root["extras"]["construct"]["history"]["period"], "then")
            self.assertEqual(root["extras"]["construct"]["history"]["ranks"]["col-lost"], 5)
            lost = next(x for x in gl["nodes"] if x.get("extras", {}).get("construct", {}).get("id") == "col-lost")
            self.assertEqual(lost["extras"]["construct"]["history"]["state"], "lost")
            self.assertEqual(lost["extras"]["construct"]["analogy"]["strength"], "same_building")
            out = Path(d) / "now.json"
            self.assertEqual(studio.run(studio_args("period", str(src), out=str(out), period="now", force=True)), 0)
            self.assertEqual(len(json.loads(out.read_text())["parts"]), 2)
            g, rep, _ = studio.build(str(src), str(Path(d) / "page"))
            self.assertTrue(rep["ok"], rep["errors"])
            page = (Path(d) / "page" / "construct.html").read_text()
            self.assertIn('"history"', page)


class Page(unittest.TestCase):
    """The page carries historical mode (viewer/history.js) only when the geometry has a history."""

    def test_a_historical_page_and_a_stock_page(self):
        from construct_hologram import render
        g = scene.compile_scene(ruin())
        html, _ = render.build_html(g)
        self.assertIn("Construct historical mode in the page", html)
        plain = ruin()
        del plain["history"]
        for q in plain["parts"]:
            q.pop("history")
        plain["parts"] = [q for q in plain["parts"] if q["id"] != "roof-steep"]
        html, _ = render.build_html(scene.compile_scene(plain))
        self.assertNotIn("Construct historical mode in the page", html)

    def test_the_light_view_keeps_the_standard_look_and_the_camera_stays(self):
        js = (HERE / "viewer" / "hologram.js").read_text(encoding="utf-8")
        self.assertIn("if (uHistOn < 0.5 || uMode < 0.5) return d;", js)            # no history line types in light
        self.assertIn("if (uHistOn < 0.5 || uMode < 0.5 || !(", js)                  # no ghost tint in light
        hj = (HERE / "viewer" / "history.js").read_text(encoding="utf-8")
        set_period = hj[hj.index("function setPeriod"):hj.index("function setHyp")]
        self.assertNotIn("HOLO.view", set_period)                                    # a change of period never moves the camera

    def test_the_skills_historical_reference_is_the_doc(self):
        ref = (HERE / "skill" / "references" / "historical.md").read_text(encoding="utf-8")
        self.assertEqual(ref, (HERE.parent / "docs" / "HISTORICAL.md").read_text(encoding="utf-8"),
                         "copy docs/HISTORICAL.md to construct_hologram/skill/references/historical.md")

    def test_the_viewer_knows_analogy_and_the_history_texture(self):
        js = (HERE / "viewer" / "hologram.js").read_text(encoding="utf-8")
        self.assertIn('analogy: 13, "analogy-1": 14, "analogy-2": 15, "analogy-3": 16', js)
        self.assertIn("uniform vec3 uCertColor[17];", js)
        self.assertEqual(js.count("[0.74, 0.9, 0.36], [0.56, 0.62, 0.4], [0.68, 0.8, 0.38], [0.78, 0.98, 0.3]]"), 1)
        hj = (HERE / "viewer" / "history.js").read_text(encoding="utf-8")
        self.assertIn("Math.ceil(n / 640)) * 1280 * 4", hj)   # the layout histA/histB read: 640 parts to a row
        self.assertIn("ivec2((i % 640) * 2, i / 640)", js)


class PanelsApart(unittest.TestCase):
    """Owner (the Parthenon in Hermes): the provenance legend was drawn over the then-and-now panel. With provenance
    on, the panel, the legend and the caption each keep their own place, in a small card and a large page, with the
    Hermes card's own CSS (the loader's) or without."""

    def test_the_legend_never_covers_the_then_and_now_panel(self):
        from construct_hologram import render
        if not render.find_browser():
            self.skipTest("no browser")
        import re as _re
        loader = (HERE.parent / "hosts" / "hermes" / "construct" / "templates" / "loader.html").read_text(encoding="utf-8")
        raw = _re.search(r'var CARD_CSS = "(.*?)";\n', loader, _re.S).group(1)
        card = "".join(_re.findall(r'"((?:[^"\\]|\\.)*)"', '"' + raw + '"'))
        html, _ = render.build_html(scene.compile_scene(ruin()))
        with tempfile.TemporaryDirectory() as t:
            page = Path(t) / "construct.html"
            page.write_text(html, encoding="utf-8")
            for w, h in ((760, 420), (1280, 800)):
                for in_card in (False, True):
                    b = render.Browser(w, h, 1.0)
                    try:
                        try:
                            b.open(page.as_uri())   # the page reports a missing WebGL2 as it opens
                            b.evaluate("HOLO.ready")
                        except render.CaptureError as e:
                            # 17 Dec: a CI runner's browser came up without WebGL2 (v1.4.3 tag run, ubuntu): the
                            # page cannot start there, which says nothing about the layout under test
                            if "WebGL2 is not available" in str(e):
                                self.skipTest("this browser has no WebGL2")
                            raise
                        if in_card:
                            b.evaluate("(() => { const d = document.createElement('div'); d.innerHTML = %r; document.head.appendChild(d.firstChild); })()" % card)
                        b.evaluate("HOLO.action('skip')")
                        b.evaluate("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'p', bubbles: true}))")
                        b.evaluate("new Promise(r => setTimeout(r, 400))")
                        r = json.loads(b.evaluate("JSON.stringify(['.history', '.legend', '.caption'].map(q => { const e = document.querySelector(q); return e ? e.getBoundingClientRect() : null; }))"))
                    finally:
                        b.close()
                    panel, legend, caption = r
                    meet = lambda a, c: a and c and a["width"] and c["width"] and a["height"] and c["height"] and not (
                        a["right"] <= c["left"] or c["right"] <= a["left"] or a["bottom"] <= c["top"] or c["bottom"] <= a["top"])
                    with self.subTest(size=(w, h), card=in_card):
                        self.assertTrue(panel and legend and legend["height"] > 0, r)
                        self.assertFalse(meet(panel, legend), r)
                        self.assertFalse(meet(caption, legend), r)
                        self.assertLessEqual(panel["top"], h)   # the panel starts in view


class Critic(unittest.TestCase):
    def test_the_critic_gets_a_provenance_pass(self):
        from construct_hologram import critic
        s = ruin()
        brief = critic.history_brief(s, scene.compile_scene(s))
        self.assertEqual(brief["surviving"], 2)
        self.assertEqual([r["parts"] for r in brief["reconstructed"]], [["col-lost"], ["roof-flat"], ["roof-steep"]])
        self.assertEqual(brief["reconstructed"][0]["analogy"]["strength"], "same_building")
        text = critic.packet_text({"title": "t", "scene_sha256": "x", "request": None, "identity": [], "pairs": [],
                                   "renders": [], "history": brief})
        self.assertIn("Under-claims are defects exactly as over-claims", text)
        self.assertIn('"band_m": 0.05', text)


class Dossier(unittest.TestCase):
    """A research dossier into a build: every fact re-graded, bands from the spread, the ground truth held out."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        dz = self.d / "dossier"
        dz.mkdir()
        (dz / "sources.json").write_text(json.dumps([
            {"id": "powell-1905", "kind": "report", "title": "Excavation report", "rights": "public_domain"},
            {"id": "andrikou-2019", "kind": "reconstruction", "title": "A reconstruction study", "rights": "reference_only"},
            {"id": "plan-1901", "kind": "drawing", "title": "Ground plan", "rights": "public_domain"},
            {"id": "ccp-2007", "kind": "document", "title": "A web compilation", "rights": "reference_only"}]))
        f = lambda k, v, src, note, cert="verified": {"key": k, "value": v, "unit": "m", "tolerance": 0.005,
                                                      "certainty": cert, "source": src, "note": note}
        (dz / "facts.json").write_text(json.dumps([
            f("stylobate-length-powell", 53.3, "powell-1905", "p. 55; measured on the foundations"),
            f("stylobate-length-andrikou-option-a", 53.46, "andrikou-2019", "p. 25; printed reconstruction"),
            f("stylobate-length-andrikou-upper-bound", 53.74, "andrikou-2019", "p. 25; printed maximum"),
            f("stylobate-width-stillwell-via-andrikou", 21.58, "andrikou-2019", "secondary report of Stillwell"),
            f("cella-length-plan", 16.0, "plan-1901", "read on plate III"),
            f("door-height-andrikou", 6.06, "andrikou-2019", "Doric proportions; not a surviving measurement"),
            f("interaxial-2007", 4.01, "andrikou-2019", "measured in 2007; NOW geometry"),
            f("stylobate-length-ccp", 53.82, "ccp-2007", "legacy page"),
            f("dome-height", 24.0, "powell-1905", "survey ±0.02 m")]))
        (dz / "ground_truth.json").write_text(json.dumps({"what": "test", "checks": [
            {"key": "stylobate-length-ccp", "value": 53.82, "unit": "m", "tolerance": 0.005, "source": "ccp-2007"}]}))

    def tearDown(self):
        self.tmp.cleanup()

    def run_import(self, cfg=None):
        from construct_hologram import dossier
        return dossier.import_dossier(self.d / "dossier", cfg or {})

    def test_every_fact_is_re_graded_and_keeps_the_dossiers_word(self):
        r = self.run_import()
        by = {q["key"]: q for q in r["facts"]}
        self.assertEqual(by["stylobate-length-powell"]["grade"], "verified")
        self.assertEqual(by["stylobate-length-andrikou-option-a"]["grade"], "analogy")
        self.assertEqual(by["stylobate-width-stillwell-via-andrikou"]["grade"], "traced")
        self.assertEqual(by["cella-length-plan"]["grade"], "traced")
        self.assertEqual(by["door-height-andrikou"]["grade"], "analogy")     # "not a surviving measurement" is no measurement
        self.assertEqual(by["interaxial-2007"]["grade"], "verified")
        for q in r["facts"]:
            self.assertEqual(q["dossier_certainty"], "verified")
            self.assertEqual(q["dossier_tolerance"], 0.005)
            self.assertEqual(q["certainty"], "verified" if q["grade"] == "verified" else "inferred")
            self.assertTrue(q["grade_reason"])

    def test_bands_come_from_the_spread_never_the_rounding(self):
        by = {q["key"]: q for q in self.run_import()["facts"]}
        self.assertAlmostEqual(by["stylobate-length-powell"]["band"], 0.08)        # (53.46 - 53.3) / 2; the bound is not a value
        self.assertIn("spread", by["stylobate-length-powell"]["band_basis"])
        # a reconstructed outline: at least 1% of its length (provisional, not yet calibrated)
        self.assertAlmostEqual(by["stylobate-length-andrikou-option-a"]["band"], 0.5346)
        self.assertIn("provisional floor, not yet calibrated", by["stylobate-length-andrikou-option-a"]["band_basis"])
        self.assertEqual(by["stylobate-length-andrikou-upper-bound"]["bound"], "upper")
        self.assertNotIn("band", by["stylobate-length-andrikou-upper-bound"])
        self.assertAlmostEqual(by["dome-height"]["band"], 0.02)                    # a stated survey precision
        self.assertIn("stated reading tolerance", by["cella-length-plan"]["band_basis"])
        self.assertEqual(by["cella-length-plan"]["band"], 0.005)                    # supplied tolerance, not an assumed band

    def test_the_ground_truth_is_held_out_and_a_leak_fails(self):
        from construct_hologram import dossier
        r = self.run_import({"holdout": {"patterns": ["*-2007"]}})
        self.assertEqual({q["key"] for q in r["holdout"]["facts"]}, {"stylobate-length-ccp", "interaxial-2007"})
        self.assertNotIn("stylobate-length-ccp", {q["key"] for q in r["facts"]})
        dossier.write(r, self.d / "build", self.d / "heldout" / "holdout.json")
        self.assertEqual(dossier.check_build([self.d / "build"], self.d / "heldout" / "holdout.json"), [])
        s = ruin()
        s["facts"].append({"key": "stylobate-length-ccp", "value": 53.82, "unit": "m", "certainty": "inferred"})
        (self.d / "build" / "scene.json").write_text(json.dumps(s))
        self.assertEqual(dossier.check_build([self.d / "build"], self.d / "heldout" / "holdout.json"),
                         ["scene.json: stylobate-length-ccp"])

    def test_overrides_need_a_fact_and_imported_facts_drop_into_a_scene(self):
        from construct_hologram import dossier
        with self.assertRaises(dossier.DossierError):
            self.run_import({"overrides": {"no-such-fact": {"grade": "verified"}}})
        r = self.run_import({"overrides": {"cella-length-plan": {"grade": "verified", "reason": "a survey after all"}}})
        by = {q["key"]: q for q in r["facts"]}
        self.assertEqual(by["cella-length-plan"]["grade"], "verified")
        s = ruin()
        s["sources"] += [x for x in r["sources"] if x["id"] not in {y["id"] for y in s["sources"]}]
        s["facts"] += r["facts"]
        self.assertEqual(scene.validate(s), [])

    def test_a_part_claims_no_more_than_its_basis_facts_grade(self):
        r = self.run_import()
        s = ruin()
        s["sources"] += r["sources"]
        s["facts"] += r["facts"]
        s["parts"][0]["basis"] = ["stylobate-length-andrikou-option-a"]   # cites a source, but its size rests on a reconstruction
        e = audit_mod.audit(s, scene.compile_scene(s))
        self.assertTrue(any(x["code"] == "overclaim" and "graded at most analogy" in x["message"] for x in e["errors"]), e["errors"])


class ImportConfigNotes(unittest.TestCase):
    setUp, tearDown, run_import = Dossier.setUp, Dossier.tearDown, Dossier.run_import

    def test_the_starter_configs_notes_are_accepted_and_never_reach_the_build(self):
        """Dresden: the starter import.json carries a top-level about and a holdout.why; the schema took neither.
        Both are the config's own notes: accepted, still strict about every other key, and the why is not copied into
        the build's import report (it may say in words what was held out)."""
        cfg = {"format": "construct-dossier-import", "version": 1, "about": "How the dossier becomes build input.",
               "holdout": {"why": "The rebuild's published dimensions are the ground truth.", "patterns": ["now-*"]},
               "overrides": {}}
        from construct_hologram import dossier
        self.assertIs(dossier.validate_config(cfg), cfg)
        for bad in ({"abuot": "x"}, {"holdout": {"whyy": "x"}}, {"about": ""}, {"holdout": {"why": 3}}):
            with self.assertRaises(dossier.DossierError):
                dossier.validate_config(bad)
        self.assertIn("about", dossier.config_schema()["properties"])
        r = self.run_import(dict(cfg, holdout={"why": "the ccp figure is the check", "keys": ["stylobate-length-ccp"]}))
        self.assertEqual(r["report"]["holdout_rule"], {"keys": ["stylobate-length-ccp"]})   # the rule, not its note
        self.assertNotIn("the ccp figure is the check", json.dumps({k: v for k, v in r.items() if k != "holdout"}))


class DossierKeys(unittest.TestCase):
    """Found in the Heraion dry run: a check holds out its own source's figure, not another source's reading of the
    same quantity; two sources of one key stay apart; a source no number came from still reaches the build."""

    def test_one_fact_per_source_and_the_check_holds_out_its_source_only(self):
        from construct_hologram import dossier
        with tempfile.TemporaryDirectory() as t:
            dz = Path(t)
            (dz / "sources.json").write_text(json.dumps([
                {"id": "table", "kind": "document", "title": "A table", "rights": "reference_only"},
                {"id": "guide", "kind": "document", "title": "A guide", "rights": "reference_only"},
                {"id": "survey", "kind": "report", "title": "The survey", "rights": "reference_only"},
                {"id": "museum", "kind": "document", "title": "A museum page", "rights": "reference_only"}]))
            f = lambda k, v, src: {"key": k, "value": v, "unit": "m", "certainty": "verified", "source": src, "note": "p. 1"}
            (dz / "facts.json").write_text(json.dumps([f("stylobate-length", 50.0, "table"), f("stylobate-length", 50.1, "guide"),
                                                       f("stylobate-width", 18.8, "table"), f("stylobate-width", 18.75, "survey")]))
            (dz / "ground_truth.json").write_text(json.dumps({"what": "the survey", "checks": [
                {"key": "stylobate-width", "value": 18.75, "unit": "m", "source": "survey"}]}))
            r = dossier.import_dossier(dz, {})
        keys = sorted(q["key"] for q in r["facts"])
        self.assertEqual(keys, ["stylobate-length-guide", "stylobate-length-table", "stylobate-width-table"])
        self.assertEqual([q["source"] for q in r["holdout"]["facts"]], ["survey"])
        by = {q["key"]: q for q in r["facts"]}
        self.assertEqual(by["stylobate-width-table"]["dossier_key"], "stylobate-width")
        self.assertEqual(by["stylobate-length-table"]["quantity"], "stylobate-length")   # one quantity, two sources
        self.assertIn("half the spread", by["stylobate-length-table"]["band_basis"])
        self.assertEqual(sorted(s["id"] for s in r["sources"]), ["guide", "museum", "table"])   # not the survey

    def test_a_figure_reconstructed_from_survivors_is_not_measured_and_renamed_keys_validate(self):
        from construct_hologram import dossier
        k = lambda kind: {"report": "report", "reconstruction": "reconstruction"}[kind]
        f = {"key": "internal-column-height", "value": 4.954, "unit": "m", "certainty": "verified",
             "note": "Reconstructed from surviving smaller capitals and shafts, section 2.6."}
        self.assertNotEqual(dossier.grade(f, "reconstruction")[0], "verified")
        self.assertEqual(dossier.grade(dict(f, note="derived from the euthynteria length"), "report"),
                         ("inferred", "worked out from other figures"))
        self.assertEqual(dossier.grade(dict(f, note="measured on the surviving shaft, section 2.6"), "report")[0], "verified")
        with tempfile.TemporaryDirectory() as t:   # a renamed fact keeps dossier_key, which the scene accepts
            dz = Path(t)
            (dz / "sources.json").write_text(json.dumps([{"id": "a", "kind": "report", "title": "A", "rights": "reference_only"},
                                                         {"id": "b", "kind": "report", "title": "B", "rights": "reference_only"}]))
            (dz / "facts.json").write_text(json.dumps([{"key": "span", "value": 9.0, "unit": "m", "certainty": "verified", "source": "a"},
                                                       {"key": "span", "value": 9.1, "unit": "m", "certainty": "verified", "source": "b"}]))
            r = dossier.import_dossier(dz, {})
        s = ruin()
        s["sources"] += [{"id": "a", "kind": "report", "title": "A", "rights": "reference_only"},
                         {"id": "b", "kind": "report", "title": "B", "rights": "reference_only"}]
        s["facts"] += r["facts"]
        self.assertTrue(all("dossier_key" in q for q in r["facts"]))
        self.assertNotIn("dossier_key", errs(s))

    def test_a_count_without_a_unit_gets_one(self):
        from construct_hologram import dossier
        with tempfile.TemporaryDirectory() as t:
            dz = Path(t)
            (dz / "sources.json").write_text(json.dumps([{"id": "a", "kind": "document", "title": "A", "rights": "reference_only"}]))
            (dz / "facts.json").write_text(json.dumps([{"key": "columns", "value": 9, "certainty": "verified", "source": "a"},
                                                       {"key": "ratio", "value": 0.8, "unit": "", "certainty": "verified", "source": "a"}]))
            r = dossier.import_dossier(dz, {})
        self.assertEqual({q["key"]: q["unit"] for q in r["facts"]}, {"columns": "count", "ratio": "ratio"})

    def test_a_traced_size_rests_on_a_traced_dimension_and_a_traced_shape_on_a_drawing(self):
        s = ruin()
        s["facts"].append({"key": "col-height-table", "value": 6.0, "unit": "m", "certainty": "inferred",
                           "grade": "traced", "grade_reason": "a rounded published figure", "source": s["sources"][0]["id"]})
        p = s["parts"][1]
        p["certainty"], p["basis"] = {"size": "traced", "shape": "inferred"}, ["col-height-table"]
        p.pop("source", None)
        self.assertNotIn("traced", errs(s))
        p["certainty"] = {"size": "inferred", "shape": "traced"}
        self.assertIn("(a traced shape)", errs(s))


class DresdenRule(unittest.TestCase):
    """Adopted by the owner after Dresden (2026-11-13): disagreeing scales widen the band; what a check runs between is
    named before the run; a span the construct does not build is said, not counted."""

    def test_a_band_covers_every_scale_reading(self):
        s = ruin()
        f = {"key": "finial-top", "value": 78.52, "unit": "m", "certainty": "inferred", "grade": "traced",
             "band": 1.09, "readings": [78.52, 85.0], "source": "plan"}
        s["facts"].append(f)
        self.assertIn("must cover every reading (at least 6.48)", errs(s))
        f["band"] = 6.5
        self.assertEqual(errs(s), "")

    def test_a_check_names_its_endpoints_and_an_unbuilt_span_is_not_counted(self):
        s = ruin()
        hold = {"checks": [{"key": "height-to-cross", "value": 12.0, "unit": "m"},
                           {"key": "length", "value": 20.0, "unit": "m"}]}
        r = history.calibrate(s, scene.compile_scene(s), hold, {
            "height-to-cross": {"measure": "extent", "parts": "*", "axis": "y", "endpoints": "the ground to the top of the cross",
                                "unbuilt": "the cross (the drawing does not show it)"},
            "length": {"measure": "extent", "parts": "stylobate", "axis": "x"}})
        by = {c["key"]: c for c in r["checks"]}
        self.assertTrue(by["height-to-cross"]["status"].startswith("not checked: the construct does not build the cross"))
        self.assertEqual(by["length"]["status"], "unmapped: the map names no endpoints for this check")
        self.assertEqual(r["checked"], 0)


class Calibration(unittest.TestCase):
    def test_the_truth_inside_or_outside_the_bands(self):
        s = ruin()
        g = scene.compile_scene(s)
        hold = {"checks": [{"key": "len", "value": 20.03, "unit": "m", "tolerance": 0.0},
                           {"key": "far", "value": 30.0, "unit": "m"},
                           {"key": "standing", "value": 3, "unit": "count"},
                           {"key": "spacing", "value": 6.0, "unit": "m"},
                           {"key": "cella", "value": 2, "unit": "count"},
                           {"key": "unmapped", "value": 1, "unit": "count"}]}
        s["parts"][0]["history"]["band_m"] = 0.05
        e = "the stylobate's west edge to its east edge"
        m = {"len": {"measure": "extent", "parts": "stylobate", "axis": "x", "endpoints": e},
             "far": {"measure": "extent", "parts": "stylobate", "axis": "x", "endpoints": e},
             "standing": {"measure": "count", "parts": "col-standing", "period": "now", "endpoints": "standing columns"},
             "spacing": {"measure": "distance", "parts": ["col-standing", "col-lost"], "axis": "x", "endpoints": "axis to axis"},
             "cella": {"measure": "not_built", "why": "an open question"}}
        r = history.calibrate(s, scene.compile_scene(s), hold, m)
        by = {c["key"]: c for c in r["checks"]}
        self.assertTrue(by["len"]["inside"])            # 20 m built, ±0.05: 20.03 is inside
        self.assertFalse(by["far"]["inside"])
        self.assertTrue(by["standing"]["inside"])       # three standing copies now
        self.assertEqual(by["cella"]["status"], "not built: an open question")
        self.assertEqual(by["unmapped"]["status"], "unmapped")
        self.assertEqual((r["checked"], r["inside"]), (4, 3))
        lvl = history.calibrate(s, scene.compile_scene(s), {"checks": [{"key": "roof", "value": 7.0, "unit": "m"}]},
                                {"roof": {"measure": "level", "parts": "roof-flat", "edge": "bottom", "endpoints": "ground to the roof's underside"}})
        self.assertAlmostEqual(lvl["checks"][0]["construct"], 7.0)   # the flat roof's underside, 7 m above the ground
        self.assertIn("3 of 4 held-out checks inside", history.format_calibration(r)[0])


class SolCorinth(unittest.TestCase):
    """Found in the Sol Corinth run: measured survivors graded as guesses, defects delivered without a word, a
    consistency check reported as if it were the check."""

    def test_measured_survivors_graded_as_guesses_are_flagged(self):
        s = ruin()
        s["parts"][0]["certainty"] = "inferred"      # the stylobate stands, and the report measured it
        s["parts"][1]["certainty"] = "inferred"
        s["parts"].append(dict(s["parts"][0], id="step", at=[0, -0.2, 0], shape={"type": "box", "size": [21, 0.4, 9]}))
        r = audit_mod.audit(s, scene.compile_scene(s))
        got = [w for w in r["warnings"] if w["code"] == "survivors-unmeasured"]
        self.assertTrue(got, r["warnings"])
        self.assertIn("3 of 3 parts", got[0]["message"])
        r = audit_mod.audit(ruin(), scene.compile_scene(ruin()))
        self.assertFalse([w for w in r["warnings"] if w["code"] == "survivors-unmeasured"])

    def test_the_report_lists_known_defects_per_period_with_their_reasons(self):
        s = ruin()
        s["parts"].append({"id": "stray-block", "role": "structure", "shape": {"type": "box", "size": [1, 1, 12]},
                           "at": [5, 0.5, 0], "certainty": "inferred", "stage": 2, "history": {"state": "surviving"}})
        defects = history.fit_defects(s)
        self.assertTrue(any("stray-block" in i["parts"] for _, i in defects), defects)
        text = history.explain(s, scene.compile_scene(s), defects=defects, reasons={})
        self.assertIn("## Known defects (the fit check, per period)", text)
        self.assertIn("**Not done:**", text)
        text = history.explain(s, scene.compile_scene(s), defects=defects,
                               reasons={"stray-block": "a fallen drum lying on the stylobate, as found"})
        self.assertIn("**Kept, because:** a fallen drum", text)
        self.assertEqual(history.fit_defects(ruin()), [])   # the two roofs are other hypotheses: never counted together


class CalibrationBands(unittest.TestCase):
    def test_a_surviving_part_takes_its_basis_dimensions_band(self):
        s = ruin()
        s["facts"].append({"key": "stylobate-length-table", "value": 20.0, "unit": "m", "certainty": "inferred",
                           "grade": "traced", "grade_reason": "a rounded figure", "band": 0.1, "source": s["sources"][0]["id"]})
        s["parts"][0]["basis"] = ["stylobate-length-table"]
        s["parts"][0]["history"].pop("band_m", None)
        e = "the stylobate's west edge to its east edge"
        r = history.calibrate(s, scene.compile_scene(s), {"checks": [{"key": "len", "value": 20.05, "unit": "m"}]},
                              {"len": {"measure": "extent", "parts": "stylobate", "axis": "x", "endpoints": e}})
        self.assertEqual(r["checks"][0]["band"], 0.1)
        self.assertTrue(r["checks"][0]["inside"])
        self.assertEqual(r["checks"][0]["band_basis"], "its basis facts' bands")


class StrangersPath(unittest.TestCase):
    """What a first-time agent needs (found in the clean-slate Sol test): the split is not optional, and the report
    has a fixed outline."""

    def dossier(self, d, truth=True):
        dz = Path(d) / "dossier"
        dz.mkdir(parents=True, exist_ok=True)
        (dz / "sources.json").write_text(json.dumps([
            {"id": "survey-1950", "kind": "report", "title": "A survey, 1950", "rights": "public_domain", "date": "1950"},
            {"id": "rebuild-2004", "kind": "document", "title": "The rebuilt bridge's data sheet", "rights": "reference_only", "date": "2004"}]))
        (dz / "facts.json").write_text(json.dumps([
            {"key": "arch-span", "value": 28.7, "unit": "m", "tolerance": 0.05, "certainty": "verified", "source": "survey-1950", "note": "measured"},
            {"key": "rebuilt-span", "value": 28.8, "unit": "m", "tolerance": 0.05, "certainty": "verified", "source": "rebuild-2004", "note": "the bridge rebuilt in 2004"}]))
        if truth:
            (dz / "ground_truth.json").write_text(json.dumps({"what": "the rebuild", "checks": [
                {"key": "rebuilt-span", "value": 28.8, "unit": "m", "tolerance": 0.05, "source": "rebuild-2004"}]}))
        return dz

    def test_a_later_rebuild_with_nothing_held_out_is_refused(self):
        from construct_hologram import dossier
        with tempfile.TemporaryDirectory() as d:
            dz = self.dossier(d, truth=False)
            with self.assertRaises(dossier.DossierError) as e:
                dossier.import_dossier(dz)
            self.assertIn("ground_truth.json", str(e.exception))
            self.assertIn("fact rebuilt-span", str(e.exception))
            r = dossier.import_dossier(dz, no_holdout="the rebuild was never surveyed")
            self.assertIn("NOTHING IS HELD OUT", r["report"]["warnings"][0])
            self.assertEqual(r["report"]["no_holdout"], "the rebuild was never surveyed")
            ok = dossier.import_dossier(self.dossier(Path(d) / "b"))
            self.assertEqual([q["key"] for q in ok["holdout"]["facts"]], ["rebuilt-span"])
            self.assertEqual(ok["report"]["warnings"], [])

    def test_the_final_report_has_a_fixed_outline(self):
        s = ruin()
        g = scene.compile_scene(s)
        cal = history.calibrate(s, g, {"checks": [{"key": "len", "value": 20.03, "unit": "m"}]},
                                {"len": {"measure": "extent", "parts": "stylobate", "axis": "x", "endpoints": "edge to edge"}})
        text = history.explain(s, g, cal, "- The roof's pitch: two reconstructions disagree.\n")
        for heading in ("## How sure each period is", "## The held-out check", "## Open questions"):
            self.assertIn(heading, text)
        self.assertIn("**As built (c. 540 BC): Well documented**", text)
        self.assertIn("2 survive", text)
        self.assertIn("len (edge to edge): the source gives 20.03 m", text)
        self.assertIn("- The roof's pitch", text)
        self.assertIn("**No independent check**: none surveyed", history.explain(s, g, None, None, "none surveyed"))


class Support(unittest.TestCase):
    def house(self, x):
        return {"format": "construct-scene", "version": 2, "id": "h", "title": "h", "units": "m", "seed": 1,
                "subject": {"category": "architecture", "accuracy": "approximate", "synthetic": False},
                "sources": [], "facts": [], "parts": [
                    {"id": "cliff", "role": "structure", "shape": {"type": "box", "size": [10, 6, 10], "anchor": "base"},
                     "at": [0, 0, 0], "certainty": "inferred", "stage": 0},
                    {"id": "house", "role": "mass", "shape": {"type": "box", "size": [8, 5, 6], "anchor": "base"},
                     "at": [x, 6, 0], "certainty": "inferred", "stage": 1}]}

    def test_a_house_mostly_off_its_cliff_is_flagged_and_one_on_it_is_not(self):
        for x, flagged in ((0, False), (8.5, True)):
            s = self.house(x)
            r = audit_mod.audit(s, scene.compile_scene(s))
            got = [w for w in r["warnings"] if w["code"] == "unsupported-base"]
            self.assertEqual(bool(got), flagged, r["warnings"])
            if flagged:
                self.assertIn("lower it onto cliff", got[0]["message"])

    def test_a_lintel_on_two_posts_is_held(self):
        s = self.house(0)
        s["parts"] = [{"id": "post-l", "role": "structure", "shape": {"type": "box", "size": [1, 4, 1], "anchor": "base"}, "at": [-4, 0, 0], "certainty": "inferred", "stage": 0},
                      {"id": "post-r", "role": "structure", "shape": {"type": "box", "size": [1, 4, 1], "anchor": "base"}, "at": [4, 0, 0], "certainty": "inferred", "stage": 0},
                      {"id": "lintel", "role": "mass", "shape": {"type": "box", "size": [9, 1, 1], "anchor": "base"}, "at": [0, 4, 0], "certainty": "inferred", "stage": 1}]
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertFalse([w for w in r["warnings"] if w["code"] == "unsupported-base"], r["warnings"])

    def test_a_roof_whose_eaves_overhang_its_walls_stands_and_a_lifted_one_does_not(self):
        s = self.house(0)
        wall = lambda i, x: {"id": "wall-%s" % i, "role": "mass", "shape": {"type": "box", "size": [0.8, 5, 30], "anchor": "base"},
                             "at": [x, 0, 0], "certainty": "inferred", "stage": 0}
        roof = {"id": "roof", "role": "mass", "shape": {"type": "roof", "size": [12, 30], "height": 2, "style": "gable",
                                                         "ridge": "z", "overhang": 0.6}, "at": [0, 4.9, 0], "certainty": "inferred", "stage": 1}
        s["parts"] = [wall("l", -5.6), wall("r", 5.6), roof]
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertFalse([w for w in r["warnings"] if w["code"] == "unsupported-base"], r["warnings"])
        roof["at"] = [0, 6.4, 0]
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertTrue([w for w in r["warnings"] if w["code"] == "unsupported-base" and w["part"] == "roof"], r["warnings"])

    def test_everything_inferred_with_measured_evidence_is_flagged(self):
        s = self.house(0)
        s["sources"] = [{"id": "survey", "kind": "measurement", "title": "A survey", "rights": "permitted"}]
        s["facts"] = [{"key": "width", "value": 8.0, "unit": "m", "certainty": "verified", "source": "survey"}]
        s["parts"] += [dict(s["parts"][1], id="house-%d" % i, at=[0, 11 + 5 * i, 0]) for i in range(8)]
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertTrue(any(w["code"] == "all-inferred" for w in r["warnings"]), r["warnings"])
        s["facts"], s["sources"] = [], []
        r = audit_mod.audit(s, scene.compile_scene(s))
        self.assertFalse(any(w["code"] == "all-inferred" for w in r["warnings"]))   # nothing measured: honest


class Approach(unittest.TestCase):
    """A world or a measured world of a real place (owner, 2026-11-14): the choice is kept, never all inferred in
    either (sizes the research found are graded by their source), a measured world is held to its data, and records
    written with the old names ("picture", "researched") read as the same."""

    def house(self, approach=None, measured=True):
        s = Support().house(0)
        if measured:
            s["sources"] = [{"id": "survey", "kind": "measurement", "title": "A survey", "rights": "permitted"}]
            s["facts"] = [{"key": "width", "value": 8.0, "unit": "m", "certainty": "verified", "source": "survey"}]
        s["parts"] += [dict(s["parts"][1], id="house-%d" % i, at=[0, 11 + 5 * i, 0]) for i in range(8)]
        if approach:
            s["authoring"] = {"tier": "masterpiece", "research": "done" if measured else "not_needed",
                              **({"sources": ["survey"]} if measured else {}), "approach": approach}
        return s

    def test_never_all_inferred_in_either_kind_of_world(self):
        codes = lambda s: [w["code"] for w in audit_mod.audit(s, scene.compile_scene(s))["warnings"]]
        for mode in ("standard", "measured", "picture", "researched"):
            self.assertIn("all-inferred", codes(self.house({"mode": mode, "place": "A real square"})), mode)
        self.assertIn("all-inferred", codes(self.house()))   # an ordinary construct keeps the check
        # nothing found by the research: everything inferred is honest, in a world as anywhere
        self.assertNotIn("all-inferred", codes(self.house({"mode": "standard"}, measured=False)))

    def test_a_measured_construct_reports_its_measure(self):
        for mode in ("measured", "researched"):
            s = self.house({"mode": mode})
            r = audit_mod.audit(s, scene.compile_scene(s))
            self.assertIn("evidence measure:", audit_mod.format_report(r), mode)
        s = self.house({"mode": "standard"})
        self.assertNotIn("evidence measure:", audit_mod.format_report(audit_mod.audit(s, scene.compile_scene(s))))

    def test_the_approach_is_checked_and_old_names_still_read(self):
        for mode in ("standard", "measured", "picture", "researched"):
            self.assertEqual(errs(self.house({"mode": mode, "place": "A square", "date": "June 2025", "fast": True})), "", mode)
        self.assertIn("approach.mode", errs(self.house({"mode": "photos"})))
        self.assertIn("approach", errs(self.house({"place": "no mode"})))
        from construct_hologram import tiers
        self.assertEqual([tiers.approach_mode({"mode": m}) for m in ("picture", "researched", "standard", "measured")],
                         ["standard", "measured", "standard", "measured"])

    def test_the_coverage_gate_names_each_face_no_photograph_shows(self):
        # Prague (finding 8): fronts outside the attached photos were guessed and never said so; each modelled face
        # now names the source that shows it, or "inferred", and check lists the gaps for the round to answer
        from construct_hologram import studio, tiers
        codes = lambda s: [(w["code"], w["message"].split(":")[0]) for w in audit_mod.audit(s, scene.compile_scene(s))["warnings"]
                           if w["code"] in audit_mod.FACE_CODES]
        s = self.house({"mode": "standard", "place": "A real square"})
        self.assertEqual(codes(s), [("faces-unlisted", "faces")])
        photo = {"id": "photo-front", "kind": "reference_image", "title": "The front, 1930", "rights": "reference_only"}
        s["sources"].append(photo)
        s["authoring"]["approach"]["faces"] = {"front": "photo-front", "rear": "inferred", "roof": ["survey", "photo-front"],
                                               "left": ["inferred"]}
        self.assertEqual(errs(s), "")
        self.assertEqual(codes(s), [("face-inferred", "face rear"), ("face-inferred", "face left")])
        self.assertEqual(audit_mod.inferred_faces(s), ["rear", "left"])
        # check --summary lists them for the round to answer; a reason in defects.md answers one
        rep = {"ok": True, "diagnostics": [{"severity": "warning", "code": c, "path": "scene", "message": m + ": ..."}
                                           for c, m in codes(s)]}
        self.assertEqual([a["code"] for a in studio.check_summary(rep)["answer"]], ["face-inferred", "face-inferred"])
        out = studio.check_summary(rep, reasons={"face rear (face-inferred)": "no photograph of the court side exists"})
        self.assertEqual(len(out["answer"]), 1)
        self.assertEqual(out["answered"], {"face-inferred": 1})
        # a face cites a source the scene has, or says inferred; unknown faces and sources are refused
        bad = dict(s["authoring"]["approach"], faces={"front": "photo-missing"})
        self.assertIn("unknown source", errs(dict(s, authoring=dict(s["authoring"], approach=bad))))
        bad = dict(s["authoring"]["approach"], faces={"facade": "photo-front"})
        self.assertIn("approach.faces", errs(dict(s, authoring=dict(s["authoring"], approach=bad))))
        bad = dict(s["authoring"]["approach"], faces={"front": ["inferred", "photo-front"]})
        self.assertIn("approach.faces.front", errs(dict(s, authoring=dict(s["authoring"], approach=bad))))
        # with the scene's folder a cited face needs a photograph that exists: saved, an image, its page recorded,
        # and naming that face (Hōryū-ji, 25 Nov: every face of every building cited one or two unsaved photos)
        s["sources"].append({"id": "photo-court", "kind": "reference_image", "title": "The court", "rights": "reference_only",
                             "ref": "https://example.org/court"})
        s["authoring"]["approach"]["faces"] = {"front": "photo-front", "rear": "photo-front", "court": "photo-court",
                                               "left": "inferred"}
        unshown = lambda s, base: [w["message"].split(":")[0] for w in audit_mod.audit(
            s, scene.compile_scene(s), base=base)["warnings"] if w["code"] == "face-unshown"]
        self.assertEqual(unshown(s, None), [])   # the scene alone cannot say what was saved
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            self.assertEqual(unshown(s, base), ["face front", "face rear", "face court"])
            photos = base / "dossier" / "photos"
            photos.mkdir(parents=True)
            (photos / "front.jpg").write_bytes(b"\xff\xd8\xff\xe0" + bytes(64))
            (photos / "court.png").write_bytes(b"not an image at all")
            (photos / "credits.json").write_text(json.dumps([
                {"id": "photo-front", "file": "front.jpg", "page": "https://example.org/front", "faces": ["front"]},
                {"file": "court.png", "page": "https://example.org/court", "faces": ["court"]},
                {"id": "photo-front", "file": "missing.jpg", "page": "https://example.org/x", "faces": ["rear"]}]))
            # the front photo names only the front; the court photo is no image; the rear one was never saved
            self.assertEqual(unshown(s, base), ["face rear", "face court"])
            self.assertEqual(audit_mod.inferred_faces(s, base), ["rear", "left", "court"])
            (photos / "court.png").write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(64))
            self.assertEqual(unshown(s, base), ["face rear"])   # matched by its page, as the source's ref
            # a member one or two folders under the world finds the world's dossier
            member = base / "members" / "house"
            member.mkdir(parents=True)
            self.assertEqual(unshown(s, member), ["face rear"])
            # check (the command) sees the folder; the hint says never to invent a photograph
            (base / "scene.json").write_text(json.dumps(s))
            rep = __import__("construct_hologram.diagnose", fromlist=["x"]).diagnose_text(
                (base / "scene.json").read_text(), base=base)
            hit = [d for d in rep["diagnostics"] if d["code"] == "face-unshown"]
            self.assertEqual(len(hit), 1)
            self.assertIn("Never", hit[0]["hint"])
            self.assertIn("face-unshown", audit_mod.FACE_CODES)
            # a reason in defects.md never answers it: only the saved photograph, or "inferred"
            from construct_hologram import studio
            said = {"face rear": "no photograph found", "face rear (face-unshown)": "no photograph found"}
            summary = studio.check_summary(rep, reasons=said)
            self.assertEqual([a["code"] for a in summary["answer"] if a["code"] == "face-unshown"], ["face-unshown"])
            self.assertNotIn("face-unshown", summary["answered"])
        # an invented place, a generic or a construct outside a world is not asked
        s["subject"]["category"] = "fictional"
        self.assertEqual(codes(s), [])
        self.assertEqual(codes(self.house()), [])
        self.assertEqual(tiers.FACES, ("front", "rear", "left", "right", "roof", "court"))

    def world(self, d, approach, sources=(), provenance=None):
        (d / "house.json").write_text(json.dumps(box_scene("house", 10, 12, 8)))
        doc = {"format": "construct-world", "version": 1, "id": "sq", "title": "A real square",
               "authoring": {"approach": approach}, "sources": list(sources),
               "placements": [dict({"id": "house", "construct": "house.json", "at": [0, 0, 0]},
                                   **({"provenance": provenance} if provenance else {}))]}
        return doc

    def test_a_measured_world_stands_on_its_data_or_says_there_is_none(self):
        lod = {"id": "lod2", "kind": "dataset", "title": "City footprints", "rights": "permitted", "licence": "CC BY 4.0"}
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            codes = lambda doc: [w["code"] for w in world.audit(doc, world.compile_world(doc, d))["warnings"]]
            self.assertEqual(world.validate(self.world(d, {"mode": "aerial"})) != [], True)
            for mode in ("measured", "researched"):
                self.assertIn("measured-no-data", codes(self.world(d, {"mode": mode, "place": "A square"})), mode)
            self.assertNotIn("measured-no-data", codes(self.world(d, {"mode": "measured", "data": "none"})))
            self.assertIn("all-inferred", codes(self.world(d, {"mode": "measured"}, [lod])))
            on = {"tier": "fabric", "position": {"certainty": "verified", "source": "lod2", "band_m": 0.5}}
            self.assertFalse({"all-inferred", "measured-no-data"} & set(codes(self.world(d, {"mode": "measured"}, [lod], on))))
            for mode in ("standard", "picture"):
                self.assertFalse({"all-inferred", "measured-no-data"} & set(codes(self.world(d, {"mode": mode}))), mode)

    def test_the_world_report_says_how_it_was_made_and_credits_its_sources(self):
        photo = {"id": "photo-1", "kind": "reference_image", "title": "The square at noon", "rights": "user_private",
                 "credit": "A photographer", "date": "2025-06-14", "ref": "references/photo-1.jpg"}
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            texts = {}
            for mode in ("standard", "picture"):
                doc = self.world(d, {"mode": mode, "place": "A real square", "date": "June 2025"}, [photo])
                g = world.compile_world(doc, d)
                sc = json.loads((d / "house.json").read_text())
                texts[mode] = history.world_explain(doc, g, {"house.json": ("A house", history.measure_scene(sc, scene.compile_scene(sc)))})
        text = texts["standard"]
        self.assertEqual(texts["picture"], text)   # an old record reads as a world
        self.assertIn("Made as **a world** of A real square (June 2025)", text)
        self.assertIn("the sizes that research found graded by their source", text)
        self.assertIn("**No independent check**: a world, not a measured one.", text)
        self.assertIn("- A house: ", text)
        self.assertIn("position worked out from the pictures", text)
        self.assertIn("The square at noon (reference_image): A photographer, user_private, 2025-06-14", text)
        self.assertIn("## What is unknown", text)


def studio_args(command, scene_path, **kw):
    from construct_hologram.__main__ import build_parser
    argv = [command, scene_path]
    for k, v in kw.items():
        if v is True:
            argv.append("--" + k.replace("_", "-"))
        else:
            argv += ["--" + k.replace("_", "-"), str(v)]
    return build_parser().parse_args(argv)


# ---------------------------------------------------------------------------- worlds

class PublishedReferences(unittest.TestCase):
    """Research keeps every photograph it finds (owner, 25 Nov 2026); licences are enforced only where something is
    published. The repository's examples are: each picture a dossier ships is in its credits.json, with a licence that
    lets anyone share it (public domain, CC0, CC BY, CC BY-SA). Any other stays a cited link, never a file here."""
    OPEN = re.compile(r"^(public domain|pd|cc0( 1\.0)?|cc by(-sa)? ?(1\.0|2\.0|2\.5|3\.0|4\.0)?( [a-z]{2,3})?)$", re.I)

    def test_every_photograph_an_example_ships_may_be_shared(self):
        root = Path(__file__).resolve().parent.parent / "examples"
        checked = 0
        for credits in sorted(root.glob("**/dossier/photos/credits.json")):
            base = credits.parent
            rows = json.loads(credits.read_text(encoding="utf-8"))
            listed = {}
            for c in rows:
                name = str(c.get("file") or "")
                listed[(base.parent / name if name.startswith("photos/") else base / name).resolve()] = c
            for f in sorted(base.iterdir()):
                if f.name == "credits.json" or f.name.startswith("."):
                    continue
                c = listed.get(f.resolve())
                self.assertIsNotNone(c, "%s is not in credits.json: no licence, so it cannot be published" % f)
                lic = str(c.get("licence") or c.get("license") or "").strip()
                self.assertTrue(self.OPEN.match(lic), "%s: %r does not let anyone share it; keep it as a cited link"
                                % (f.relative_to(root), lic))
                checked += 1
        self.assertGreater(checked, 0)


def box_scene(sid, w, h, d):
    return {"format": "construct-scene", "version": 2, "id": sid, "title": sid, "units": "m", "seed": 1,
            "subject": {"category": "architecture", "accuracy": "approximate", "synthetic": False},
            "sources": [{"id": "photo", "kind": "reference_image", "title": "A photograph", "rights": "permitted"}],
            "facts": [], "parts": [{"id": "block", "role": "mass", "shape": {"type": "box", "size": [w, h, d]},
                                    "at": [0, h / 2, 0], "certainty": "inferred", "source": "photo", "stage": 0}]}


class Worlds(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / "church.json").write_text(json.dumps(box_scene("church", 20, 30, 40)))
        (self.d / "house.json").write_text(json.dumps(box_scene("house", 10, 12, 8)))
        r = ruin()
        r["history"]["built"] = "1890"
        r["history"]["periods"][0]["date"] = "1890"
        r["history"]["claim"] = {"then": "Well documented", "now": "Well documented"}
        (self.d / "ruin.json").write_text(json.dumps(r))

    def tearDown(self):
        self.tmp.cleanup()

    def world(self, **kw):
        doc = {"format": "construct-world", "version": 1, "id": "square", "title": "A square",
               "sources": [{"id": "lod2", "kind": "dataset", "title": "LOD2 buildings", "rights": "permitted",
                            "licence": "CC BY 4.0"},
                           {"id": "map-1773", "kind": "drawing", "title": "Map, 1773", "rights": "public_domain"},
                           {"id": "photo", "kind": "reference_image", "title": "A photograph", "rights": "permitted"}],
               "history": {"periods": [{"id": "then", "label": "1773", "date": "1773", "kind": "then"}]},
               "placements": [
                   {"id": "church", "construct": "church.json", "at": [0, 0, 0],
                    "provenance": {"tier": "landmark", "position": {"certainty": "verified", "source": "lod2", "band_m": 0.5}}},
                   {"id": "house", "construct": "house.json", "at": [40, 0, 0],
                    "provenance": {"tier": "fabric", "position": {"certainty": "traced", "source": "map-1773", "band_m": 1.5}}},
                   {"id": "shed", "construct": "house.json", "at": [-40, 0, 0],
                    "provenance": {"tier": "fabric", "position": {"certainty": "inferred", "source": "photo", "band_m": 4}}}]}
        doc.update(kw)
        p = self.d / "world.json"
        p.write_text(json.dumps(doc))
        return doc, p

    def test_placement_provenance_is_checked(self):
        doc, _ = self.world()
        self.assertEqual(world.validate(doc), [])
        bad = copy.deepcopy(doc)
        bad["placements"][2]["provenance"]["position"]["certainty"] = "verified"
        self.assertIn("survey, cadastre or LOD2 data verifies", "\n".join(world.validate(bad)))
        bad = copy.deepcopy(doc)
        del bad["placements"][0]["provenance"]["position"]["band_m"]
        self.assertIn("error band", "\n".join(world.validate(bad)))
        bad = copy.deepcopy(doc)
        bad["placements"][0]["provenance"]["tier"] = "hero"
        self.assertIn("landmark", "\n".join(world.validate(bad)))

    def test_the_world_measure_has_a_position_axis(self):
        doc, p = self.world()
        g = world.compile_world(doc, self.d)
        m = g["world"]["measure"]["then"]
        self.assertEqual(set(m["axes"]), {"identity", "size", "shape", "position"})
        # the church is by far the largest: its verified position dominates
        self.assertGreater(m["axes"]["position"], 0.85)

    def test_the_claim_is_checked_and_underclaims_are_found(self):
        doc, p = self.world()
        doc["history"]["claim"] = "Well documented"
        p.write_text(json.dumps(doc))
        r = world.check(str(p))
        self.assertFalse(r["ok"])
        self.assertTrue(any(x["code"] == "overclaim" for x in r["diagnostics"]))
        g = world.compile_world(doc, self.d)
        grade = g["world"]["measure"]["then"]["grade"]
        doc["history"]["claim"] = grade
        doc["placements"][1]["provenance"]["position"] = {"certainty": "inferred", "source": "lod2", "band_m": 1}
        p.write_text(json.dumps(doc))
        r = world.check(str(p))
        self.assertTrue(any(x["code"] == "underclaim" and "house" in x["path"] for x in r["diagnostics"]), r["diagnostics"])

    def test_assembly_runs_in_order_of_evidence(self):
        doc, _ = self.world()
        doc["placements"].reverse()
        g = world.compile_world(doc, self.d)
        start = {}
        for q in g["parts"]:
            start.setdefault(q["placement"], q["stage"])
        self.assertEqual(sorted(start, key=start.get), ["shed", "house", "church"])  # placement order, as compiled
        phases = {}
        L = g["lines"]
        for i in range(0, len(L), 9):
            pid = g["parts"][g["styles"][int(L[i + 6])][6]]["placement"]
            phases[pid] = min(phases.get(pid, 9), L[i + 7], L[i + 8])
        self.assertLess(phases["church"], phases["house"])
        self.assertLess(phases["house"], phases["shed"])

    def test_a_construct_built_after_the_worlds_date_is_flagged(self):
        doc, p = self.world()
        doc["placements"].append({"id": "ruin", "construct": "ruin.json", "at": [0, 0, 60],
                                  "provenance": {"tier": "landmark", "position": {"certainty": "verified", "source": "lod2", "band_m": 0.5}}})
        p.write_text(json.dumps(doc))
        r = world.check(str(p))
        self.assertTrue(any(x["code"] == "date" for x in r["diagnostics"]), r["diagnostics"])
        doc["history"]["periods"].append({"id": "now", "label": "Now", "kind": "now"})
        doc["placements"][-1]["periods"] = ["now"]
        p.write_text(json.dumps(doc))
        self.assertFalse(any(x["code"] == "date" for x in world.check(str(p))["diagnostics"]))

    def test_a_historical_construct_in_a_world_shows_its_default_period(self):
        doc, p = self.world()
        doc["placements"].append({"id": "ruin", "construct": "ruin.json", "at": [0, 0, 60]})
        g = world.compile_world(doc, self.d)
        rec = next(r for r in g["world"]["placements"] if r["id"] == "ruin")
        self.assertEqual(rec["history"]["default"], "then")
        lost = next(q for q in g["parts"] if q["id"] == "ruin/col-lost")
        self.assertEqual(lost["analogy"]["of"], "ruin/col-standing")


class Footprints(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / "church.json").write_text(json.dumps(box_scene("church", 20, 30, 40)))   # 40 m long along z

    def tearDown(self):
        self.tmp.cleanup()

    def rect(self, cx, cz, length, width, deg):
        """A rectangle in local metres (x east, z south), long side at `deg` from +x towards +z."""
        a = math.radians(deg)
        u, v = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
        return [(cx + su * length / 2 * u[0] + sv * width / 2 * v[0], cz + su * length / 2 * u[1] + sv * width / 2 * v[1])
                for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    def test_geometry(self):
        poly = self.rect(5, -3, 40, 20, 30)
        (cx, cz), area = footprints.centroid(poly)
        self.assertAlmostEqual(cx, 5, 6)
        self.assertAlmostEqual(cz, -3, 6)
        self.assertAlmostEqual(area, 800, 4)
        L, W, deg = footprints.min_rect(poly)
        self.assertAlmostEqual(L, 40, 4)
        self.assertAlmostEqual(W, 20, 4)
        self.assertAlmostEqual(deg, 30, 4)
        # points as JSON gives them, [x, z] lists (Dresden: "unhashable type: 'list'"), are the same polygon
        self.assertEqual(footprints.min_rect([list(p) for p in poly]), (L, W, deg))
        self.assertEqual(footprints.min_rect([list(p) for p in poly], centre=True), footprints.min_rect(poly, centre=True))

    def world_doc(self):
        return {"format": "construct-world", "version": 1, "id": "w", "title": "W", "origin": {"lat": 51.0519, "lon": 13.7416},
                "placements": [{"id": "church", "construct": "church.json",
                                "provenance": {"tier": "landmark",
                                               "position": {"certainty": "inferred", "band_m": 5}}}]}

    def lonlat(self, local, origin=(13.7416, 51.0519)):
        lon0, lat0 = origin
        phi = math.radians(lat0)
        s = math.sin(phi)
        m = footprints.A_WGS84 * (1 - footprints.E2_WGS84) / (1 - footprints.E2_WGS84 * s * s) ** 1.5
        n = footprints.A_WGS84 / math.sqrt(1 - footprints.E2_WGS84 * s * s)
        return [(lon0 + math.degrees(x / (n * math.cos(phi))), lat0 + math.degrees(-z / m)) for x, z in local]

    def check_placed(self, doc, rep, cx, cz, deg):
        p = doc["placements"][0]
        g = world.compile_world(doc, self.d)
        b = [q for q in g["parts"] if q["placement"] == "church"][0]["instances"][0]
        self.assertAlmostEqual((b["min"][0] + b["max"][0]) / 2, cx, 2)
        self.assertAlmostEqual((b["min"][2] + b["max"][2]) / 2, cz, 2)
        long_dir = footprints._yaw_dir(p["yaw"]) + 90.0     # the church's long side is its z
        self.assertAlmostEqual(abs(footprints._diff(long_dir, deg)) % 180.0, 0.0, 3)
        pv = p["provenance"]
        self.assertEqual(pv["position"]["certainty"], "verified")
        self.assertEqual(pv["footprint"]["certainty"], "verified")
        self.assertTrue(rep["placed"][0]["fits"])

    def test_geojson_in_longitude_and_latitude(self):
        poly = self.lonlat(self.rect(30, -12, 40, 20, 25))
        fc = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "id": "w123", "properties": {"name": "Frauenkirche"},
             "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in poly + poly[:1]]]}}]}
        (self.d / "fp.geojson").write_text(json.dumps(fc))
        (self.d / "w.json").write_text(json.dumps(self.world_doc()))
        doc, rep = footprints.place_file(str(self.d / "w.json"), str(self.d / "fp.geojson"), {"church": "Frauenkirche"},
                                         key="name", source="cadastre", band=0.3, source_title="A cadastre's footprints",
                                         licence="CC BY 4.0")
        self.assertEqual(world.validate(doc), [])
        self.check_placed(doc, rep, 30, -12, 25)
        self.assertEqual(doc["sources"][0]["kind"], "dataset")

    def test_cityjson_ground_surfaces(self):
        x0, y0 = 411000.0, 5656000.0
        local = self.rect(-8, 5, 40, 20, 100)
        ring = [(x0 + x, y0 - z) for x, z in local]
        verts = [[x, y, 110.0] for x, y in ring] + [[x, y, 140.0] for x, y in ring]
        cj = {"type": "CityJSON", "version": "2.0", "transform": {"scale": [0.001, 0.001, 0.001], "translate": [0, 0, 0]},
              "vertices": [[round(v[0] * 1000), round(v[1] * 1000), round(v[2] * 1000)] for v in verts],
              "CityObjects": {"b1": {"type": "Building", "geometry": [{"type": "Solid", "lod": "2",
                                     "boundaries": [[[[0, 3, 2, 1]], [[4, 5, 6, 7]], [[0, 1, 5, 4]]]],
                                     "semantics": {"surfaces": [{"type": "GroundSurface"}, {"type": "RoofSurface"},
                                                                {"type": "WallSurface"}], "values": [[0, 1, 2]]}}]}}}
        (self.d / "city.json").write_text(json.dumps(cj))
        doc = self.world_doc()
        doc["sources"] = [{"id": "lod2", "kind": "dataset", "title": "LOD2", "rights": "permitted"}]
        (self.d / "w.json").write_text(json.dumps(doc))
        doc, rep = footprints.place_file(str(self.d / "w.json"), str(self.d / "city.json"), {"church": "b1"},
                                         source="lod2", band=0.2, origin=(x0, y0))
        self.check_placed(doc, rep, -8, 5, 100)
        self.assertAlmostEqual(rep["placed"][0]["height_data_m"], 30.0, 3)
        self.assertIn("height 30.00 m in the data", "\n".join(footprints.format_report(rep)))

    def test_a_construct_drawn_at_its_footprints_angle_keeps_it(self):
        # a construct already turned like its footprint (extruded from it): no extra turn, and its footprint fits
        poly = self.rect(0, 0, 40, 20, 25)
        sc = box_scene("drawn", 1, 1, 1)
        sc["parts"][0]["shape"] = {"type": "extrude", "profile": [[round(x, 4), round(z, 4)] for x, z in poly], "height": 12, "axis": "y"}
        sc["parts"][0]["at"] = [0, 0, 0]
        (self.d / "drawn.json").write_text(json.dumps(sc))
        ll = self.lonlat(self.rect(15, -5, 40, 20, 25))
        fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "id": "b",
              "geometry": {"type": "Polygon", "coordinates": [[list(q) for q in ll]]}}]}
        (self.d / "fp.geojson").write_text(json.dumps(fc))
        doc = self.world_doc()
        doc["placements"][0]["construct"] = "drawn.json"
        doc["sources"] = [{"id": "lod2", "kind": "dataset", "title": "LOD2", "rights": "permitted"}]
        (self.d / "w.json").write_text(json.dumps(doc))
        doc, rep = footprints.place_file(str(self.d / "w.json"), str(self.d / "fp.geojson"), {"church": "b"},
                                         source="lod2", band=0.3)
        self.assertAlmostEqual(footprints._diff(rep["placed"][0]["yaw"], 0.0) % 180.0, 0.0, 2)
        self.assertTrue(rep["placed"][0]["fits"])
        self.assertAlmostEqual(rep["placed"][0]["at"][0], 15, 1)
        self.assertAlmostEqual(rep["placed"][0]["at"][2], -5, 1)

    def test_a_misfit_is_reported_not_claimed(self):
        poly = self.lonlat(self.rect(0, 0, 60, 20, 0))
        fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "id": "big",
              "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in poly]]}}]}
        (self.d / "fp.geojson").write_text(json.dumps(fc))
        doc = self.world_doc()
        doc["sources"] = [{"id": "lod2", "kind": "dataset", "title": "LOD2", "rights": "permitted"}]
        (self.d / "w.json").write_text(json.dumps(doc))
        doc, rep = footprints.place_file(str(self.d / "w.json"), str(self.d / "fp.geojson"), {"church": "big"},
                                         source="lod2", band=0.3)
        self.assertFalse(rep["placed"][0]["fits"])
        self.assertNotIn("footprint", doc["placements"][0]["provenance"])
        self.assertEqual(doc["placements"][0]["provenance"]["position"]["certainty"], "verified")

    def test_a_near_square_footprint_places_a_world_its_check_accepts(self):
        # audit 1.4 F3: the facing of a near-square footprint is inferred, so it cites no dataset (an under-claim)
        (self.d / "shed.json").write_text(json.dumps(box_scene("shed", 4, 3, 4)))
        fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "id": "sq",
              "geometry": {"type": "Polygon", "coordinates": [[list(q) for q in self.lonlat(self.rect(3, 2, 4, 4, 10))]]}}]}
        (self.d / "fp.geojson").write_text(json.dumps(fc))
        doc = self.world_doc()
        doc["placements"][0]["construct"] = "shed.json"
        doc["sources"] = [{"id": "osm", "kind": "dataset", "title": "OSM", "rights": "permitted"}]
        (self.d / "w.json").write_text(json.dumps(doc))
        # a round history beside the world is the run's, never baked into the world written back (audit 1.4 F7)
        (self.d / "w.rounds.json").write_text(json.dumps({"format": "construct-round-history", "version": 1,
                                                           "tier": "masterpiece", "rounds": []}))
        doc, rep = footprints.place_file(str(self.d / "w.json"), str(self.d / "fp.geojson"), {"church": "sq"},
                                         source="osm", band=0.3)
        self.assertTrue(rep["placed"][0]["fits"])
        orient = doc["placements"][0]["provenance"]["orientation"]
        self.assertEqual(orient["certainty"], "inferred")
        self.assertNotIn("source", orient)
        self.assertNotIn("authoring", doc)
        found = []
        history.world_audit(doc, world.compile_world(doc, self.d), lambda *row: found.append(row))
        self.assertEqual([r for r in found if r[3]], [], "no error from the world's own check")

    def test_unknown_names(self):
        (self.d / "w.json").write_text(json.dumps(self.world_doc()))
        (self.d / "fp.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": []}))
        with self.assertRaises(footprints.FootprintError):
            footprints.place_file(str(self.d / "w.json"), str(self.d / "fp.geojson"), {"church": "x"},
                                  source="s", band=1, source_title="S")


if __name__ == "__main__":
    unittest.main()
