"""The geometric and provenance audit of a compiled construct.

Validation proves a scene is well-formed; the audit asks whether the object stands up
and tells the truth. Errors must be zero before visual review. Warnings are judgment
calls the author resolves or explains. Bounding boxes keep it conservative: contact
between two boxes is necessary for contact between their parts, so the audit never
reports a part as floating when it really touches something.
"""

import json
import math
import re
from pathlib import Path

from . import evidence, export as export_mod, scene as scene_mod


def _touch(a, b, tol):
    return all(a["min"][k] <= b["max"][k] + tol and b["min"][k] <= a["max"][k] + tol for k in range(3))


# ---------------------------------------------------------------------------- which boxes are near which
#
# The support and contact checks ask, for every copy of every part, which others its box touches. Asked of every
# pair that is n² (a spruce of 7,700 copies took ten minutes); on a grid each box is tried only against those in its
# cells. The grid only finds candidates: the test that decides is the same one, so the answers are the same.

_BRUTE = False   # every pair, the old way (the tests compare the two)
_BIG = 64        # a box over this many cells (a ground plane, a hull) is tried against everything instead


class BoxIndex:
    """Boxes (lo, hi) on a uniform grid sized to a typical one. `near(lo, hi, pad)` gives the indices of every box
    that might come within `pad` of (lo, hi): a superset of those that do, never missing one."""

    def __init__(self, boxes, least=0.0):
        self.n = len(boxes)
        ext = sorted(max(hi[k] - lo[k] for k in range(3)) for lo, hi in boxes) or [0.0]
        self.cell = max(ext[len(ext) // 2], least, 1e-6)   # `least`: the reach asked about, so a query spans few cells
        self.grid, self.big = {}, []
        for i, (lo, hi) in enumerate(boxes):
            cells = self._cells(lo, hi, 0.0)
            if cells is None:
                self.big.append(i)
                continue
            for c in cells:
                self.grid.setdefault(c, []).append(i)

    def _cells(self, lo, hi, pad):
        pad = pad * (1 + 1e-6) + 1e-9   # past the rounding of lo - pad: a box exactly `pad` away is still found
        a = [math.floor((lo[k] - pad) / self.cell) for k in range(3)]
        b = [math.floor((hi[k] + pad) / self.cell) for k in range(3)]
        if (b[0] - a[0] + 1) * (b[1] - a[1] + 1) * (b[2] - a[2] + 1) > _BIG:
            return None
        return [(x, y, z) for x in range(a[0], b[0] + 1) for y in range(a[1], b[1] + 1) for z in range(a[2], b[2] + 1)]

    def near(self, lo, hi, pad=0.0):
        cells = None if _BRUTE else self._cells(lo, hi, pad)
        if cells is None:
            return range(self.n)
        out = set(self.big)
        for c in cells:
            out.update(self.grid.get(c, ()))
        return sorted(out)


def _box_neighbours(boxes, tol):
    """Per box ({"min", "max"}), the set of the other boxes' indices it touches within `tol` (_touch)."""
    n = len(boxes)
    near = [set() for _ in range(n)]
    if _BRUTE:
        for i in range(n):
            for j in range(i + 1, n):
                if _touch(boxes[i], boxes[j], tol):
                    near[i].add(j)
                    near[j].add(i)
        return near
    index = BoxIndex([(b["min"], b["max"]) for b in boxes], 2 * tol)
    for i, b in enumerate(boxes):
        for j in index.near(b["min"], b["max"], tol):
            if j > i and _touch(b, boxes[j], tol):
                near[i].add(j)
                near[j].add(i)
    return near


def _before_holders(parts, inst, near, at, ground, tol, stage):
    """(part id, its stage, its holders' stages) for every part with a copy off the ground that comes, by `stage`
    ({part id: stage}), before everything that copy touches: it would float while it assembles."""
    out = []
    for p in parts:
        if p["floating"]:
            continue
        for i, b in enumerate(p["instances"]):
            if b["min"][1] <= ground + tol:
                continue
            holders = [inst[m][0] for m in near[at[(p["id"], i)]] if inst[m][0] != p["id"]]
            if holders and all(stage[h] > stage[p["id"]] for h in holders):
                out.append((p["id"], stage[p["id"]], [stage[h] for h in holders]))
                break
    return out


def before_holders(geometry, stage=None):
    """The stage-order check on its own, for a compiled geometry: by default on the stages the geometry assembles
    in (a then-and-now building's structural tiers), or on `stage` ({part id: stage})."""
    parts = geometry["parts"]
    by_id = {p["id"]: p for p in parts}
    tol = max(0.001, 0.004 * max(geometry["bounds"]["radius"], 1e-6))
    inst = [(p["id"], i, b) for p in parts for i, b in enumerate(p["instances"])]
    ground = min((b["min"][1] for pid, _, b in inst if not by_id[pid]["floating"]), default=0.0)
    near = _box_neighbours([b for _, _, b in inst], tol)
    at = {(pid, i): n for n, (pid, i, _) in enumerate(inst)}
    return _before_holders(parts, inst, near, at, ground, tol, stage or {p["id"]: p["stage"] for p in parts})


def audit(scene, geometry, base=None, verify_traces=False, materials=None):
    errors, warnings, info = [], [], {}

    def add(target, code, part, message, measured=None, fix=None):
        row = {"code": code, "part": part, "message": message}
        if measured is not None:   # the measured problem and the suggested change, for a program (finding 51)
            row["measured"] = measured
        if fix is not None:
            row["fix"] = fix
        target.append(row)

    parts = geometry["parts"]
    radius = max(geometry["bounds"]["radius"], 1e-6)
    tol = max(0.001, 0.004 * radius)
    by_id = {p["id"]: p for p in parts}
    scene_parts = {p["id"]: p for p in scene["parts"]}
    # Context stays physically present (it can support the subject), but never sets the subject's visual scale.
    scope_bounds = {context: scene_mod.part_bounds([p for p in parts if bool(p.get("context")) == context])
                    for context in (False, True)}
    source_kind = {s["id"]: s["kind"] for s in scene.get("sources", [])}
    facts_by_key = {f["key"]: f for f in scene.get("facts", [])}

    # ---- support: every part rests on the ground or on something that does
    # the ground and every declared-floating part are anchors: what touches them, transitively,
    # is held up (a creature's tentacles hang from its floating bell)
    inst = [(p["id"], i, b) for p in parts for i, b in enumerate(p["instances"])]
    solid = [x for x in inst if not by_id[x[0]]["floating"]]
    ground = min((b["min"][1] for _, _, b in solid), default=0.0)
    supported = {(pid, i) for pid, i, b in solid if b["min"][1] <= ground + tol}
    supported |= {(pid, i) for pid, i, b in inst if by_id[pid]["floating"]}
    near = _box_neighbours([b for _, _, b in inst], tol)   # which copies' boxes touch which (indices into inst)
    at = {(pid, i): n for n, (pid, i, _) in enumerate(inst)}
    frontier = list(supported)
    while frontier:
        for m in near[at[frontier.pop()]]:
            key = inst[m][:2]
            if key not in supported:
                supported.add(key)
                frontier.append(key)
    for p in parts:
        if p["floating"]:
            continue
        loose = [i for i in range(len(p["instances"])) if (p["id"], i) not in supported]
        if loose:
            add(errors, "floating", p["id"],
                "%d of %d copies touch nothing that reaches the ground. Move them onto their support, "
                "or declare \"floating\": true if they truly hover (a halo, a beam, particles)."
                % (len(loose), len(p["instances"])))

    # ---- assembly order: nothing should appear before what holds it up. This judges the stages the author
    # wrote (the page's default order, and the glTF and FreeCAD groups); a then-and-now building's structural
    # order is built so it never shows a part before its holders (scene._held_levels).
    stage = {pid: scene_parts[pid]["stage"] if pid in scene_parts else by_id[pid]["stage"] for pid in by_id}
    after = "it will float during assembly." if (geometry.get("animation") or {}).get("assembly", {}).get(
        "order", "build") == "build" else ("it floats in the authored stages (the glTF and FreeCAD stage groups); "
                                           "the page's structural assembly is not affected.")
    for pid, own, held in _before_holders(parts, inst, near, at, ground, tol, stage):
        add(warnings, "stage-order", pid, "appears (stage %d) before everything it rests on (stages %s): %s"
            % (own, ", ".join(sorted({str(s) for s in held})), after))

    # ---- provenance: a part never claims more than its evidence
    facts = {f["key"]: f for f in scene["facts"]}
    rank = {"verified": 3, "user_supplied": 2, "inferred": 1, "decorative": 0}
    for p in parts:
        basis = [facts[k] for k in p["basis"]]
        sp = scene_parts[p["id"]]
        size, shape = scene_mod.certainty_axes(sp)   # basis facts are sizes: they back the size axis
        if basis and size in ("verified", "user_supplied"):
            best = max(rank[f["certainty"]] for f in basis)
            if best < rank[size] and not p["source"]:
                add(errors, "overclaim", p["id"],
                    "is %s but its basis facts are at most %s and it cites no source."
                    % (size, [k for k, v in rank.items() if v == best][0]))
        if shape == "verified" and _freeform_points(sp["shape"]) >= 6:
            kinds = {source_kind.get(sp.get("source"))} | {source_kind.get(facts_by_key.get(b, {}).get("source"))
                                                           for b in scene_mod.basis_keys(sp)}
            if not kinds & set(scene_mod.SHAPE_EVIDENCE):
                add(warnings, "shape-overclaim", p["id"],
                    "has a verified shape, but no cited source gives it (a spec page verifies dimensions, not an "
                    "outline or profile: make it {\"size\": \"verified\", \"shape\": \"traced\"} or \"inferred\").")
        if p["role"] in ("mass", "identity") and p["certainty"] == "decorative" and scene["subject"]["category"] != "fictional":
            add(warnings, "decorative-identity", p["id"],
                "a %s part is decorative: say so when delivering, it is not evidence." % p["role"])
    accuracy = scene["subject"]["accuracy"]
    key_parts = [p for p in parts if not p.get("context") and p["role"] in ("mass", "identity")]
    backed = [p for p in key_parts if p["certainty"] in ("verified", "user_supplied", "traced", "analogy")]
    info["evidence_backed_key_parts"] = "%d of %d" % (len(backed), len(key_parts))
    # designed parts (inferred, citing nothing they were read from): those made to a requirement (what the user asked
    # for, or what the documentation says it does) and those that are free design
    wants = {f["key"] for f in scene["facts"] if f.get("requirement")}
    designed = [p for p in parts if p.get("evidence") == 1 and p["certainty"] == "inferred"]
    to_req = [p for p in designed if scene_mod.requirements(p, wants)]
    info["designed_parts"] = {"to_a_requirement": len(to_req), "free": len(designed) - len(to_req)}
    info["requirements_met"] = sorted({k for p in to_req for k in scene_mod.requirements(p, wants)})
    unmet = sorted(wants - {b for p in parts for b in p.get("basis", [])})   # compiled: fact keys only
    if unmet:
        add(warnings, "requirement-unmet", None,
            "no part names the requirement%s %s in its basis: say which parts realise %s." % (
                "" if len(unmet) == 1 else "s", ", ".join(unmet), "it" if len(unmet) == 1 else "them"))
    if accuracy == "documented" and key_parts and len(backed) < len(key_parts) / 2:
        add(errors, "accuracy", None,
            "subject.accuracy is \"documented\" but most mass/identity parts are inferred or decorative: "
            "use \"approximate\" or \"generic\", or cite the evidence.")
    if accuracy == "generic" and any("verified" in scene_mod.certainty_axes(scene_parts[p["id"]]) for p in parts):
        add(warnings, "accuracy", None, "verified parts in a generic reconstruction: consider \"approximate\".")

    # ---- recognition: hierarchy and identity
    roles = {p["role"] for p in parts}
    if "mass" not in roles:
        add(warnings, "no-mass", None, "no part has role \"mass\": the silhouette has no primary volume.")
    if "identity" not in roles and scene["subject"]["category"] not in ("cd", "book", "artwork-carrier"):
        add(warnings, "no-identity", None,
            "no part has role \"identity\": which two or three features make this recognisably itself?")
    if geometry.get("articulations") and not any(v.get("id") == "open" for v in geometry["presentation"]["views"]):
        add(warnings, "no-open-view", None,
            "it opens but has no view named \"open\": from the hero the opened pose may look closed.")
    from . import tiers
    tiers.audit(scene, add, warnings)
    from . import history
    history.audit(scene, geometry, add, errors, warnings, info)
    # a body drawn with thin tubes reads as glowing wire, not a surface (seen in live car runs)
    size = max(radius * 2, 1e-6)
    wires = []
    for sp in scene["parts"]:
        sh = sp["shape"]
        if sh["type"] != "tube" or sp.get("floating"):
            continue
        r = max(sh["radius"]) if isinstance(sh["radius"], list) else sh["radius"]
        length = sum(math.dist(a_, b_) for a_, b_ in zip(sh["path"], sh["path"][1:]))
        if r <= 0.02 * size and length >= 0.25 * size:
            wires.append(sp["id"])
    surfaces = [sp for sp in scene["parts"] if sp["role"] == "mass" and sp["shape"]["type"] in
                ("box", "loft", "extrude", "lathe", "sphere", "cylinder", "cone", "mesh")]
    # a vehicle whose body is built of surfaces keeps its real rods and rails (a T1's drip rail, bumpers, tie-rods)
    if (scene["subject"]["category"] == "vehicle" and len(wires) >= 6 and len(wires) > len(surfaces)) or \
            (len(wires) >= 8 and len(surfaces) <= 1):
        add(warnings, "tube-outline", None, "%d long thin tubes (%s) trace the outline: they render as glowing wires, "
            "not a body. Build the body as a loft through its sections (or filled slices with section curves), and keep "
            "tubes for real rods, pipes and frames." % (len(wires), ", ".join(wires[:5]) + (", ..." if len(wires) > 5 else "")))
    # a main surface drawn as a flat dark shape with no contour reads as cardboard (seen in live car
    # runs): line "none" is for occluders and backings, never for a visible main surface
    for sp in scene["parts"]:
        look = sp.get("look") or {}
        if look.get("line") != "none" or look.get("fill") == "none":
            continue
        b = by_id[sp["id"]]["instances"][0]
        diag = math.sqrt(sum((b["max"][k] - b["min"][k]) ** 2 for k in range(3)))
        if sp["role"] == "mass" or (sp["shape"]["type"] in ("loft", "extrude", "mesh") and diag >= 0.25 * size):
            add(warnings, "bare-surface", sp["id"],
                "a main surface drawn with line \"none\": with no contour it reads as a flat cardboard shape. Keep a "
                "faint contour wire over its dark fill (look weight about 0.4-0.5, alpha about 0.5-0.6); line \"none\" "
                "is for occluders and backings only.")
    asm_s = ((scene.get("animation") or {}).get("assembly") or {}).get("seconds", 0)
    if isinstance(asm_s, (int, float)) and asm_s > scene_mod.ASSEMBLY_S:
        add(warnings, "long-assembly", None,
            "the assembly lasts %g s: long assemblies are for film mode (a construct assembles in at most %d s). "
            "For a film, keep the scene's assembly short and set the length when you render: `video --assembly`."
            % (asm_s, scene_mod.ASSEMBLY_S))
    styles = geometry["styles"]
    stride = geometry["line_stride"]
    lines = geometry["lines"]
    n = len(lines) // stride
    quiet = sum(1 for i in range(n) if parts[int(styles[int(lines[i * stride + 6])][6])]["role"] in ("detail", "ornament"))
    if n and quiet / n > 0.55:
        add(warnings, "clutter", None,
            "%.0f%% of lines are detail or ornament: the primary structure may drown. Reduce rings/ribs or repeats."
            % (100.0 * quiet / n))
    seen, dup = set(), 0   # within a part: two parts that meet along an edge (a knob on its skirt) both draw it
    for i in range(n):
        a = tuple(lines[i * stride:i * stride + 3])
        b = tuple(lines[i * stride + 3:i * stride + 6])
        key = (int(styles[int(lines[i * stride + 6])][6]),) + ((a, b) if a <= b else (b, a))
        if key in seen:
            dup += 1
        seen.add(key)
    if n and dup / n > 0.02:
        add(warnings, "duplicates", None,
            "%d duplicate segments (%.1f%%): repeats or mirrors overlap themselves." % (dup, 100.0 * dup / n))
    carriers = {x["part"] for x in geometry.get("labels", []) + geometry.get("artwork", [])}
    carriers |= {a["part"] for a in geometry.get("anchors", {}).values() if isinstance(a, dict) and a.get("part")}
    data_lines = drawn_data(scene)   # lines a generator drew from recorded data: not objects, no surface owed
    unmarked = unmarked_data(scene)   # ... and those a 1.3 NetLogo construct drew before the mark existed
    drawn = {int(s[6]) for s in styles}   # the parts (by index) that some style draws
    for n_p, p in enumerate(parts):
        b = p["instances"][0]
        diag = math.sqrt(sum((b["max"][k] - b["min"][k]) ** 2 for k in range(3)))
        scope = scope_bounds[bool(p.get("context"))]
        scale = max(2 * scope["radius"], 1e-6) if scope else 1e-6
        if diag < 0.015 * scale and p["shape"] not in ("marker", "points"):
            add(warnings, "tiny", p["id"],
                "is %.1f%% of the %s's size: it may vanish at the hero framing."
                % (100.0 * diag / scale, "context" if p.get("context") else "object"))
        # glass named in the label but not in the id: everything past the light (the solid view, exports, prints,
        # kits) knows glass by its id, so it would come out as an opaque panel hiding what is behind it
        sp = scene_parts.get(p["id"], {})
        label = str(sp.get("label", "")).lower().replace("glazed", "glazing")
        if (sp.get("look") or {}).get("fill") == "glass" and not export_mod.is_glass_name(p["id"]) and \
                any(w in label for w in export_mod.GLASS_WORDS) and not any(w in label for w in export_mod.NOT_GLASS_WORDS):
            add(warnings, "glass-name", p["id"],
                "is glass by its label, but its id does not say so: the solid view, exports, prints and kits know glass by "
                "its id and make it an opaque panel. Put glass, glazing or window in it (\"hood-door-glass\").")
        if p["id"] not in carriers and n_p not in drawn:
            add(warnings, "invisible", p["id"], "produces nothing to draw (line \"none\" and no fill).")
        # the 3D export keeps every surface: a load-bearing part drawn only as lines has none (any other part drawn
        # only as lines is asked about where it stands, in _contact_and_thickness: on a surface, or clear of every one)
        if p["role"] in ("mass", "structure") and p["id"] in scene_parts and p["id"] not in data_lines and \
                not scene_mod._local_mesh(scene_parts[p["id"]]["shape"], 0).tris:
            add(warnings, "no-surface", p["id"],
                "is a %s with no surface (shape %s): it will be missing from the solid view and a 3D export. If it "
                "is an object, give it a solid shape: a tube, a lathe or a box. If it is a mark drawn on a surface "
                "(a belt, a seam, a course) rather than the part that carries the load, give it a mark's role "
                "(detail or identity) and lay it on the surface it marks.%s"
                % (p["role"], p["shape"], DATA_LINE_UNHELD if scene_parts[p["id"]].get("data_line") else
                   REMARK if p["id"] in unmarked else ""),
                measured={"role": p["role"], "shape": p["shape"]}, fix=NO_SURFACE_FIX)

    kept = {}
    _contact_and_thickness(scene, geometry, add, warnings, errors, keep=kept)
    _solid_view(scene, geometry, add, warnings, kept.get("geo"))
    _riders(geometry, add, warnings, kept.get("geo"))
    for pid, share, near in unsupported_bases(scene, geometry, ground, radius):   # mostly in the air (a house off its cliff)
        add(warnings, "unsupported-base", pid, support_message(pid, share, near))
    # everything inferred, though the scene holds measured evidence: the grading says nothing (seen in a Sol run)
    measured = [f["key"] for f in scene["facts"] if f.get("certainty") in ("verified", "user_supplied")
                and f.get("unit") in ("m", "mm", "cm", "km") and isinstance(f.get("value"), (int, float))]
    drawn = [s["id"] for s in scene.get("sources", []) if s.get("kind") in scene_mod.SHAPE_EVIDENCE]
    graded = [scene_mod.certainty_axes(sp) for sp in scene["parts"] if not sp.get("context")]
    approach = tiers.approach_mode((scene.get("authoring") or {}).get("approach"))
    # never all inferred, in a world or a measured world alike: sizes the research found are graded by their source
    if len(graded) >= 10 and all(set(ax) <= {"inferred", "analogy", "decorative"} for ax in graded) and (measured or drawn) and \
            scene["subject"]["category"] != "fictional" and accuracy not in ("generic", "original"):
        add(warnings, "all-inferred", None,
            "every part is inferred or by analogy, but the scene holds measured evidence (%s): put it on the parts it sizes or shapes "
            "(a size from a measured dimension is verified, an outline fitted to a measured drawing traced, split as "
            "{\"size\": .., \"shape\": ..} where they differ)" % ", ".join((measured + drawn)[:5]))
    for code, face, message in face_gaps(scene, base):   # the coverage gate: a guessed front is never taken for a researched one
        add(warnings, code, None, message)
    for code, name, message in evidence.credit_problems(base):   # evidence is acquired by tools, never typed
        add(warnings, code, None, message)
    sources_by_id = {s["id"]: s for s in scene.get("sources", [])}
    recorded = scene["subject"].get("accuracy") == "recorded"   # a run drawn from its data: the data is locked
    for i, f in enumerate(scene.get("facts", [])):   # a verified fact quotes the saved text it comes from
        for code, message in evidence.quote_findings(f, sources_by_id.get(f.get("source")), base, recorded):
            add(warnings, code, None, message)
            warnings[-1]["path"] = "$.facts[%d]" % i
    # a shape said to be traced names its trace, the trace its saved photo; asked, a pixel trace is read again
    unread = []
    for code, pid, message in evidence.trace_findings(scene, base, verify=verify_traces, notes=unread):
        add(warnings, code, pid if pid in scene_parts else None, message)
    if unread:
        info["traces_not_verified"] = unread
    for pid, message in evidence.principle_findings(scene, base):   # a design rule quotes where it comes from
        add(warnings, "principle-unquoted", pid, message)
    kinds = {}   # what a design's parts rest on, counted: a fact measured, a sourced principle, its own decision
    for sp in scene["parts"]:
        for b in scene_mod.basis_entries(sp):
            if b.get("kind") in scene_mod.DESIGN_KINDS:
                kinds.setdefault(b["kind"], set()).add(sp["id"])
    if kinds:
        info["designed_from"] = {k: len(kinds[k]) for k in scene_mod.DESIGN_KINDS if k in kinds}
    if approach == "measured" and not history.is_historical(scene):   # a measured world grades each building
        m = history.measure_scene(scene, geometry)
        if m:
            info["evidence_measure"] = m
        if scope_bounds[True]:
            info["context_evidence_measure"] = history.measure_scene(scene, geometry, context=True)
    for where, text, fact, said in stale_numbers(scene):
        add(warnings, "stale-number", None,
            "%s says %r, but the fact %s is %s%s: say the fact's value, or correct the fact."
            % (where, said, fact["key"], fact["value"], " " + fact["unit"] if fact.get("unit") else ""))

    # ---- a construct drawn from recorded data (the NetLogo bridge) keeps that data as it was drawn
    if "data_lock" in facts_by_key:
        from . import netlogo
        problem = netlogo.lock_problem(scene)
        if problem:
            add(errors, "data-lock", None, problem)

    # ---- the finish map: a rule that every part it names reaches only after an earlier rule never applies
    if materials is not None:
        try:
            dead = export_mod.shadowed_rules(materials, [p["id"] for p in parts])
        except (OSError, ValueError, TypeError, KeyError):   # a map that cannot be read: the build notes it
            dead = []
        name = Path(materials).name if isinstance(materials, (str, Path)) else "the finish map"

        def said(r, k):
            own = "" if re.match(r"^map:\d+$", r) else " \"%s\"" % r
            return "materials[%d]%s" % (k, own)
        for d in dead:
            add(warnings, "finish-rule-shadowed", None,
                "%s: %s (%s) never applies: %s (%s) comes first and takes %s %d part%s (the first rule that matches a "
                "part wins)" % (name, said(d["name"], d["rule"]), ", ".join(d["parts"]), said(d["by_name"], d["by"]),
                                ", ".join(d["by_parts"]), "all" if d["matched"] > 1 else "its", d["matched"],
                                "" if d["matched"] == 1 else "s"),
                measured={"rule": d["rule"], "by": d["by"], "parts": d["matched"]},
                fix="move materials[%d] above materials[%d], or narrow materials[%d]" % (d["rule"], d["by"], d["by"]))

    lo, hi = geometry["bounds"]["min"], geometry["bounds"]["max"]
    dims = [round(hi[k] - lo[k], 4) for k in range(3)]
    info.update({"dimensions_m": {"width": dims[0], "height": dims[1], "depth": dims[2]},
                 "counts": geometry["counts"], "parts": len(parts),
                 "stages": [s["stage"] for s in geometry["stages"]]})
    return {"ok": not errors, "errors": errors, "warnings": warnings, "info": info}


def format_report(report):
    out = ["audit: %s (%d errors, %d warnings)" % ("PASS" if report["ok"] else "FAIL",
                                                  len(report["errors"]), len(report["warnings"]))]
    for label, items in (("ERROR", report["errors"]), ("warn", report["warnings"])):
        for it in items:
            out.append("  %s [%s]%s %s" % (label, it["code"], " " + it["part"] if it["part"] else "", it["message"]))
    i = report["info"]
    out.append("  size %(width)g x %(height)g x %(depth)g m" % i["dimensions_m"])
    out.append("  %(lines)d lines, %(triangles)d triangles, %(points)d points, %(motions)d moving copies" % i["counts"])
    out.append("  evidence-backed key parts: %s" % i["evidence_backed_key_parts"])
    for period, m in ((i.get("history") or {}).get("measure") or {}).items():
        if m:
            out.append("  evidence measure, %s: %s (%.2f; %s)" % (period, m["grade"], m["value"], ", ".join(
                "%s %.2f" % kv for kv in m["axes"].items())))
    for period, m in ((i.get("history") or {}).get("context_measure") or {}).items():
        if m:
            out.append("  context evidence measure, %s (not included in subject): %s (%.2f; %s)" % (
                period, m["grade"], m["value"], ", ".join("%s %.2f" % kv for kv in m["axes"].items())))
    m = i.get("evidence_measure")
    if m:
        out.append("  evidence measure: %s (%.2f; %s)" % (m["grade"], m["value"], ", ".join("%s %.2f" % kv for kv in m["axes"].items())))
    m = i.get("context_evidence_measure")
    if m:
        out.append("  context evidence measure (not included in subject): %s (%.2f; %s)" % (
            m["grade"], m["value"], ", ".join("%s %.2f" % kv for kv in m["axes"].items())))
    d = i.get("designed_parts") or {}
    if d.get("to_a_requirement"):
        out.append("  designed parts: %d to a requirement (%s), %d designed freely" % (
            d["to_a_requirement"], ", ".join(i["requirements_met"][:6]) + (", ..." if len(i["requirements_met"]) > 6 else ""),
            d["free"]))
    return "\n".join(out)


# ---------------------------------------------------------------------------- real contact and thickness
#
# The support check above works on bounding boxes, which is safe but blind to a part that only
# appears to touch: the box of a diagonal arm covers the whole lamp, so a shade floating off its
# end still "touches" it. These two checks look at the actual surfaces and segments, rebuilt
# from the scene in rest pose.

THIN = 0.006      # a structural part thinner than this share of the object's largest size is a hairline
GAP = 0.01        # parts further apart than this share of the object's largest size do not touch
NEAR = 0.005      # nor, for `detached`, parts further apart than this (metres; 1% of a car is 4.6 cm), or than
NEAR_SHARE = 0.003  # this share of the object's largest size, whichever is larger (a cathedral's stones are not set to 5 mm)
THIN_HOLD = 0.05  # a holder this thin, as a share of what it holds, is a strut, not a support
THIN_SET = 3      # unless there are this many copies of it (legs, spokes, cables share the load)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _seg_dist2(p, a, b):
    ab, ap = _sub(b, a), _sub(p, a)
    d = _dot(ab, ab)
    t = 0.0 if d <= 1e-18 else max(0.0, min(1.0, _dot(ap, ab) / d))
    q = (a[0] + ab[0] * t - p[0], a[1] + ab[1] * t - p[1], a[2] + ab[2] * t - p[2])
    return _dot(q, q)


def _tri_dist2(p, a, b, c):
    """Squared distance from p to triangle abc (closest point by region)."""
    ab, ac, ap = _sub(b, a), _sub(c, a), _sub(p, a)
    d1, d2 = _dot(ab, ap), _dot(ac, ap)
    if d1 <= 0 and d2 <= 0:
        return _dot(ap, ap)
    bp = _sub(p, b)
    d3, d4 = _dot(ab, bp), _dot(ac, bp)
    if d3 >= 0 and d4 <= d3:
        return _dot(bp, bp)
    cp = _sub(p, c)
    d5, d6 = _dot(ab, cp), _dot(ac, cp)
    if d6 >= 0 and d5 <= d6:
        return _dot(cp, cp)
    vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        return _seg_dist2(p, a, b)
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        return _seg_dist2(p, a, c)
    if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
        return _seg_dist2(p, b, c)
    den = 1.0 / (va + vb + vc)
    v, w = vb * den, vc * den
    q = (a[0] + ab[0] * v + ac[0] * w - p[0], a[1] + ab[1] * v + ac[1] * w - p[1], a[2] + ab[2] * v + ac[2] * w - p[2])
    return _dot(q, q)


def _part_geometry(scene):
    """Per part id: (samples, primitives) in world space, rest pose; primitives are segments
    (2 points) and triangles (3 points). Sprites (points, markers) are left out."""
    out = _Geo()
    for part in scene["parts"]:
        if part["shape"]["type"] in ("points", "marker"):
            continue
        mesh = scene_mod._local_mesh(part["shape"], scene_mod._hash_part(scene["seed"], part["id"]))
        samples, prims = [], []
        for xf, _, _, _ in scene_mod._instances(part):
            for a, b, _ in mesh.lines:
                a, b = xf(a), xf(b)
                prims.append((a, b))
                samples += [a, b, tuple((a[k] + b[k]) / 2 for k in range(3))]
            for a, b, c in mesh.tris:
                a, b, c = xf(a), xf(b), xf(c)
                prims.append((a, b, c))
                samples += [a, b, c, tuple((a[k] + b[k] + c[k]) / 3 for k in range(3))]
        out[part["id"]] = (samples, prims)
    return out


def _contact_and_thickness(scene, geometry, add, warnings, errors=None, keep=None):
    lo, hi = geometry["bounds"]["min"], geometry["bounds"]["max"]
    size = max(hi[k] - lo[k] for k in range(3)) or 1e-6
    gap = max(0.0015, GAP * size)
    parts = {p["id"]: p for p in scene["parts"]}

    # ---- thickness: a mass or structure part that is a hairline barely renders
    scope_sizes = {}
    for context in (False, True):
        b = scene_mod.part_bounds([p for p in geometry["parts"] if bool(p.get("context")) == context])
        scope_sizes[context] = max(b["max"][k] - b["min"][k] for k in range(3)) if b else 1e-6
    for p in scene["parts"]:
        if p["role"] not in ("mass", "structure") or p.get("floating"):
            continue
        thin = _thickness(p)
        own_size = scope_sizes[bool(p.get("context"))]
        if thin is None or thin >= THIN * own_size:
            continue
        need = THIN * own_size
        what = {"tube": "radius %.4g m" % (need / 2), "cylinder": "radius %.4g m" % (need / 2),
                "cone": "radii of %.4g m" % (need / 2), "torus": "minor radius %.4g m" % (need / 2),
                "box": "%.4g m on its two thin sides" % need,
                "curve": "a tube of radius %.4g m (a curve has no thickness)" % (need / 2)}.get(p["shape"]["type"], "%.4g m across" % need)
        add(warnings, "thin", p["id"],
            "is %s thick, a hairline next to the object's %.3g m: it will barely render. Use at least %s, "
            "or give it role \"detail\" if it is meant to be fine." % ("%.4g m" % thin if thin else "zero", own_size, what))

    # ---- contact: a part whose real geometry comes near no other part's (and not the ground)
    geo = _part_geometry(scene)
    if keep is not None:
        keep["geo"] = geo
    cell = max(gap * 4, size / 48)
    grid = _contact_grid(geo, gap, cell)
    gap2 = gap * gap
    near2 = min(gap, max(NEAR, NEAR_SHARE * size)) ** 2   # touching, for `detached`: a fin 2 cm under a car is not
    ground = lo[1]

    def touches(pid):
        samples, _ = geo[pid]
        for sp in samples:
            if sp[1] <= ground + gap:
                return True
            for qid, idx in grid.get(tuple(int(math.floor(sp[k] / cell)) for k in range(3)), ()):
                if qid == pid:
                    continue
                pr = geo[qid][1][idx]
                d = _seg_dist2(sp, *pr) if len(pr) == 2 else _tri_dist2(sp, *pr)
                if d <= near2:
                    return True
        return crosses(pid)

    def crosses(pid):   # an edge of one through a face of the other: a pedal set into its box, a post into a beam,
        # whose samples (corners, midpoints) all lie further from the other's faces than touching
        for pr in geo[pid][1]:
            for a, b in ((pr[0], pr[1]),) if len(pr) == 2 else ((pr[0], pr[1]), (pr[1], pr[2]), (pr[2], pr[0])):
                lo_c = [int(math.floor(min(a[k], b[k]) / cell)) for k in range(3)]
                hi_c = [int(math.floor(max(a[k], b[k]) / cell)) for k in range(3)]
                if (hi_c[0] - lo_c[0] + 1) * (hi_c[1] - lo_c[1] + 1) * (hi_c[2] - lo_c[2] + 1) > 64:
                    continue
                for x in range(lo_c[0], hi_c[0] + 1):
                    for y in range(lo_c[1], hi_c[1] + 1):
                        for z in range(lo_c[2], hi_c[2] + 1):
                            for qid, idx in grid.get((x, y, z), ()):
                                q = geo[qid][1][idx]
                                if qid != pid and len(q) == 3 and _seg_crosses_tri(a, b, *q):
                                    return True
        return False

    # ---- a part drawn only as lines that stands clear of every surface (a mast, a wire, a lamp post, a bench drawn in
    # lines): the solid view, exports and prints draw surfaces only, so it vanishes from them. Lines that lie on a
    # surface (a seam, a course, trim, a glazing bar over its glass) are drawn over that surface and stay legal. On a
    # surface is the contact check's own measure: every sample of the part within the gap of a surface or the ground
    tri_cells = {}
    big = []   # triangles too large for the grid (it leaves them out): asked directly
    for qid, (_, prims) in geo.items():
        for idx, pr in enumerate(prims):
            if len(pr) == 3:
                lo_c = [int(math.floor((min(v[k] for v in pr) - gap) / cell)) for k in range(3)]
                hi_c = [int(math.floor((max(v[k] for v in pr) + gap) / cell)) for k in range(3)]
                if (hi_c[0] - lo_c[0] + 1) * (hi_c[1] - lo_c[1] + 1) * (hi_c[2] - lo_c[2] + 1) > 4096:
                    big.append(pr)

    def on_surface(sp, pid):
        if sp[1] <= ground + gap:
            return True
        for qid, idx in grid.get(tuple(int(math.floor(sp[k] / cell)) for k in range(3)), ()):
            pr = geo[qid][1][idx]
            if qid != pid and len(pr) == 3 and _tri_dist2(sp, *pr) <= gap2:
                return True
        return any(_tri_dist2(sp, *pr) <= gap2 for pr in big)
    surfaced = {qid for qid, (_, prims) in geo.items() if any(len(pr) == 3 for pr in prims)}
    boxes = {}   # each surface's box, worked out when a part is first found clear
    data_lines = drawn_data(scene)
    unmarked = unmarked_data(scene)
    for pid, (samples, prims) in geo.items():
        p = parts[pid]
        if not samples or p["role"] in ("mass", "structure") or pid in data_lines or any(len(pr) == 3 for pr in prims):
            continue   # a surface of its own; a load-bearing part drawn in lines is warned wherever it stands
        clear = next((sp for sp in samples if not on_surface(sp, pid)), None)
        if clear is not None:
            # the nearest surface, for a mark that belongs on one: how far it stands off it (a measure, no threshold)
            near_id, near_d = _nearest_surface(clear, geo, surfaced, boxes)
            where = (", the nearest surface %r %.3g m away" % (near_id, near_d)) if near_id is not None else ""
            measured = {"shape": p["shape"]["type"], "clear_at": [round(c, 3) for c in clear], "gap_m": round(gap, 4)}
            if near_id is not None:
                measured.update(nearest_surface=near_id, nearest_m=round(near_d, 4))
            add(warnings, "no-surface", pid,
                "is drawn only as lines (shape %s) and stands clear of every surface (at %s m, further than %.3g m "
                "from any%s): the solid view, exports and prints draw surfaces, so it vanishes from them. If it is a "
                "mark that belongs on a surface (a seam, a crease, grain, a course, a body line), move it onto that "
                "surface, or the surface to it where the line is the truer drawing. If it is an object (a mast, a "
                "wire, a rail, a post, a bench), give it a solid shape: a tube, a lathe or a box.%s"
                % (p["shape"]["type"], "[%s]" % ", ".join("%.3g" % c for c in clear), gap, where,
                   DATA_LINE_UNHELD if p.get("data_line") else REMARK if pid in unmarked else ""),
                measured=measured, fix=NO_SURFACE_FIX)

    connected = {pid for pid in geo if touches(pid)}
    # touching is mutual: a part another part touches is connected too
    for pid in list(geo):
        if pid not in connected and any(_near(geo[q][0], pid, geo, grid, cell, near2) for q in connected if q != pid):
            connected.add(pid)
    for pid in geo:
        p = parts[pid]
        if pid in connected or p.get("floating") or p["role"] in ("ornament", "ground") or len(geo) < 2:
            continue
        near, dist = _nearest(pid, geo)
        add(warnings, "detached", pid,
            "touches no other part: its nearest is %r, %.3g m away (the object is %.3g m). Move it onto %r, "
            "or set \"floating\": true if it truly hovers." % (near, dist, size, near))

    # ---- support through real contact. The box check (floating) lets a gap pass when something thin bridges it (a
    # strut, a ring) or a round part's box is bigger than the part; here support travels only where surfaces meet
    if errors is None or len(geo) < 2:
        return
    from . import fit as fit_mod
    vox, lattice = fit_mod.solids(scene, grid=True)   # each part's solid as voxels: whether two parts meet, measured on the solids
    h = lattice.h if lattice else 0.0
    within = max(1, int(math.ceil(gap / h))) if h else 1   # as near as the contact check above calls touching
    boxes = {p["id"]: p["instances"] for p in geometry["parts"]}

    whole = {pid: {"min": [min(c["min"][k] for c in cs) for k in range(3)],
                   "max": [max(c["max"][k] for c in cs) for k in range(3)]} for pid, cs in boxes.items() if cs}
    # which parts have copies whose boxes touch (within the gap): found once for all, on the grid
    copies = [(pid, c) for pid, cs in boxes.items() for c in cs]
    by_box = {pid: set() for pid in boxes}
    for n_c, others in enumerate(_box_neighbours([c for _, c in copies], gap) if not _BRUTE else ()):
        by_box[copies[n_c][0]].update(copies[m][0] for m in others)

    def boxes_touch(a, b):
        if a not in whole or b not in whole:
            return False
        if _BRUTE:
            return _touch(whole[a], whole[b], gap) and any(_touch(x, y, gap) for x in boxes[a] for y in boxes[b])
        return b in by_box[a]

    def inside(a, b):   # a set inside b, as a movement in its case or a lens in its barrel: b holds it
        return all(whole[b]["min"][k] - gap <= whole[a]["min"][k] and whole[a]["max"][k] <= whole[b]["max"][k] + gap
                   for k in range(3))
    low = min(((m & -m).bit_length() - 1 for v in vox.values() for m in v.values()), default=0)
    anchors = {pid for pid in geo if parts[pid].get("floating") or
               any(sp[1] <= ground + gap for sp in geo[pid][0]) or
               any((m & -m).bit_length() - 1 <= low + 1 for m in vox.get(pid, {}).values())}
    contacts = {pid: set() for pid in geo}
    ids = list(geo)
    pos = {pid: i for i, pid in enumerate(ids)}
    for i, a in enumerate(ids):
        for b in ids[i + 1:] if _BRUTE else sorted((q for q in by_box[a] if pos.get(q, -1) > i), key=pos.get) \
                if a in by_box else ():   # the pairs in the same order as trying every one
            if not boxes_touch(a, b):
                continue
            if a in vox and b in vox and (fit_mod.touch(vox[a], vox[b], within) or inside(a, b) or inside(b, a)):
                contacts[a].add(b)
                contacts[b].add(a)

    def reach(blocked=()):
        seen = set(anchors) - set(blocked)
        todo = list(seen)
        while todo:
            for q in contacts[todo.pop()]:
                if q not in seen and q not in blocked:
                    seen.add(q)
                    todo.append(q)
        return seen
    held = reach()
    # a part drawn only in lines has no solid; it is asked about only for a solid nothing else holds up (a motor on a
    # bracket drawn in lines): then its lines touch or not, and it carries what it touches
    lined = [q for q in geo if q not in vox]
    for pid in [q for q in vox if q in geo and q not in held]:
        for qid in lined:
            if qid != pid and boxes_touch(pid, qid) and \
                    (_near(geo[pid][0], qid, geo, grid, cell, gap2) or _near(geo[qid][0], pid, geo, grid, cell, gap2)):
                contacts[pid].add(qid)
                contacts[qid].add(pid)
                for rid in geo:
                    if rid in held and rid != qid and boxes_touch(qid, rid) and \
                            (_near(geo[qid][0], rid, geo, grid, cell, gap2) or _near(geo[rid][0], qid, geo, grid, cell, gap2)):
                        contacts[qid].add(rid)
                        contacts[rid].add(qid)
    held = reach()
    # a group that hangs in the air together is one fault: name the part nearest to what is held up, the one to move
    loose = {q for q in geo if q not in held and contacts[q]}   # touching nothing at all is "detached", above
    while loose:
        group, todo = set(), [loose.pop()]
        while todo:
            q = todo.pop()
            group.add(q)
            for r in contacts[q]:
                if r in loose:
                    loose.discard(r)
                    todo.append(r)
        if all(parts[q]["role"] in ("ornament", "ground") for q in group):
            continue
        dist, pid, near = min((d, q, n) for q in sorted(group) for n, d in [_nearest(q, geo, among=held, most=60)])
        rest = sorted(group - {pid})
        add(errors, "unsupported", pid,
            "rests on nothing that reaches the ground%s: its box touches its neighbours', but no surface meets one "
            "that is held up. The nearest is %r, %.3g m away: move it onto %r, or set \"floating\": true if it "
            "truly hovers." % (" (and so do %s, resting on it)" % ", ".join(repr(q) for q in rest[:3]) if rest else "",
                               near, dist, near))
    # is it held? A part that stands on an edge or a point with its weight off it tips over: a back board leaning back
    # from the rail its foot stands on, with nothing behind it (a part fixed into the side of another, or hung, is left
    # to the eye; a part drawn only in lines, or set inside another, has no contact to measure)
    standing = {pid: contacts[pid] for pid in vox if pid in held and pid in parts and not parts[pid].get("floating")
                and parts[pid]["role"] in ("mass", "structure", "identity") and not export_mod.is_glass_name(pid)
                and all(q in vox for q in contacts[pid]) and not any(inside(pid, q) for q in contacts[pid])}
    for t in fit_mod.tipping(vox, lattice, standing, within, low, {q: _thickness(parts[q]) for q in standing}) \
            if lattice else ():
        on = " and ".join(q if q == "the ground" else repr(q) for q in t["by"][:3])
        how = {"line": "along one edge (a line %.3g m long)" % t["span"], "point": "at one point",
               "area": "on a patch %.3g m across" % t["span"]}[t["kind"]]
        add(warnings, "tips", t["part"],
            "stands on %s only %s, around %s m, with its weight %.3g m to the %s of it: it would tip over. Give it a "
            "second hold on that side (a rail or a stop it leans against), or move it until its weight is over what it "
            "stands on." % (on, how, t["at"], t["lever"], t["toward"]))
    # held up only through something far thinner than itself: a motor on a wire strut, a lamp on a hairline
    across = {q: _thickness(parts[q]) for q in geo}
    for pid in geo:
        p = parts[pid]
        if pid in anchors or pid not in held or p["role"] not in ("mass", "structure", "identity"):
            continue
        bulk = min(max(c["max"][k] for c in boxes[pid]) - min(c["min"][k] for c in boxes[pid]) for k in range(3))
        own = across[pid]
        if own is not None and own < 0.5 * bulk:
            continue   # itself a rod or a cable
        thin = {q for q in geo if q != pid and q not in anchors and len(boxes.get(q, ())) < THIN_SET and
                across[q] is not None and across[q] <= THIN_HOLD * bulk}
        if not thin or pid in reach(thin):
            continue
        by = sorted(q for q in contacts[pid] if q in thin) or sorted(thin & held)[:1]
        sturdy = reach(thin | {pid})
        near, dist = _nearest(pid, geo, among=sturdy, most=150)
        add(warnings, "thin-support", pid,
            "is held up only by %s, %.3g m across under a part %.3g m across. Is that really what carries it? If it "
            "rests on something, its surfaces should meet: the nearest sturdy part is %r, %.3g m away." % (
                " and ".join(repr(q) for q in by[:2]), _thickness(parts[by[0]]), bulk, near, dist))


def _seg_crosses_tri(a, b, p, q, r):
    """Whether segment ab passes through triangle pqr (Moller-Trumbore)."""
    e1, e2, d = _sub(q, p), _sub(r, p), _sub(b, a)
    h = (d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0])
    det = _dot(e1, h)
    if abs(det) < 1e-14:
        return False
    s = _sub(a, p)
    u = _dot(s, h) / det
    if u < 0 or u > 1:
        return False
    c = (s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0])
    v = _dot(d, c) / det
    if v < 0 or u + v > 1:
        return False
    return 0 <= _dot(e2, c) / det <= 1


class _Grid(dict):
    """The contact grid ({cell: [(part, primitive)]}) with the same cells by part, and each part's box grown by the
    gap: whether one part's samples come near another's primitives is then asked of that part's cells only, after a
    box test, rather than of everything in each cell (a dense facade of thousands of copies: minutes, not seconds)."""
    def __init__(self, cells, own, boxes):
        super().__init__(cells)
        self.own, self.boxes = own, boxes


def _contact_grid(geo, gap, cell):
    """Every part's primitives in the cells they reach (grown by the gap)."""
    grid = {}
    own = {pid: {} for pid in geo}   # the same grid by part: a cell gives only the asked-for part's primitives
    for pid, (_, prims) in geo.items():
        mine = own[pid]
        for idx, pr in enumerate(prims):
            lo_c = [int(math.floor((min(v[k] for v in pr) - gap) / cell)) for k in range(3)]
            hi_c = [int(math.floor((max(v[k] for v in pr) + gap) / cell)) for k in range(3)]
            if (hi_c[0] - lo_c[0] + 1) * (hi_c[1] - lo_c[1] + 1) * (hi_c[2] - lo_c[2] + 1) > 4096:
                continue  # an enormous triangle: its vertices are samples of their own
            for x in range(lo_c[0], hi_c[0] + 1):
                for y in range(lo_c[1], hi_c[1] + 1):
                    for z in range(lo_c[2], hi_c[2] + 1):
                        grid.setdefault((x, y, z), []).append((pid, idx))
                        mine.setdefault((x, y, z), []).append(idx)
    return _Grid(grid, own, _reach_boxes(geo, gap))


def _reach_boxes(geo, gap):
    out = {}
    for pid, (samples, prims) in geo.items():
        pts = [v for pr in prims for v in pr] + list(samples)
        if pts:
            out[pid] = ([min(v[k] for v in pts) - gap for k in range(3)], [max(v[k] for v in pts) + gap for k in range(3)])
    return out


def _near(samples, target, geo, grid, cell, gap2):
    if _BRUTE or not isinstance(grid, _Grid):   # every primitive in each cell, the old way (the tests compare the two)
        for sp in samples:
            for qid, idx in grid.get(tuple(int(math.floor(sp[k] / cell)) for k in range(3)), ()):
                if qid != target:
                    continue
                pr = geo[qid][1][idx]
                if (_seg_dist2(sp, *pr) if len(pr) == 2 else _tri_dist2(sp, *pr)) <= gap2:
                    return True
        return False
    box = grid.boxes.get(target)
    if box is None:
        return False
    lo, hi = box
    cells, prims = grid.own[target], geo[target][1]
    for sp in samples:
        if not (lo[0] <= sp[0] <= hi[0] and lo[1] <= sp[1] <= hi[1] and lo[2] <= sp[2] <= hi[2]):
            continue
        for idx in cells.get((int(math.floor(sp[0] / cell)), int(math.floor(sp[1] / cell)), int(math.floor(sp[2] / cell))), ()):
            pr = prims[idx]
            if (_seg_dist2(sp, *pr) if len(pr) == 2 else _tri_dist2(sp, *pr)) <= gap2:
                return True
    return False


# ---------------------------------------------------------------------------- the photographs' coverage (Prague)
def face_gaps(scene, base=None):
    """A world member's faces no photograph shows: [(code, face, message)]. Each modelled face names the source that
    shows it in `authoring.approach.faces`, or "inferred"; a member of a real place that lists none is asked to. With
    the scene's folder (`base`), a face counts as photographed only when a photograph saved for it exists
    (saved_photos) and names that face: a citation with nothing behind it is a guess too."""
    from . import tiers
    a = (scene.get("authoring") or {}).get("approach")
    if not isinstance(a, dict) or scene["subject"].get("category") == "fictional" or \
            scene["subject"].get("accuracy") in ("generic", "original"):
        return []
    faces = a.get("faces")
    if not isinstance(faces, dict):
        return [("faces-unlisted", None, "faces: the construct lists none of its modelled faces: record "
                 "authoring.approach.faces, each face it models (%s) with the source that shows it, or \"inferred\" where "
                 "no photograph does" % ", ".join(tiers.FACES))]
    out = [("face-inferred", f, "face %s: not photographed, inferred. Search harder (street-level images, postcards, "
            "archive and heritage photographs, other dates) and cite the one that shows it; only for a main front where "
            "nothing turns up ask the user, or give the reason in defects.md (`- face %s (face-inferred): ...`)" % (f, f))
           for f in tiers.FACES if faces.get(f) in (tiers.FACE_INFERRED, [tiers.FACE_INFERRED])]
    for f in unshown_faces(scene, base):
        cited = faces[f] if isinstance(faces[f], list) else [faces[f]]
        out.append(("face-unshown", f, "face %s: it cites %s, but no photograph saved for this construct (an image file "
                    "in dossier/photos/ with its page in credits.json) is that source and names the %s among the faces it "
                    "shows. Save the photograph with construct fetch and list the face in its credits entry (\"faces\": [...]) only if the "
                    "picture shows it; otherwise mark the face \"inferred\". Never record a photograph, a file or a "
                    "viewpoint that does not exist" % (f, ", ".join(map(str, cited)), f)))
    return out


PHOTO_MAGIC = (b"\xff\xd8\xff", b"\x89PNG", b"GIF8")


def saved_photos(base):
    """The photographs saved for a construct: credits.json entries in dossier/photos/ beside the scene, or one or two
    folders up (a world's member), whose file is an image on disk and which name the page it came from. None without
    a folder: the scene alone cannot say what was saved."""
    if base is None:
        return None
    base, out = Path(base), []
    for d in (base, base.parent, base.parent.parent):
        f = d / "dossier" / "photos" / "credits.json"
        try:
            credits = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []
        except (OSError, ValueError):
            continue
        for c in credits if isinstance(credits, list) else []:
            if not isinstance(c, dict) or not c.get("file") or not c.get("page"):
                continue
            name = str(c["file"])
            path = (f.parent.parent / name) if name.startswith("photos/") else (f.parent / name)
            try:
                head = path.read_bytes()[:12] if path.resolve().is_relative_to(f.parent.parent.resolve()) else b""
            except OSError:
                continue
            if head.startswith(PHOTO_MAGIC) or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
                out.append(c)
    return out


def _photo_shows(credit, sid, face, sources):
    """A saved photograph is the source `sid` and names `face` among the faces it shows."""
    src = next((x for x in sources if x.get("id") == sid), {})
    same = sid in (credit.get("id"), credit.get("source")) or \
        (src.get("ref") and src.get("ref") == credit.get("page")) or \
        (src.get("file") and Path(str(src["file"])).name == Path(str(credit["file"])).name)
    return bool(same) and face in [str(x).lower() for x in credit.get("faces") or []]


def unshown_faces(scene, base):
    """The faces that cite a photograph no saved photograph backs (saved_photos), in FACES order; [] without a folder."""
    from . import tiers
    photos = saved_photos(base)
    a = (scene.get("authoring") or {}).get("approach")
    faces = a.get("faces") if isinstance(a, dict) else None
    if photos is None or not isinstance(faces, dict):
        return []
    sources = scene.get("sources") or []
    out = []
    for f in tiers.FACES:
        v = faces.get(f)
        if v is None or v in (tiers.FACE_INFERRED, [tiers.FACE_INFERRED]):
            continue
        cited = [x for x in (v if isinstance(v, list) else [v]) if x != tiers.FACE_INFERRED]
        if not any(_photo_shows(c, sid, f, sources) for sid in cited for c in photos):
            out.append(f)
    return out


def inferred_faces(scene, base=None):
    """The faces a construct says no photograph shows ("inferred"), and with its folder those whose cited photograph
    was never saved or does not show them, in FACES order."""
    from . import tiers
    a = (scene.get("authoring") or {}).get("approach")
    faces = a.get("faces") if isinstance(a, dict) else None
    said = [f for f in tiers.FACES if isinstance(faces, dict) and faces.get(f) in (tiers.FACE_INFERRED, [tiers.FACE_INFERRED])]
    unshown = unshown_faces(scene, base)
    return [f for f in tiers.FACES if f in said or f in unshown]


# the warnings `check --summary` lists in full for a round to answer: the solid view's, and the photographs' coverage
FACE_CODES = ("face-inferred", "face-unshown", "faces-unlisted")
# a reason in defects.md never answers these: a citation with no saved photograph behind it is fixed by saving the
# photograph or by marking the face "inferred" (whose face-inferred warning a reason may then answer); an entry the
# fetch tool did not write, or a saved file changed since, by fetching it with construct fetch; a verified fact
# without its quote, by fetching the page and quoting it, or by grading the fact inferred; a traced shape without
# the trace that backs it, by tracing the saved photo, or by grading the shape inferred
NO_REASON_CODES = ("face-unshown", "credit-unfetched", "credit-altered") + evidence.QUOTE_CODES + evidence.TRACE_CODES + \
    ("principle-unquoted", "shell-leak", "shell-court")   # a gap in the shell: closed, or declared an opening (shell.py)


# ---------------------------------------------------------------------------- what the solid view shows (finding 48)
# the warnings a quality stop and a world's placement ask a reason for (finding 51): each names the part, what was
# measured (`measured`) and the change that answers it (`fix`)
SOLID_VIEW_CODES = ("see-through-by-name", "curve-bulge", "open-roof", "source-skin", "repeat-anchor",
                    "off-centre-opening", "lopsided-gable", "no-surface")
# no-surface (a part drawn only as lines the solid view, exports and prints leave out): the change that answers it
NO_SURFACE_FIX = {"mark": "a line that belongs on a surface (a seam, a crease, grain, a course, a body line): move it "
                          "onto that surface, or the surface to it where the line is the truer drawing",
                  "object": "a thing of its own (a mast, a wire, a rail, a post, a bench): a solid shape, a tube, a "
                            "lathe or a box"}
OPEN_ROOF_AREA = 5.0        # m2 of a pitched sheet's underside seen sideways from the open air: an open gable
BULGE_RADII = 3.0           # a smoothed tube this many radii off its own points has swept a corner into an arc
BULGE_SPAN = 0.15           # and this share of the span it bows across (an arc through its points stays within 0.1)
SKIN_GAP = (0.3, 3.0)       # metres: a second skin this far outside a modelled surface
SKIN_AREA = 10.0            # m2 of such a second skin before it is named
SKIN_PARALLEL = math.cos(math.radians(30))
SOURCE_WORDS = re.compile(r"(?i)(^|[^a-z])(source|gis|ipr|municipal|lod2?|survey|cadastr\w*)([^a-z]|$)|footprint"
                          r"|^(roof|wall|mass|footprint)-\d+|(^|[^0-9])\d{5,}([^0-9]|$)")   # a GIS record's own number


def _riders(geometry, add, warnings, geo):
    """A part drawn on a moving part but left out of its articulation (the shed's board joint on its door leaf): when
    the articulation opens, it stays where it was and hangs in the opening. Flagged when every point along it lies on
    the articulation's moving surfaces, most of them on no fixed surface (a seam or rim where a lid meets its case is
    an interface, fixed on purpose), and it does not sit on a hinge's own axis (a barrel there does not move)."""
    arts = geometry.get("articulations") or []
    if not arts or not geo:
        return
    moving = {pid for a in arts for pid in a["parts"]}

    def points(pid):   # along each line (not its ends, which may touch a frame), and each face's middle
        out = []
        for prim in geo.get(pid, ((), ()))[1]:
            if len(prim) == 2:
                a, b = prim
                out += [tuple(a[k] + w * (b[k] - a[k]) for k in range(3)) for w in (0.25, 0.5, 0.75)]
            else:
                out.append(tuple(sum(c[k] for c in prim) / 3 for k in range(3)))
        return out[::max(1, len(out) // 60)]

    def grid(tris, cell):
        g = {}
        for i, t in enumerate(tris):
            lo = [int(min(c[k] for c in t) // cell) for k in range(3)]
            hi = [int(max(c[k] for c in t) // cell) for k in range(3)]
            for x in range(lo[0] - 1, hi[0] + 2):
                for y in range(lo[1] - 1, hi[1] + 2):
                    for z in range(lo[2] - 1, hi[2] + 2):
                        g.setdefault((x, y, z), []).append(i)
        return g

    def near(p, tris, g, cell, tol2):
        return any(_tri_dist2(p, *tris[i]) <= tol2 for i in g.get(tuple(int(p[k] // cell) for k in range(3)), ()))

    for a in arts:
        tris = [prim for pid in a["parts"] for prim in geo.get(pid, ((), ()))[1] if len(prim) == 3]
        if not tris:
            continue
        lo = [min(c[k] for t in tris for c in t) for k in range(3)]
        hi = [max(c[k] for t in tris for c in t) for k in range(3)]
        size = max(hi[k] - lo[k] for k in range(3)) or 1e-6
        tol = max(0.002, 0.004 * size)
        cell = max(4 * tol, size / 40)
        g = grid(tris, cell)
        fixed = [prim for pid, (_, prims) in geo.items() if pid not in moving for prim in prims if len(prim) == 3 and
                 all(lo[k] - tol <= max(c[k] for c in prim) and min(c[k] for c in prim) <= hi[k] + tol for k in range(3))]
        fg = grid(fixed, cell)
        axis = a.get("axis") if a.get("type") == "hinge" else None
        for pid in geo:
            if pid in moving:
                continue
            pts = points(pid)
            if not pts or not all(lo[k] - tol <= p[k] <= hi[k] + tol for p in pts for k in range(3)):
                continue
            if not all(near(p, tris, g, cell, tol * tol) for p in pts):
                continue
            if sum(1 for p in pts if fixed and near(p, fixed, fg, cell, tol * tol)) >= len(pts) / 2:
                continue   # an interface: on a fixed surface too
            if axis:
                n = math.sqrt(sum(x * x for x in axis)) or 1.0
                u, o = [x / n for x in axis], a.get("pivot") or [0, 0, 0]
                far = max(math.sqrt(max(0.0, sum((p[k] - o[k]) ** 2 for k in range(3)) -
                                        sum((p[k] - o[k]) * u[k] for k in range(3)) ** 2)) for p in pts)
                if far <= max(0.01, 2 * tol):
                    continue   # on the hinge's own axis: it does not move when the hinge turns
            add(warnings, "rides-unmoved", pid,
                "lies on %s, which articulation %s moves, but is not one of its parts: when it opens, %s stays where it "
                "was (its lines hang in the opening)" % (", ".join(a["parts"][:3]) + (", ..." if len(a["parts"]) > 3 else ""),
                                                         a["id"], pid),
                measured={"articulation": a["id"], "points": len(pts)}, fix='add "%s" to articulation %s\'s parts' % (pid, a["id"]))


def _solid_view(scene, geometry, add, warnings, geo=None):
    """What the solid view shows that the light forgives: a front or a roof drawn see-through because its id says
    window or glass, a smoothed tube bowed off its points, and in a building, a pitched roof sheet open to the side
    (a gable with no end wall) and a surveyed outline standing as a second skin over the modelled one. Warnings, each
    with the part, what was measured and what to do."""
    parts = {p["id"]: p for p in scene["parts"]}
    gparts = {p["id"]: p for p in geometry["parts"]}
    building = scene["subject"].get("category") == "architecture"
    for pid, p in parts.items():
        t = p["shape"]["type"]
        if building and t != "facade" and export_mod.is_glass_name(pid) and pid in gparts:   # a glass, a car's glasshouse: glass
            a, b = _largest_face(gparts[pid])
            # a pane, a windscreen, a crystal is detail or identity; a main or load-bearing part drawn clear is a
            # front, a roof or a wall that only says window (unless the author drew it as glass)
            if p["role"] in ("mass", "structure") and (p.get("look") or {}).get("fill") != "glass":
                add(warnings, "see-through-by-name", pid,
                    "will be drawn see-through in the solid view (and exported as glass) because its id says glass, "
                    "though it is a %s of %.3g x %.3g m: rename it for what it is (a frame, a mullion, a facade), or "
                    "give it its finish in the finish map (a rule naming it wins over its name)." % (p["role"], a, b),
                    measured={"role": p["role"], "span_m": [round(a, 3), round(b, 3)]},
                    fix={"rename": True, "or_map": {"parts": pid, "finish": "paint"}})
        if t == "tube" and p["shape"].get("smooth", True) and len(p["shape"].get("path") or []) >= 3:
            path = [tuple(x) for x in p["shape"]["path"]]
            r = p["shape"]["radius"]
            r = max(r) if isinstance(r, list) else r
            from . import shapes
            off, span = _off_polyline(shapes.corner_smooth(path, p["shape"].get("samples", 8), p["shape"].get("corners", ())),
                                      path, spans=True)
            # an arc through its points sits inside them by a tenth of a span at most (a 45 degree turn); more is a
            # swing past them
            if r > 0 and off > BULGE_RADII * r and off > BULGE_SPAN * span:
                add(warnings, "curve-bulge", pid,
                    "bows %.2f m off its own points where it is smoothed (%.1f times its %.3g m radius): add points "
                    "along the bend where it should curve, list the points where it turns sharply in \"corners\" "
                    "(their indices in the path), or set \"smooth\": false to keep it straight between them."
                    % (off, off / r, r), measured={"bow_m": round(off, 3), "radius_m": r, "span_m": round(span, 3)},
                    fix={"shape": {"smooth": False}, "or": "add points along the bend"})
    if not building:
        return
    _openings(scene, add, warnings)
    geo = geo if geo is not None else _part_geometry(scene)
    rays = _Rays(geo)
    lo, hi = geometry["bounds"]["min"], geometry["bounds"]["max"]
    reach = 1.5 * max(hi[k] - lo[k] for k in range(3)) + 1.0
    for pid, gp in gparts.items():   # ---- open roof: a pitched sheet whose underside the open air sees sideways
        if pid not in parts or parts[pid].get("context") or parts[pid].get("floating"):
            continue
        open_area, total = 0.0, 0.0
        for inst in gp["instances"]:
            sheet = _pitched_sheet(inst)
            if sheet is None:
                continue
            points, each, along = sheet
            total += each * len(points)
            for q in points:
                if not rays.hit(q, along, reach, skip=pid) or not rays.hit(q, tuple(-x for x in along), reach, skip=pid):
                    open_area += each
        if open_area > OPEN_ROOF_AREA:
            add(warnings, "open-roof", pid,
                "is a pitched sheet whose underside is open to the side over about %.0f m2 of its %.0f m2 (a gable with "
                "no end wall: the solid view sees under the roof): close each end with a gable wall (an extruded "
                "triangle under the roof), or make the roof one extruded prism." % (open_area, total),
                measured={"open_m2": round(open_area, 1), "area_m2": round(total, 1)},
                fix={"add": "a gable wall under each open end (extrude, a triangle under the roof)"})
    surveyed = {s["id"] for s in scene.get("sources", []) if s.get("kind") == "dataset"}
    for pid, p in parts.items():   # ---- a second skin: a surveyed outline over the modelled building
        if p.get("context") or p.get("reference") or pid not in geo or not (p.get("source") in surveyed or SOURCE_WORDS.search(pid)
                                                      or SOURCE_WORDS.search(str(p.get("label", "")))):
            continue
        area, near = 0.0, {}
        for q, n, each in _surface_samples(geo[pid][1]):
            out = tuple(q[k] + 0.01 * n[k] for k in range(3))
            if rays.hit(out, n, reach, skip=pid):
                continue   # not the outside: something stands beyond it
            hit = rays.nearest(tuple(q[k] - 0.01 * n[k] for k in range(3)), tuple(-x for x in n), SKIN_GAP[1], skip=pid)
            if hit and hit[0] >= SKIN_GAP[0] and abs(sum(hit[2][k] * n[k] for k in range(3))) >= SKIN_PARALLEL:
                area += each
                near[hit[1]] = near.get(hit[1], 0.0) + each
        if area > SKIN_AREA:
            under = max(near, key=near.get)
            add(warnings, "source-skin", pid,
                "stands as a second skin %.1f to %.1f m outside %r over about %.0f m2 (a surveyed outline over the "
                "modelled wall or roof: the solid view shows both): mark it \"reference\": true (kept as evidence, drawn faint, "
                "left out of the solid view and exports once the model covers it), or trim or move it onto the "
                "modelled surface." % (SKIN_GAP[0], SKIN_GAP[1], under, area),
                measured={"area_m2": round(area, 1), "gap_m": list(SKIN_GAP), "over": under},
                fix={"reference": True})


OPENING_WORDS = re.compile(r"(?i)window|lancet|pane|glass|door|opening|louvre|louver|slot|sash|oculus|niche|arch")
OPENING_HOST_MAX = 12.0     # metres: a host wider than this is a whole front, not the gable or bay an opening is set in
GABLE_WORDS = re.compile(r"(?i)gable|dormer|arch|pediment|lunette|tympan|lancet-head|apse|oriel|bay-head")


def _openings(scene, add, warnings):
    """Openings set off-centre in what holds them (finding 50, Prague's Old Town Hall and Storch house): a repeated
    group whose `at` was meant as its middle (repeat steps from the FIRST copy), openings off both the middle and the
    apex of their gable, dormer or arch (or over its edge), and a gable whose apex is off its own base centre while
    the openings in it keep to the middle. Each host is the narrowest part turned the same way that holds the group's
    middle in its width and height, within 0.8 m in depth."""
    parts = [p for p in scene["parts"] if p["shape"]["type"] not in ("points", "marker", "paths", "curve", "terrain")
             and not p.get("context")]
    local, world_box = {}, {}
    for p in parts:
        try:
            m = scene_mod._local_mesh(p["shape"], scene_mod._hash_part(scene["seed"], p["id"]))
        except Exception:   # noqa: BLE001 (a shape the audit cannot mesh is left to the compiler's own message)
            continue
        pts = list({v for tr in m.tris for v in tr} or {v for ln in m.lines for v in ln[:2]})
        if not pts:
            continue
        pts = pts[::max(1, len(pts) // 600)]
        copies = [[xf(v) for v in pts] for xf, *_ in scene_mod._instances(p)]
        local[p["id"]] = (p, copies)
        allw = [v for c in copies for v in c]
        world_box[p["id"]] = ([min(v[k] for v in allw) for k in range(3)], [max(v[k] for v in allw) for k in range(3)])

    def turned(p):
        return [round(a, 1) for a in (p.get("rotate") or [0, 0, 0])]

    def to_frame(p, pts):   # world points into a part's own turned frame (metres, origin at its `at`)
        r = scene_mod._rot(p.get("rotate", [0, 0, 0]))
        at = p.get("at", [0, 0, 0])
        return [tuple(sum(r[i][k] * (v[i] - at[i]) for i in range(3)) for k in range(3)) for v in pts]
    found = []
    for gid, (g, copies) in local.items():
        rp = g.get("repeat") or {}
        if not OPENING_WORDS.search(gid + " " + str(g.get("label", ""))):
            continue
        if rp and not ("step" in rp and not any((rp["step"].get("rotate") or [0, 0, 0]))):
            continue
        if g.get("mirror"):
            continue
        L = to_frame(g, [v for c in copies for v in c])
        gx0, gx1 = min(v[0] for v in L), max(v[0] for v in L)
        gy0, gy1 = min(v[1] for v in L), max(v[1] for v in L)
        gz0, gz1 = min(v[2] for v in L), max(v[2] for v in L)
        gx, gy = (gx0 + gx1) / 2, (gy0 + gy1) / 2
        wc = [sum(world_box[gid][e][k] for e in (0, 1)) / 2 for k in range(3)]
        best = None
        for hid, (h, hcopies) in local.items():
            if hid == gid or h.get("repeat") or h.get("mirror") or OPENING_WORDS.search(hid) or turned(h) != turned(g):
                continue
            lo, hi = world_box[hid]
            if any(wc[k] < lo[k] - 1.0 or wc[k] > hi[k] + 1.0 for k in range(3)):
                continue
            H = to_frame(g, hcopies[0])
            x0, x1 = min(v[0] for v in H), max(v[0] for v in H)
            y0, y1 = min(v[1] for v in H), max(v[1] for v in H)
            z0, z1 = min(v[2] for v in H), max(v[2] for v in H)
            w = x1 - x0
            if not (x0 <= gx <= x1 and y0 <= gy <= y1) or z1 < gz0 - 0.8 or z0 > gz1 + 0.8:
                continue
            if w <= 0.8 * (gx1 - gx0) or w > OPENING_HOST_MAX or (y1 - y0) < 0.5 * (gy1 - gy0):
                continue
            if best is None or w < best["w"]:
                top = [v[0] for v in H if v[1] > y1 - 0.02]
                base = [v[0] for v in H if v[1] < y0 + 0.02]
                best = {"host": hid, "w": w, "x0": x0, "x1": x1, "apex": (min(top) + max(top)) / 2,
                        "base": (min(base) + max(base)) / 2 if base else (x0 + x1) / 2,
                        "gable": h["shape"]["type"] == "extrude" and max(top) - min(top) < 0.25 * w,   # it rises to a point
                        "pointed": bool(GABLE_WORDS.search(hid + " " + str(h.get("label", ""))))}
        if best is not None:
            step = rp.get("step", {}).get("at", [0, 0, 0]) if rp else [0, 0, 0]
            found.append(dict(best, group=gid, count=rp.get("count", 1) if rp else 1, gx0=gx0, gx1=gx1,
                              step=step, step_len=math.sqrt(sum(a * a for a in step))))
    by = {}
    for r in found:
        by.setdefault(r["host"], []).append(r)
    for hid, rs in sorted(by.items()):
        h = rs[0]
        w, mid = h["w"], (h["x0"] + h["x1"]) / 2
        g0, g1 = min(r["gx0"] for r in rs), max(r["gx1"] for r in rs)
        gc = (g0 + g1) / 2
        off, over = gc - mid, max(0.0, h["x0"] - g0, g1 - h["x1"])
        tol = max(0.12, 0.06 * w)
        anchor = next((r for r in rs if r["count"] > 1 and abs(abs(off) - r["step_len"] * (r["count"] - 1) / 2) < 0.05), None)
        if anchor is not None and (abs(off) > tol or over > 0.15):
            g = local[anchor["group"]][0]
            half = [a * (anchor["count"] - 1) / 2 for a in anchor["step"]]
            moved = [round(g.get("at", [0, 0, 0])[k] - half[k], 4) for k in range(3)]
            add(warnings, "repeat-anchor", anchor["group"],
                "its %d copies sit %.2f m off the middle of %r%s: `at` looks meant as the group's centre, but a repeat "
                "steps from the FIRST copy. Shift `at` back by half the run, (count-1)/2 x step: \"at\": %s (or keep "
                "`at` and add \"anchor\": \"centre\" to the repeat)."
                % (anchor["count"], abs(off), hid, " and overhang its edge by %.2f m" % over if over > 0.02 else "",
                   json.dumps(moved)), measured={"offset_m": round(abs(off), 3), "overhang_m": round(over, 3),
                                                 "host": hid, "copies": anchor["count"]},
                fix={"at": moved, "or_repeat": {"anchor": "centre"}})
            continue
        dev = min(abs(off), abs(gc - h["apex"]))   # centred on the middle, or under the apex, is fine
        if (h["gable"] or h["pointed"]) and (dev > tol or over > 0.15):   # a gable, a dormer, an arch: set from its axis
            add(warnings, "off-centre-opening", hid,
                "holds %s off its middle by %.2f m and off its apex by %.2f m (it is %.2f m wide)%s: set them from the "
                "host's axis (its middle, or the apex for a gable)." % (", ".join(sorted({r["group"] for r in rs})),
                    abs(off), abs(gc - h["apex"]), w, ", overhanging its edge by %.2f m" % over if over > 0.15 else ""),
                measured={"off_middle_m": round(abs(off), 3), "off_apex_m": round(abs(gc - h["apex"]), 3),
                          "overhang_m": round(over, 3), "width_m": round(w, 3),
                          "openings": sorted({r["group"] for r in rs})},
                fix={"move_openings_by_m": round(-off, 3), "along": "the host's own x axis"})
        elif h["gable"] and abs(h["apex"] - h["base"]) > 0.05 * w and abs(off) <= tol:
            add(warnings, "lopsided-gable", hid,
                "is a gable whose apex stands %.2f m off its base's centre (%.0f%% of its %.2f m width) while the "
                "openings in it (%s) keep to the middle: a traced outline off its axis? Make the outline symmetric, or "
                "set the openings under the apex if the building is." % (abs(h["apex"] - h["base"]),
                    100 * abs(h["apex"] - h["base"]) / w, w, ", ".join(sorted({r["group"] for r in rs}))),
                measured={"apex_off_m": round(h["apex"] - h["base"], 3), "width_m": round(w, 3)},
                fix={"move_apex_by_m": round(h["base"] - h["apex"], 3), "along": "the profile's own x axis"})


def read_reasons(path):
    """A builder's reasons a warning stays (defects.md): `- <part id>: <reason>`, or `- <part id> (<code>): <reason>`
    for one of several warnings on a part. {"part" or "part (code)": reason}."""
    out = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return out
    for line in text.splitlines():
        m = re.match(r"^\s*[-*]\s*`?([^`:\s(][^`:(]*?)`?\s*(?:\(\s*`?([a-z-]+)`?\s*\))?\s*:\s*(\S.*)$", line)
        if m:
            key = m.group(1).strip() + (" (%s)" % m.group(2) if m.group(2) else "")
            out[key] = m.group(3).strip()
    return out


def open_solid_view(scene, reasons=None, geometry=None):
    """The solid-view and opening warnings (SOLID_VIEW_CODES) a quality stop or a world's placement asks a reason
    for, less those `reasons` (read_reasons) gives one for, by part id."""
    reasons = reasons or {}
    if scene.get("format") not in scene_mod.FORMATS:
        return []
    rep = audit(scene, geometry if geometry is not None else scene_mod.compile_scene(scene))
    rows = [w for w in rep["warnings"] if w["code"] in SOLID_VIEW_CODES]
    per_part = {}
    for w in rows:
        per_part[w.get("part")] = per_part.get(w.get("part"), 0) + 1
    # a reason clears one warning: `part (code)`, or `part` alone when that part has only the one
    return [w for w in rows if "%s (%s)" % (w.get("part"), w["code"]) not in reasons
            and not (w.get("part") in reasons and per_part[w.get("part")] == 1)]


def gate_text(rows, where):
    """The plain text a refusal gives: each open warning with its part and its fix, and how to give a reason."""
    def fix(w):
        f = w.get("fix")
        return json.dumps(f, separators=(", ", ": "))[:140] if f is not None else "see `construct check`"
    lines = "; ".join("%s (%s), fix: %s" % (w["part"], w["code"], fix(w)) for w in rows[:12]) + (
        "; and %d more (`construct check` lists them)" % (len(rows) - 12) if len(rows) > 12 else "")
    return ("%d solid-view warning%s open without a reason: %s. Fix each, or say why it stays in %s: one line per "
            "warning, `- <part id> (<code>): <reason>` (`- <part id>: <reason>` when the part has only the one)"
            % (len(rows), "" if len(rows) == 1 else "s", lines, where))


def reference_cover(scene, reach=SKIN_GAP[1]):
    """How much of each reference part's surface (survey or GIS geometry kept as evidence) the modelled parts cover:
    the share of its surface with a modelled surface within `reach` metres along its normal, either way."""
    geo = _part_geometry(scene)
    parts = {p["id"]: p for p in scene["parts"]}
    modelled = {pid: g for pid, g in geo.items() if not parts[pid].get("reference") and not parts[pid].get("context")}
    rays = _Rays(modelled)
    out = {}
    for pid, (_, prims) in geo.items():
        if not parts[pid].get("reference"):
            continue
        total = near = 0.0
        for q, n, each in _surface_samples(prims):
            total += each
            for s in (1.0, -1.0):
                d = tuple(s * x for x in n)
                if rays.nearest(tuple(q[k] + 0.01 * d[k] for k in range(3)), d, reach) is not None:
                    near += each
                    break
        out[pid] = near / total if total else 0.0
    return out


def _largest_face(gpart):
    """The two largest spans of a part's largest copy (its oriented box where it has one)."""
    best = (0.0, 0.0)
    for b in gpart["instances"]:
        ob = b.get("obb")
        if ob:
            s = sorted((math.sqrt(sum(x * x for x in ob[3 + 3 * k:6 + 3 * k])) for k in range(3)), reverse=True)
        else:
            s = sorted((b["max"][k] - b["min"][k] for k in range(3)), reverse=True)
        if s[0] * s[1] > best[0] * best[1]:
            best = (s[0], s[1])
    return best


def _off_polyline(pts, path, spans=False):
    """How far the furthest of `pts` lies from the polyline `path` (and, with `spans`, the length of the span it is
    nearest)."""
    def seg(p, a, b):
        ab = [b[k] - a[k] for k in range(3)]
        d = sum(x * x for x in ab)
        t = 0.0 if d < 1e-18 else max(0.0, min(1.0, sum(ab[k] * (p[k] - a[k]) for k in range(3)) / d))
        return math.sqrt(sum((p[k] - a[k] - t * ab[k]) ** 2 for k in range(3)))
    worst, span = 0.0, 0.0
    for p in pts:
        d, i = min((seg(p, path[i], path[i + 1]), i) for i in range(len(path) - 1))
        if d > worst:
            worst, span = d, math.sqrt(sum((path[i + 1][k] - path[i][k]) ** 2 for k in range(3)))
    return (worst, span) if spans else worst


def _pitched_sheet(inst, most=48):
    """A thin, pitched copy (a roof sheet): points just under its underside, the area each stands for, and the
    horizontal direction along it (its ridge's, where a gable would close it); None for anything else."""
    ob = inst.get("obb")
    if not ob:
        return None
    o = ob[0:3]
    edges = [tuple(ob[3 + 3 * k:6 + 3 * k]) for k in range(3)]
    lens = [math.sqrt(sum(x * x for x in e)) for e in edges]
    order = sorted(range(3), key=lambda k: lens[k])
    t, a, b = order
    if lens[t] > 0.6 or lens[t] > 0.08 * lens[a] or lens[a] * lens[b] < OPEN_ROOF_AREA:
        return None
    if lens[t] > 1e-9:
        n = tuple(x / lens[t] for x in edges[t])
    else:   # a plane: its normal across its two spans
        ea, eb = edges[a], edges[b]
        c = (ea[1] * eb[2] - ea[2] * eb[1], ea[2] * eb[0] - ea[0] * eb[2], ea[0] * eb[1] - ea[1] * eb[0])
        lc = math.sqrt(sum(x * x for x in c))
        if lc < 1e-12:
            return None
        n = tuple(x / lc for x in c)
    pitch = math.degrees(math.acos(min(1.0, abs(n[1]))))
    if not 10.0 <= pitch <= 80.0:
        return None
    up = n[1] > 0   # the thin edge points up: the underside is the face at the corner
    base = o if up else tuple(o[k] + edges[t][k] for k in range(3))
    down = tuple(-x for x in n) if up else n
    along = (-n[2], 0.0, n[0])   # horizontal, in the sheet's plane
    la = math.sqrt(along[0] ** 2 + along[2] ** 2)
    along = (along[0] / la, 0.0, along[2] / la)
    na = max(2, int(round(math.sqrt(most * lens[a] / lens[b]))))
    nb = max(2, most // na)
    each = lens[a] * lens[b] / (na * nb)
    pts = []
    for i in range(na):
        for j in range(nb):
            u, v = (i + 0.5) / na, (j + 0.5) / nb
            pts.append(tuple(base[k] + u * edges[a][k] + v * edges[b][k] + 0.05 * down[k] for k in range(3)))
    return pts, each, along


def _surface_samples(prims, most=240):
    """Points on a part's triangles with their outward normals and the area each stands for, at most `most`."""
    tris = [pr for pr in prims if len(pr) == 3]
    out, areas = [], []
    for a, b, c in tris:
        u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        ln = math.sqrt(sum(x * x for x in n))
        if ln > 1e-12:
            areas.append((0.5 * ln, (a, b, c), tuple(x / ln for x in n)))
    total = sum(x[0] for x in areas)
    if not total:
        return out
    step = total / most
    acc = 0.0
    for area, (a, b, c), n in areas:   # a point at each `step` of area, at its triangle's middle
        acc += area
        while acc >= step:
            acc -= step
            out.append((tuple((a[k] + b[k] + c[k]) / 3 for k in range(3)), n, step))
    return out


class _Rays:
    """Rays against every part's triangles (each part's box tested first)."""
    def __init__(self, geo):
        self.parts = []
        for pid, (_, prims) in geo.items():
            tris = [pr for pr in prims if len(pr) == 3]
            if tris:
                pts = [v for tr in tris for v in tr]
                self.parts.append((pid, [min(v[k] for v in pts) for k in range(3)], [max(v[k] for v in pts) for k in range(3)], tris))

    @staticmethod
    def _box(o, d, lo, hi, tmax):
        t0, t1 = 0.0, tmax
        for k in range(3):
            if abs(d[k]) < 1e-12:
                if o[k] < lo[k] or o[k] > hi[k]:
                    return None
                continue
            a, b = (lo[k] - o[k]) / d[k], (hi[k] - o[k]) / d[k]
            if a > b:
                a, b = b, a
            t0, t1 = max(t0, a), min(t1, b)
            if t0 > t1:
                return None
        return t0

    @staticmethod
    def _tri(o, d, a, b, c):
        e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        p = (d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0])
        det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2]
        if abs(det) < 1e-14:
            return None
        s = (o[0] - a[0], o[1] - a[1], o[2] - a[2])
        u = (s[0] * p[0] + s[1] * p[1] + s[2] * p[2]) / det
        if u < 0 or u > 1:
            return None
        q = (s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0])
        v = (d[0] * q[0] + d[1] * q[1] + d[2] * q[2]) / det
        if v < 0 or u + v > 1:
            return None
        t = (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) / det
        return t if t > 1e-6 else None

    def hit(self, o, d, tmax, skip=None):
        for pid, lo, hi, tris in self.parts:
            if pid == skip or self._box(o, d, lo, hi, tmax) is None:
                continue
            for a, b, c in tris:
                t = self._tri(o, d, a, b, c)
                if t is not None and t <= tmax:
                    return True
        return False

    def nearest(self, o, d, tmax, skip=None):
        """(distance, part, unit normal) of the first triangle the ray meets within tmax, or None."""
        best = None
        for pid, lo, hi, tris in self.parts:
            if pid == skip:
                continue
            t0 = self._box(o, d, lo, hi, tmax if best is None else best[0])
            if t0 is None:
                continue
            for a, b, c in tris:
                t = self._tri(o, d, a, b, c)
                if t is not None and t <= tmax and (best is None or t < best[0]):
                    u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
                    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
                    ln = math.sqrt(sum(x * x for x in n)) or 1.0
                    best = (t, pid, tuple(x / ln for x in n))
        return best


class _Geo(dict):
    """_part_geometry's answer, which keeps each part's sample box once worked out: _nearest asks them of every part,
    for every part it names."""
    boxes = None


def _sample_boxes(geo, box):
    boxes = getattr(geo, "boxes", None)
    if boxes is None:
        boxes = {q: box(s) for q, (s, _) in geo.items() if s}
        if isinstance(geo, _Geo):
            geo.boxes = boxes
    return boxes


def _nearest(pid, geo, among=None, most=400):
    mine = geo[pid][0][::max(1, len(geo[pid][0]) // most)]
    if not mine:
        return None, math.inf

    def box(pts):
        return [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]
    lo, hi = box(mine)
    boxes = _sample_boxes(geo, box)
    order = []   # the others by how near their boxes are: no part can be nearer than its box
    for qid, (samples, _) in geo.items():
        if qid == pid or not samples or (among is not None and qid not in among):
            continue
        qlo, qhi = boxes[qid]
        gap = sum(max(0.0, qlo[k] - hi[k], lo[k] - qhi[k]) ** 2 for k in range(3))
        order.append((gap, qid, samples))
    best, best_d = None, math.inf
    for gap, qid, samples in sorted(order, key=lambda o: o[0]):
        if gap >= best_d:
            break
        theirs = samples[::max(1, len(samples) // most)]
        d = min((_dot(_sub(a, b), _sub(a, b)) for a in mine for b in theirs), default=math.inf)
        if d < best_d:
            best, best_d = qid, d
    if best is not None:   # the distance said, measured to the other's faces rather than between sample points
        for pts, prims in ((mine, geo[best][1]), (geo[best][0][::max(1, len(geo[best][0]) // most)], geo[pid][1])):
            for sp in pts:
                for pr in prims:
                    best_d = min(best_d, _seg_dist2(sp, *pr) if len(pr) == 2 else _tri_dist2(sp, *pr))
    return best, math.sqrt(best_d)


REMARK = (" It is a line the recording drew, in a NetLogo construct locked before the data_line mark (1.3): "
          "`construct netlogo-remark` marks the recording's lines as drawn data, under the same lock.")
DATA_LINE_UNHELD = (" Its data_line mark does not excuse it: the mark holds only on a line a generator drew from a "
                    "recording (construct netlogo), under an intact data lock.")


def unmarked_data(scene):
    """A NetLogo construct locked before the data_line mark (1.3): the recording's lines left unmarked."""
    if not any(f.get("key") == "data_lock" for f in scene.get("facts", [])):
        return set()
    from . import netlogo
    return netlogo.unmarked_lines(scene)


def drawn_data(scene):
    """The parts a generator drew from recorded data and marked so (`data_line`, under an intact data lock): they are
    the data's drawing, not objects, and `no-surface` does not ask them for a surface. A mark anywhere else holds
    nothing."""
    if not any(p.get("data_line") for p in scene.get("parts", [])):
        return set()
    from . import netlogo
    return netlogo.drawn_data(scene)


def _nearest_surface(point, geo, among, boxes):
    """The surface part nearest a point and its distance to that part's faces: parts asked nearest box first, and
    none whose box is further than the best found so far. `boxes` caches each part's box between calls."""
    order = []
    for qid in among:
        if qid not in boxes:
            vs = [v for pr in geo[qid][1] if len(pr) == 3 for v in pr]
            boxes[qid] = ([min(v[k] for v in vs) for k in range(3)], [max(v[k] for v in vs) for k in range(3)])
        lo, hi = boxes[qid]
        order.append((sum(max(0.0, lo[k] - point[k], point[k] - hi[k]) ** 2 for k in range(3)), qid))
    best, best_d = None, math.inf
    for gap2, qid in sorted(order):
        if gap2 >= best_d:
            break
        for pr in geo[qid][1]:
            if len(pr) == 3:
                d = _tri_dist2(point, *pr)
                if d < best_d:
                    best, best_d = qid, d
    return best, math.sqrt(best_d)


def _freeform_points(shape):
    """How many authored points shape a free-form part (0 for primitives)."""
    for k in ("profile", "path", "points"):
        if isinstance(shape.get(k), list):
            return len(shape[k])
    if shape.get("type") == "terrain":
        return sum(len(r) for r in shape.get("heights", []))  # relief is a shape: verified only from data
    if shape.get("type") == "mesh":
        return len(shape.get("vertices", []))  # given point by point: verified only from what gives the points
    if shape.get("type") == "loft":
        return len(shape.get("sections", [])) * 4  # a loft's sections are a traced or designed shape
    if shape.get("type") == "globe":
        return sum(len(q) for q in shape.get("paths", []))  # coastlines too
    return 0


def _thickness(p):
    return scene_mod.cross_section(p)


# ---------------------------------------------------------------------------- numbers in the words
#
# How to read it and the annotations are written once and drift when the scene changes (a reading that still gave an
# 11.8 deg lean after the fact became 15.2). A number with a unit there is checked against a fact only when it clearly
# names it: every telling word of the fact's key stands in the same clause, and no fact at all has that value.

UNITS = {"mm": ("length", 0.001), "cm": ("length", 0.01), "m": ("length", 1.0), "km": ("length", 1000.0),
         "metres": ("length", 1.0), "meters": ("length", 1.0), "°": ("angle", 1.0), "deg": ("angle", 1.0),
         "degree": ("angle", 1.0), "degrees": ("angle", 1.0), "g": ("mass", 0.001), "kg": ("mass", 1.0)}
# words too common in fact keys to tell one from another: a key made only of them must stand right by its number
PLAIN = {"length", "width", "height", "depth", "size", "diameter", "radius", "thickness", "overall", "total", "count",
         "the", "of", "a"}
_NUMBER = re.compile(r"(?<![\w.\-–/])(\d+(?:\.\d+)?)\s?(mm|cm|km|metres|meters|m|°|deg|degrees|degree|kg|g)(?![\w²³/])")


def _words(text):
    return [w[:-2] if w.endswith("'s") else w[:-1] if w.endswith("s") and len(w) > 3 else w
            for w in re.findall(r"[a-z]+(?:'s)?", text.lower())]


def stale_numbers(scene):
    """[(where, text, fact, what it says)]: numbers with a unit in the reading and the annotations that contradict
    the one fact they clearly name."""
    facts = [f for f in scene.get("facts", []) if isinstance(f.get("value"), (int, float))
             and not isinstance(f.get("value"), bool) and UNITS.get(str(f.get("unit", "")).strip())]
    if not facts:
        return []
    texts = [("How to read it (line %d)" % (i + 1), t) for i, t in enumerate((scene.get("reading") or {}).get("how", []))
             if isinstance(t, str)]
    texts += [("The annotation %r" % a.get("id"), a.get("text")) for a in scene.get("annotations", [])
              if isinstance(a, dict) and isinstance(a.get("text"), str)]
    known = {}   # every fact's value, by kind, in base units
    for f in facts:
        kind, k = UNITS[f["unit"].strip()]
        known.setdefault(kind, []).append(f["value"] * k)
    out = []
    for where, text in texts:
        head = re.split(r"[,:·(]", text)[0]   # an annotation's subject: "Tiburio, 68 m"
        for clause in re.split(r"[,;:()]|\.\s|\band\b", text):
            for m in _NUMBER.finditer(clause):
                if re.search(r"(-|–|\bto\s)$", clause[:m.start()].rstrip()) or re.match(r"\s?(-|–|to\b)", clause[m.end():]):
                    continue   # a range
                kind, k = UNITS[m.group(2)]
                said = float(m.group(1)) * k
                decimals = len(m.group(1).split(".")[1]) if "." in m.group(1) else 0
                loose = re.search(r"(about|around|roughly|nearly|almost|over|under|some|~|c\.?)\s*$",
                                  clause[:m.start()].lower())
                tol = lambda v: max(abs(v) * (0.15 if loose else 0.01), 0.5 * 10 ** -decimals * k)
                if any(abs(v - said) <= tol(v) for v in known[kind]) if kind in known else True:
                    continue   # some fact has that value (or no fact is of its kind)
                near = set(_words(clause)) | (set(_words(head)) if where.startswith("The annotation") else set())
                beside = set(_words(clause[max(0, m.start() - 24):m.end() + 24]))
                named, touched = [], 0   # the facts it names outright, and how many it might mean at all
                for f in facts:
                    if UNITS[f["unit"].strip()][0] != kind:
                        continue
                    key = set(_words(re.sub(r"[_.\-]", " ", f["key"])))
                    telling = key - PLAIN
                    touched += bool(telling & near) if telling else bool(key and key <= beside)
                    if (telling and telling <= near) or (not telling and key and key <= beside):
                        named.append(f)
                if len(named) == 1 and touched == 1:
                    out.append((where, text, named[0], m.group(0)))
    return out


# ---------------------------------------------------------------------------- what a part rests on

BASE_SHARE = 0.5   # a base held over less than this share of its points, and not at both ends, rests on nothing for most of it


def _surface_below(tris_index, cell, x, z, y, tol):
    """The highest triangle surface at (x, z) no higher than y + tol, from a grid of triangles; None if none."""
    best = None
    for (a, b, c) in tris_index.get((math.floor(x / cell), math.floor(z / cell)), ()):
        d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
        if abs(d) < 1e-12:
            continue
        l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
        l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
        l3 = 1 - l1 - l2
        if min(l1, l2, l3) < -1e-6:
            continue
        sy = l1 * a[1] + l2 * b[1] + l3 * c[1]
        if sy <= y + tol and (best is None or sy > best):
            best = sy
    return best


def _lowest_at(tris, x, z):
    """The lowest of these triangles' surfaces at (x, z), or None."""
    best = None
    for (a, b, c) in tris:
        d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
        if abs(d) < 1e-12:
            continue
        l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
        l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
        l3 = 1 - l1 - l2
        if min(l1, l2, l3) < -1e-6:
            continue
        sy = l1 * a[1] + l2 * b[1] + l3 * c[1]
        if best is None or sy < best:
            best = sy
    return best


def unsupported_bases(scene, geometry, ground, radius):
    """Mass parts of a building whose base is mostly in the air, measured on the real surfaces: from each point of
    the part's base, the gap down to the highest surface of another part (or the ground). (part id, the held share,
    the part below). A base held over half its points, or at both ends of its long side (a lintel on two columns,
    an arch on its abutments), passes; so does a part declared floating."""
    if (scene.get("subject") or {}).get("category") != "architecture":
        return []
    tol = max(0.02, 0.01 * radius)
    geo = _part_geometry(scene)
    by_id = {p["id"]: p for p in scene["parts"]}
    tris = [(pid, prim) for pid, (_, prims) in geo.items() for prim in prims if len(prim) == 3
            and not by_id[pid].get("floating")]
    cell = max(radius / 16.0, 1e-3)
    out = []
    for pid, (_, prims) in geo.items():
        part = by_id[pid]
        if part.get("role") != "mass" or part.get("floating"):
            continue
        own = [prim for prim in prims if len(prim) == 3]
        if not own:
            continue
        y_lo = min(v[1] for prim in own for v in prim)
        if y_lo <= ground + tol:
            continue
        y_hi = max(v[1] for prim in own for v in prim)
        band = y_lo + max(tol, 0.02 * (y_hi - y_lo))
        base = {(round(v[0], 4), round(v[1], 4), round(v[2], 4)) for prim in own for v in prim if v[1] <= band}
        if not base:
            continue
        floor = [prim for prim in own if all(v[1] <= band for v in prim)]   # the part's own base faces: sampled inside
        bx0 = min(v[0] for v in base); bx1 = max(v[0] for v in base)
        bz0 = min(v[2] for v in base); bz1 = max(v[2] for v in base)
        for i in range(7):
            for j in range(7):
                x, z = bx0 + (bx1 - bx0) * (i + 0.5) / 7, bz0 + (bz1 - bz0) * (j + 0.5) / 7
                yy = _surface_below({(0, 0): floor}, 1e18, x, z, 1e18, 0.0)
                if yy is not None:
                    base.add((round(x, 4), round(yy, 4), round(z, 4)))
        base = sorted(base)
        index = {}
        x0 = min(v[0] for v in base); x1 = max(v[0] for v in base)
        z0 = min(v[2] for v in base); z1 = max(v[2] for v in base)
        pad = tol + max(0.5, 0.12 * max(x1 - x0, z1 - z0))
        for other, (a, b, c) in tris:
            if other == pid:
                continue
            lo = (min(a[0], b[0], c[0]), min(a[2], b[2], c[2]))
            hi = (max(a[0], b[0], c[0]), max(a[2], b[2], c[2]))
            if hi[0] < x0 - pad or lo[0] > x1 + pad or hi[1] < z0 - pad or lo[1] > z1 + pad:
                continue
            for gx in range(math.floor(lo[0] / cell), math.floor(hi[0] / cell) + 1):
                for gz in range(math.floor(lo[1] / cell), math.floor(hi[1] / cell) + 1):
                    index.setdefault((gx, gz), []).append((a, b, c))
        long_x = (x1 - x0) >= (z1 - z0)
        span = (x1 - x0) if long_x else (z1 - z0)
        reach = max(0.5, 0.12 * max(x1 - x0, z1 - z0))   # eaves, rims and cornices overhang what holds them
        held, ends = 0, [False, False]

        step = max(reach / 24.0, cell / 2.0, 0.05)   # fine enough not to step over a wall or an entablature
        offsets = [(0.0, 0.0)] + [(sx * k * step, sz * k * step) for k in range(1, int(reach / step) + 1)
                                  for sx, sz in ((1, 0), (-1, 0), (0, 1), (0, -1))]

        def held_at(x, y, z):
            for dx, dz in offsets:
                s = _surface_below(index, cell, x + dx, z + dz, y, tol)
                if s is not None and y - s <= tol:
                    return True
            return y - ground <= tol
        for (x, y, z) in base:
            if held_at(x, y, z):
                held += 1
                u = ((x - x0) if long_x else (z - z0)) / span if span > 1e-9 else 0.5
                ends[0] = ends[0] or u < 0.34
                ends[1] = ends[1] or u > 0.66
        share = held / float(len(base))
        if share >= BASE_SHARE or all(ends):
            continue
        # a roof's eaves hang below and beyond what holds it: it rests on its underside, where the walls meet it.
        # Sampled from below on a grid; held at both ends of its long side, it stands
        u_ends = [False, False]
        for i in range(9):
            for j in range(9):
                x, z = x0 + (x1 - x0) * (i + 0.5) / 9, z0 + (z1 - z0) * (j + 0.5) / 9
                under = _lowest_at(own, x, z)
                if under is not None and held_at(x, under, z):
                    u = ((x - x0) if long_x else (z - z0)) / span if span > 1e-9 else 0.5
                    u_ends[0] = u_ends[0] or u < 0.34
                    u_ends[1] = u_ends[1] or u > 0.66
        if all(u_ends):
            continue
        below = sorted(((max(b["max"][1] for b in q["instances"] if b["max"][1] <= y_lo + tol and b["min"][0] < x1 and
                              b["max"][0] > x0 and b["min"][2] < z1 and b["max"][2] > z0), q["id"])
                        for q in geometry["parts"] if q["id"] != pid and any(
            b["max"][1] <= y_lo + tol and b["min"][0] < x1 and b["max"][0] > x0 and b["min"][2] < z1 and b["max"][2] > z0
            for b in q["instances"])), reverse=True)   # the nearest part under it, not the first in the list
        out.append((pid, round(share, 2), below[0][1] if below else None))
    return out


def support_message(pid, share, near):
    return ("%s rests on nothing for most of its base (%d%% of it is held): %s, or declare \"floating\": true if it "
            "truly hovers" % (pid, round(100 * share), ("lower it onto %s, or extend %s under it" % (near, near)) if near
                                                       else "lower it onto what holds it, or give it a support under its base"))
