"""Command-line workflow for Construct scenes (format construct-scene, version 2).

  new <category> [--title T] [--output scene.json]     a valid starter scene to edit
  check <scene.json>                                    validate, compile and audit
  build <scene.json> --out DIR [--asset-root DIR]       geometry.json, construct.html, audit.txt
                     [--v1]                             … plus geometry.v1.json for v1 consumers
  review <scene.json> --out DIR [--asset-root DIR]      build, then capture the review set
  video <scene.json> --out FILE.mp4|.gif [--seconds S] [--fps N] [--start S] [--view V]
  export <scene.json> --out FILE.glb|.obj [--wire edges|tubes|none] [--pose closed|open]
                      [--materials map.json] [--frame y-up|z-up] [--merge] [--colliders] [--pieces [glued]]
                                                        a 3D model (docs/EXPORT.md, docs/GODOT.md)
  print <scene.json> --out FILE.stl|.3mf [--size MM | --scale N] [--detail MM] [--wall MM] [--join MM]
                     [--lines engrave|raised] [--bed WxDxH]   one watertight body to 3D print (docs/PRINTING.md)
  freecad <scene.json> --out FILE.FCStd|.step [--step FILE.step] [--freecad PATH]
                                                        named solids and joints in FreeCAD, and STEP (docs/FREECAD.md)

Exit status: 0 success, 1 the scene or audit has errors, 2 capture unavailable.
"""

import html
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import audit as audit_mod
from . import diagnose as diagnose_mod
from . import params as params_mod
from . import product as product_mod
from . import hologram, procenv, render, rounds, scene as scene_mod

STARTER = {
    "object": ("A starter object", "object", [
        {"id": "body", "label": "Body", "role": "mass", "shape": {"type": "cylinder", "radius": 0.08, "height": 0.22},
         "certainty": "inferred", "stage": 0, "basis": ["height"]},
        {"id": "handle", "label": "Handle", "role": "identity",
         "shape": {"type": "tube", "path": [[0.08, 0.17, 0], [0.13, 0.15, 0], [0.13, 0.07, 0], [0.08, 0.05, 0]], "radius": 0.012},
         "certainty": "inferred", "stage": 1},
    ]),
    "architecture": ("A starter building", "architecture", [
        {"id": "hall", "label": "Hall", "role": "mass", "shape": {"type": "extrude", "profile": [[-6, -0.0], [6, 0], [6, 9], [0, 13], [-6, 9]], "height": 20, "axis": "z"},
         "at": [0, 0, -10], "certainty": "inferred", "stage": 0, "basis": ["height"]},
        {"id": "tower", "label": "Tower", "role": "identity", "shape": {"type": "box", "size": [4, 22, 4], "anchor": "base"},
         "at": [8, 0, 6], "certainty": "inferred", "stage": 1},
    ]),
    "machine": ("A starter machine", "machine", [
        {"id": "housing", "role": "mass", "shape": {"type": "box", "size": [1.2, 0.6, 0.8], "anchor": "base"}, "certainty": "inferred", "stage": 0, "basis": ["height"]},
        {"id": "rotor", "role": "identity", "shape": {"type": "torus", "major": 0.25, "minor": 0.04}, "at": [0, 0.85, 0], "rotate": [90, 0, 0],
         "certainty": "inferred", "stage": 1, "motion": {"type": "spin", "axis": [0, 0, 1], "rpm": 20}},
        {"id": "mast", "role": "structure", "shape": {"type": "cylinder", "radius": 0.03, "height": 0.25}, "at": [0, 0.6, 0], "certainty": "inferred", "stage": 1},
    ]),
    "organism": ("A starter creature", "organism", [
        {"id": "body", "role": "mass", "shape": {"type": "sphere", "radii": [0.3, 0.2, 0.5], "anchor": "base"}, "at": [0, 0.25, 0], "certainty": "inferred", "stage": 1, "basis": ["height"]},
        {"id": "leg", "role": "structure", "shape": {"type": "tube", "path": [[0.18, 0.35, 0.25], [0.3, 0.2, 0.3], [0.32, 0.0, 0.32]], "radius": [0.04, 0.03, 0.02]},
         "certainty": "inferred", "stage": 0, "mirror": "x", "repeat": {"count": 2, "step": {"at": [0, 0, -0.5]}}},
        {"id": "eye", "role": "identity", "shape": {"type": "sphere", "radius": 0.04}, "at": [0.12, 0.57, 0.38], "certainty": "inferred", "stage": 2, "mirror": "x"},
    ]),
    "cd": ("A generic CD in a jewel case", "cd", [
        {"id": "case", "role": "mass", "shape": {"type": "box", "size": [0.142, 0.125, 0.0104]}, "at": [0, 0.0625, 0], "certainty": "inferred", "stage": 0, "basis": ["height"]},
        {"id": "front", "role": "artwork", "shape": {"type": "plane", "size": [0.12, 0.12]}, "at": [0.008, 0.0625, 0.0053], "certainty": "decorative", "stage": 1,
         "artwork": {"slot": "cover-front"},
         "note": "an empty artwork slot until real, permitted cover bytes are supplied"},
    ]),
    "book": ("A generic hardcover book", "book", [
        {"id": "block", "role": "structure", "shape": {"type": "box", "size": [0.150, 0.228, 0.030], "ribs": 6}, "at": [0.002, 0.114, 0], "certainty": "inferred", "stage": 0, "basis": ["height"]},
        {"id": "cover", "role": "mass", "shape": {"type": "box", "size": [0.156, 0.234, 0.036]}, "at": [0, 0.117, 0], "certainty": "inferred", "stage": 1},
    ]),
}


def starter(category, title=None):
    if category not in STARTER:
        raise scene_mod.SceneError("no starter for %r; choose one of %s" % (category, ", ".join(sorted(STARTER))))
    default_title, cat, parts = STARTER[category]
    height = {"object": 0.22, "architecture": 13.0, "machine": 1.1, "organism": 0.7, "cd": 0.125, "book": 0.234}[category]
    return {
        "format": scene_mod.FORMAT, "version": scene_mod.VERSION,
        "id": "starter-%s" % category, "title": title or default_title,
        "subject": {"category": cat, "summary": "Replace with what the user asked for.", "accuracy": "generic", "synthetic": False},
        "units": "m", "seed": 7,
        "sources": [{"id": "request", "kind": "user_request", "title": "The user's request", "rights": "user_private"}],
        "facts": [{"key": "height", "value": height, "unit": "m", "certainty": "inferred", "source": "request",
                   "note": "typical size; replace with a measurement or a cited figure when one exists"}],
        "parts": json.loads(json.dumps(parts)),
        "presentation": {"framing": {"yaw": 35, "pitch": 18}, "atmosphere": {"haze": 0.7, "grid": True, "projector": category != "architecture"}},
        "animation": {"assembly": {"style": "ceremony", "seconds": 6.0, "interference": True},
                      "idle": {"life": "alive", "events": ["scan", "sweep", "shimmer"], "cadence": [5, 11], "strength": 0.6},
                      "camera": {"drift": 6, "breathe": 0.03}},
    }


def _write(path, text, force):
    path = Path(path)
    if path.exists() and not force:
        raise scene_mod.SceneError("%s exists; use --force to overwrite" % path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".hologram-", dir=str(path.parent))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _is_world_file(path):
    try:
        with open(path, "rb") as f:
            head = f.read(4096).decode("utf-8", "replace")
    except OSError:
        return False
    import re
    return re.search(r'"format"\s*:\s*"construct-world"', head) is not None


def _artwork_lines(s):
    """An export's artwork, and what was left out of it, for the command line."""
    if s.get("artwork"):
        n = s.get("images", len([f for f in s.get("files", []) if not f.endswith((".obj", ".mtl"))]))
        sys.stdout.write("  artwork: %d face%s, %d image%s\n" % (s["artwork"], "" if s["artwork"] == 1 else "s",
                                                               n, "" if n == 1 else "s"))
    for note in s.get("notes", []):
        sys.stdout.write("  note: %s\n" % note)


def _json_input(path, kind):
    """Name malformed/unreadable auxiliary input rather than exposing a decoder traceback."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise scene_mod.SceneError("%s %s: %s" % (kind, path, exc)) from exc


def load(path):
    """A scene, or the scene a parameter document builds."""
    try:
        doc = hologram.read_sheet(path)
    except hologram.SheetError as exc:
        with open(path, "rb"):   # a file that is not there or cannot be opened raises its own error, naming it
            pass
        if str(exc).endswith("RecursionError"):
            raise scene_mod.SceneError("%s is nested too deeply to read (thousands of brackets inside each other)" % path)
        raise scene_mod.SceneError(str(exc).replace("sheet", "file"))
    if params_mod.is_params(doc):
        doc = params_mod.expand(doc)
    try:
        return rounds.with_history(doc, path)
    except rounds.RoundsError as exc:
        raise scene_mod.SceneError(str(exc)) from exc


def build(scene_path, out_dir, asset_root=None, v1=False, force=True, frame="y-up", palette=None, identity=None,
          film=False, resolver=None, blind=False, world_detail=None, pieces=False):
    if _is_world_file(scene_path):   # a world: constructs placed together, each kept whole (world.py)
        from . import world as world_mod
        try:
            return world_mod.build(scene_path, out_dir, resolver=resolver, force=force, blind=blind, detail=world_detail,
                                   pieces=pieces)
        except world_mod.WorldError as exc:
            raise scene_mod.SceneError(str(exc))
    if pieces:
        raise scene_mod.SceneError("--pieces writes a world in pieces; a construct's page is one file")
    scene = load(scene_path)
    if blind:
        from .critic import blind_scene
        scene = blind_scene(scene)
    elif scene_path != "-" and isinstance(scene.get("authoring"), dict):   # a masterpiece never reads as finished early
        from . import rounds
        if not rounds.gate(scene_path)["finished"]:
            scene["authoring"]["outcome"] = "unfinished"
    geometry = scene_mod.compile_scene(scene)
    if palette or identity:  # the person's choice, never the model's
        geometry["presentation"]["style_hint"].update(
            {k: v for k, v in (("palette", palette), ("identity", identity)) if v}, note="chosen by the person (host option)")
    from . import export as export_mod
    finish_map = export_mod.map_beside(scene_path)
    report = audit_mod.audit(scene, geometry, base=Path(scene_path).resolve().parent, materials=finish_map)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    root = asset_root or str(Path(scene_path).resolve().parent)
    # the solid view (S) in the colours an export gives: the finish map beside the scene (export.map_beside)
    page, glass, map_notes, mapped = export_mod.page_colours(geometry, finish_map)
    html, notes = render.build_html(page, root, film=film, solid=render.solid_payload(scene, page, glass=glass, mapped=mapped))
    notes = map_notes + notes
    _write(out / "geometry.json", json.dumps(geometry, separators=(",", ":")) + "\n", force)
    _write(out / "construct.html", html, force)
    _write(out / "audit.json", json.dumps(report, indent=2) + "\n", force)
    text = audit_mod.format_report(report) + ("\n" + "\n".join("  note: " + n for n in notes) if notes else "")
    if scene["subject"].get("category") == "architecture":   # a building's solids, checked on every build (finding 48)
        from . import diagnose as diagnose_mod, fit as fit_mod
        try:
            fitted = fit_mod.check(scene)
        except Exception as exc:   # the fit is a reading, never a reason the page is not written
            fitted, text = None, text + "\n  note: the fit was not checked (%s)" % exc
        if fitted is not None:
            for issue in fitted["issues"]:
                issue["hint"] = diagnose_mod.FIT_HINTS.get(issue["code"])
            report["fit"] = fitted
            _write(out / "audit.json", json.dumps(report, indent=2) + "\n", force)
            text += "\n" + fit_mod.report(fitted)
    _write(out / "audit.txt", text + "\n", force)
    if v1:
        _write(out / "geometry.v1.json", json.dumps(scene_mod.to_v1(geometry), separators=(",", ":")) + "\n", force)
    if frame == "z-up":
        _write(out / "geometry.z-up.json", json.dumps(scene_mod.reframe(geometry, "z-up"), separators=(",", ":")) + "\n", force)
    return geometry, report, text


def _critique(args, critic_mod):
    """Build the packet; record an answer; or run the critic as a second model call and record it."""
    scene_path = Path(args.scene)
    out = Path(args.out) if args.out else scene_path.resolve().parent / "critique"
    doc, diags = diagnose_mod.parse_text(scene_path.read_text(encoding="utf-8"))
    if doc is None:
        sys.stderr.write("critique: %s\n" % "; ".join(d["message"] for d in diags))
        return 1
    try:
        if args.record:
            answer, _ = diagnose_mod.parse_text(Path(args.record).read_text(encoding="utf-8"))
            model = None
        else:
            pk = critic_mod.packet(str(scene_path), str(out), args.reference, args.request)
            if not args.base_url:
                sys.stdout.write("wrote the packet: %s\nGive packet.md and its images to a fresh critic (a subagent, a "
                                 "delegated task or another model) and save its answer as critique.json, then:\n"
                                 "  construct critique %s --record critique.json\n" % (out / "packet.md", args.scene))
                return 0
            key = os.environ.get(args.key_env) if args.key_env else None
            from . import runner
            answer, _ = critic_mod.run(pk, str(out), args.base_url, args.model, key,
                                       log=lambda m: sys.stdout.write(m + "\n"))
            (out / "critique.json").write_text(json.dumps(answer, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            model = args.model
        if not isinstance(answer, dict):
            raise critic_mod.CriticError("the answer is not a JSON object")
        new, verdict = critic_mod.record(doc, answer, model)
    except (critic_mod.CriticError, OSError) as exc:
        sys.stderr.write("critique: %s\n" % exc)
        return 1
    scene_path.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    out.mkdir(parents=True, exist_ok=True)
    (out / "defects.md").write_text(critic_mod.defects_text(answer, top=10) + "\n", encoding="utf-8")
    sys.stdout.write("verdict: %s (scores %s)\nrecorded in %s; ranked defects in %s\n" % (
        verdict, ", ".join("%s %d" % kv for kv in answer["scores"].items()), scene_path, out / "defects.md"))
    return 0


def _rounds(args):
    from . import brief, rounds
    folder, a = Path(args.dir), list(args.args)
    try:
        request = args.request
        if getattr(args, "request_file", None):   # a request too long for one argument
            if request is not None:
                raise rounds.RoundsError("give --request or --request-file, not both")
            rf = Path(args.request_file)
            if not rf.is_file() or rf.stat().st_size > 64000:
                raise rounds.RoundsError("--request-file %s: expected a text file of at most 64 KB" % rf)
            request = rf.read_text(encoding="utf-8").strip()
            if not request:
                raise rounds.RoundsError("--request-file %s is empty (an empty --request \"\" drops the kept request)" % rf)
        if args.action == "start":
            if len(a) != 1:
                raise rounds.RoundsError("usage: construct rounds start scene.json [--tier masterpiece] [--dir run]")
            st = rounds.start(a[0], args.tier, folder if args.dir != "." else Path(a[0]).resolve().parent,
                              max_rounds=getattr(args, "max_rounds", None), references=args.reference, request=request,
                              builder_model=args.builder_model, confirm_family=args.confirm_family)
            sys.stdout.write("started: round 1, %s mode, %s; the medium's limits are seeded as known limits (L1-L3)\n" % (
                st["tier"], "stops after 2 rounds without a win, at %d rounds or %d minutes of %s" % (
                    st["max_rounds"], st["limit_seconds"] // 60, "working time, the critic's included"
                    if st["tier"] == "timeboxed" else "active time") if st.get("limit_seconds") else
                "stops only after 2 rounds without a win (or every criterion 3): no round cap, no time ceiling, so "
                "report every round and let the user stop it"))
            note = rounds.holdout_note(a[0], folder if args.dir != "." else None)
            if note:
                sys.stdout.write("WARNING: " + note + "\n")
            sys.stdout.write("brief: %s (a fresh builder session starts each round from it)\n" % brief.write(
                folder if args.dir != "." else Path(a[0]).resolve().parent))
        elif args.action == "change":
            if len(a) != 2:
                raise rounds.RoundsError("usage: construct rounds change D3 \"what changed\"")
            st = rounds.change(folder, a[0], a[1])
            sys.stdout.write("round %d: %d change(s) on %s\n" % (st["round"], len(st["changes"]), ", ".join(
                sorted({c["ledger"] for c in st["changes"]}))))
        elif args.action == "packet":
            scene = rounds.scene_of(folder)
            pk, key = rounds.packet(folder, scene, args.reference, request, args.out, compact=args.compact)
            sys.stdout.write("round packet: %s (part 1 this version%s, part 3 the ledger)\nGive it to ONE fresh critic "
                             "started in that folder, or `construct rounds run --base-url ...`; then:\n"
                             "  construct rounds record answer.json\n" % (pk, "" if key is None else ", part 2 the pair"))
        elif args.action in ("record", "run"):
            if args.action == "record":
                if len(a) != 1:
                    raise rounds.RoundsError("usage: construct rounds record answer.json")
                answer, _ = diagnose_mod.parse_text(Path(a[0]).read_text(encoding="utf-8"))
                if not isinstance(answer, dict):
                    raise rounds.RoundsError("the answer is not a JSON object")
                if getattr(args, "dry_run", False):
                    sys.stdout.write(rounds.check(folder, answer) + "\n")
                    return 0
                model = None
            else:
                base = args.base_url or os.environ.get("CONSTRUCT_CRITIC_BASE_URL")
                if not base:
                    raise rounds.RoundsError("run needs --base-url (or CONSTRUCT_CRITIC_BASE_URL)")
                model = args.model or os.environ.get("CONSTRUCT_CRITIC_MODEL")
                key_env = args.key_env or os.environ.get("CONSTRUCT_CRITIC_KEY_ENV")
                st = rounds.state(folder)
                if not st.get("packet") or st.get("step") != "packet":
                    raise rounds.RoundsError("no round packet waiting: `construct rounds packet` first")
                answer = rounds.run(st["packet"], base, model, os.environ.get(key_env) if key_env else None,
                                    log=lambda m: sys.stdout.write(m + "\n"))
            e = rounds.record(folder, answer, rounds.scene_of(folder), model, compact=not args.keep_renders,
                              critic_session=args.critic_session,
                              critic_model=args.critic_model or args.critic_session_model)
            st = rounds.state(folder)
            if st["tier"] in ("masterpiece", "timeboxed", "unbounded") or e["stop"]:
                sys.stdout.write(rounds.summary(e) + "\n")
            else:
                sys.stdout.write("round %d recorded (%s); details in rounds.md\n" % (
                    e["round"], "baseline" if e["baseline"] else "kept" if e["kept"] else
                    "not kept: the audit fails or the outside sees in" if e.get("shell_held") or e.get("audit_held")
                    else "reverted"))
                if e.get("unclean"):
                    sys.stdout.write("%s.\n" % (e["unclean"][0].upper() + e["unclean"][1:]))
            if st["status"] == "running":
                sys.stdout.write("brief: %s (the next round starts from it, in a fresh session)\n" % brief.write(folder))
        elif args.action == "extend" and args.rounds is not None:   # more rounds past the cap, asked for by the person
            st = rounds.extend_rounds(folder, args.rounds)
            sys.stdout.write("extended: %s; round %d is next\n" % (st["extension_reason"], st["round"]))
        elif args.action == "extend":   # more working time, when the person asks for it
            if len(a) != 1 or not a[0].isdigit():
                raise rounds.RoundsError("usage: construct rounds extend MINUTES, or extend --rounds N for a run stopped "
                                         "on its round cap (asked for by the person)")
            st = rounds.extend(folder, int(a[0]))
            sys.stdout.write("extended: the ceiling is now %d minutes; round %d is next\n" % (st["limit_seconds"] // 60, st["round"]))
            if st.get("extension_reason"):
                sys.stdout.write(st["extension_reason"] + ". The round cap and time ceiling still apply.\n")
        elif args.action == "stop":   # close a run its budget ran out on mid-round, or that the person ends
            if a:
                raise rounds.RoundsError("usage: construct rounds stop [--reason \"why\"] [--dir DIR]")
            _, msg = rounds.stop(folder, args.reason)
            sys.stdout.write(msg + "\n")
        elif args.action == "pause":
            rounds.pause(folder)
            sys.stdout.write("paused: the time until the next command is not counted; resume with `construct rounds "
                             "status`\n")
        elif args.action == "status":
            sys.stdout.write(rounds.status(folder) + "\n")
        elif args.action == "brief":
            brief.write(folder)
            sys.stdout.write(brief.text(folder))
        elif args.action == "parts":
            if not (args.item or args.part or args.match or args.index):
                raise rounds.RoundsError("usage: construct rounds parts --item D3 | --part ID | --match TEXT | --index")
            sys.stdout.write("\n".join(brief.parts(folder, args.part, args.item, args.match, args.index)) + "\n")
        else:
            sys.stdout.write(rounds.report(folder))
            sys.stdout.write(usage_line(folder) + "\n")
    except (rounds.RoundsError, OSError) as exc:
        sys.stderr.write("rounds: %s\n" % exc)
        return 1
    return 0


def check_summary(report, examples=3, reasons=None):
    """check, summarised for a round's builder (finding 52): the errors, the solid view's warnings and the faces no
    photograph shows (which a round answers by a fix or a line in defects.md, except face-unshown: only a saved
    photograph or "inferred" answers it) whole, each other warning counted by code with a few examples, one
    hint a code."""
    must = set(audit_mod.SOLID_VIEW_CODES) | set(audit_mod.FACE_CODES) | {"shell-leak", "shell-court"}
    out = {"ok": report["ok"], "errors": [], "answer": [], "counted": {}, "hints": {}, "answered": {}}
    for d in report.get("diagnostics") or []:
        code = d.get("code")
        part = (d.get("message") or "").split(":", 1)[0].strip()
        if reasons and d.get("severity") != "error" and code not in audit_mod.NO_REASON_CODES and \
                (part in reasons or "%s (%s)" % (part, code) in reasons):
            out["answered"][code] = out["answered"].get(code, 0) + 1   # a reason stands in defects.md
            continue
        if d.get("hint"):
            out["hints"].setdefault(code, d["hint"])
        row = {k: d[k] for k in ("code", "path", "message") if d.get(k)}
        if d.get("severity") == "error":
            out["errors"].append(row)
        elif code in must:
            out["answer"].append(row)
        else:
            c = out["counted"].setdefault(code, {"count": 0, "examples": []})
            c["count"] += 1
            if len(c["examples"]) < examples:
                c["examples"].append(d.get("message", ""))
    if report.get("stats"):
        out["stats"] = {k: report["stats"][k] for k in ("lines", "triangles", "instances") if k in report["stats"]}
    if report.get("shell") is not None:
        out["shell"] = {k: report["shell"][k] for k in ("cell_m", "smallest_m", "leaks", "courts", "declared", "error")
                        if k in report["shell"]}
    return out


def shell_text(report):
    """check's lines for shell closure: each gap the outside sees into, the declared openings counted."""
    sh = report["shell"]
    if sh.get("error"):
        return "shell closure: not checked (%s)" % sh["error"]
    rows = [d["message"] for d in report["diagnostics"] if d.get("code") in ("shell-leak", "shell-court")]
    head = "shell closure (finds gaps from %.2g m, cell %.2g m, %.1f s): %s%s" % (
        sh.get("smallest_m") or 2.5 * (sh["cell_m"] or 0), sh["cell_m"] or 0, sh["seconds"], "%d gap%s the outside sees into" % (sh["leaks"], "" if sh["leaks"] == 1 else "s")
        if sh["leaks"] else "closed", ("; %d open to the sky (a court, or a roof missing)" % sh["courts"]
                                       if sh.get("courts") else "") +
        ("; %d through declared openings" % sh["declared"] if sh["declared"] else ""))
    return "\n".join([head] + ["  - " + r for r in rows])


def usage_line(folder):
    """The run's usage in one line, with metrics.html written beside it (or why it was not read)."""
    from . import usage
    try:
        m, page = usage.write(folder, html=True)
    except (OSError, ValueError) as exc:
        return "Usage: not written (%s)" % exc
    return usage.one_line(m["usage"], page, off=m.get("off"))


def page_in(folder):
    """The built page in a folder: construct.html (or hologram.html from before 0.2)."""
    new = Path(folder, "construct.html")
    return str(new if new.exists() or not Path(folder, "hologram.html").exists() else Path(folder, "hologram.html"))


def add_commands(sub):
    p = sub.add_parser("new", help="write a valid starter scene for a category")
    p.add_argument("category", choices=sorted(STARTER))
    p.add_argument("--title")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("params", help="a parameter document for an archetype (the simple path); --list to see them all")
    p.add_argument("archetype", nargs="?", choices=sorted(params_mod.VARIANTS))
    p.add_argument("--variant")
    p.add_argument("--list", action="store_true")
    p.add_argument("--seed", type=int, help="a seeded variant: sizes drawn near the standard, the same seed the same "
                                            "object (marked synthetic)")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("author", help="draft a construct with any OpenAI-compatible model: check and repair until clean")
    p.add_argument("request", help="what to make, in plain words")
    p.add_argument("--base-url", required=True, help="e.g. https://api.deepseek.com/v1 or http://localhost:11434/v1")
    p.add_argument("--model", required=True)
    p.add_argument("--key-env", help="the environment variable that holds the API key (never stored)")
    p.add_argument("--out", required=True)
    p.add_argument("--params", action="store_true", help="ask for a parameter document (best for small models)")
    p.add_argument("--reference", action="append",
                   help="a reference image (a local photo or an https URL), optionally view=image (side=photo.jpg) so "
                        "the critic compares it with the render from that view; repeatable")
    p.add_argument("--tier", "--mode", dest="tier", choices=("fast", "masterpiece", "timeboxed", "unbounded", "quick",
                                                            "standard", "showcase"),
                   help="the mode and its limits: fast (the default: one pass, 10 min; quick, standard and showcase "
                        "are its tiers), masterpiece (the critic every round: 12 rounds, 2 hours), timeboxed (masterpiece in 2 "
                        "hours in all, the critic's time included), unbounded (only on "
                        "explicit request: no round cap, no time ceiling); also 'mode: ...' in the request")
    p.add_argument("--research", choices=("auto", "on", "off"),
                   help="auto follows the research policy; on/off overrides it (also 'research: ...' in the request)")
    p.add_argument("--vision", action="store_true",
                   help="the model can see images: review its own captures and improve (needs a browser)")
    p.add_argument("--rounds", type=int, help="override the tier's check rounds")
    p.add_argument("--review-rounds", type=int, help="override the tier's review/improve rounds")
    p.add_argument("--max-seconds", type=float, help="override the tier's wall clock")
    p.add_argument("--max-images", type=int, help="override the tier's limit on web reference images")
    p.add_argument("--critic", action="store_true",
                   help="an independent critic (a fresh call, same endpoint) judges each review against the references")
    p.add_argument("--critic-model", help="the critic's model (implies --critic)")
    p.add_argument("--critic-base-url", help="the critic's endpoint (default: the author's)")
    p.add_argument("--critic-key-env", help="the critic's API key variable (default: the author's)")
    p.add_argument("--max-total-tokens", type=int, help="stop when prompt + completion tokens reach this")
    p.add_argument("--max-cost", type=float, help="stop when the estimated cost (USD) reaches this")
    p.add_argument("--price-in", type=float, help="USD per million prompt tokens (for --max-cost)")
    p.add_argument("--price-out", type=float, help="USD per million completion tokens (for --max-cost)")
    p = sub.add_parser("trace", help="fit a traced outline (construct-trace) to a documented dimension: an extrude profile")
    p.add_argument("trace")
    p.add_argument("--fit", required=True, help="a:b=metres between two traced features, or height=metres / width=metres")
    p.add_argument("--origin", default="bottom-center", help="bottom-center, center or feature:<name>")
    p.add_argument("--points", type=int, default=96)
    p.add_argument("--out")
    p = sub.add_parser("trace-photo", help="trace a photo on a clean background by its pixels (a cut-out, plain white, "
                                           "or a grey gradient behind a coloured object): a construct-trace that "
                                           "records the photo and how it was read")
    p.add_argument("photo", help="the saved photo (dossier/photos/...): PNG read here; JPEG, GIF and WebP through the "
                                 "browser the review uses")
    p.add_argument("--out", required=True, help="the construct-trace to write (traces/<name>.json in the project)")
    p.add_argument("--points", type=int, default=120, help="outline points, 12 to 400 (default 120), denser at turns")
    p.add_argument("--threshold", type=int, default=235, help="plain white: any channel darker than this is the object")
    p.add_argument("--flood", type=int, help="a background that is not plain white: flood it from the border, "
                                             "stepping between neighbours closer than this per channel (try 6 to 12)")
    p.add_argument("--neutral", type=int, help="with --flood: enter only pixels whose channels differ by less than "
                                               "this (try 15 to 25), so a coloured object stays whole")
    p.add_argument("--max-side", type=int, default=1200, help="read at most this many pixels a side (points are given "
                                                               "back in the photo's own pixels)")
    p.add_argument("--mask", help="also write the mask as a PNG (white is the object), to check it by eye")
    p.add_argument("--id", default="ref-photo", help="the reference's id (a source id for the scene)")
    p.add_argument("--title", default="photo, traced by its pixels", help="how to cite the reference")
    p.add_argument("--view", choices=("front", "back", "side", "top", "three-quarter"))
    p.add_argument("--force", action="store_true", help="replace the trace if it exists")
    p = sub.add_parser("trace-image", help="have a vision model trace a reference image, then fit it (OpenAI-compatible)")
    p.add_argument("image", nargs="+", help="saved photos (dossier/photos/, saved with fetch) or local image files; "
                                         "an https URL is shown to the model, not saved: fetch it first to keep it")
    p.add_argument("--what", required=True, help='what to trace, e.g. "the guitar body outline, front view"')
    p.add_argument("--features", help="comma-separated feature names to mark, e.g. nut,bridge,neck-joint")
    p.add_argument("--fit", required=True)
    p.add_argument("--origin", default="bottom-center")
    p.add_argument("--points", type=int, default=96)
    p.add_argument("--title", help="how to cite the reference")
    p.add_argument("--base-url", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--key-env")
    p.add_argument("--out", required=True)
    p = sub.add_parser("terrain", help="a measured-terrain construct from elevation data you supply (.asc or .xyz)")
    p.add_argument("--dem", required=True, nargs="+",
                   help="ESRI ASCII grids (.asc) or XYZ exports, or a folder of tiles; never downloaded")
    p.add_argument("--center", help="lat,lon (WGS84) of the area's centre")
    p.add_argument("--extent", type=float, help="the area's side in metres, with --center")
    p.add_argument("--bbox", help="xmin,ymin,xmax,ymax in the grid's coordinates")
    p.add_argument("--crs", help="EPSG:2056 (Swiss LV95), EPSG:326xx/327xx (UTM) or EPSG:4326; guessed when omitted")
    p.add_argument("--resolution", type=int, default=72, help="grid cells along the longer side (8..100)")
    p.add_argument("--class", dest="cls", choices=("spot", "site", "valley", "massif", "range"), help="scale class (from the extent when omitted)")
    p.add_argument("--exaggeration", type=float, default=1.0, help="vertical exaggeration, stated on the construct (1 = true)")
    p.add_argument("--title", default="Terrain")
    p.add_argument("--source-title", required=True, help='the dataset and its attribution, e.g. "swissALTI3D, ©swisstopo"')
    p.add_argument("--source-ref")
    p.add_argument("--rights", default="permitted", choices=("permitted", "public_domain", "user_private"))
    p.add_argument("--gpx", help="a route to drape on the terrain")
    p.add_argument("--mark", action="append", default=[], help="Name=lat,lon; repeatable")
    p.add_argument("--from", dest="view_from", default="S", help="the side to view from: S, SE, E, NE, N, NW, W, SW")
    p.add_argument("--plain", action="store_true", help="no traced ridgelines or summit marker")
    p.add_argument("--into", help="put the terrain under an existing scene as its plinth, at real scale, the ground "
                                  "at --center level with the scene's y = 0")
    p.add_argument("--output", help="the terrain scene to write (or use --into)")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("critique", help="an independent critic's packet (renders beside references), its answer, "
                                         "or a second model call that runs it")
    p.add_argument("scene")
    p.add_argument("--out", help="the packet folder (default: <scene folder>/critique)")
    p.add_argument("--reference", action="append", default=[],
                   help="view=image: a reference photo and the view it shows (front, side, back, top, three-quarter, hero); repeatable")
    p.add_argument("--request", help="the request in plain words (default: the scene's summary)")
    p.add_argument("--record", help="a construct-critique answer to check and record in the scene's authoring block")
    p.add_argument("--base-url", help="run the critic as a second model call on this OpenAI-compatible endpoint")
    p.add_argument("--model")
    p.add_argument("--key-env")
    p = sub.add_parser("rounds", help="improvement rounds: a defect ledger, a pairwise gate, stop rules and a log")
    p.add_argument("action", choices=("start", "change", "packet", "record", "run", "pause", "extend", "stop", "status",
                                      "report", "brief", "parts"))
    p.add_argument("args", nargs="*", help="start: scene.json; change: ID \"what changed\"; record: answer.json")
    p.add_argument("--item", help="parts: the parts a ledger item names (D3)")
    p.add_argument("--part", action="append", default=[], help="parts: one part by its id; repeatable")
    p.add_argument("--match", help="parts: the parts whose id has this text")
    p.add_argument("--index", action="store_true", help="parts: one short line a part (id, role, shape, copies)")
    p.add_argument("--dir", default=".", help="the run's folder (state.json, ledger.json, rounds.md, checkpoints/)")
    p.add_argument("--tier", "--mode", dest="tier", default="masterpiece", choices=("masterpiece", "timeboxed", "unbounded"),
                   help="masterpiece (12 rounds, 2 hours active), timeboxed (the same, 2 hours in all: the critic's "
                        "time counted too) or unbounded (only the stop rules; explicit request)")
    p.add_argument("--max-rounds", type=int, help="start: a lower round cap than the mode's (at least 2): a small prop "
                                                     "in a world, seen many times, needs fewer rounds than its hero")
    p.add_argument("--reference", action="append", default=[],
                   help="start/packet: view=image (or just image: beside the hero), as for critique; repeatable. Kept "
                        "for later packets until new ones are given; `--reference none` drops them")
    p.add_argument("--request", help="start/packet: the request in plain words, kept for later packets; \"\" drops it")
    p.add_argument("--request-file", help="start/packet: read the request from this text file (a long request)")
    p.add_argument("--out", help="packet: the packet folder (default: packets/round-NN/ in the run's folder, kept)")
    p.add_argument("--dry-run", action="store_true", help="record: check the answer as record would; write nothing")
    p.add_argument("--compact", action="store_true", help="packet: a packet the critic reads in four files, for hosts "
                                                           "that ask before each file read: packet.md and sheet-1.png "
                                                           "(part 1, written first; a big world's part 1 on more "
                                                           "sheets, each named), then part2.md and sheet-2-AB.png")
    p.add_argument("--reason", help="stop: why the person ends the run while budget remains (without it, stop "
                                    "closes only a run whose time ceiling or round cap is exhausted)")
    p.add_argument("--rounds", type=int, help="extend: raise the round cap of a run stopped on it by this many rounds "
                                                "(1 to 12, asked for by the person)")
    p.add_argument("--critic-model", help="record: the critic's model, recorded with the round and named with the "
                                          "stop (a weak or unrecorded critic is a warning only)")
    p.add_argument("--builder-model", help="start: the builder's model (with --confirm-family, its family's critic "
                                           "cannot confirm a quality stop)")
    p.add_argument("--confirm-family", action="store_true", help="start: an all-3 verdict waits for a critic of another "
                                                                 "model family before the run stops (opt-in; by default "
                                                                 "a winning all-3 stops the run)")
    p.add_argument("--critic-session", help="record: the critic's own session, host:id (antigravity:<conversation id>, "
                                            "claude-code:<session id>, codex:<id>, hermes:<id>), so its tokens count "
                                            "toward the project")
    p.add_argument("--critic-session-model", help="record: the model of that session, when its host does not record it "
                                                  "(Antigravity)")
    p.add_argument("--keep-renders", action="store_true", help="record: keep every render full size (by default renders "
                                                                "stay for at most three rounds: the best whole, the "
                                                                "newest recorded as small previews, one not yet "
                                                                "recorded; the others' regenerate from their scene: "
                                                                "construct compact)")
    p.add_argument("--base-url", help="run the round's critic as direct model calls (default: $CONSTRUCT_CRITIC_BASE_URL)")
    p.add_argument("--model")
    p.add_argument("--key-env")
    p = sub.add_parser("compare", help="measure the construct's silhouette from a view against a traced reference")
    p.add_argument("scene")
    p.add_argument("--trace", required=True, help="the reference's construct-trace (its outline in pixels)")
    p.add_argument("--view", default="side", help="front, side, back, top, three-quarter or one of the scene's views")
    p.add_argument("--fit", default="width", choices=("width", "height"), help="the dimension both are scaled to")
    p.add_argument("--overlay", help="write the two outlines over each other as a PNG")
    p.add_argument("--record", action="store_true", help="record the result in the scene's authoring block")
    p = sub.add_parser("loft-from-traces", help="loft stations for a body from traced side, top and front views")
    p.add_argument("--side", required=True, help="construct-trace of the side view")
    p.add_argument("--top", required=True, help="construct-trace of the top (plan) view")
    p.add_argument("--front", help="construct-trace of the front view (how the body narrows towards its top)")
    p.add_argument("--length", required=True, type=float, help="the documented overall length, metres")
    p.add_argument("--height", type=float, help="the documented height, to check the traces against")
    p.add_argument("--width", type=float, help="the documented width, to check the traces against")
    p.add_argument("--stations", type=int, default=24)
    p.add_argument("--nose-side", default="left", choices=("left", "right"), help="where the nose is in the side image")
    p.add_argument("--nose-top", default="up", choices=("up", "down", "left", "right"),
                   help="where the nose is in the top image")
    p.add_argument("--sill", type=float, help="the body's lowest height between the wheels (default 10%% of the height)")
    p.add_argument("--out", help="write the result (loft shape, sources, part stub, checks) as JSON")
    p.add_argument("--into", help="a scene whose part gets this loft as its shape (with the references as sources)")
    p.add_argument("--part", default="body", help="the part to replace with --into")
    p.add_argument("--drop", action="append", default=[],
                   help="parts the traced body replaces, removed with --into (a traced side includes the cabin: "
                        "--drop glasshouse); repeatable")
    p = sub.add_parser("globe", help="a measured globe from coastline data you supply (GeoJSON)")
    p.add_argument("--coastlines", required=True, help="GeoJSON lines or polygons in longitude/latitude; never downloaded")
    p.add_argument("--title", default="Earth")
    p.add_argument("--source-title", required=True, help='the dataset and its attribution, e.g. "Natural Earth (public domain)"')
    p.add_argument("--source-ref")
    p.add_argument("--rights", default="public_domain", choices=("permitted", "public_domain", "user_private"))
    p.add_argument("--graticule", type=int, default=30, choices=(0, 10, 15, 20, 30, 45), help="degrees; 0 for none")
    p.add_argument("--no-tilt", action="store_true", help="draw the axis upright instead of at the axial tilt")
    p.add_argument("--rpm", type=float, default=1.0, help="spin speed (0: still)")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("prompts", help="write the any-model authoring package (prompts and params schema)")
    p.add_argument("--out", required=True)
    p = sub.add_parser("expand", help="the full scene a parameter document builds")
    p.add_argument("params")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("check", help="validate, compile and audit a scene ('-' reads stdin); --json for "
                                     "machine-readable diagnostics with JSON paths and fix hints")
    p.add_argument("scene")
    p.add_argument("--json", action="store_true", help="the diagnostics as JSON: each with a code, a JSON path, a "
                                                         "message and a fix hint (and --fit's findings)")
    p.add_argument("--fit", action="store_true",
                   help="also how its solids fit: parts that poke through others or through glass where it shows, solid "
                        "shapes left open, and parts buried in others (what a solid, a print or a kit shows and the light "
                        "forgives)")
    p.add_argument("--cells", type=int, default=160,
                   help="--fit: voxels along the longest side (default 160; more finds thinner parts, slower)")
    p.add_argument("--verify-traces", action="store_true",
                   help="also read every trace-photo trace a part names again from its saved photo, with its recorded "
                        "parameters, and warn trace-edited where the outline differs")
    p.add_argument("--summary", action="store_true",
                   help="a short JSON for a round's builder: the errors and the warnings a round must answer in full "
                        "(the solid view's and the shell's), every other warning counted by code with a few examples")
    p.add_argument("--no-shell", action="store_true",
                   help="leave out shell closure (the gaps the outside sees into: a few seconds a period on a new "
                        "version, at once on one already checked)")
    p = sub.add_parser("build", help="geometry, the HTML preview and the audit")
    p.add_argument("scene")
    p.add_argument("--out", required=True)
    p.add_argument("--asset-root")
    p.add_argument("--v1", action="store_true")
    p.add_argument("--frame", choices=("y-up", "z-up"), default="y-up",
                   help="also write geometry.z-up.json for consumers with a Z-up object frame")
    p.add_argument("--palette", choices=scene_mod.PALETTES, help="a colour the person chose (the default is the house palette)")
    p.add_argument("--identity", choices=scene_mod.IDENTITIES, help="an identity tint the person chose")
    p.add_argument("--film", action="store_true", help="also embed film mode, for ?assembly=, ?audio=, ?reactivity= "
                                                        "and ?camera=steady (docs/FILM.md)")
    p.add_argument("--world-detail", choices=("auto", "full", "overview"),
                   help="a world: draw each construct whole (full) or without its detail parts, each whole on its own "
                        "page (overview); auto (the default, else the world's presentation.world_detail) is full: the "
                        "page draws what is on screen (docs/WORLDS.md)")
    p.add_argument("--whole", action="store_true",
                   help="a world over the budget of 2,000,000 solid triangles: build it whole anyway (one page that may "
                        "be slow to open, or not open, on a smaller machine; the default refuses it: docs/WORLDS.md)")
    p.add_argument("--pieces", action="store_true",
                   help="a world: also write it as a folder for a static web host (OUT/site: index.html and one piece "
                        "a placement, each under 25 MiB), drawn at once and filled in nearest first (docs/WORLDS.md)")
    p = sub.add_parser("review", help="build, then capture contact sheets and stills")
    p.add_argument("scene")
    p.add_argument("--summary", action="store_true", help="one line for the audit and the images' names (a round's builder)")
    p.add_argument("--out", required=True)
    p.add_argument("--asset-root")
    p.add_argument("--size", default="1440x900")
    p.add_argument("--sheets", default=",".join(render.SHEETS))
    p.add_argument("--palette", choices=scene_mod.PALETTES, help="a colour the person chose (the default is the house palette)")
    p.add_argument("--identity", choices=scene_mod.IDENTITIES, help="an identity tint the person chose")
    p = sub.add_parser("video", help="render the animation to MP4 or GIF (needs ffmpeg)")
    p.add_argument("--period", help="a historical construct or a world: film it in this period (a world's period drives "
                                    "each placed construct's own)")
    p.add_argument("scene")
    p.add_argument("--out", required=True)
    p.add_argument("--asset-root")
    p.add_argument("--seconds", type=float, help="length of the video (default 12, or the assembly plus 3 s with --assembly)")
    p.add_argument("--fps", type=int, default=24)
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--view")
    p.add_argument("--size", default="1280x720")
    p.add_argument("--palette", choices=scene_mod.PALETTES, help="a colour the person chose (the default is the house palette)")
    p.add_argument("--identity", choices=scene_mod.IDENTITIES, help="an identity tint the person chose")
    p.add_argument("--assembly", type=float, help="film mode: the assembly lasts this many seconds (e.g. a whole track), "
                                                   "overriding the scene's")
    p.add_argument("--audio", help="film mode: audio features from `audio` (energy, high, voice); the build and the "
                                   "light follow them")
    p.add_argument("--sound", help="film mode: an audio file to put in the MP4, from --start, cut to the video's length")
    p.add_argument("--camera", choices=("tour", "steady", "still"), default="tour",
                   help="tour: the scene's own camera choreography (the default); steady: one long shot from the "
                        "view, drifting and breathing; still: the view held, no motion")
    p.add_argument("--reactivity", type=float, help="film mode, with --audio: how strongly the music shows, 0..2 "
                                                    "(default 1; 0 is an even build with no light or accents)")
    p = sub.add_parser("export", help="a 3D model: glTF (.glb) for Blender, game engines and the web, or OBJ "
                                      "(docs/EXPORT.md)")
    p.add_argument("scene")
    p.add_argument("--out", required=True, help="FILE.glb or FILE.obj (an .mtl is written beside it); FILE.fbx, .usd or "
                                                 ".usdz through Blender when it is installed")
    p.add_argument("--format", choices=("glb", "obj", "fbx", "usd", "usdz"), help="default: from the file's extension")
    p.add_argument("--wire", choices=("edges", "tubes", "seams", "none"), default="edges",
                   help="the line art: edges (default), thin tubes (for engines that drop lines), tubes for the "
                        "design lines only (seams, creases, outlines: for finished game models) or none")
    p.add_argument("--wire-radius", type=float, help="the tubes' radius in metres (default: from the object's size)")
    p.add_argument("--pose", choices=("closed", "open"), default="closed",
                   help="the pose the model rests in; glTF also carries the open animation either way")
    p.add_argument("--materials", help="a material map: part ids or patterns to colour, metalness and roughness")
    p.add_argument("--frame", choices=("y-up", "z-up"), default="y-up", help="OBJ only (glTF is always Y up)")
    p.add_argument("--merge", action="store_true",
                   help="glTF: merge every part that does not move into one mesh per material (for game engines)")
    p.add_argument("--colliders", action="store_true",
                   help="glTF: a box collider per part, <part>-convcolonly (a collision shape in Godot), moving with its joint")
    p.add_argument("--whole", action="store_true",
                   help="a world over the budget of 2,000,000 solid triangles: export it whole anyway (one file that "
                        "may be slow to open on a smaller machine; the default refuses it)")
    p.add_argument("--pieces", nargs="?", const="loose", choices=("loose", "glued"),
                   help="glTF: the pieces it would break into, each a rigid body with convex shapes (OMI_physics_body; "
                        "a RigidBody3D in Godot), interlocked parts together, made to settle rather than burst; "
                        "glued: what stays put is one body and each hinged or sliding part one more, its joint in its "
                        "extras (docs/GODOT.md connects them)")
    p.add_argument("--quality", action="store_true",
                   help="glTF: each triangle coloured by its smallest angle (green good, amber under 20 degrees, red "
                        "under 10: slivers that subdivide and shade badly)")
    p.add_argument("--asset-root", help="the folder the scene's artwork paths are read from (default: the scene's own)")
    p = sub.add_parser("print", help="one watertight body to 3D print: STL or 3MF, checked (docs/PRINTING.md)")
    p.add_argument("scene")
    p.add_argument("--out", help="FILE.stl or FILE.3mf")
    p.add_argument("--format", choices=("stl", "3mf"), help="default: from the file's extension")
    size = p.add_mutually_exclusive_group()
    size.add_argument("--size", type=float, help="the longest side in mm (default %g)" % 100.0)
    size.add_argument("--scale", type=float, help="print at 1:N of the object's real size, e.g. 43")
    size.add_argument("--fit", action="store_true", help="the largest print that stands on the printer's bed")
    p.add_argument("--printer", choices=("small", "desktop", "cube", "large", "resin"),
                   help="a printer class: its bed, its finest voxel and its thinnest wall (--printers compares them)")
    p.add_argument("--exact", action="store_true",
                   help="3MF: the construct's own solids as they are, parts of one object the slicer joins (only open "
                        "and too-thin surfaces become voxels): every detail the construct has, at the printer's resolution")
    p.add_argument("--printers", action="store_true",
                   help="for each printer class, the largest print and how much detail survives; writes nothing")
    p.add_argument("--detail", type=float, help="the voxel size in mm (default 0.4, a nozzle's width, or the printer's)")
    p.add_argument("--wall", type=float, help="open surfaces are thickened to this wall in mm (default 0.8, or the printer's)")
    p.add_argument("--join", type=float, default=1.6,
                   help="close gaps between parts up to this wide, in mm, so the print is one piece (default 1.6; 0: off)")
    p.add_argument("--lines", nargs="?", const="raised", default="none", choices=("none", "engrave", "raised"),
                   help="the parts drawn only in lines: none (left out, the default), engrave (cut into the surface, "
                        "like a model kit's panel lines) or raised (--lines alone)")
    p.add_argument("--bed", help="the printer's build volume in mm (default 250x210x220, or the printer's)")
    p = sub.add_parser("kit", help="a model kit to print, glue and paint: pieces on plates, numbered, with a booklet "
                                   "(docs/PRINTING.md)")
    p.add_argument("scene")
    p.add_argument("--out", required=True, help="the folder for the plates (3MF), booklet.html and kit.json")
    size = p.add_mutually_exclusive_group()
    size.add_argument("--scale", type=float, default=24, help="1:N (default 24, a common car-kit scale)")
    size.add_argument("--size", type=float, help="the built model's longest side in mm, instead of a scale")
    p.add_argument("--detail", type=float, default=0.35, help="the voxel size in mm (default 0.35)")
    p.add_argument("--printer", choices=("small", "desktop", "cube", "large", "resin"),
                   help="a printer class: its bed for the plates (a large kit wants a large bed)")
    p.add_argument("--plan", help="a kit plan (kit-plan.json): parts to merge, small parts to keep, clear parts, a title")
    p.add_argument("--materials", help="a material map: each piece's paint (default: <scene>.materials.json beside it)")
    p.add_argument("--bed", help="the printer's build volume in mm (default 250x210x220, or the printer's)")
    p.add_argument("--critic", action="store_true", help="print the kit critic's brief and stop")
    p.add_argument("--only", help="also only.3mf: just these pieces on a plate, to print again (numbers as on the "
                                  "plates, ranges, or part names: '12,14', '3-5', 'door-glass*')")
    p = sub.add_parser("freecad", help="named solids and joints in FreeCAD (.FCStd), and STEP; runs FreeCAD "
                                       "(docs/FREECAD.md)")
    p.add_argument("scene")
    p.add_argument("--out", required=True, help="FILE.FCStd, or FILE.step for STEP alone")
    p.add_argument("--step", help="also write STEP here")
    p.add_argument("--freecad", help="the FreeCAD command line to run (default: $CONSTRUCT_FREECAD, `freecadcmd`, "
                                     "or the usual installs)")
    p.add_argument("--facets", action="store_true",
                   help="every part faceted as the construct draws it, instead of true shapes (exact solids, splines, "
                        "NURBS lofts) where the part's shape allows")
    p = sub.add_parser("netlogo-compare", help="NetLogo runs side by side (2 to 8), drawn the same way on one time "
                                               "scale (a slider moved step by step, other seeds)")
    p.add_argument("runs", nargs="+", help="the recordings (.jsonl), left to right")
    p.add_argument("--view", default="auto", help="space-time, network-time, phase, field or auto (default)")
    p.add_argument("--labels", help="the runs' names, left to right, as 'vision 3,vision 6' (default A,B,C...)")
    p.add_argument("--state", help="network-time: the variable that turns")
    p.add_argument("--title")
    p.add_argument("--out", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("netlogo-remark", help="a NetLogo construct locked before 1.4: mark the recording's lines as "
                                              "drawn data under the same lock (no more no-surface warnings for them)")
    p.add_argument("scene", help="the scene (`construct netlogo` or `netlogo-compare` drew it, its data lock intact)")
    p.add_argument("--out", help="write it here (default: the scene itself, with --force)")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("migrate-corners", help="a scene authored on a 1.4.0.dev engine (16 Nov to 1 Dec 2026), which "
                                               "kept a tube's turns over 45 degrees as corners by itself: those "
                                               "corners written into its tubes, so 1.4 draws it as before (a 1.3 "
                                               "scene needs nothing)")
    p.add_argument("scene", help="the scene")
    p.add_argument("--out", help="write it here (default: the scene itself, with --force)")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("netlogo-film", help="a NetLogo run as a film in Blender: every turtle as moving light "
                                            "(needs Blender; docs/NETLOGO.md)")
    p.add_argument("run", help="the recording (.jsonl)")
    p.add_argument("--out", help="render the film to this .mp4")
    p.add_argument("--blend", help="save the film's scene as this .blend, to play or render in Blender")
    p.add_argument("--size", default="1920x1080")
    p.add_argument("--from", dest="start", type=float, default=0.0, help="seconds into the run to start at")
    p.add_argument("--seconds", type=float, help="how long (default: the whole run)")
    p.add_argument("--samples", type=int, default=16, help="EEVEE samples per frame")
    p.add_argument("--trail", type=float, default=0.35, help="seconds of light trail behind each turtle")
    p.add_argument("--blender", help="the Blender to run (default: $CONSTRUCT_BLENDER, `blender`, or the usual installs)")
    p = sub.add_parser("netlogo-plates", help="a NetLogo run as printed plates, one per moment, that stack in order "
                                              "on pins: a simulation you can hold (docs/PRINTING.md)")
    p.add_argument("run", help="the recording (.jsonl)")
    p.add_argument("--out", required=True, help="the folder for the plates, pins, sleeves and KEY.md")
    when = p.add_mutually_exclusive_group()
    when.add_argument("--plates", type=int, default=6, help="how many plates, evenly over the run (default 6)")
    when.add_argument("--at", help="the ticks to print, e.g. 0,20,68,300")
    p.add_argument("--size", type=float, default=100.0, help="the world's longer side in mm (default 100)")
    p.add_argument("--format", choices=("3mf", "stl"), default="3mf")
    p.add_argument("--title", help="the title on the key card (default: the model's)")
    p.add_argument("--state", help="the true/false turtle variable shown by a dot's height (default: the first)")
    p.add_argument("--tall", choices=("true", "false"), default="true",
                   help="which value stands tall (Fireflies: --state hidden? --tall false, the flashing ones)")
    p = sub.add_parser("netlogo-instrument", help="a copy of a NetLogo model that records its run for Construct, "
                                                  "and a headless experiment (docs/NETLOGO.md)")
    p.add_argument("model", help="the model (.nlogox)")
    p.add_argument("--title", required=True, help="the model's name, as the construct will cite it")
    p.add_argument("--out", required=True, help="a folder for the copy, construct.nls and the experiment")
    p.add_argument("--run-file", default="run.jsonl", help="the recording's name, beside the model (default run.jsonl)")
    p.add_argument("--turtles", default="", help="turtle variables or reporters to record, comma-separated")
    p.add_argument("--reporters", default="", help="observer reporters to record each tick, separated by ';'")
    p.add_argument("--patches", help="a patch reporter and how often, as REPORTER:EVERY (for example pcolor:5)")
    p.add_argument("--every", type=int, default=1, help="record every N ticks (default 1)")
    p.add_argument("--seed", type=int, help="the random seed the experiment sets (recorded with the run)")
    p.add_argument("--ticks", type=int, default=500, help="the experiment's time limit (default 500)")
    p.add_argument("--no-turtles", action="store_true", help="record no turtles (reporters or patches only)")
    p.add_argument("--setup", help="the model's setup command (default: its `setup`, else its setup button; with "
                   "inputs, if it takes any: \"setup 3\")")
    p.add_argument("--go", help="the model's go command (default: its `go`, else its forever button)")
    p = sub.add_parser("netlogo", help="a construct of a recorded NetLogo run (docs/NETLOGO.md)")
    p.add_argument("run", help="the recording (.jsonl, written by construct.nls)")
    p.add_argument("--view", required=True, choices=("auto", "space-time", "network-time", "phase", "field", "pulse"),
                   help="auto: the view the data suits (a network that turned, changing patches, turtles switching "
                        "on and off (pulse), two moving counts, else the agents' paths)")
    p.add_argument("--out", required=True, help="the scene to write (.json); then `build` it")
    p.add_argument("--title", help="the construct's title (default: the model's)")
    p.add_argument("--state", help="network-time: the turtle variable whose turning true lifts a node; pulse: the "
                                   "true/false variable that switches on and off (hidden? too)")
    p.add_argument("--landmarks", choices=("on", "off"), default="on", help="mark the moments worth marking, computed "
                   "from the run's first count (half way and most of the way, a peak, or half and all at once): on (default) or off")
    p.add_argument("--colors", choices=("run", "house"), default="run",
                   help="run (default): the run's own NetLogo colours, made to read as light; house: Construct's tones")
    p.add_argument("--window", help="space-time and pulse: auto (default: the window where the order formed, when "
                                    "it forms early), whole (the whole run), or the tick to end at")
    p.add_argument("--x", help="phase: the reporter across the floor (default: the first recorded)")
    p.add_argument("--z", help="phase: the reporter front to back (default: the second)")
    p.add_argument("--change", choices=("first", "last"), default="first", help="field: lift each patch to its "
                                                                               "first or its last change")
    p.add_argument("--max-agents", type=int, help="space-time: draw at most this many turtles (default 150)")
    p.add_argument("--smooth", type=int, help="phase: a centred moving average over N records (recorded as a fact)")
    p.add_argument("--levels", type=int, help="field: how many fronts to draw (default 32)")
    p.add_argument("--resolution", type=int, help="field: blocks across the world (default 64)")
    p.add_argument("--time", choices=("linear", "sqrt"),
                   help="height from ticks: linear (default) or sqrt, to stretch a run whose changes come early")
    p.add_argument("--solid", action="store_true", help="add solids for a 3D model: each turtle as a sphere "
                   "(network-time), the cycle as a tube (phase), the change as a surface (field)")
    p.add_argument("--materials-out", help="also write a material map in the run's own NetLogo colours (for export)")
    p.add_argument("--csv", help="also write the run's counts at every record as CSV (the clock, each reporter, each "
                                 "breed's turtles), for a spreadsheet")
    p.add_argument("--glb", help="also export the 3D model (.glb: tubes, solids, the run's colours, the build)")
    p.add_argument("--art", help="an art-direction layer (art.json) on top of the data: views, emphasis, labels, "
                                 "milestones; never the data itself (docs/NETLOGO.md)")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("audio", help="film mode: per-frame audio features (energy, high, voice) for `video --audio`")
    p.add_argument("music", help="the track (any format ffmpeg reads)")
    p.add_argument("--out", required=True, help="the features JSON")
    p.add_argument("--voice", help="an optional voice stem; its level drives the voice shimmer")
    p.add_argument("--fps", type=int, default=24, help="frames per second of the features (match the video's)")
    p.add_argument("--scale", choices=("track", "fixed"), default="track",
                   help="track (default): each track mapped to its own loudness range; fixed: the older -40..-10 dB window")
    # historical constructs (docs/HISTORICAL.md): every export can be made of any period, under any hypothesis
    for name in ("export", "print", "kit", "freecad"):
        sp = sub.choices[name]
        sp.add_argument("--period", help="a historical construct: the period to make (default: its default period, "
                                         "usually THEN); e.g. now")
        sp.add_argument("--hypothesis", help="a historical construct: the hypothesis to make (default: its default)")
    p = sub.add_parser("period", help="a historical construct as a plain construct of one period (and hypothesis), "
                                      "for any command that reads a scene (docs/HISTORICAL.md)")
    p.add_argument("scene")
    p.add_argument("--period", help="the period's id (default: the construct's default period)")
    p.add_argument("--hypothesis", help="the hypothesis's id (default: the construct's default)")
    p.add_argument("--out", help="where to write the scene (default: print it)")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("dossier", help="a research dossier into a construct's build input: every fact re-graded, bands "
                                       "from the spread between sources, the ground truth held out (docs/HISTORICAL.md)")
    p.add_argument("op", choices=("import", "check"))
    p.add_argument("paths", nargs="+", help="import: the dossier folder; check: build files or folders")
    p.add_argument("--config", help="import: the site's import file (overrides with reasons, the held-out set)")
    p.add_argument("--build", help="import: the build input folder to write")
    p.add_argument("--holdout", required=True, help="the held-out file: written by import, read by check")
    p.add_argument("--no-holdout", help="import: why there is no independent check (a dossier describing a later "
                                        "rebuild or survey is refused without held-out values or this reason)")
    p = sub.add_parser("fetch", help="save evidence from the web into a project's dossier: an image (a real JPEG, PNG, "
                                     "GIF or WebP) in dossier/photos/, a page (HTML, text, a PDF's text) as a text snapshot "
                                     "in dossier/pages/; the tool writes each entry (credits.json, index.json) itself")
    p.add_argument("urls", nargs="+", help="https addresses; a file the user attached by its path")
    p.add_argument("--into", required=True, help="the project folder (its dossier/ is made if needed)")
    p.add_argument("--name", help="the file name to save under (one URL only); a saved file is never replaced")
    p.add_argument("--page", help="an image: the page it was found on, when the URL is the image file itself")
    p.add_argument("--json", action="store_true", help="the results as JSON")
    p = sub.add_parser("explain", help="the final report in plain words: for a then-and-now construct, how sure each "
                                       "period is, what survives, the check's result, the open questions; for a world, "
                                       "how it was made, the world's and each building's measure, the check, licences")
    p.add_argument("scene")
    p.add_argument("--calibration", help="the result calibrate wrote with --json")
    p.add_argument("--questions", help="the open questions (dossier/open_questions.md)")
    p.add_argument("--import-report", help="build/import-report.json (says why nothing was held out, if so)")
    p.add_argument("--defects", help="why a fit defect stays: one '- <part id>: <reason>' line each (defects.md)")
    p.add_argument("--no-fit", action="store_true", help="leave out the fit check (the known defects)")
    p.add_argument("--cells", type=int, default=240, help="the fit check's voxels along the longest side (40 to 600; "
                                                          "more is finer and slower, and drops grid artefacts)")
    p.add_argument("--out", help="write the report here as well")
    p = sub.add_parser("metrics", help="a project's time, rounds and tokens on every host (Hermes, Claude Code, Codex, "
                                       "Antigravity), read only from this machine's own records, with an estimate at "
                                       "API list prices: metrics.json and, with --html, metrics.html")
    p.add_argument("folder", nargs="?", default=".", help="the project (or run) folder")
    p.add_argument("--html", action="store_true", help="also write metrics.html, a small page to open")
    p.add_argument("--session", action="append", default=[], metavar="HOST:ID",
                   help="record a session this project ran elsewhere (antigravity:<conversation id>, "
                        "claude-code:<session id>, codex:<id>, hermes:<id>), optionally with its model and role "
                        "(antigravity:<id>=gemini-4-hydrogen-high:critic); repeatable")
    p.add_argument("--sessions-file", help="record many sessions at once: one host:id[=model[:role]] a line")
    p.add_argument("--model", help="the model of the --session (Antigravity records none); a session's own "
                                   "host:id=model:role wins")
    p.add_argument("--role", choices=("builder", "critic"), help="what the --session did")
    p.add_argument("--note", help="a figure read on a host's own page (\"Antigravity weekly Gemini quota: 6%%\")")
    p.add_argument("--note-host", choices=("hermes", "claude-code", "codex", "antigravity"), help="the host of --note")
    p.add_argument("--json", action="store_true", help="print the numbers as JSON")
    p.add_argument("--usage", choices=("on", "off"), help="store the user's answer: whether the hosts' records may be "
                                                          "read (all hosts, or those given with --host); ask first")
    p.add_argument("--host", action="append", default=[], choices=("hermes", "claude-code", "codex", "antigravity"),
                   help="the host --usage applies to (repeatable; default: every host)")
    p.add_argument("--estimate", action="store_true", help="also show an estimate at API list prices (never a bill)")
    p = sub.add_parser("compact", help="shrink a long run's pictures: renders stay for at most three rounds (the "
                                       "best whole, the newest recorded as previews, one not yet recorded), the "
                                       "others' images go (their scene draws them again); older builds and reviews "
                                       "drop what can be built again; every scene, answer, ledger and reference stays")
    p.add_argument("folder", nargs="?", default=".", help="a project or run folder, or a folder of projects")
    p.add_argument("--dry-run", action="store_true", help="change nothing: say what would go and about how much is saved")
    p.add_argument("--keep-builds", type=int, default=3, help="the newest builds kept whole (default 3)")
    p.add_argument("--keep-reviews", type=int, default=1, help="the newest reviews kept whole (default 1)")
    p = sub.add_parser("pack", help="a construct or a world packed whole for another agent, provider or harness to "
                                    "resume: every file checksummed, each member's state, HANDOFF.md (docs/PORTABLE.md)")
    p.add_argument("folder", nargs="?", default=".", help="the project or world folder (only read)")
    p.add_argument("--out", help="the pack: a .zip, or a folder (default: <name>.construct-pack.zip here)")
    p.add_argument("--attach", action="append", default=[], metavar="NOTES",
                   help="a free-form note to carry along as it is (a coordinator's state file); repeatable")
    p.add_argument("--with", dest="with_projects", action="append", default=[], metavar="PROJECT",
                   help="a world: a member built for it and not placed yet (a project beside the world, or a path); "
                        "repeatable. The world's own plan (world record --members) comes without asking")
    p.add_argument("--with-glob", action="append", default=[], metavar="PATTERN",
                   help="a world: every project beside it whose name matches ('prague-christmas-2023-*'); repeatable")
    p.add_argument("--no-audit", action="store_true", help="leave each member's audit out of the manifest (faster)")
    p.add_argument("--json", action="store_true", help="print the manifest")
    p = sub.add_parser("resume", help="restore a pack: checksums verified, a newer engine's refused, an older one's "
                                      "upgraded after a verified backup; prints where to start (docs/PORTABLE.md)")
    p.add_argument("pack", help="the pack (.zip or folder)")
    p.add_argument("--into", help="the folder to restore into (default: here): <into>/<name>/, members beside it")
    p.add_argument("--member", help="only this member of a world's pack, as <into>/<member>/ (its files checked; the "
                                    "pack's handoff and attachments beside it)")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p = sub.add_parser("budget", help="a project's or a world's budget in rounds and/or tokens: the run pauses at it "
                                      "(never stops); no budget unless set (docs/PORTABLE.md)")
    p.add_argument("folder", nargs="?", default=".", help="the project, run or world folder")
    p.add_argument("--rounds", type=int, help="at most this many recorded rounds (a world: across its members)")
    p.add_argument("--tokens", type=int, help="at most this many tokens (only with the usage on: construct metrics "
                                              "--usage on)")
    p.add_argument("--clear", action="store_true", help="no budget")
    p.add_argument("--json", action="store_true", help="print the budget and what is spent as JSON")
    p = sub.add_parser("calibrate", help="a historical construct against its held-out ground truth: how often the truth "
                                         "falls inside the bands (docs/HISTORICAL.md)")
    p.add_argument("scene")
    p.add_argument("--holdout", required=True, help="the held-out file (construct dossier import wrote it)")
    p.add_argument("--map", required=True, help="which part, extent, distance or count each check is measured on")
    p.add_argument("--hypothesis", help="the hypothesis to check (default: the construct's default)")
    p.add_argument("--json", help="also write the result here")
    from . import worldcli
    worldcli.add_parser(sub)
    from . import board
    board.add_parser(sub)
    p = sub.add_parser("footprints", help="place a world's constructs on surveyed footprints (GeoJSON or CityJSON): "
                                          "verified positions, orientations and footprints (docs/HISTORICAL.md)")
    p.add_argument("world", help="the world (construct-world JSON) to place into")
    p.add_argument("data", help="a GeoJSON FeatureCollection of footprint polygons, or a CityJSON file")
    p.add_argument("--match", action="append", default=[], metavar="PLACEMENT=FEATURE",
                   help="which feature a placement stands on: the feature's id, or the value of --key (repeatable)")
    p.add_argument("--key", help="the feature property that names it (default: the feature's id)")
    p.add_argument("--source", required=True, help="the world source id the footprints come from (added if --source-title)")
    p.add_argument("--source-title", help="adds the source to the world: its title (a citation)")
    p.add_argument("--source-ref", help="the source's URL")
    p.add_argument("--rights", default="permitted", choices=scene_mod.SOURCE_RIGHTS)
    p.add_argument("--licence", help="the open-data licence (e.g. \"dl-de/by-2-0\", \"CC BY 4.0\")")
    p.add_argument("--band", type=float, required=True, help="the data's stated positional accuracy, in metres")
    p.add_argument("--certainty", choices=("verified", "traced"), default="verified",
                   help="verified: survey, cadastre or LOD2 data (default); traced: digitised from a historic map")
    p.add_argument("--origin", nargs=2, type=float, metavar=("X", "Y"),
                   help="projected data (metres): the data coordinates of the world's origin (default: the world's "
                        "origin lat/lon for WGS84 GeoJSON, else the first matched footprint's centre)")
    p.add_argument("--ground", help="the terrain placement the buildings stand on: each footprint's height is sampled "
                                    "from its surface (the lowest point under the footprint)")
    p.add_argument("--yaw-offset", type=float, default=0.0,
                   help="degrees added to each placement's yaw (if the constructs' fronts do not face +Z)")
    p.add_argument("--out", help="write the placed world here (default: overwrite the world with --force)")
    p.add_argument("--force", action="store_true")


def export_errors():
    from . import export
    return export.ExportError


def printing_list(ids):
    from . import printing
    return printing._list(ids)


COMMANDS = ("new", "params", "expand", "prompts", "author", "trace", "trace-image", "terrain", "globe", "critique", "rounds", "compare", "loft-from-traces", "check", "build", "review",
            "video", "audio", "export", "print", "kit", "freecad", "netlogo-plates", "netlogo", "netlogo-instrument", "netlogo-film", "netlogo-compare",
            "netlogo-remark", "migrate-corners",
            "period", "world", "board", "footprints", "dossier", "calibrate", "explain", "compact", "metrics",
            "pack", "resume", "budget", "fetch", "trace-photo")


def _project_path(path, out=None):
    """A file as the project names it: relative to the folder of `out` (or one or two above it) when it is inside,
    else as given."""
    try:
        p = Path(path).resolve()
        here = Path(out).resolve().parent if out else Path.cwd()
        for root in (here, here.parent, here.parent.parent):
            if p.is_relative_to(root):
                return p.relative_to(root).as_posix()
    except (OSError, ValueError):
        pass
    return str(path)


def state(args):
    """The scene a command reads: a historical construct as the period (and hypothesis) asked for, else its default
    period; any other construct as it is."""
    from . import history
    try:
        return history.select(load(args.scene), getattr(args, "period", None), getattr(args, "hypothesis", None))
    except ValueError as exc:
        raise scene_mod.SceneError(str(exc))


def _gated(path, code, out=None, quiet=False, g=None):
    """The masterpiece gate after build, check or explain (rounds.gate): when the recorded mode is a rounds mode and
    its rounds have not reached a stop rule, say NOT FINISHED with what is missing and the next command, write it to
    `masterpiece.json` beside a build, and return rounds.GATE_EXIT (3) instead of 0. A failure (1) stays a failure."""
    from . import rounds
    g = g or rounds.gate(path)
    if not g["required"]:
        return code
    if out is not None:
        try:
            (Path(out) / "masterpiece.json").write_text(json.dumps(
                {k: g[k] for k in ("mode", "finished", "missing", "next", "subjects")}, indent=2, ensure_ascii=False)
                + "\n", encoding="utf-8")
        except OSError:
            pass
    if not quiet:
        sys.stdout.write(rounds.gate_text(g) + "\n")
    return code if code or g["finished"] else rounds.GATE_EXIT


def run(args):
    try:
        if args.command == "period":
            from . import history
            s = state(args)
            if not history.is_historical(load(args.scene)):
                raise scene_mod.SceneError("%s has no history: it has no periods to choose from" % args.scene)
            text = json.dumps(s, indent=2, ensure_ascii=False) + "\n"
            if args.out:
                _write(args.out, text, args.force)
                sys.stdout.write("wrote %s: %s, %d parts\n" % (args.out, s["title"], len(s["parts"])))
            else:
                sys.stdout.write(text)
            return 0
        if args.command == "explain":
            from . import history, rounds as rounds_mod, world as world_mod
            raw = json.loads(Path(args.scene).read_text())
            if world_mod.is_world(raw):   # a world: how it was made, the world's and each building's measure, licences
                g = world_mod.compile_world(raw, Path(args.scene).parent)
                buildings = {}
                for r in g["world"]["placements"]:
                    if r["construct"] in buildings or r.get("kind") == "world":
                        continue
                    try:
                        sc = load(str(world_mod.default_resolver(r["construct"], Path(args.scene).parent)))
                        buildings[r["construct"]] = (sc.get("title", r["construct"]),
                                                     history.measure_scene(sc, scene_mod.compile_scene(sc)))
                    except Exception:   # a construct that cannot be read again is reported without a measure
                        buildings[r["construct"]] = (r.get("title") or r["construct"], None)
                cal = json.loads(Path(args.calibration).read_text()) if args.calibration else None
                qs = Path(args.questions).read_text() if args.questions and Path(args.questions).exists() else None
                text = history.world_explain(raw, g, buildings, cal, qs)
                gate = rounds_mod.gate(args.scene)
                if gate["required"] and not gate["finished"]:   # the report says so first, never as finished
                    text = "%s\n\n%s" % (rounds_mod.gate_text(gate), text)
                if args.out:
                    _write(args.out, text, True)
                sys.stdout.write(text)
                sys.stdout.write("\n" + usage_line(Path(args.scene).resolve().parent) + "\n")
                return _gated(args.scene, 0, quiet=True, g=gate)
            s = load(args.scene)
            if not history.is_historical(s):
                raise scene_mod.SceneError("%s has no history: explain reports on a then-and-now construct" % args.scene)
            cal = json.loads(Path(args.calibration).read_text()) if args.calibration else None
            qs = Path(args.questions).read_text() if args.questions and Path(args.questions).exists() else None
            ir = json.loads(Path(args.import_report).read_text()) if args.import_report and Path(args.import_report).exists() else {}
            hidden = []
            defects = None if args.no_fit else history.fit_defects(s, max(40, min(600, args.cells)), hidden)
            reasons = {}
            if args.defects and Path(args.defects).exists():   # "- part-id: why it stays" lines
                for line in Path(args.defects).read_text().splitlines():
                    m = re.match(r"\s*[-*]\s*([^:]+):\s*(.+)", line)
                    if m:
                        reasons[m.group(1).strip()] = m.group(2).strip()
            text = history.explain(s, scene_mod.compile_scene(s), cal, qs, ir.get("no_holdout"), defects, reasons, hidden)
            gate = rounds_mod.gate(args.scene)
            if gate["required"] and not gate["finished"]:   # the report says so first, never as finished
                text = "%s\n\n%s" % (rounds_mod.gate_text(gate), text)
            if args.out:
                _write(args.out, text, True)
            sys.stdout.write(text)
            sys.stdout.write("\n" + usage_line(Path(args.scene).resolve().parent) + "\n")
            return _gated(args.scene, 0, quiet=True, g=gate)
        if args.command == "metrics":
            from . import usage
            folder = Path(args.folder)
            if not folder.is_dir():
                raise scene_mod.SceneError("%s is not a folder" % folder)
            try:
                if args.usage:
                    usage.set_consent(args.usage == "on", args.host or None)
                specs = [usage.parse_session_spec(s) for s in args.session]
                if args.sessions_file:
                    specs += usage.sessions_file(args.sessions_file)
                for host, sid, model, role in specs:   # a session's own =model:role wins over --model/--role
                    usage.add_session(folder, host, sid, model or args.model, role or args.role)
                if args.note:
                    usage.add_note(folder, args.note, args.note_host)
                m, page = usage.write(folder, html=args.html, estimate=args.estimate)
            except (ValueError, OSError) as exc:
                raise scene_mod.SceneError(str(exc))
            if args.json:
                sys.stdout.write(json.dumps({k: m[k] for k in ("time", "usage", "notes", "lines", "consent")}, indent=1) + "\n")
                return 0
            sys.stdout.write("\n".join(m["lines"]) + "\n" + usage.one_line(m["usage"], page or folder / usage.METRICS,
                                                                           args.estimate, m.get("off")) + "\n")
            unasked = [h for h, ok in m["consent"].items() if not ok]
            if unasked and not m.get("off"):
                if any(m["consent"].values()):   # some host agreed: the others in one line, not the whole question again
                    sys.stdout.write("Other hosts not read: %s (`construct metrics --usage on --host <host>` to add, after "
                                     "asking)\n" % ", ".join(unasked))
                else:   # nothing agreed yet: the question the agent puts to the user, host by host (not an error)
                    sys.stdout.write("\n" + usage.ask_text(unasked) + "\n")
            return 0
        if args.command == "compact":
            from . import compact
            if args.keep_builds < 0 or args.keep_reviews < 0:
                raise scene_mod.SceneError("--keep-builds and --keep-reviews are 0 or more")
            try:
                reports = compact.compact_tree(args.folder, args.dry_run, args.keep_builds, args.keep_reviews)
            except compact.CompactError as exc:
                raise scene_mod.SceneError(str(exc))
            sys.stdout.write(compact.format_report(reports, args.dry_run) + "\n")
            return 0
        if args.command in ("pack", "resume"):
            from . import portable
            try:
                if args.command == "pack":
                    man = portable.pack(args.folder, args.out, args.attach, audit_it=not args.no_audit,
                                        with_=args.with_projects, with_glob=args.with_glob)
                    sys.stdout.write(json.dumps(man, indent=1, ensure_ascii=False) + "\n" if args.json
                                     else portable.pack_text(man))
                else:
                    rep = portable.resume(args.pack, args.into, member=getattr(args, "member", None))
                    sys.stdout.write(json.dumps(rep, indent=1, ensure_ascii=False) + "\n" if args.json
                                     else portable.resume_text(rep))
            except (portable.PackError, OSError) as exc:
                raise scene_mod.SceneError(str(exc))
            return 0
        if args.command == "budget":
            from . import budget
            try:
                if args.clear or args.rounds is not None or args.tokens is not None:
                    budget.set_budget(args.folder, args.rounds, args.tokens, args.clear)
            except budget.BudgetError as exc:
                raise scene_mod.SceneError(str(exc))
            got = budget.summary(args.folder)
            if args.json:
                sys.stdout.write(json.dumps(got, indent=1) + "\n")
            else:
                text = "\n".join(budget.lines(args.folder)) or "no budget%s" % (" of its own" if budget.governing(
                    args.folder) else "")
                sys.stdout.write(text + "\n")
            return 0
        if args.command == "calibrate":
            from . import history
            s = load(args.scene)
            res = history.calibrate(s, scene_mod.compile_scene(s), _json_input(args.holdout, "calibration holdout"),
                                    _json_input(args.map, "calibration map"), args.hypothesis)
            for line in history.format_calibration(res):
                sys.stdout.write(line + "\n")
            if args.json:
                _write(args.json, json.dumps(res, indent=2, ensure_ascii=False) + "\n", True)
            return 0
        if args.command == "dossier":
            from . import dossier
            try:
                if args.op == "import":
                    if not args.build:
                        raise dossier.DossierError("import writes the build input: give --build")
                    cfg = json.loads(Path(args.config).read_text()) if args.config else {}
                    res = dossier.import_dossier(args.paths[0], cfg, args.no_holdout)
                    dossier.write(res, args.build, args.holdout)
                    leaks = dossier.check_build([args.build], args.holdout)
                    for line in dossier.summary(res):
                        sys.stdout.write(line + "\n")
                    if leaks:
                        raise dossier.DossierError("held-out keys in the build input: " + ", ".join(leaks))
                    return 0
                leaks = dossier.check_build(args.paths, args.holdout)
                for given in args.paths:   # held-out material where the builder reads: said, never silent
                    g = Path(given)
                    for d in {x for x in (g if g.is_dir() else g.parent, (g if g.is_dir() else g.parent).parent / "dossier")
                              if x.name == "dossier" and x.is_dir()}:
                        for line in dossier.heldout_material(d):
                            sys.stderr.write("dossier check: WARNING: %s\n" % line)
                if leaks:
                    sys.stderr.write("dossier check: held-out facts reached the build input:\n  " + "\n  ".join(leaks) + "\n")
                    return 1
                sys.stdout.write("dossier check: no held-out fact in the build input\n")
                return 0
            except dossier.DossierError as exc:
                sys.stderr.write("dossier: %s\n" % exc)
                return 1
        if args.command == "world":
            from . import worldcli
            return worldcli.main(args, sys.stdout)
        if args.command == "board":
            from . import board
            return board.main(args, sys.stdout)
        if args.command == "trace-photo":
            from . import tracephoto
            return tracephoto.main(args, sys.stdout)
        if args.command == "fetch":
            from . import fetch
            return fetch.main(args, sys.stdout)
        if args.command == "footprints":
            from . import footprints
            try:
                doc, rep = footprints.place_file(args.world, args.data, dict(m.split("=", 1) for m in args.match),
                                                 key=args.key, source=args.source, band=args.band,
                                                 certainty=args.certainty, origin=args.origin,
                                                 yaw_offset=args.yaw_offset, source_title=args.source_title,
                                                 source_ref=args.source_ref, rights=args.rights, licence=args.licence,
                                                 ground=args.ground)
            except footprints.FootprintError as exc:
                sys.stderr.write("footprints: %s\n" % exc)
                return 1
            out = args.out or args.world
            _write(out, json.dumps(doc, indent=2, ensure_ascii=False) + "\n", args.force)
            for line in footprints.format_report(rep):
                sys.stdout.write(line + "\n")
            return 0
        if args.command == "new":
            text = json.dumps(starter(args.category, args.title), indent=2) + "\n"
            if args.output:
                _write(args.output, text, args.force)
            else:
                sys.stdout.write(text)
            return 0
        if args.command == "params":
            if args.list or not args.archetype:
                sys.stdout.write(params_mod.describe() + "\n")
                return 0
            doc = params_mod.template(args.archetype, args.variant)
            if args.seed is not None:
                doc = params_mod.vary(doc, args.seed)
            text = json.dumps(doc, indent=2) + "\n"
            if args.output:
                _write(args.output, text, args.force)
            else:
                sys.stdout.write(text)
            return 0
        if args.command == "terrain":
            from . import terrain as terrain_mod
            try:
                sc = terrain_mod.build(
                    args.dem, center=tuple(float(x) for x in args.center.split(",")) if args.center else None,
                    extent=args.extent, bbox=tuple(float(x) for x in args.bbox.split(",")) if args.bbox else None,
                    crs=args.crs, resolution=args.resolution, cls=args.cls, exaggeration=args.exaggeration,
                    title=args.title, source_title=args.source_title, source_ref=args.source_ref, rights=args.rights,
                    gpx=args.gpx, marks=args.mark, view_from=args.view_from,
                    emphasis=not args.plain and not args.into, real_scale=bool(args.into))
            except (terrain_mod.TerrainError, OSError, ValueError) as exc:
                sys.stderr.write("terrain: %s\n" % exc)
                return 1
            if args.into:
                if not (args.center and args.extent):
                    sys.stderr.write("terrain: --into needs --center and --extent (the building stands at the centre)\n")
                    return 1
                host, _ = diagnose_mod.parse_text(Path(args.into).read_text(encoding="utf-8"))
                if not isinstance(host, dict) or "parts" not in host:
                    sys.stderr.write("terrain: %s is not a scene\n" % args.into)
                    return 1
                merged = terrain_mod.plinth(host, sc)
                Path(args.into).write_text(json.dumps(merged, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
                sys.stdout.write("put the measured terrain under %s as its plinth (real scale)\n" % args.into)
                return 0
            if not args.output:
                sys.stderr.write("terrain: give --output (or --into)\n")
                return 1
            _write(args.output, json.dumps(sc, indent=1, ensure_ascii=False) + "\n", args.force)
            sys.stdout.write("wrote %s: %s\n" % (args.output, sc["subject"]["summary"]))
            return 0
        if args.command == "rounds":
            return _rounds(args)
        if args.command == "compare":
            from . import compare as compare_mod
            from . import trace as trace_mod
            doc, diags = diagnose_mod.parse_text(Path(args.scene).read_text(encoding="utf-8"))
            tdoc, tdiags = diagnose_mod.parse_text(Path(args.trace).read_text(encoding="utf-8"))
            if doc is None or tdoc is None:
                sys.stderr.write("compare: cannot read %s\n" % (args.scene if doc is None else args.trace))
                return 1
            try:
                result, picture = compare_mod.compare(doc, tdoc, args.view, args.fit)
            except (compare_mod.CompareError, trace_mod.TraceError, scene_mod.SceneError) as exc:
                sys.stderr.write("compare: %s\n" % exc)
                return 1
            if args.overlay:
                Path(args.overlay).write_bytes(picture)
            sys.stdout.write("%s view against %s: IoU %.3f (needs %.2f), outlines %.2f%% apart (of the view's %s; "
                             "needs <= %.1f%%)%s: %s\n" % (
                                 args.view, result["reference"], result["iou"], result["threshold"]["iou"],
                                 100 * result["edge"], args.fit, 100 * result["threshold"]["edge"],
                                 ", reference %s" % result["orientation"] if result["mirrored"] else "",
                                 "PASS" if result["pass"] else "not yet"))
            for w in result["warnings"]:
                sys.stdout.write("warning: %s\n" % w)
            if args.record:
                new = compare_mod.record(doc, result, tdoc)
                Path(args.scene).write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                sys.stdout.write("recorded in %s\n" % args.scene)
            return 0 if result["pass"] else 2
        if args.command == "loft-from-traces":
            from . import trace as trace_mod
            docs = {}
            for k in ("side", "top", "front"):
                path = getattr(args, k)
                if path:
                    docs[k], _ = diagnose_mod.parse_text(Path(path).read_text(encoding="utf-8"))
                    if docs[k] is None:
                        sys.stderr.write("loft-from-traces: cannot read %s\n" % path)
                        return 1
            try:
                res = trace_mod.stations(docs["side"], docs["top"], args.length, docs.get("front"), args.height,
                                         args.width, args.stations, args.nose_side, args.nose_top, args.sill)
            except trace_mod.TraceError as exc:
                sys.stderr.write("loft-from-traces: %s\n" % exc)
                return 1
            if args.out:
                _write(args.out, json.dumps(res, indent=1) + "\n", True)
            if args.into:
                sc, _ = diagnose_mod.parse_text(Path(args.into).read_text(encoding="utf-8"))
                part = next((p for p in (sc or {}).get("parts", []) if p.get("id") == args.part), None)
                if part is None:
                    sys.stderr.write("loft-from-traces: %s has no part %r\n" % (args.into, args.part))
                    return 1
                sc["parts"] = [p for p in sc["parts"] if p.get("id") not in set(args.drop)]
                for idf in (sc.get("authoring") or {}).get("identity", []):
                    idf["parts"] = [x for x in idf.get("parts", []) if x not in set(args.drop)]
                part["shape"] = res["loft"]
                part["at"] = [0, 0, 0]
                part.pop("rotate", None)
                part.update({k: v for k, v in res["part"].items()})
                have = {s_.get("id") for s_ in sc.get("sources", [])}
                sc.setdefault("sources", []).extend(src for src in res["sources"] if src["id"] not in have)
                Path(args.into).write_text(json.dumps(sc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            c = res["checks"]
            sys.stdout.write("%d stations; traced %.3f x %.3f x %.3f m (w x h x l)%s%s\n" % (
                len(res["loft"]["sections"]), res["size_m"][0], res["size_m"][1], res["size_m"][2],
                "; height %.0f%% of the documented" % (100 * c["height_ratio"]) if "height_ratio" in c else "",
                "; width %.0f%% of the documented" % (100 * c["width_ratio"]) if "width_ratio" in c else ""))
            return 0
        if args.command == "critique":
            from . import critic as critic_mod
            return _critique(args, critic_mod)
        if args.command == "globe":
            from . import globe as globe_mod
            try:
                sc = globe_mod.build(args.coastlines, title=args.title, source_title=args.source_title,
                                     source_ref=args.source_ref, rights=args.rights, graticule=args.graticule,
                                     tilt=not args.no_tilt, rpm=args.rpm)
            except globe_mod.GlobeError as exc:
                sys.stderr.write("globe: %s\n" % exc)
                return 1
            _write(args.output, json.dumps(sc, indent=1, ensure_ascii=False) + "\n", args.force)
            sys.stdout.write("wrote %s: %s\n" % (args.output, sc["subject"]["summary"]))
            return 0
        if args.command == "trace":
            from . import trace as trace_mod
            doc, diags = diagnose_mod.parse_text(Path(args.trace).read_text(encoding="utf-8"))
            if doc is None:
                sys.stderr.write("trace: %s\n" % "; ".join(d["message"] for d in diags))
                return 1
            try:
                result = trace_mod.fit(doc, args.fit, args.origin, args.points, trace_file=_project_path(args.trace, args.out))
            except trace_mod.TraceError as exc:
                sys.stderr.write("trace: %s\n" % exc)
                return 1
            text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
            if args.out:
                _write(args.out, text, True)
                sys.stdout.write("wrote %s: %d points, %.3f x %.3f m\n" % (args.out, len(result["profile"]), *result["size_m"]))
            else:
                sys.stdout.write(text)
            return 0
        if args.command == "trace-image":
            try:
                from . import runner
            except ImportError:
                sys.stderr.write("trace-image: not part of this package; use the full checkout (%s)\n" % product_mod.REPO)
                return 2
            try:
                return runner.run_trace_image(args, sys.stdout)
            except (runner.RunnerError, OSError) as exc:
                sys.stderr.write("trace-image: %s\n" % exc)
                return 2
        if args.command in ("author", "prompts"):
            try:
                importlib.import_module("." + ("runner" if args.command == "author" else "prompts"), __package__)
            except ImportError:
                sys.stderr.write("%s: not part of this package; use the full checkout (%s)\n" % (args.command, product_mod.REPO))
                return 2
        if args.command == "author":
            from . import runner
            try:
                return runner.run(args, sys.stdout)
            except runner.RunnerError as exc:
                sys.stderr.write("author: %s\n" % exc)
                return 2
        if args.command == "prompts":
            from . import prompts as prompts_mod
            for name in prompts_mod.write(args.out):
                sys.stdout.write("wrote %s\n" % Path(args.out, name))
            return 0
        if args.command == "expand":
            text = json.dumps(load(args.params), indent=2, ensure_ascii=False) + "\n"
            if args.output:
                _write(args.output, text, args.force)
            else:
                sys.stdout.write(text)
            return 0
        if args.command == "check" and args.scene != "-" and _is_world_file(args.scene):
            from . import world as world_mod
            report = world_mod.check(args.scene, shell=not getattr(args, "no_shell", False))
            from . import rounds as rounds_mod
            g = rounds_mod.gate(args.scene)
            if g["required"]:   # the final check: a masterpiece world is not finished before its rounds stop
                report["masterpiece"] = {k: g[k] for k in ("mode", "finished", "missing", "next", "subjects")}
            if args.json:
                sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
            else:
                st = report["stats"]
                if st:
                    sys.stdout.write("world: %d placements, %d parts, %d lines, %d triangles; %g x %g x %g m\n" % (
                        st["placements"], st["parts"], st["lines"], st["triangles"], *st["size_m"]))
                for d in report["diagnostics"]:
                    sys.stdout.write("%s %s: %s\n" % (d["severity"], d["path"], d["message"]))
                if st and not report["diagnostics"]:
                    sys.stdout.write("nothing overlaps, runs into what it stands in, or stands on nothing\n")
                sh = report.get("shell")
                if sh:
                    sys.stdout.write(("shell closure: not checked (%s)\n" % sh["error"]) if sh.get("error") else
                                     "shell closure: %d members and %d seams checked in %.1f s: %s%s\n" % (
                                         sh["members"], sh["seams"], sh["seconds"], "%d gap%s the outside sees into"
                                         % (sh["leaks"], "" if sh["leaks"] == 1 else "s") if sh["leaks"] else "closed",
                                         "; %d through declared openings" % sh["declared"] if sh["declared"] else ""))
            return _gated(args.scene, 0 if report["ok"] else 1, quiet=args.json, g=g)
        if args.command == "check":
            text = sys.stdin.read() if args.scene == "-" else Path(args.scene).read_text(encoding="utf-8")
            peek, _ = diagnose_mod.parse_text(text)
            other = {"construct-trace": "a trace: use it with construct trace, compare or loft-from-traces",
                     "construct-critique": "a critique: record it with construct critique",
                     "construct-rounds": "a rounds state: see it with construct rounds status"}.get(
                         (peek or {}).get("format") if isinstance(peek, dict) else None)
            if other:
                sys.stderr.write("check: %s is not a scene, it is %s\n" % (args.scene, other))
                return 1
            report = diagnose_mod.diagnose_text(text, base=None if args.scene == "-" else Path(args.scene).resolve().parent,
                                                verify_traces=getattr(args, "verify_traces", False),
                                                shell=not getattr(args, "no_shell", False))
            if getattr(args, "fit", False) and report.get("stats") is not None:
                from . import fit as fit_mod
                fitted = fit_mod.check(diagnose_mod.parse_text(text)[0] if not params_mod.is_params(
                    diagnose_mod.parse_text(text)[0]) else params_mod.expand(diagnose_mod.parse_text(text)[0]),
                    cells=max(40, min(600, args.cells)))
                for issue in fitted["issues"]:   # as every diagnostic: a code, a message and a hint
                    issue["hint"] = diagnose_mod.FIT_HINTS.get(issue["code"])
                report["fit"] = fitted
            from . import rounds as rounds_mod
            g = None if args.scene == "-" or getattr(args, "summary", False) else rounds_mod.gate(args.scene)
            if g and g["required"]:   # the final check: a masterpiece is not finished before its rounds stop
                report["masterpiece"] = {k: g[k] for k in ("mode", "finished", "missing", "next", "subjects")}
            if getattr(args, "summary", False):
                reasons = audit_mod.read_reasons(Path(args.scene).parent / "defects.md") if args.scene != "-" else {}
                sys.stdout.write(json.dumps(check_summary(report, reasons=reasons), ensure_ascii=False, separators=(",", ":")) + "\n")
            elif args.json:
                sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
            elif report["stats"] is not None:  # it compiled: the audit report, then anything left to fix
                scene, _ = diagnose_mod.parse_text(text)
                if params_mod.is_params(scene):
                    scene = params_mod.expand(scene)
                from . import export as export_mod   # the finish map beside it: its rules that never apply
                sys.stdout.write(audit_mod.format_report(audit_mod.audit(
                    scene, scene_mod.compile_scene(scene), base=Path(args.scene).resolve().parent,
                    verify_traces=getattr(args, "verify_traces", False),
                    materials=None if args.scene == "-" else export_mod.map_beside(args.scene))) + "\n")
                if report.get("shell") is not None:
                    sys.stdout.write("\n" + shell_text(report) + "\n")
                if not report["ok"]:
                    sys.stdout.write("\nhow to fix:\n" + report["repair_text"] + "\n")
                if report.get("fit") is not None:
                    sys.stdout.write("\n" + fit_mod.report(report["fit"]) + "\n")
            else:
                n = report["errors"]
                sys.stdout.write("invalid scene (%d problem%s)\n%s\n" % (n, "" if n == 1 else "s", report["repair_text"]))
            if not g:
                return 0 if report["ok"] else 1
            return _gated(args.scene, 0 if report["ok"] else 1, quiet=args.json, g=g)
        if args.command == "build":
            if getattr(args, "whole", False):
                from . import world as world_mod
                world_mod.WHOLE[0] = True
            _, report, text = build(args.scene, args.out, args.asset_root, args.v1, frame=args.frame,
                                    palette=args.palette, identity=args.identity, film=args.film,
                                    world_detail=args.world_detail, pieces=args.pieces)
            sys.stdout.write(text + "\nwrote %s\n" % Path(args.out, "construct.html"))
            return _gated(args.scene, 0 if report["ok"] else 1, Path(args.out))
        if args.command == "review":
            _, report, text = build(args.scene, args.out, args.asset_root, palette=args.palette, identity=args.identity)
            short = getattr(args, "summary", False)
            if short:   # a round's builder: one line for the audit (check --summary has the rest), not the report
                sys.stdout.write("audit: %s, %d errors, %d warnings\n" % ("PASS" if report["ok"] else "FAIL",
                                                                     len(report.get("errors") or []), len(report.get("warnings") or [])))
            else:
                sys.stdout.write(text + "\n")
            w, h = (int(x) for x in args.size.lower().split("x"))
            sheets = [s for s in args.sheets.split(",") if s]
            paths = render.review(page_in(args.out), str(Path(args.out, "review")), w, h, sheets=sheets)
            if short:
                sys.stdout.write("captured %d in %s: %s\n" % (len(paths), Path(args.out, "review"), ", ".join(Path(x).name for x in paths)))
            else:
                sys.stdout.write("captured:\n  %s\n" % "\n  ".join(paths))
            return 0 if report["ok"] else 1
        if args.command == "netlogo-compare":
            from . import netlogo as nl
            labels = [x.strip() for x in args.labels.split(",")] if args.labels else None
            try:
                sc = nl.compare([nl.read_run(r) for r in args.runs], args.view, labels, args.title, state=args.state)
            except nl.NetLogoError as exc:
                sys.stderr.write("netlogo-compare: %s\n" % exc)
                return 1
            _write(args.out, json.dumps(sc, separators=(",", ":"), ensure_ascii=False) + "\n", args.force)
            sys.stdout.write("wrote %s: %d runs side by side; build it as any scene\n" % (args.out, len(args.runs)))
            return 0
        if args.command == "netlogo-remark":
            from . import netlogo as nl
            try:
                sc = json.loads(Path(args.scene).read_text(encoding="utf-8"))
                marked = nl.remark(sc)
            except (OSError, ValueError, nl.NetLogoError) as exc:
                sys.stderr.write("netlogo-remark: %s\n" % exc)
                return 1
            _write(args.out or args.scene, json.dumps(sc, separators=(",", ":"), ensure_ascii=False) + "\n", args.force)
            sys.stdout.write("wrote %s: %d line part%s marked as drawn data, the data lock recomputed over them\n"
                             % (args.out or args.scene, len(marked), "" if len(marked) == 1 else "s"))
            return 0
        if args.command == "migrate-corners":
            try:
                text = Path(args.scene).read_text(encoding="utf-8")
                sc = json.loads(text)
                done = scene_mod.migrate_dev_corners(sc)
            except (OSError, ValueError, scene_mod.SceneError) as exc:
                sys.stderr.write("migrate-corners: %s\n" % exc)
                return 1
            # the file's own layout kept (indent, or compact), so the change is only the corners
            second = text.split("\n", 2)[1] if text.startswith("{\n") else None
            indent = len(second) - len(second.lstrip(" ")) if second else None
            out = (json.dumps(sc, indent=indent, ensure_ascii=False) if indent
                   else json.dumps(sc, separators=(",", ":"), ensure_ascii=False)) + "\n"
            _write(args.out or args.scene, out, args.force)
            sys.stdout.write("wrote %s: corners in %d tube%s%s\n" % (args.out or args.scene, len(done),
                             "" if len(done) == 1 else "s", "".join("\n  %s %s" % (i, c) for i, c in done)))
            return 0
        if args.command == "netlogo-plates":
            from . import netlogo as netlogo_mod, plates
            try:
                at = [int(x) for x in args.at.split(",")] if args.at else None
            except ValueError:
                sys.stderr.write("netlogo-plates: --at takes ticks, e.g. 0,20,68,300\n")
                return 1
            try:
                run = netlogo_mod.read_run(args.run)
                r = plates.write(run, args.out, args.format, recording=args.run, count=args.plates, at=at,
                                 size=args.size, title=args.title, state=args.state, tall=args.tall == "true")
            except (plates.PlatesError, netlogo_mod.NetLogoError, OSError) as exc:
                sys.stderr.write("netlogo-plates: %s\n" % exc)
                return 1
            sys.stdout.write("wrote %d plates (ticks %s), 2 pins, sleeves and KEY.md to %s: %s x %s mm plates, a "
                             "stack %s mm tall%s\n" % (len(r["plates"]), ", ".join(str(p["tick"]) for p in r["plates"]),
                                                       args.out, r["size_mm"][0], r["size_mm"][1], r["stack_mm"],
                                                       "; tall dots: %s %s" % (r["state"], args.tall) if r["state"] else ""))
            return 0 if r["watertight"] else 1
        if args.command == "netlogo-film":
            from . import runfilm
            if not (args.out or args.blend):
                sys.stderr.write("netlogo-film: --out film.mp4, --blend film.blend, or both\n")
                return 1
            try:   # read it here first: a bad recording is refused without starting Blender
                runfilm.parse(args.run)
            except (ValueError, KeyError, TypeError) as exc:
                sys.stderr.write("netlogo-film: %s\n" % exc)
                return 1
            blender = runfilm.find_blender(args.blender)
            if not blender:
                sys.stderr.write("netlogo-film: Blender was not found; install it (blender.org) or pass --blender PATH "
                                 "(or set CONSTRUCT_BLENDER)\n")
                return 1
            job = {"root": str(Path(__file__).resolve().parent.parent), "run": str(Path(args.run).resolve()),
                   "out": args.out and str(Path(args.out).resolve()), "blend": args.blend and str(Path(args.blend).resolve()),
                   "size": args.size, "start": args.start, "seconds": args.seconds, "samples": args.samples,
                   "trail": args.trail}
            code = ("import sys, json; a = json.loads(sys.argv[sys.argv.index('--') + 1]); sys.path.insert(0, a.pop('root'))\n"
                    "from construct_hologram import runfilm\n"
                    "f = runfilm.render(**a); print('CONSTRUCT-FILM %d %d' % f)\n")
            r = subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", code, "--",
                                json.dumps(job)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env=procenv.minimal())
            done = next((ln for ln in r.stdout.splitlines() if ln.startswith("CONSTRUCT-FILM ")), None)
            if r.returncode or not done:
                tail = (r.stderr or r.stdout).strip().splitlines()[-6:]
                sys.stderr.write("netlogo-film: Blender failed:\n%s\n" % "\n".join(tail))
                return 1
            first, last = (int(x) for x in done.split()[1:])
            for path, what in ((args.blend, "the film's scene: open it in Blender with the Construct add-on and press play"),
                               (args.out, "the film")):
                if path:
                    sys.stdout.write("wrote %s: %s (frames %d to %d)\n" % (path, what, first, last))
            return 0
        if args.command in ("netlogo", "netlogo-instrument"):
            from . import netlogo as nl
            try:
                if args.command == "netlogo-instrument":
                    src = Path(args.model)
                    patches = None
                    if args.patches:
                        rep_, _, every = args.patches.rpartition(":")
                        patches = (rep_, int(every)) if rep_ and every.isdigit() else (args.patches, 1)
                    model, xml = nl.instrument(src.read_text(encoding="utf-8"), args.title, args.run_file,
                                               [t.strip() for t in args.turtles.split(",") if t.strip()],
                                               [r.strip() for r in args.reporters.split(";") if r.strip()],
                                               patches, args.every, args.seed, args.ticks, args.no_turtles,
                                               args.setup, args.go)
                    out = Path(args.out)
                    out.mkdir(parents=True, exist_ok=True)
                    target = out / (src.stem + "-construct.nlogox")
                    target.write_text(model, encoding="utf-8")
                    shutil.copyfile(nl.NLS, out / "construct.nls")
                    (out / "construct-experiment.xml").write_text(xml, encoding="utf-8")
                    run_with = [html.unescape(re.search(r"<%s>(.*?)</%s>" % (k, k), xml, re.S).group(1)) for k in ("setup", "go")]
                    run_with = ["; ".join(ln.strip() for ln in c.splitlines()
                                          if ln.strip() and not ln.strip().startswith(("construct-", "random-seed")))
                                for c in run_with]
                    sys.stdout.write("wrote %s, construct.nls and construct-experiment.xml in %s\n"
                                     "Run it in NetLogo (setup: %s; go: %s), or headless:\n"
                                     "  NetLogo_Console --headless --model \"%s\" --setup-file \"%s\" "
                                     "--experiment construct --threads 1\n"
                                     "then: construct netlogo %s --view VIEW --out scene.json\n"
                                     "  (VIEW: space-time for moving agents, network-time --state VAR for spreading "
                                     "on a network,\n   phase for two reporters in a cycle, field for patches; "
                                     "docs/NETLOGO.md)\n"
                                     % (target.name, out, run_with[0], run_with[1], target, out / "construct-experiment.xml",
                                        out / args.run_file))
                    return 0
                if args.view == "auto":
                    run_auto = nl.read_run(args.run)
                    picked, _, why = nl.choose_view(run_auto)
                    if picked == "field":
                        try:
                            nl.scene_from_run(run_auto, "field")
                        except nl.NetLogoError:
                            picked, _, why = nl.choose_view(run_auto, exclude=("field",))
                            why += "; the patches changed all at once"
                    sys.stdout.write("view: %s (%s)\n" % (picked, why))
                scene = nl.scene_from_run(nl.read_run(args.run), args.view, args.title, state=args.state, x=args.x,
                                          z=args.z, change=args.change, max_agents=args.max_agents,
                                          time=args.time, smooth=args.smooth, levels=args.levels,
                                          resolution=args.resolution, solid=args.solid, window=args.window,
                                          landmarks=args.landmarks, colors=args.colors)
                win = next((f for f in scene["facts"] if f["key"] == "window"), None)
                if win:
                    sys.stdout.write("window: %s (%s)\n" % (win["value"], win["note"].split(":")[0].lower()))
                run_data = nl.read_run(args.run)
                if args.art:
                    scene = nl.apply_art(scene, json.loads(Path(args.art).read_text(encoding="utf-8")))
            except (nl.NetLogoError, json.JSONDecodeError) as exc:
                sys.stderr.write("netlogo: %s\n" % exc)
                return 1
            text = json.dumps(scene, separators=(",", ":"), ensure_ascii=False) + "\n"   # data: compact
            _write(args.out, text, args.force)
            if args.csv:
                _write(args.csv, nl.counts_csv(run_data), args.force)
            if args.materials_out or args.glb:
                mats = nl.materials_from_run(run_data, scene)
                if args.materials_out:
                    _write(args.materials_out, json.dumps(mats, indent=1) + "\n", args.force)
                if args.glb:
                    from . import export as export_mod
                    export_mod.export(scene, args.glb, wire="tubes", materials=mats)
                    sys.stdout.write("wrote %s: the 3D model (tubes, solids, the run's colours)\n" % args.glb)
            g = scene_mod.compile_scene(scene)
            sys.stdout.write("wrote %s: %s, %d parts, %d lines, %d triangles\n"
                             % (args.out, args.view, len(scene["parts"]), g["counts"]["lines"], g["counts"]["triangles"]))
            return 0
        if args.command == "export" and (args.format or Path(args.out).suffix.lower().lstrip(".")) in ("fbx", "usd", "usdz"):
            # FBX and USD: the glTF made here, carried over by Blender (its importer keeps the parts, materials and
            # the open animation)
            import argparse as _ap   # (tempfile is the module's own: a local import would shadow it in all of run)
            from . import export as export_mod
            fmt = args.format or Path(args.out).suffix.lower().lstrip(".")
            with tempfile.TemporaryDirectory() as tmp:
                inner = _ap.Namespace(**dict(vars(args), out=str(Path(tmp, "model.glb")), format="glb"))
                code = globals()["run"](inner)   # `run` is also a local name further down
                if code:
                    return code
                try:
                    s = export_mod.via_blender(Path(tmp, "model.glb"), args.out, fmt)
                except export_mod.ExportError as exc:
                    sys.stderr.write("export: %s\n" % exc)
                    return 1
            sys.stdout.write("wrote %s (%s, %d KB, through Blender)\n" % (args.out, fmt.upper(), s["bytes"] // 1024))
            return 0
        if args.command == "export" and _is_world_file(args.scene):
            from . import world as world_mod, export as export_mod
            world_mod.WHOLE[0] = bool(getattr(args, "whole", False))
            try:
                s = world_mod.export(args.scene, args.out, args.format, args.wire, args.pose, args.materials,
                                     args.merge, args.colliders, {None: False, "loose": True}.get(args.pieces, args.pieces),
                                     period=args.period)
            except (world_mod.WorldError, export_mod.ExportError, scene_mod.SceneError) as exc:
                sys.stderr.write("export: %s\n" % exc)
                return 1
            anims = ", ".join(s.get("animations", [])[:8]) or "none"
            sys.stdout.write("wrote %s: a world of %d constructs, %d parts, %d triangles, %d edges%s\n"
                             % (", ".join(s["files"]), s["placements"], s["parts"], s["triangles"], s["edges"],
                                "; animations: " + anims + (" …" if len(s.get("animations", [])) > 8 else "")
                                if s["format"] == "glb" else ""))
            _artwork_lines(s)
            return 0
        if args.command == "export":
            from . import export as export_mod
            try:
                s = export_mod.export(state(args), args.out, args.format, args.wire, args.pose, args.materials or export_mod.map_beside(args.scene),
                                      args.frame, args.wire_radius, args.merge, args.colliders,
                                      {None: False, "loose": True}.get(args.pieces, args.pieces), args.quality,
                                      args.asset_root or str(Path(args.scene).resolve().parent))
            except export_mod.ExportError as exc:
                sys.stderr.write("export: %s\n" % exc)
                return 1
            anims = ", ".join(s.get("animations", [])) or "none"
            sys.stdout.write("wrote %s: %d parts, %d triangles, %d edges%s\n"
                             % (", ".join(s["files"]), s["parts"], s["triangles"], s["edges"],
                                "; animations: " + anims if s["format"] == "glb" else ""))
            q = s["quality"]
            if q["triangles"]:
                sys.stdout.write("  triangles: %.0f%% thin (an angle under 10 degrees), %.0f%% fair (under 20)%s\n" % (
                    100 * q["thin_share"], 100 * q["fair_share"], "" if args.quality else "; --quality shows where"))
            if s.get("quads"):
                sys.stdout.write("  %d quads, positions shared: ready to subdivide\n" % s["quads"])
            _artwork_lines(s)
            return 0
        if args.command in ("print", "kit", "freecad") and _is_world_file(args.scene):
            raise scene_mod.SceneError(
                "%s makes one construct, not a world: print each member from its own project (with --period, the "
                "period the world shows it in), or export the world whole: `construct export %s --period <id> --out "
                "world.glb`" % (args.command, args.scene))
        if args.command == "print":
            from . import printing
            pr = printing.PRINTERS.get(args.printer or "desktop")
            try:
                bed = tuple(float(x) for x in args.bed.lower().split("x")) if args.bed else pr["bed"]
                if len(bed) != 3:
                    raise ValueError
            except ValueError:
                sys.stderr.write("print: --bed WxDxH in mm, e.g. 250x210x220\n")
                return 1
            if args.printers:
                try:
                    rows = printing.printers(state(args), lines=args.lines, wall=args.wall)
                except printing.PrintError as exc:
                    sys.stderr.write("print: %s\n" % exc)
                    return 1
                sys.stdout.write("the largest print on each printer class (parts: kept / thickened / lost, an estimate "
                                 "from each part's size)\n")
                for r in rows:
                    sys.stdout.write("  %-8s %-7s %s mm, voxel %g mm%s; real features under ~%g mm lost; parts %d / %d / %d"
                                     "  (%s)\n" % (r["printer"], r["scale"], " x ".join("%g" % x for x in r["size_mm"]),
                                                   r["detail_mm"], " (the grid's limit)" if r["limited_by_grid"] else "",
                                                   r["smallest_real_mm"], r["kept"], r["thickened"], r["lost"], r["label"]))
                return 0
            if not args.out:
                sys.stderr.write("print: --out FILE.stl or FILE.3mf (or --printers to compare printers)\n")
                return 1
            try:
                r = printing.write(state(args), args.out, args.format,
                                   size=printing.SIZE_MM if args.size is None else args.size, scale=args.scale, fit=args.fit,
                                   detail=args.detail if args.detail is not None else
                                   (pr["detail"] if args.printer else printing.DETAIL_MM),
                                   wall=args.wall if args.wall is not None else
                                   (pr["wall"] if args.printer else printing.WALL_MM), join=args.join,
                                   lines=args.lines, bed=bed, coarsen=bool(args.printer or args.fit), exact=args.exact)
            except printing.PrintError as exc:
                sys.stderr.write("print: %s\n" % exc)
                return 1
            sys.stdout.write("wrote %s: %s mm at %s, %d triangles\n" % (
                r["files"][0], " x ".join("%g" % x for x in r["size_mm"]), r["scale"], r["triangles"]))
            for line in printing.notes(r):
                sys.stdout.write("  %s\n" % line)
            return 0 if r["watertight"] else 1
        if args.command == "kit":
            from . import kit as kit_mod
            if args.critic:
                sys.stdout.write(kit_mod.CRITIC + "\n")
                return 0
            try:
                bed = tuple(float(x) for x in args.bed.lower().split("x")) if args.bed else \
                    __import__("construct_hologram.printing", fromlist=["PRINTERS"]).PRINTERS[args.printer or "desktop"]["bed"]
                from . import export as _export
                mats = args.materials or (str(_export.map_beside(args.scene)) if _export.map_beside(args.scene) else None)
                progress = lambda m: sys.stderr.write(m + "\n")   # a building's kit takes many minutes: say where it is
                k = kit_mod.make(state(args), scale=args.scale, size=args.size, detail=args.detail, plan=args.plan,
                                 materials=mats, bed=bed, log=progress)
                kit_mod.write(k, args.out, only=args.only, log=progress)
            except (kit_mod.KitError, export_errors(), ValueError) as exc:
                sys.stderr.write("kit: %s\n" % exc)
                return 1
            c = k["report"]["counts"]
            sys.stdout.write("wrote %s: %s on %s, %s, at %s (%s mm)\n" % (
                args.out, kit_mod.counted(c["pieces"], "piece"), kit_mod.counted(c["plates"], "plate"),
                kit_mod.counted(c["steps"], "step"), k["scale"], " x ".join("%g" % x for x in k["size_mm"])))
            for prob in k["report"]["problems"]:
                sys.stdout.write("  %s\n" % prob["message"])
            return 0 if k["report"]["ok"] else 1
        if args.command == "freecad":
            from . import freecad
            out = Path(args.out)
            is_step = out.suffix.lower() in (".step", ".stp")
            if not is_step and out.suffix.lower() != ".fcstd":
                sys.stderr.write("freecad: --out FILE.FCStd or FILE.step\n")
                return 1
            try:
                r = freecad.make(state(args), fcstd=None if is_step else out, step=out if is_step else args.step,
                                 freecad=args.freecad, exact=not args.facets)
            except freecad.FreeCADError as exc:
                sys.stderr.write("freecad: %s\n" % exc)
                return 1
            sys.stdout.write("wrote %s: %d named parts, %d joint%s\n" % (", ".join(r["files"]), r["parts"], r["joints"],
                                                                         "" if r["joints"] == 1 else "s"))
            if r.get("exact"):
                sys.stdout.write("  true shapes (exact solids, splines, NURBS): %d of %d parts\n" % (len(r["exact"]), r["parts"]))
            if r.get("faceted"):
                sys.stdout.write("  faceted, the true shape did not match the construct: %s\n" % printing_list(r["faceted"]))
            if r["surfaces"]:
                sys.stdout.write("  surfaces, not solids (open in the construct): %s\n" % printing_list(r["surfaces"]))
            if r["left_out"]:
                sys.stdout.write("  drawn only in lines, left out: %s\n" % printing_list(r["left_out"]))
            if r["invalid"]:
                sys.stdout.write("  FreeCAD found these shapes invalid: %s\n" % printing_list(r["invalid"]))
            return 0 if not r["invalid"] else 1
        if args.command == "audio":
            from . import film_audio
            try:
                n = film_audio.features(args.music, args.voice, args.fps, args.out, args.scale)
            except (FileNotFoundError, subprocess.CalledProcessError) as exc:
                sys.stderr.write("audio: %s\n" % (exc if isinstance(exc, FileNotFoundError) else
                                                   "ffmpeg could not read %s" % args.music))
                return 1
            sys.stdout.write("wrote %s (%d frames at %d fps)\n" % (args.out, n, args.fps))
            return 0
        if args.command == "video":
            out = Path(args.out)
            seconds = args.seconds if args.seconds is not None else (args.assembly + 3.0 if args.assembly else 12.0)
            # film mode is embedded only when a film option asks for it; otherwise the stock page
            film = bool(args.audio or args.assembly or args.camera == "steady" or args.reactivity is not None)
            with tempfile.TemporaryDirectory(prefix="hologram-video-") as tmp:
                build(args.scene, tmp, args.asset_root, palette=args.palette, identity=args.identity, film=film)
                w, h = (int(x) for x in args.size.lower().split("x"))
                extra = {}
                if args.audio:  # the features travel beside the page, which fetches them
                    shutil.copyfile(args.audio, Path(tmp, "audio.json"))
                    extra["audio"] = "audio.json"
                if args.assembly:
                    extra["assembly"] = "%.3f" % args.assembly
                if args.camera != "tour":
                    extra["camera"] = args.camera
                if args.reactivity is not None:
                    extra["reactivity"] = "%g" % args.reactivity
                if getattr(args, "period", None):   # a historical construct or world filmed in one period
                    extra["period"] = args.period
                render.frames(page_in(tmp), str(Path(tmp, "frames")), seconds, args.fps,
                              args.start, w, h, view=args.view, extra=extra)
                out.parent.mkdir(parents=True, exist_ok=True)
                render.encode_video(str(Path(tmp, "frames")), str(out), args.fps, sound=args.sound,
                                    sound_start=args.start)
            sys.stdout.write("wrote %s\n" % out)
            return 0
    except (scene_mod.SceneError, rounds.RoundsError) as exc:
        sys.stderr.write("error: %s\n" % exc)
        return 1
    except render.CaptureError as exc:
        sys.stderr.write("capture unavailable: %s\n" % exc)
        return 2
    return 1
