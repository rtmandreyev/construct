"""`construct world`: a world assembled from the command line, the same operations as the Hermes construct_world tool.

A world is a folder of its own: world.json (the placements) and constructs/<name>/ (a copy of each construct it
places, so the world travels whole and a change to the original never moves it by surprise). Every change is
validated, compiled and audited before it is written (a placement that cannot stand where it was put is refused),
and the world as it was is kept in edits/, so `undo` takes the last change back. Build it with `construct build
<folder>/world.json`. Hosts with a command tool (MCP clients with a shell, Claude Code, Codex, Antigravity) run these
as `construct world <op> ...`.
"""

import json
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from . import world as w

OPS = ("new", "place", "move", "remove", "list", "view", "record", "refresh", "undo", "schedule")
SOURCE = ".source.json"   # beside each copy: what it was copied from, for refresh
VIEW_KEYS = ("label", "target", "yaw", "pitch", "distance")
NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
MAX_BATCH = 64


class WorldCliError(Exception):
    pass


def _slug(text, n=40):
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:n].strip("-")
    return s or "construct"


def _stamp():
    return time.strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]


def _write_json(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _source(name):
    """A construct to place, by path: a scene (or parameter document), a world.json, or a folder holding one (a
    project). Returns (key, scene path, material map or None)."""
    p = Path(name).expanduser()
    if p.is_dir():
        for cand in ("world.json", "scene.json", "scene.params.json"):
            if (p / cand).is_file():
                p = p / cand
                break
        else:
            info = p / "project.json"
            scene = None
            if info.is_file():
                try:
                    scene = json.loads(info.read_text(encoding="utf-8")).get("scene")
                except (OSError, ValueError, AttributeError):
                    scene = None
            if not (isinstance(scene, str) and (p / scene).is_file()):
                raise WorldCliError("%s holds no world.json or scene.json" % name)
            p = p / scene
    if not p.is_file():
        raise WorldCliError("no construct at %s: give a scene's path, a world.json or a folder holding one" % name)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WorldCliError("%s is not JSON: %s" % (name, exc))
    if not isinstance(doc, dict) or not (doc.get("parts") or doc.get("archetype") or doc.get("format")):
        raise WorldCliError("%s is not a Construct scene, parameter document or world" % name)
    key = doc.get("id") if isinstance(doc.get("id"), str) and doc["id"].strip() else \
        (p.parent.name if p.name in ("scene.json", "world.json", "scene.params.json") else p.stem)
    maps = p.with_name(re.sub(r"(\.params)?\.json$", "", p.name) + ".materials.json")
    return _slug(key, 60), p, (maps if maps.is_file() and p.name != "world.json" else None)


def _copy_scene(src, dst):
    """A scene and the artwork files it names by relative path (never a path that leaves its folder)."""
    doc = json.loads(src.read_text(encoding="utf-8"))
    shutil.copyfile(src, dst)
    base = src.parent.resolve()
    paths = [a.get("path") for a in doc.get("assets", []) if isinstance(a, dict)]
    if isinstance(doc.get("artwork"), dict):
        paths += [a.get("path") for a in doc["artwork"].values() if isinstance(a, dict)]
    for rel in paths:
        if not isinstance(rel, str) or Path(rel).is_absolute():
            continue
        f = (base / rel).resolve()
        if base in f.parents and f.is_file() and f.stat().st_size <= 32 * 1024 * 1024:
            (dst.parent / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dst.parent / rel)


def _copy_in(dest, scene, maps):
    dest.mkdir(parents=True, exist_ok=True)
    if scene.name == "world.json":   # a world placed in a world (a building in a district): it comes whole
        shutil.copytree(scene.parent, dest, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("builds", "exports", "review", "work", "edits", "films", "stills",
                                                      "rounds", "checkpoints"))
        return
    _copy_scene(scene, dest / ("scene.params.json" if scene.name.endswith(".params.json") else "scene.json"))
    if maps is not None:
        shutil.copyfile(maps, dest / "scene.materials.json")


def _read_source(dest):
    try:
        rec = json.loads((dest / SOURCE).read_text(encoding="utf-8"))
        return rec if isinstance(rec, dict) and isinstance(rec.get("construct"), str) else None
    except (OSError, ValueError):
        return None


def _kind(dest):
    for k in ("world.json", "scene.json", "scene.params.json"):
        if (dest / k).is_file():
            return k
    return None


def open_warnings(scene):
    """The solid-view and opening warnings open without a reason on a building about to come into a world (finding
    51): each fixed, or given a reason in defects.md beside its scene. [] for a world, a scene that does not load (the
    world's own check names it) or anything that is not architecture. The one rule the command line, the Hermes world
    tool and the Desktop's place by hand share."""
    from . import audit, studio
    if Path(scene).name == "world.json":
        return []
    try:
        doc = studio.load(str(scene))
    except Exception:   # noqa: BLE001 (the world's own check names a construct that does not load)
        return []
    if (doc.get("subject") or {}).get("category") != "architecture":
        return []
    return audit.open_solid_view(doc, audit.read_reasons(Path(scene).parent / "defects.md"))


def not_placed(name, rows):
    """A refusal's text: what is open on `name`, each warning with its part and its fix, and how to give a reason."""
    from . import audit
    return "%s is not placed: %s." % (name, audit.gate_text(rows, "defects.md beside its scene"))


def _accepted(scene, accept=None, log=None):
    """A building comes into a world only with its solid view answered (finding 51): every solid-view or opening
    warning fixed, or given a reason in defects.md beside it. Raises WorldCliError with what is open, unless the
    owner overrides it (`accept`: their reason, kept in the world's authoring.accepted_open_warnings via `log`)."""
    rows = open_warnings(scene)
    if rows and accept:
        log.append({"construct": Path(scene).parent.name or str(scene), "warnings": ["%s %s" % (w["code"], w["part"])
                    for w in rows], "why": accept, "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        return
    if rows:
        raise WorldCliError(not_placed(Path(scene).parent.name or str(scene), rows))


def _bring(folder, name, accept=None, log=None):
    """Copy a construct into the world (constructs/<key>/), once per source; the placement's `construct` path."""
    key, scene, maps = _source(name)
    origin = str(scene.resolve())
    base, n = key, 2
    while True:
        dest = folder / "constructs" / key
        if not dest.exists():
            break
        rec = _read_source(dest)
        if rec and rec.get("origin") == origin and _kind(dest):
            return "constructs/%s/%s" % (key, _kind(dest))
        key, n = "%s-%d" % (base, n), n + 1
    _accepted(scene, accept, log)
    _copy_in(dest, scene, maps)
    _write_json(dest / SOURCE, {"construct": name, "origin": origin, "copied": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return "constructs/%s/%s" % (key, _kind(dest))


def _vec(text, flag):
    try:
        v = [float(x) for x in str(text).replace(" ", "").split(",")]
    except ValueError:
        v = []
    if len(v) != 3:
        raise WorldCliError("%s is x,y,z in metres (three numbers, comma separated)" % flag)
    return v


def _fields(args, p):
    """The placement keys a command line sets (a placement given as JSON in a batch file passes through as it is)."""
    if getattr(args, "at", None) is not None:
        p["at"] = _vec(args.at, "--at")
    if getattr(args, "rotate", None) is not None:
        p["rotate"] = _vec(args.rotate, "--rotate")
    for k in ("yaw", "scale"):
        if getattr(args, k, None) is not None:
            p[k] = float(getattr(args, k))
    for k in ("on", "note", "label"):
        v = getattr(args, k, None)
        if v is not None:
            if v == "" and k == "on":
                p.pop("on", None)
            else:
                p[k] = v
    if getattr(args, "floating", None) is not None:
        p["floating"] = args.floating == "true"
    pm = getattr(args, "period_map", None)
    if pm:
        out = dict(p.get("period_map") or {})
        for item in pm:
            k, sep, v = item.partition("=")
            if not sep or not k or not v:
                raise WorldCliError("--period-map is WORLD_PERIOD=MEMBER_PERIOD (repeat it per period)")
            out[k] = v
        p["period_map"] = out
    return p


def check(doc, folder, surfaces_of=None):
    """The world as it would stand: {"errors"} when it is not valid or cannot be built, else its placements, the
    audit's counts, warnings and notes, and for `surfaces_of` where things can stand on that placement."""
    errors = w.validate(doc)
    if errors:
        return {"errors": errors[:12]}
    try:
        g = w.compile_world(doc, str(folder), None)
    except w.WorldError as exc:
        return {"errors": [str(exc)]}
    report = w.audit(doc, g)
    rows = []
    for r in g["world"]["placements"]:
        row = {"id": r["id"], "title": r["title"], "at": r["at"], "yaw": r["yaw"]}
        for k in ("on", "scale", "floating", "note", "angular_deg"):
            if k in r and not (k == "scale" and abs(r["scale"] - 1) < 1e-9):
                row[k] = r[k]
        box = w._wbox(g, r["id"])
        if box[0]:
            row["size_m"] = [round(box[1][k] - box[0][k], 3) for k in range(3)]
            row["bottom_y"] = round(box[0][1], 3)
        rows.append(row)
    out = {"title": doc.get("title"), "placements": rows, "counts": dict(report["counts"]),
           "errors_audit": [x["message"] for x in report["errors"]][:20],
           "warnings": [x["message"] for x in report["warnings"]][:20], "notes": report["info"]["notes"][:10]}
    if surfaces_of:
        tops = []
        for part in g["parts"]:
            if part.get("placement") != surfaces_of:
                continue
            for b in part["instances"][:1]:
                dx, dy, dz = (b["max"][k] - b["min"][k] for k in range(3))
                if dy < 0.6 * min(dx, dz) and dx * dz > 0.05:
                    tops.append((dx * dz, part["id"], round(b["max"][1], 3), [round(dx, 2), round(dz, 2)]))
        tops.sort(reverse=True)
        out["surfaces"] = [{"on": i, "top_y": y, "size_xz_m": s} for _, i, y, s in tops[:24]]
    return out


def _load(folder):
    path = folder / "world.json"
    if not path.is_file():
        raise WorldCliError("%s is not a world (no world.json); start one with `construct world new`" % folder)
    try:
        return path, json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise WorldCliError("world.json is not JSON: %s" % exc)


def _save(path, doc, folder, op, placement, surfaces_of=None):
    """Check, keep the world as it was (edits/<id>-before.json, logged in edits/log.jsonl), write."""
    res = check(doc, folder, surfaces_of)
    if res.get("errors"):
        raise WorldCliError("the world would not be valid (nothing written):\n" + "\n".join(res["errors"]))
    if path.is_file():
        stamp = _stamp()
        (folder / "edits").mkdir(exist_ok=True)
        shutil.copyfile(path, folder / "edits" / ("%s-before.json" % stamp))
        with open(folder / "edits" / "log.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": stamp, "op": op, "by": "cli", "placement": placement}) + "\n")
    _write_json(path, doc)
    return res


def _members_arg(text):
    """--members: a JSON list, a JSON file, or names separated by commas."""
    if text is None:
        return None
    t = text.strip()
    got = _json_arg(t, "--members") if t.startswith("[") or (t.endswith(".json") and Path(t).expanduser().is_file()) \
        else [x.strip() for x in t.split(",") if x.strip()]
    if not isinstance(got, list) or not all(isinstance(x, str) and x.strip() for x in got):
        raise WorldCliError("--members is the world's planned member projects: names beside the world (or paths), "
                            "comma separated or a JSON list")
    return got


MODES = ("fast", "masterpiece", "timeboxed", "unbounded")


def _mode(doc, mode=None, judged=None, why=None):
    """--mode and --judged: the mode the world was asked for, a recorded fact the masterpiece gate reads (rounds.gate).
    A rounds mode is lowered only with the owner's words (--accept-mode-change), kept in authoring.mode_changes."""
    from . import tiers
    auth = doc.setdefault("authoring", {})
    if mode is not None:
        if mode not in MODES:
            raise WorldCliError("--mode is fast, masterpiece, timeboxed or unbounded")
        was = auth.get("mode")
        if was in tiers.ROUNDS and mode != was:
            if not why or len(why.strip()) < 8:
                raise WorldCliError("the world was asked for in %s mode: only the owner changes that, in words "
                                    "(--accept-mode-change \"WHY\"); an agent never lowers it on its own" % was)
            auth.setdefault("mode_changes", []).append({"from": was, "to": mode, "why": why.strip()[:400],
                                                        "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        auth["mode"] = mode
    if judged is not None:
        names = [x.strip() for x in judged.split(",") if x.strip()]
        if names == ["all"]:
            auth["judged"] = "all"
        elif names:
            auth["judged"] = list(dict.fromkeys(names))
        else:
            auth.pop("judged", None)
    if not auth:
        doc.pop("authoring")


def _record(doc, approach=None, sources=None, members=None):
    if members is not None:   # the world's plan: projects built for it, not placed yet (a pack carries them)
        auth = doc.setdefault("authoring", {})
        if members:
            auth["members"] = list(dict.fromkeys(x.strip() for x in members))
        else:
            auth.pop("members", None)
    if approach is not None:
        if not isinstance(approach, dict):
            raise WorldCliError("--approach is JSON {mode: \"standard\" (a world) or \"measured\" (a measured world), "
                                "place?, date?, fast?, data?, note?}")
        auth = doc.setdefault("authoring", {})
        auth["approach"] = dict(auth.get("approach") or {}, **approach)
    if sources is not None:
        if not isinstance(sources, list) or not all(isinstance(x, dict) and isinstance(x.get("id"), str) for x in sources):
            raise WorldCliError("--sources is a JSON list of {id, kind, title, rights, ref?, date?, licence?, credit?}")
        have = doc.setdefault("sources", [])
        for x in sources:
            i = next((k for k, y in enumerate(have) if y.get("id") == x["id"]), None)
            if i is None:
                have.append(dict(x))
            else:
                have[i] = dict(x)


def _json_arg(text, flag):
    if text is None:
        return None
    p = Path(text).expanduser()
    try:
        raw = p.read_text(encoding="utf-8") if not text.lstrip().startswith(("{", "[")) and p.is_file() else text
        return json.loads(raw)
    except (OSError, ValueError) as exc:
        raise WorldCliError("%s is JSON, or a JSON file's path: %s" % (flag, exc))


def _unique(doc, pid):
    base, n = pid, 2
    while any(p["id"] == pid for p in doc["placements"]):
        pid, n = "%s-%d" % (base, n), n + 1
    return pid


def run(args):
    """One world operation; the result as a dict (what the command line prints)."""
    op = args.op
    folder = Path(args.folder).expanduser()
    accept = getattr(args, "accept_open_warnings", None)   # the owner's override, never an agent's own choice
    if accept is not None and len(accept.strip()) < 8:
        raise WorldCliError("--accept-open-warnings takes the owner's reason, in words")
    log = []

    def logged(doc):
        if log:
            doc.setdefault("authoring", {}).setdefault("accepted_open_warnings", []).extend(log)
    if op == "new":
        if (folder / "world.json").exists():
            raise WorldCliError("%s already holds a world.json; change it with place, move or remove" % folder)
        if not args.title or len(args.title) > 120:
            raise WorldCliError("a new world needs --title (at most 120 characters)")
        if not args.construct:
            raise WorldCliError("a new world starts from a construct to hold the rest (--construct: a scene, a world or "
                                "a folder holding one): a house, a street, a plinth, a terrain")
        folder.mkdir(parents=True, exist_ok=True)
        doc = {"format": "construct-world", "version": 1, "id": _slug(args.title, 64), "title": args.title.strip(),
               "placements": []}
        if args.summary:
            doc["summary"] = args.summary[:400]
        _record(doc, _json_arg(args.approach, "--approach"), _json_arg(args.sources, "--sources"),
                _members_arg(getattr(args, "members", None)))
        _mode(doc, getattr(args, "mode", None), getattr(args, "judged", None))
        made = not (folder / "constructs").exists()
        try:
            rel = _bring(folder, args.construct[0], accept, log)
            pid = args.id or _source(args.construct[0])[0][:40]
            doc["placements"].append(_fields(args, {"id": pid, "construct": rel}))
            logged(doc)
            res = _save(folder / "world.json", doc, folder, "new", pid, surfaces_of=pid)
        except Exception:
            if made:
                shutil.rmtree(folder / "constructs", ignore_errors=True)
            raise
        return dict(res, world=str(folder / "world.json"),
                    next="place constructs with `construct world place` (--on one of `surfaces` to stand on it); "
                         "build with `construct build %s`" % (folder / "world.json"))
    path, doc = _load(folder)
    if op == "list":
        res = check(doc, folder, args.id)
        res.update(title=doc.get("title"))
        if (doc.get("authoring") or {}).get("approach"):
            res["approach"] = doc["authoring"]["approach"]
        if doc.get("sources"):
            res["sources"] = [{k: x.get(k) for k in ("id", "kind", "title", "credit", "licence") if x.get(k)}
                              for x in doc["sources"]]
        from . import budget
        got = budget.summary(folder)   # what the world's members have spent against its budget (docs/PORTABLE.md)
        if got:
            res["budget"] = got
        return res
    if op == "undo":
        log = folder / "edits" / "log.jsonl"
        lines = [ln for ln in (log.read_text(encoding="utf-8").splitlines() if log.is_file() else []) if ln.strip()]
        while lines:
            last = json.loads(lines.pop())
            before = folder / "edits" / ("%s-before.json" % last["id"])
            if before.is_file():
                shutil.copyfile(before, path)
                before.unlink()
                log.write_text("".join(ln + "\n" for ln in lines), encoding="utf-8")
                _, doc = _load(folder)
                return dict(check(doc, folder), undone=last.get("op"), placement=last.get("placement"))
        raise WorldCliError("nothing to undo")
    if op == "record":
        mode, judged = getattr(args, "mode", None), getattr(args, "judged", None)
        if args.approach is None and args.sources is None and args.members is None and mode is None and judged is None:
            raise WorldCliError("record takes --approach JSON, --sources JSON (or a JSON file's path), --members, "
                                "--mode and/or --judged")
        _record(doc, _json_arg(args.approach, "--approach"), _json_arg(args.sources, "--sources"),
                _members_arg(getattr(args, "members", None)))
        _mode(doc, mode, judged, getattr(args, "accept_mode_change", None))
        res = _save(path, doc, folder, "record", "")
        return dict(res, approach=(doc.get("authoring") or {}).get("approach"),
                    sources=[x["id"] for x in doc.get("sources", [])],
                    members=(doc.get("authoring") or {}).get("members", []),
                    mode=(doc.get("authoring") or {}).get("mode"), judged=(doc.get("authoring") or {}).get("judged"))
    if op == "refresh":
        res = _refresh(path, folder, doc, args.id, accept, log)
        if log:
            logged(doc)
            _save(path, doc, folder, "refresh", args.id or "")
        return res
    pid = args.id
    if op == "place":
        if args.batch:
            many = _json_arg(args.batch, "--batch")
            if not isinstance(many, list) or not 0 < len(many) <= MAX_BATCH or not all(isinstance(x, dict) for x in many):
                raise WorldCliError("--batch is a JSON list of 1..%d placements, each {construct, id?, on?, at?, yaw?, "
                                    "...}" % MAX_BATCH)
        elif args.construct:
            many = [{"construct": c} for c in args.construct]
        else:
            raise WorldCliError("place takes --construct (repeat it for several) or --batch FILE")
        added = []
        for i, one in enumerate(many):
            name = one.get("construct")
            if not isinstance(name, str):
                raise WorldCliError("each placement names its construct (a scene's path)")
            rel = _bring(folder, name, accept, log)
            p = {k: v for k, v in one.items() if k != "construct"}
            p["id"] = _unique(doc, p.get("id") or (args.id if args.id and len(many) == 1 else _source(name)[0][:40]))
            p["construct"] = rel
            if not args.batch:
                _fields(args, p)
            doc["placements"].append(p)
            added.append(p["id"])
        logged(doc)
        pid = ", ".join(added)
    elif op == "view":
        vid = args.id or (_slug(args.label) if args.label else None)
        if not isinstance(vid, str) or not NAME.match(vid):
            raise WorldCliError("a view needs --id or --label (id: lowercase letters, digits, - _ .)")
        pr = doc.setdefault("presentation", {})
        views = [v for v in pr.get("views", []) if v.get("id") != vid]
        if not args.remove:
            v = {"id": vid}
            if args.label:
                v["label"] = args.label
            if args.target is not None:
                v["target"] = args.target if not re.fullmatch(r"[-\d., ]+", args.target) else _vec(args.target, "--target")
            if args.eye is not None:   # a camera: where the eye stands, looking at the point --target
                v["eye"] = _vec(args.eye, "--eye")
            for k in ("yaw", "pitch", "distance", "fov"):
                if getattr(args, k) is not None:
                    v[k] = float(getattr(args, k))
            views.append(v)
        pr["views"] = views
        if not views:
            pr.pop("views")
        if not pr:
            doc.pop("presentation")
        pid = vid
    elif op in ("move", "remove"):
        idx = next((i for i, p in enumerate(doc["placements"]) if p["id"] == pid), None)
        if idx is None:
            raise WorldCliError("no placement %r (placements: %s)" % (pid, ", ".join(p["id"] for p in doc["placements"])))
        if op == "remove":
            if idx == 0 and len(doc["placements"]) > 1:
                raise WorldCliError("%s holds the others; remove them first or start a new world" % pid)
            if any(str(p.get("on", "")).split("/")[0] == pid for p in doc["placements"]):
                raise WorldCliError("other placements stand on %s; move them first" % pid)
            doc["placements"].pop(idx)
        else:
            _fields(args, doc["placements"][idx])
    res = _save(path, doc, folder, op, pid)
    return dict(res, changed=pid, undo="construct world undo %s" % folder)


def _refresh(path, folder, doc, pid=None, accept=None, log=None):
    """Re-copy the placed constructs (one placement's, or all) from where they were copied from; on a failed check
    the copies go back as they were."""
    placements = doc["placements"]
    if pid is not None:
        placements = [p for p in placements if p["id"] == pid]
        if not placements:
            raise WorldCliError("no placement %r (placements: %s)" % (pid, ", ".join(p["id"] for p in doc["placements"])))
    keys = {}
    for p in placements:
        parts = p["construct"].split("/")
        if len(parts) == 3 and parts[0] == "constructs":
            keys.setdefault(parts[1], []).append(p["id"])
    refreshed, skipped, backups = [], [], {}
    stash = Path(tempfile.mkdtemp(prefix=".refresh-", dir=str(folder)))
    try:
        for key, ids in sorted(keys.items()):
            dest = folder / "constructs" / key
            rec = _read_source(dest)
            if rec is None:
                skipped.append({"construct": key, "placements": ids, "why": "no source recorded (it came with the world)"})
                continue
            try:
                _, scene, maps = _source(rec.get("origin") or rec["construct"])
            except WorldCliError as exc:
                skipped.append({"construct": key, "placements": ids, "why": str(exc)})
                continue
            _accepted(scene, accept, log)
            kind = _kind(dest)
            before = (dest / kind).read_bytes() if kind else None
            shutil.move(str(dest), str(stash / key))
            backups[key] = dest
            _copy_in(dest, scene, maps)
            _write_json(dest / SOURCE, dict(rec, copied=time.strftime("%Y-%m-%dT%H:%M:%S")))
            refreshed.append({"construct": key, "placements": ids, "changed": before != (dest / _kind(dest)).read_bytes()})
        res = check(doc, folder)
        if res.get("errors"):
            raise WorldCliError("refreshed, the world would not be valid (the copies are back as they were):\n" +
                                "\n".join(res["errors"]))
    except Exception:
        for key, dest in backups.items():
            shutil.rmtree(dest, ignore_errors=True)
            shutil.move(str(stash / key), str(dest))
        raise
    finally:
        shutil.rmtree(stash, ignore_errors=True)
    return dict(res, refreshed=refreshed, skipped=skipped)


def add_parser(sub):
    p = sub.add_parser("world", help="assemble a world: new, place, move, remove, list, view, record, refresh, undo "
                                     "(docs/WORLDS.md); each change is checked before it is written")
    p.add_argument("op", choices=OPS)
    p.add_argument("folder", help="the world's folder (it holds world.json and constructs/)")
    p.add_argument("--construct", action="append", help="new, place: a scene, a world.json or a folder holding one "
                                                         "(copied into the world); repeat to place several")
    p.add_argument("--batch", help="place: a JSON list of placements ({construct, id?, on?, at?, yaw?, ...}), or its file")
    p.add_argument("--id", help="the placement (move, remove, list: its surfaces), the new placement's id, or the view's")
    p.add_argument("--title", help="new: the world's title")
    p.add_argument("--summary", help="new: a line about the world")
    p.add_argument("--at", help="x,y,z in metres (relative to the part it stands on, with --on)")
    p.add_argument("--yaw", type=float, help="degrees about the vertical; view: the camera's")
    p.add_argument("--rotate", help="x,y,z degrees (a tilt)")
    p.add_argument("--scale", type=float, help="1 is real size")
    p.add_argument("--on", help="the placement (or placement/part) it stands on; '' to stand it on the ground")
    p.add_argument("--floating", choices=("true", "false"), help="it hovers on purpose")
    p.add_argument("--note", help="a note kept with the placement")
    p.add_argument("--accept-open-warnings", metavar="WHY",
                   help="new, place, refresh: the OWNER's override of the solid-view gate, in words, kept in the "
                        "world's authoring.accepted_open_warnings; an agent never uses it on its own")
    p.add_argument("--label", help="a placement's label, or a view's button")
    p.add_argument("--period-map", action="append", metavar="WORLD=MEMBER",
                   help="which of the member's own periods shows in a world period (repeat per period); left out, "
                        "the same id, then the same kind, then the nearest date")
    p.add_argument("--approach", help="new, record: JSON {mode: standard|measured, place?, date?, fast?, data?}, or a file")
    p.add_argument("--sources", help="new, record: a JSON list of sources, or a file")
    p.add_argument("--members", help="new, record: the world's planned member projects, built for it and not placed "
                                     "yet (names beside the world, or paths; comma separated or a JSON list; \"\" "
                                     "clears it): `construct pack` carries them with the world")
    p.add_argument("--mode", choices=MODES, help="new, record: the mode the world was asked for, kept in its record; "
                                                "in masterpiece (timeboxed, unbounded) mode build, check, explain and "
                                                "record say NOT FINISHED (exit 3) until its rounds reach a stop rule "
                                                "(references/rounds.md, A world in masterpiece mode)")
    p.add_argument("--judged", help="new, record: the members the user named (placement ids or construct names, comma "
                                    "separated; \"all\" for every member; \"\" clears it): in masterpiece mode each gets "
                                    "its own rounds, as does every member that carries likeness")
    p.add_argument("--accept-mode-change", metavar="WHY",
                   help="record: the OWNER's words for lowering a world asked for in masterpiece (timeboxed, "
                        "unbounded) mode, kept in authoring.mode_changes; an agent never uses it on its own")
    p.add_argument("--target", help="view: a placement id, or x,y,z")
    p.add_argument("--pitch", type=float, help="view: degrees")
    p.add_argument("--distance", type=float, help="view: metres")
    p.add_argument("--eye", help="view: a camera, where the eye stands (x,y,z), looking at --target x,y,z; write "
                                 "--eye=-54,1.7,58 when it starts with a minus")
    p.add_argument("--fov", type=float, help="view: its lens, the vertical field of view in degrees (more than 0, "
                                             "less than 180; default 34)")
    p.add_argument("--remove", action="store_true", help="view: remove it")
    p.add_argument("--runs", action="append", help="schedule: the members' run folders (globs, relative to the world's "
                                                     "folder, comma separated or repeated): each holds a state.json")
    p.add_argument("--set", action="append", default=[], metavar="SWITCH=VALUE",
                   help="schedule: a switch kept in schedule.json (adaptive, pipeline, light_accept, extend_improving, "
                        "fresh_on_plateau: true or false; max_jobs, checkpoint_every, ...); false is the old behaviour")
    p.add_argument("--building", help="schedule: members whose builder you just started (comma separated)")
    p.add_argument("--free", help="schedule: members whose builder ended without a packet (comma separated)")
    p.add_argument("--verified", help="schedule: members a full verification passed (comma separated)")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    return p


def _schedule(args, out):
    """`world schedule`: what a world run starts now (construct_hologram/scheduler.py)."""
    import glob
    from . import scheduler
    folder = Path(args.folder).expanduser()
    pats = [x for a in (args.runs or []) for x in a.split(",") if x]
    if not pats:
        raise WorldCliError("schedule needs --runs: the members' run folders (globs), e.g. --runs 'members/*'")
    runs = sorted({Path(q) for pat in pats for q in glob.glob(str(folder / pat)) if (Path(q) / "state.json").is_file()})
    if not runs:
        raise WorldCliError("no run folder (with a state.json) matches %s" % ", ".join(pats))
    split = lambda v: [x for x in (v or "").split(",") if x]
    try:
        res = scheduler.plan(folder, runs, args.set, split(args.building), split(args.free), split(args.verified))
    except ValueError as exc:
        raise WorldCliError(str(exc))
    if args.json:
        out.write(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
        return 0
    c = res["counts"]
    out.write("jobs at once now: %d; members: %s\n" % (res["limit"], ", ".join("%d %s" % (c[k], k) for k in c)))
    off = [k for k in ("adaptive", "pipeline", "light_accept", "extend_improving", "fresh_on_plateau") if not res["config"][k]]
    if off:
        out.write("switched off (the old behaviour): %s\n" % ", ".join(off))
    for a in res["actions"]:
        out.write("- %s\n" % a["text"])
    if not res["actions"]:
        out.write("- nothing to start: wait for a builder or a critic\n")
    return 0


def main(args, out):
    if args.op == "schedule":
        try:
            return _schedule(args, out)
        except WorldCliError as exc:
            import sys
            sys.stderr.write("world schedule: %s\n" % exc)
            return 1
    try:
        res = run(args)
    except (WorldCliError, w.WorldError) as exc:
        import sys
        sys.stderr.write("world %s: %s\n" % (args.op, exc))
        return 1
    from . import rounds
    g, code = None, 0
    if args.op in ("new", "record", "list"):   # the masterpiece gate: what the recorded mode still requires
        g = rounds.gate(Path(args.folder).expanduser() / "world.json")
        if g["required"]:
            res["masterpiece"] = {k: g[k] for k in ("mode", "finished", "missing", "next", "subjects")}
            if not g["finished"] and args.op == "record":
                code = rounds.GATE_EXIT
    if args.json:
        out.write(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
        return code
    rows = res.get("placements") or []
    out.write("%s: %d placement%s\n" % (res.get("title") or args.folder, len(rows), "" if len(rows) == 1 else "s"))
    for r in rows:
        extra = "".join(" %s=%s" % (k, r[k]) for k in ("on", "scale", "floating") if k in r)
        out.write("  %-24s at %s yaw %s%s%s\n" % (r["id"], [round(x, 3) for x in r["at"]], r["yaw"],
                                                  " size %s" % r["size_m"] if "size_m" in r else "", extra))
    for k in ("surfaces",):
        for s in (res.get(k) or [])[:10]:
            out.write("  surface %s top %.3f m, %s m\n" % (s["on"], s["top_y"], s["size_xz_m"]))
    for m in res.get("errors_audit") or []:
        out.write("error: %s\n" % m)
    for m in res.get("warnings") or []:
        out.write("warning: %s\n" % m)
    for m in res.get("notes") or []:
        out.write("note: %s\n" % m)
    for line in (res.get("budget") or {}).get("lines") or []:
        out.write("%s\n" % line)
    for k in ("changed", "undone", "refreshed", "skipped", "undo", "next"):
        if res.get(k):
            out.write("%s: %s\n" % (k, res[k] if isinstance(res[k], str) else json.dumps(res[k])))
    if g and g["required"]:
        out.write(rounds.gate_text(g) + "\n")
    return code
