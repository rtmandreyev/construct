"""Machine-readable diagnostics for a scene draft.

Every problem comes back as {severity, code, path, message, hint}: `path` is a JSON path into
the draft ($.parts[3].shape.size), `hint` says what to write instead. A model of any size
can repair its own draft from this list; `repair_text` is the list as a message to send back
to it. Covers the JSON text itself (fences, comments, trailing commas, duplicate keys),
validation, budgets and the audit (support, assembly order, overclaims, accuracy).

    from construct_hologram import diagnose
    report = diagnose.diagnose_text(open("draft.json").read())
    if not report["ok"]: send(report["repair_text"])
"""

import json
import re

from . import tiers as tiers_mod
from . import audit as audit_mod
from . import params as params_mod
from . import scene as scene_mod

AUDIT_HINTS = {
    "face-inferred": "Find a photograph of that face (street-level images, postcards, archive and heritage photographs, "
                     "another date where the fabric is unchanged), save it with construct fetch (it records the source "
                     "URL), add the date and licence the page states to its entry, add it as a source and cite it in "
                     "authoring.approach.faces; or give the reason in defects.md.",
    "face-unshown": "Save the photograph with construct fetch <url> --into <project> (it saves the image in "
                    "dossier/photos/ and writes its credits.json entry), add the faces it shows to that entry and cite "
                    "it; or, when no photograph of that face exists, mark it \"inferred\". Never write a credits "
                    "entry, a file or a face for a picture that was not found.",
    "credit-unfetched": "Fetch it again with construct fetch <its page or image URL> --into <project> (a file the user "
                        "attached: its path), which writes the entry itself; then add only what you saw (faces, shows, "
                        "viewpoint, and the author, date and licence the page states). Never write fetched_at or a "
                        "hash by hand.",
    "fact-unquoted": "Fetch the page the fact comes from (construct fetch <url> --into <project>) and copy the sentence or "
                     "table row that gives it, exactly as the snapshot in dossier/pages/ has it, into \"quote\" (with "
                     "\"as_written\" when the figure is written otherwise, \"25.5 in\"); or grade the fact \"inferred\". "
                     "Never write a quote that is not in the page.",
    "quote-missing": "Fetch the source's page with construct fetch (the snapshot must be of the source's ref) and quote "
                     "it exactly as the snapshot has it; or grade the fact \"inferred\". Never write a quote that is "
                     "not in the page, and never edit a snapshot.",
    "number-not-in-quote": "Quote the sentence or row that gives this figure (with \"as_written\" as the page writes "
                           "it), or correct the value to what the page says; if no page gives it, grade the fact "
                           "\"inferred\". Never change the quote to fit the value.",
    "traced-no-trace": "Trace the outline from the saved photo or drawing (construct trace-photo on a clean "
                       "background; otherwise a model's trace naming the saved photo) and name the trace in the part's "
                       "basis: {\"kind\": \"trace\", \"file\": \"traces/body.json\"}; or grade the shape \"inferred\". "
                       "Never call an outline placed by eye traced.",
    "trace-unbacked": "Save the photo the trace was read from with construct fetch and trace it again (trace-photo records "
                      "its file and sha256; a model's trace names it in \"photo\": {\"file\": \"dossier/photos/...\"}).",
    "trace-edited": "Run construct trace-photo again (with other parameters if its mask was wrong) instead of editing its "
                    "outline: a hand-moved outline is not a trace. Or grade the shape \"inferred\".",
    "principle-unquoted": "Fetch the page the design rule comes from (construct fetch) and put the sentence that states it, "
                          "exactly as the snapshot has it, in the principle's \"quote\"; or, if it is the design's own "
                          "choice, make it {\"kind\": \"decision\", \"note\": ...}. Never write a quote the page does not hold.",
    "outline-coarse": "Fit the trace again with construct trace (it keeps up to 128 points, thinned evenly with the "
                      "extremes kept) and build the outline from that profile; never cut a traced outline to a few dozen "
                      "points by hand.",
    "critic-weak": "A warning only (the verdict counts): if you can, have a model not on the weak list (free, flash, "
                   "mini, nano, lite, haiku, small) judge the same version (critique --record with --model, or rounds "
                   "record --critic-model).",
    "critic-unknown": "Record the model that judged: critique --record answer.json --model <its id>, or rounds record "
                      "--critic-model <its id>.",
    "credit-altered": "Fetch the original again with construct fetch (under a new --name if the changed file must stay); "
                      "a saved picture or snapshot is never edited, cropped or resized in place.",
    "faces-unlisted": "Add authoring.approach.faces: {\"front\": \"photo-front\", \"rear\": \"inferred\", ...}, one entry per "
                      "modelled face, each the source that shows it or \"inferred\".",
    "see-through-by-name": "Rename the part for what it is (a frame, a mullion, a facade), or name it in the finish map: "
                           "a rule naming a part wins over its name in the solid view.",
    "curve-bulge": "Add points along the bend where the tube should curve, list the points where it turns sharply in "
                   "\"corners\" (their indices in the path), or set \"smooth\": false.",
    "open-roof": "Close each gable end with a wall (an extruded triangle under the roof), or make the roof one extruded prism.",
    "rides-unmoved": "Add the part to the articulation's \"parts\" so it moves with what it is drawn on (a joint on a door "
                     "leaf, a seam on a lid).",
    "repeat-anchor": "A repeat steps from the FIRST copy: move `at` back by (count - 1) / 2 x step (the message gives it).",
    "off-centre-opening": "Set the openings from the host's axis: its middle, or under the apex of a gable or arch.",
    "lopsided-gable": "Make the gable's outline symmetric about its base, or set the openings under its apex if the building is so.",
    "source-skin": "Mark the surveyed outline \"reference\": true (evidence, drawn faint, out of the solid view and exports "
                   "once covered), or trim it onto the modelled surface.",
    "floating": "Move the part so its box touches what holds it (a centred box sits half its height above "
                "its \"at\"; use \"anchor\": \"base\" to stand it on \"at\"), or set \"floating\": true only if it truly hovers.",
    "stage-order": "Give the part a stage equal to or later than the part it rests on.",
    "overclaim": "Claim no more than the evidence gives: lower the part's size certainty to the weakest certainty among "
                 "its basis facts, or cite a source; a claimed grade above the audit's measure comes down to it.",
    "underclaim": "Claim at the strongest level the evidence supports: an axis a cited plan, survey or dataset gives is "
                  "traced or verified, not inferred (move a source that does not show this part to history.sources); a "
                  "claimed grade below the audit's measure goes up to it.",
    "no-claim": "State the grade the audit computes in history.claim (one per period, or one for all).",
    "unsupported-base": "Rest the part on what holds it: lower it onto the part below, extend that part under it, or "
                        "add a support (a wall, a pier, a bracket); declare \"floating\": true only if it truly hovers.",
    "all-inferred": "Grade by the evidence: a size from a measured dimension (basis: that fact) is verified, an outline "
                    "fitted to a measured drawing traced; inferred only where nothing was measured.",
    "survivors-unmeasured": "A surviving part a survey measured: put that dimension in its basis and grade its size "
                            "verified ({\"size\": \"verified\", \"shape\": ...}); analogy is for what is lost.",
    "measured-no-data": "Record the open data used (`construct footprints` adds its source; in Hermes, construct_command footprints), or set "
                          "authoring.approach.data to \"none\" and say so in the report.",
    "date": "Leave the placement out of the period it postdates (its periods), or correct the date.",
    "no-provenance": "Give the placement provenance: its tier and its position's certainty, source and band_m.",
    "accuracy": "Use subject.accuracy \"generic\" (a typical example) unless key parts rest on evidence, or "
                "\"original\" for a new design with nothing real to reconstruct.",
    "decorative-identity": "Designed parts of a requested object are \"inferred\", not \"decorative\".",
    "no-mass": "Give the primary volume role \"mass\".",
    "no-identity": "Give the two or three recognisable features role \"identity\".",
    "clutter": "Fewer detail parts, or lower segments/ribs/repeat counts.",
    "duplicates": "Remove the duplicated part, or move it to where it belongs.",
    "tiny": "Make it larger, merge it into a neighbour or delete it; it will not read at this size.",
    "invisible": "Give it lines (look.line \"auto\") or a fill, or delete it.",
    "long-assembly": "Set animation.assembly.seconds to 20 or less; for a film, set the length when rendering "
                     "(`video --assembly SECONDS`).",
    "bare-surface": "Drop look.line \"none\" and give the surface a faint contour over its dark fill: look "
                    "{\"fill\": \"dark\", \"weight\": 0.45, \"alpha\": 0.55}. Keep line \"none\" only for an occluder or backing.",
    "detached": "Move the part so its surface meets the part it hangs from or rests on (named in the message): "
                "align its end with that part's surface, or extend it to reach. Use \"floating\": true only "
                "for things that really hover.",
    "unsupported": "Seat the part on what holds it (named in the message): its surface must meet that part's surface, "
                   "not only its box. Work out both heights: a cylinder's base is at its \"at\" (turned on its side, its "
                   "underside is at at.y - radius); a centred box's underside is half its height below \"at\".",
    "thin-support": "If the part rests on something, move it until its surface meets that part (named in the message): "
                    "a strut or a wire alone does not carry it. Leave it only if the thin part truly carries it.",
    "tips": "Hold the part on the side its weight leans to: a rail, a stop or a second support it rests against "
            "(its surface meeting that part's), or move it until its weight is over what it stands on. A board standing "
            "on one edge needs a second contact above.",
    "requirement-unmet": "Name the requirement's key in the basis of each part that realises it (the part stays "
                         "\"inferred\"), or drop \"requirement\" from a fact no part has to meet.",
    "stale-number": "Rewrite the line (reading.how or the annotation named) with the fact's value, or correct the fact "
                    "if the line is right: a reading written once drifts when the scene changes.",
    "shape-overclaim": "Keep the size and lower the shape: {\"size\": \"verified\", \"shape\": \"traced\"} when it was "
                       "fitted to an orthographic drawing or reference image (see construct trace), \"inferred\" when it was "
                       "designed. Verify a shape only from a drawing, a measurement or a dataset that gives its coordinates.",
    "thin": "Thicken it to the radius given in the message, or make it role \"detail\" if it is meant to be a fine line.",
    "no-open-view": "Add presentation.views {\"id\": \"open\", \"yaw\": ..., \"pitch\": ...} facing what opening reveals "
                    "(roughly the yaw the opened part's inside or the taken-out part faces; check review/view-open.png "
                    "if you can see images). A joint that only poses a part (an elbow) needs none: ignore this.",
    "finish-rule-shadowed": "In a finish map the first rule that matches a part wins: move this rule above the one "
                            "named (narrow rules first, the catch-all \"*\" last), or narrow that earlier rule; if "
                            "the earlier rule's finish is the one wanted, delete this rule.",
    "glass-name": "Rename the part with glass, glazing or window in its id (\"hood-door-glass\"), and every reference "
                  "to it (basis, motions, articulations, identity, stages).",
    "no-surface": "First say what it is. A mark that belongs on a surface (a seam, a crease, grain, a course, a body "
                  "line, a belt): move it onto that surface, within the contact gap (the warning names the nearest "
                  "surface and how far off it stands), or move the surface to it where the line is the truer drawing; "
                  "a mark is a detail or identity part, not a main or structural one. An object (a mast, a wire, a rod, "
                  "a rail, a post, a bollard, a bench, a bar): give it a solid shape at its real size, a tube, a lathe, "
                  "a box or a loft.",
    "tube-outline": "Build the body as a loft through its sections (or filled slices with section curves) and keep "
                    "tubes for real rods, pipes and frames.",
    "data-lock": "Restore the data parts, facts and sources from `construct netlogo`; change only a data part's "
                 "label, look and note, and add art direction as parts and facts of its own (construct netlogo --art).",
    "tier-rounds": "Stop reviewing and deliver the saved scene with its next notes, or record the higher tier the "
                   "user asked for.",
    "tier-budget": "Keep in authoring.sources the few sources that carry the identity, or record the higher tier the "
                   "user asked for.",
    "research": "Record authoring.research \"done\" when you looked things up, or drop the looked-up sources from "
                "authoring.sources.",
    "authoring": "Add authoring.next: what the next improvement would be, in a line or two.",
    "identity-unbuilt": "Build the feature and list its parts in authoring.identity (their ids exactly), or say in "
                        "authoring.next why it is missing.",
    "no-checklist": "Write authoring.identity: each feature that makes the subject itself, with the ids of the parts "
                    "that build it.",
    "critic-stale": "Run the critic again on this version (construct critique, then --record its answer), or record "
                    "the outcome \"self-reviewed\".",
    "critic-claim": "Record the verdict the scores support (outstanding: every score 3; good: every score 2 or more), "
                    "or run the critic again.",
    "compare-stale": "Compare again on this version (construct compare --record), or drop the old comparison.",
    "likeness": "Trace a side or front reference (construct trace) and record a passing comparison (construct compare "
                "--record), or record a lower outcome than outstanding.",
    "self-graded": "Record \"self-reviewed\", or run an independent critic (construct critique) and record its answer.",
    "shell-leak": "Close the gap: carry the wall, roof or cornice on each side until they meet (or add the piece that "
                  "fills it: a pier, a reveal, a spandrel, a closing slab), or put glass in it. If it is a real opening "
                  "(a door, a window, an arcade, a vent, an open hatch), declare it: \"opening\": \"door\" (window, "
                  "arcade, vent, hatch) on the part that frames it. A reason in defects.md does not answer it.",
    "shell-court": "Air open to the sky that the outside looks down into: a court, or a roof missing. Roof it, or, if "
                   "it is a real court (a light well, a roof terrace, a cloister), declare it: \"opening\": \"court\" "
                   "on its floor or the walls round it (sight lines from above then pass). A reason in defects.md does "
                   "not answer it.",
}
# check --fit's codes: the message says where; the hint says what to write
FIT_HINTS = {
    "pokes": "Trim the part (or move it) so it ends at the other part's face; if it is meant to pass through, "
             "leave it.",
    "crosses-glass": "Stop the part at the glass, or split the pane around it (a pillar between two panes).",
    "glass-gap": "Bring the pane's edge to the body or frame that holds it, or the body to the pane: end the pane where "
                 "the opening ends and close the rest with the body (a sill, a pillar), or split it into panes that "
                 "each meet it. A flat pane beside a body that curves in plan or leans in meets it along one line only.",
    "open": "Close the shape where it shows: \"caps\": true on a tube, cylinder, cone or extrusion, a lathe's profile "
            "started and ended on its axis (x 0), or end it inside the part it meets.",
    "buried": "Leave it if it is meant to be hidden; otherwise move it out to where it shows, or delete it.",
}
BUDGET_HINT = ("Simplify: lower segments, meridians, ribs, rings, lat/lon and repeat counts, or set "
               "look.fill \"none\" on thin parts.")


def _path(where):
    """`scene.parts[3].shape` -> `$.parts[3].shape`."""
    if where == "scene":
        return "$"
    return "$" + where[len("scene"):] if where.startswith("scene") else "$." + where


def _diag(severity, code, path, message, hint=None):
    return {"severity": severity, "code": code, "path": path, "message": message, "hint": hint}


def parse_text(text):
    """(scene or None, diagnostics) for a draft's raw text."""
    diags = []
    stripped = text.strip()
    if stripped.startswith("```"):
        diags.append(_diag("error", "json", "$", "the draft is wrapped in a ``` code fence",
                           "Send only the JSON object: no ``` fences and no prose before or after it."))
        stripped = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", stripped)
    dupes = []

    def pairs(items):
        seen = {}
        for k, v in items:
            if k in seen:
                dupes.append(k)
            seen[k] = v
        return seen
    try:
        obj = json.loads(stripped, object_pairs_hook=pairs)
    except json.JSONDecodeError as exc:
        line = stripped.splitlines()[exc.lineno - 1] if 0 < exc.lineno <= len(stripped.splitlines()) else ""
        hint = "Write strict JSON: double-quoted keys and strings, no comments, no trailing commas, no NaN."
        if "//" in line or "/*" in line:
            hint = "Remove the comment: JSON has no comments. Put explanations in a \"note\" field."
        elif re.search(r",\s*[}\]]", stripped[max(0, exc.pos - 3):exc.pos + 2]):
            hint = "Remove the trailing comma before the closing bracket."
        diags.append(_diag("error", "json", "$", "not valid JSON at line %d column %d: %s" % (exc.lineno, exc.colno, exc.msg), hint))
        return None, diags
    except RecursionError:   # brackets nested thousands deep: no scene is shaped like that
        diags.append(_diag("error", "json", "$", "nested too deeply to read (thousands of brackets inside each other)",
                           "Send a scene: one object of facts and parts, a few levels deep."))
        return None, diags
    for k in sorted(set(dupes)):
        diags.append(_diag("error", "duplicate-key", "$", "the key %r appears twice in one object" % k,
                           "Keep one %r per object; merge the two." % k))
    if not isinstance(obj, dict):
        diags.append(_diag("error", "type", "$", "the draft must be one JSON object", "Send a single {...} scene."))
        return None, diags
    return obj, diags


def diagnose(scene, prior=(), base=None, verify_traces=False, shell=False):
    """The report for a parsed draft; `base`, the scene's folder, lets the evidence checks see what was saved (the
    photographs, the page snapshots, the traces); `verify_traces` reads each pixel trace again from its photo;
    `shell` also looks for gaps in the shell the outside sees into (shell.py; `construct check` asks for it)."""
    diags = list(prior)
    if isinstance(scene, dict) and scene.get("format") == scene_mod.FORMATS[1]:
        diags.append(_diag("warning", "legacy-format", "$.format", "%r is the format's old id" % scene_mod.FORMATS[1],
                           "Write \"format\": \"%s\"; the old id is read until the next release." % scene_mod.FORMAT))
    items = scene_mod.validate_items(scene)
    for item in items:
        diags.append(_diag("error", item["code"], _path(item["where"]), item["message"], item["hint"]))
    gap = tiers_mod.research_gap(scene, base)   # every mode researches first: research is the core of a construct (1.4.6)
    if gap and not _shipped(scene):   # an unchanged shipped example made before the rule passes; an edit is new work
        diags.append(_diag("error", "research", "$.authoring.research", gap, RESEARCH_HINT))
    uncited = None if gap else tiers_mod.research_uncited(scene)
    if uncited and not _shipped(scene):
        diags.append(_diag("warning", "research-uncited", "$.authoring.research", uncited, RESEARCH_UNCITED_HINT))
    geometry = None
    pres = scene.get("presentation") if isinstance(scene, dict) else None
    hint = pres.get("style_hint") if isinstance(pres, dict) else None
    if hint:
        diags.append(_diag("warning", "style-hint-ignored", "$.presentation.style_hint",
                           "style_hint is ignored: every construct renders in the house palette",
                           "Delete presentation.style_hint. Only the person chooses another colour, with the host's "
                           "option (build --palette)."))
    if not items:  # text-level problems (a fence) do not stop the rest of the check
        try:
            geometry = scene_mod.compile_scene(scene)
        except scene_mod.SceneError as exc:
            diags.append(_diag("error", "budget", "$.parts", str(exc), BUDGET_HINT))
    report = None
    if geometry is not None:
        report = audit_mod.audit(scene, geometry, base=base, verify_traces=verify_traces)
        index = {p.get("id"): i for i, p in enumerate(scene.get("parts", []))}
        for sev, rows in (("error", report["errors"]), ("warning", report["warnings"])):
            for r in rows:
                path = r.get("path") or ("$.parts[%d]" % index[r["part"]] if r.get("part") in index else "$")
                d = _diag(sev, r["code"], path, (("%s: " % r["part"]) if r.get("part") else "") + r["message"],
                          AUDIT_HINTS.get(r["code"]))
                for k in ("measured", "fix"):   # what was measured, and the change that answers it (finding 51)
                    if k in r:
                        d[k] = r[k]
                diags.append(d)
    closure = None
    if shell and geometry is not None:
        closure = shell_diagnostics(scene, diags)
    errors = [d for d in diags if d["severity"] == "error"]
    out = {
        "ok": not errors,
        "contract": scene_mod.product.CONTRACT,
        "errors": len(errors),
        "warnings": len(diags) - len(errors),
        "diagnostics": diags,
        "stats": dict(geometry["counts"], size_m=[round(geometry["bounds"]["max"][k] - geometry["bounds"]["min"][k], 4)
                                                for k in range(3)]) if geometry else None,
    }
    if closure is not None:
        out["shell"] = closure
    out["repair_text"] = repair_text(out)
    return out


def shell_diagnostics(scene, diags):
    """Shell closure (shell.py, cached by the scene's hash): a `shell-leak` warning a gap, added to `diags`; returns
    the summary a report carries ({cell_m, seconds, leaks, declared, more, ...}), or None when it could not run."""
    from . import shell as shell_mod
    try:
        res = shell_mod.cached(scene)
    except (ValueError, KeyError, TypeError, scene_mod.SceneError) as exc:
        return {"error": "%s: %s" % (type(exc).__name__, exc)}
    for s in res["leaks"]:
        d = _diag("warning", "shell-leak", "$", shell_mod.describe(s), AUDIT_HINTS["shell-leak"])
        d["measured"] = {k: s[k] for k in ("period", "at", "height_m", "width_m", "yaw", "left", "right", "through")}
        diags.append(d)
    for s in res.get("courts", []):
        d = _diag("warning", "shell-court", "$", shell_mod.describe(s), AUDIT_HINTS["shell-court"])
        d["measured"] = {k: s[k] for k in ("period", "at", "height_m", "width_m", "yaw", "left", "right", "through")}
        diags.append(d)
    if res.get("more"):
        diags.append(_diag("warning", "shell-leak", "$", "%d more gaps in the shell like these (a construct's first %d "
                                                          "are listed a period)" % (res["more"], shell_mod.MAX_SITES),
                           AUDIT_HINTS["shell-leak"]))
    return {"cell_m": res["cell_m"], "smallest_m": shell_mod.smallest(res), "seconds": res["seconds"],
            "leaks": len(res["leaks"]) + res.get("more", 0),
            "declared": len(res["declared"]), "courts": len(res.get("courts", [])),
            "declared_at": [{"period": s["period"], "opening": s["opening"], "at": s["at"], "height_m": s["height_m"]}
                            for s in res["declared"][:12]]}


def diagnose_text(text, base=None, verify_traces=False, shell=False):
    scene, diags = parse_text(text)
    if params_mod.is_params(scene):
        return diagnose_params(scene, diags, shell=shell)
    if isinstance(scene, dict) and scene.get("format") in ("construct-trace", "construct-critique"):
        if scene["format"] == "construct-trace":
            from . import trace as trace_mod
            items = trace_mod.validate_items(scene)
        else:
            from . import critic as critic_mod
            items = critic_mod.validate_items(scene)
        diags += [_diag("error", i["code"], _path(i["where"]), i["message"], i["hint"]) for i in items]
        out = {"ok": not any(d["severity"] == "error" for d in diags), "contract": scene_mod.product.CONTRACT,
               "errors": sum(d["severity"] == "error" for d in diags), "warnings": 0, "diagnostics": diags, "stats": None}
        out["repair_text"] = repair_text(out)
        return out
    if scene is None:
        out = {"ok": False, "contract": scene_mod.product.CONTRACT, "errors": len(diags), "warnings": 0,
               "diagnostics": diags, "stats": None}
        out["repair_text"] = repair_text(out)
        return out
    return diagnose(scene, diags, base=base, verify_traces=verify_traces, shell=shell)


# warnings a viewer would see at once: the repair loop goes on until they are gone
VISIBLE_DEFECTS = ("detached", "thin-support", "tips", "thin", "shape-overclaim")


def needs_repair(report):
    return report["errors"] > 0 or any(d["code"] in VISIBLE_DEFECTS for d in report["diagnostics"])


def repair_text(report, limit=40):
    """The diagnostics as a short message for the model that wrote the draft."""
    report["needs_repair"] = needs_repair(report)
    if report["ok"] and not report["warnings"]:
        return "The scene is valid and the audit is clean."
    # visible defects are listed with the errors: the draft is not done while they remain
    errs = [d for d in report["diagnostics"] if d["severity"] == "error" or d["code"] in VISIBLE_DEFECTS]
    warns = [d for d in report["diagnostics"] if d["severity"] == "warning" and d["code"] not in VISIBLE_DEFECTS]
    lines = []
    if errs:
        lines.append("Your scene has %d problem%s%s. Fix every one and send the whole corrected JSON object "
                     "(no prose, no code fences):" % (len(errs), "" if len(errs) == 1 else "s",
                                                      "" if report["errors"] else " a viewer will see"))
        for d in errs[:limit]:
            lines.append("- %s [%s] %s%s" % (d["path"], d["code"], d["message"], " -> " + d["hint"] if d["hint"] else ""))
        if len(errs) > limit:
            lines.append("- ... and %d more of the same kinds" % (len(errs) - limit))
    if warns:
        lines.append("Warnings (fix them if you can; otherwise explain them when you deliver):")
        for d in warns[:12]:
            lines.append("- %s [%s] %s%s" % (d["path"], d["code"], d["message"], " -> " + d["hint"] if d["hint"] else ""))
    return "\n".join(lines)


def diagnose_params(doc, prior=(), shell=False):
    """The report for a parameter document: its own problems, then the generated scene's."""
    diags = list(prior)
    if doc.get("format") == params_mod.FORMATS[1]:
        diags.append(_diag("warning", "legacy-format", "$.format", "%r is the format's old id" % params_mod.FORMATS[1],
                           "Write \"format\": \"%s\"; the old id is read until the next release." % params_mod.FORMAT))
    for item in params_mod.validate_items(doc):
        diags.append(_diag("error", item["code"], _path(item["where"]), item["message"], item["hint"]))
    if any(d["severity"] == "error" and d["code"] != "json" for d in diags):
        # the document cannot be built yet, but its facts, sources and assets can still be
        # checked now, so a model learns every problem in one round
        probe = {"format": scene_mod.FORMAT, "version": scene_mod.VERSION, "id": "probe", "title": "probe",
                 "subject": {"category": "object", "accuracy": "generic", "synthetic": True}, "units": "m", "seed": 1,
                 "sources": doc.get("sources", []), "facts": doc.get("facts", []), "assets": doc.get("assets", []),
                 "parts": [{"id": "p", "role": "mass", "certainty": "inferred", "stage": 0,
                            "shape": {"type": "box", "size": [1, 1, 1]}}]}
        if not doc.get("sources") and any(isinstance(f, dict) and f.get("source") == "request" for f in doc.get("facts", [])):
            probe["sources"] = [{"id": "request", "kind": "user_request", "title": "request", "rights": "user_private"}]
        for item in scene_mod.validate_items(probe):
            if item["where"].startswith(("scene.facts", "scene.sources", "scene.assets")):
                diags.append(_diag("error", item["code"], _path(item["where"]), item["message"], item["hint"]))
        out = {"ok": False, "contract": scene_mod.product.CONTRACT, "errors": len(diags), "warnings": 0,
               "diagnostics": diags, "stats": None}
        out["repair_text"] = repair_text(out)
        return out
    # facts, sources and assets keep their paths: the builder copies them first, in order
    return diagnose(params_mod.expand(doc), diags, shell=shell)


RESEARCH_HINT = ("Look up the real things the design rests on (real examples of its kind, their sizes, joints and "
                 "materials), save them with `fetch`, cite them as the scene's sources, and record "
                 "authoring {\"tier\": ..., \"research\": \"done\", \"sources\": [their ids]}.")
RESEARCH_UNCITED_HINT = ("Cite the non-user sources in the facts, parts or part basis that rest on them, or record "
                         "authoring.research \"off\" / \"unavailable\" when no fetched source was used.")


def _shipped(scene):
    """Whether this scene is an unchanged example that ships with the engine (its critic hash)."""
    try:
        from . import rounds
        return tiers_mod.critic_hash(scene) in rounds.shipped_hashes()
    except Exception:   # noqa: BLE001 (no proof of a shipped example: treat it as new work)
        return False
