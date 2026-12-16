"""construct_world: whole constructs placed together in one world, from the chat.

A world is a project of its own: world.json (the placements) and constructs/<name>/ (a copy of each construct it
places, so the world travels whole and a change to the original never moves it by surprise). Every change is
checked (construct_hologram/world.py), rebuilt and shown live in the chat, like a construct.
"""

import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from . import runtime, tools
from .runtime import ConstructError

OPS = ("new", "place", "move", "remove", "list", "view", "tidy", "refresh", "record")
MODES = ("fast", "masterpiece", "timeboxed", "unbounded")   # tiers.MODES: fast first, then the rounds modes
MAX_BATCH = 64
VIEW_KEYS = ("label", "target", "yaw", "pitch", "distance", "eye", "fov")
HOUSE_LENS = 34   # a view's lens without fov (construct_hologram.scene.VIEW_FOV: this process never imports the engine)
NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")


def _load(folder):
    path = folder / "world.json"
    if not path.is_file():
        raise ConstructError("project %s is not a world (no world.json); start one with op new" % folder.name)
    return path, json.loads(path.read_text(encoding="utf-8"))


def _source(name, shipped=False):
    """A construct to place: the user's own project, a construct the plugin ships, or a scene by absolute path.
    `shipped` (a world that ships naming its constructs): the plugin's own or the gallery's first, never a project of
    the user's that happens to have the same name (an older copy, made before its finish map). Returns (key, scene
    path, material map or None, title)."""
    if not isinstance(name, str) or not name.strip():
        raise ConstructError("construct must be a project id, a shipped construct's name or a scene's path")
    root = runtime.projects_root()
    if not (shipped and (name in runtime.examples() or name in runtime.gallery())) and \
            runtime.SLUG.match(name) and (root / name).is_dir():   # the user's own construct (or world) first
        folder = root / name
        info = runtime.read_project(folder)
        scene = Path(info.get("scene") or "scene.json")
        scene = scene if scene.is_absolute() else folder / scene
        if (folder / "world.json").is_file():
            scene = folder / "world.json"
        if not scene.is_file():
            raise ConstructError("project %s has no scene yet" % name)
        maps = scene.with_name(re.sub(r"(\.params)?\.json$", "", scene.name) + ".materials.json")
        return name, scene, maps if maps.is_file() else None, info.get("title") or name
    stock = runtime.examples()
    if name in stock:
        f = stock[name]
        return name, f["scene"], f.get("materials"), name
    if name in runtime.gallery():   # any construct in the gallery, fetched once
        f = runtime.gallery_files(name)
        return name, f["scene"], f.get("materials"), runtime.gallery()[name].get("title", name)
    p = Path(name).expanduser()
    if p.is_absolute() and p.is_file():
        maps = p.with_name(re.sub(r"(\.params)?\.json$", "", p.name) + ".materials.json")
        key, title = _path_key(p)
        return key, p, maps if maps.is_file() else None, title or p.stem
    raise ConstructError("no construct %r: name one of your projects, a shipped construct (%s) or a scene's absolute "
                         "path" % (name, ", ".join(sorted(stock))))


def _path_key(path):
    """The name a scene given by path is kept under in a world, and its title: the project it belongs to (a scene in
    a checkpoint or round folder of one of the user's projects), else the scene's own id, else its folder's name."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    doc = doc if isinstance(doc, dict) else {}
    root = runtime.projects_root()
    try:
        rel = path.resolve().relative_to(root).parts
    except ValueError:
        rel = ()
    if len(rel) > 1 and runtime.SLUG.match(rel[0]) and (root / rel[0]).is_dir() and rel[1] != "constructs":
        return rel[0], doc.get("title")
    if isinstance(doc.get("id"), str) and runtime.slugify(doc["id"]) != "construct":
        return runtime.slugify(doc["id"]), doc.get("title")
    stem = path.stem[:-7] if path.stem.endswith(".params") else path.stem
    return runtime.slugify(path.parent.name if stem in ("scene", "world") else stem), doc.get("title")


SOURCE = ".source.json"   # beside each copy: what it was copied from, for refresh


def _origin(name):
    p = Path(name).expanduser()
    return str(p.resolve()) if p.is_absolute() else name.strip()


def _copy_in(dest, scene, maps):
    """A construct (or a world, whole) copied into `dest`, with its artwork and material map."""
    dest.mkdir(parents=True, exist_ok=True)
    if scene.name == "world.json":   # a world placed in a world (a building in a district): it comes whole
        shutil.copytree(scene.parent, dest, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("builds", "exports", "review", "work", "edits", "films", "stills"))
        return
    tools._copy_scene(scene, dest / "scene.json")
    if maps is not None:
        shutil.copyfile(maps, dest / "scene.materials.json")


def _slot(folder, name, shipped=False):
    """Where a construct goes in the world: (the placement's `construct` path, whether that copy is here already, the
    copy's folder, the source's scene, its material map, its origin). The key is the source's project id or the
    scene's own id; a different construct under a taken key gets key-2."""
    key, scene, maps, _ = _source(name, shipped)
    origin, base, n = "shipped:" + name if shipped else _origin(name), key, 2
    kind = "world.json" if scene.name == "world.json" else "scene.json"
    while True:
        dest = folder / "constructs" / key
        rel = "constructs/%s/%s" % (key, kind)
        if not dest.exists():
            return rel, False, dest, scene, maps, origin
        rec = _read_source(dest)
        if (folder / rel).is_file() and (rec.get("origin") == origin if rec else key == base):
            return rel, True, dest, scene, maps, origin   # here already (a copy from before records: by its name)
        key, n = "%s-%d" % (base, n), n + 1


def _bring(folder, name, shipped=False):
    """Copy a construct into the world (constructs/<key>/), once per source; the placement's `construct` path."""
    rel, here, dest, scene, maps, origin = _slot(folder, name, shipped)
    if not here:
        _copy_in(dest, scene, maps)
        runtime.write_json(dest / SOURCE, {"construct": name.strip(), "origin": origin, "copied": runtime.stamp_iso()})
    return rel


GATE_OWNER = ("Only the owner can bring a building in with these open, from the command line (`construct world "
              "place|refresh ... --accept-open-warnings \"<why>\"`, kept in the world's record); this tool never does")


def _gate_scenes(folder, scenes):
    """Finding 51, as on the command line: a building comes into a world only with its solid view answered, each
    solid-view or opening warning fixed or given a reason in defects.md beside its scene. `scenes`: [(name, scene
    path)]. Refuses, naming every open warning, its part and its fix; never overridden here."""
    todo = [{"name": str(n).strip(), "scene": str(sc)} for n, sc in scenes]
    if not todo:
        return
    spec = _temp_json(folder, ".world-gate-")
    try:
        runtime.write_json(spec, {"scenes": todo})
        code, out, err = runtime.run_child("gate", str(spec), timeout=600, cwd=folder)
    finally:
        spec.unlink(missing_ok=True)
    try:
        got = json.loads(out) if code == 0 else None
    except ValueError:
        got = None
    if not isinstance(got, dict):
        raise ConstructError("Construct could not check the solid view of what is placed: %s" % (
            (err.strip().splitlines() or ["no answer"])[-1]))
    if got.get("open"):
        raise ConstructError(" ".join(o["text"] for o in got["open"]) + " " + GATE_OWNER + ".")


def _gate(folder, names):
    """The gate for constructs about to be copied into the world by name (one already copied is not looked at
    again: refresh brings a changed one in, through the same gate)."""
    scenes, seen = [], set()
    for name in names:
        _, here, _, scene, _, _ = _slot(folder, name)
        if not here and str(scene) not in seen:
            seen.add(str(scene))
            scenes.append((name, scene))
    _gate_scenes(folder, scenes)


def _read_source(dest):
    try:
        rec = json.loads((dest / SOURCE).read_text(encoding="utf-8"))
        return rec if isinstance(rec, dict) and isinstance(rec.get("construct"), str) else None
    except (OSError, ValueError):
        return None


def _refresh(slug, folder, doc, pid=None):
    """Re-copy the placed constructs (one placement's, or all) from their sources as they are now, then check the
    world; on a failed check the copies go back as they were. Returns (refreshed, skipped, the world's check)."""
    placements = doc["placements"]
    if pid is not None:
        placements = [p for p in placements if p["id"] == pid]
        if not placements:
            raise ConstructError("no placement %r in %s (placements: %s)" % (
                pid, slug, ", ".join(p["id"] for p in doc["placements"])))
    keys = {}
    for p in placements:
        parts = p["construct"].split("/")
        if len(parts) == 3 and parts[0] == "constructs":
            keys.setdefault(parts[1], []).append(p["id"])
    refreshed, skipped, backups, res, todo = [], [], {}, None, []
    for key, ids in sorted(keys.items()):
        dest = folder / "constructs" / key
        rec = _read_source(dest)
        name = rec["construct"] if rec else key
        if rec is None and not (runtime.SLUG.match(key) and (runtime.projects_root() / key).is_dir()):
            skipped.append({"construct": key, "placements": ids, "why": "no source recorded (it came with the world)"})
            continue
        shipped = bool(rec and str(rec.get("origin", "")).startswith("shipped:"))
        try:
            _, scene, maps, _ = _source(name, shipped)
        except ConstructError as exc:
            skipped.append({"construct": key, "placements": ids, "why": str(exc)})
            continue
        todo.append((key, ids, name, shipped, scene, maps))
    # a shipped world's own constructs came in with it, accepted at release; the user's own come through the gate
    _gate_scenes(folder, [(name, scene) for _, _, name, shipped, scene, _ in todo if not shipped])
    stash = Path(tempfile.mkdtemp(prefix=".refresh-", dir=str(folder)))
    try:
        for key, ids, name, shipped, scene, maps in todo:
            dest = folder / "constructs" / key
            kind = "world.json" if scene.name == "world.json" else "scene.json"
            before = (dest / kind).read_bytes() if (dest / kind).is_file() else None
            shutil.move(str(dest), str(stash / key))
            backups[key] = dest
            _copy_in(dest, scene, maps)
            runtime.write_json(dest / SOURCE, {"construct": name, "origin": "shipped:" + name if shipped else _origin(name),
                                               "copied": runtime.stamp_iso()})
            refreshed.append({"construct": key, "placements": ids, "from": name,
                              "changed": before != (dest / kind).read_bytes()})
        if backups:
            res = check(doc, folder)
            if res.get("errors"):
                raise ConstructError("refreshed, the world would not be valid (the copies are back as they were):\n" +
                                     "\n".join(res["errors"]))
    except Exception:
        for key, dest in backups.items():
            runtime.remove_tree(dest)
            shutil.move(str(stash / key), str(dest))
        raise
    finally:
        runtime.remove_tree(stash)
    return refreshed, skipped, res


def _vec(args, key):
    v = args.get(key)
    if v is None:
        return None
    if not (isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)):
        raise ConstructError("%s must be [x, y, z] in metres" % key)
    return [float(x) for x in v]


def _placement_fields(args, p):
    for key in ("at", "rotate"):
        v = _vec(args, key)
        if v is not None:
            p[key] = v
    for key in ("yaw", "scale"):
        v = args.get(key)
        if v is not None:
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise ConstructError("%s must be a number" % key)
            p[key] = float(v)
    for key in ("on", "note", "label"):
        v = args.get(key)
        if v is not None:
            if not isinstance(v, str):
                raise ConstructError("%s must be text" % key)
            if v == "" and key == "on":
                p.pop("on", None)
            else:
                p[key] = v
    if args.get("floating") is not None:
        p["floating"] = tools._bool(args, "floating")
    if args.get("sky") is not None:
        if not isinstance(args["sky"], dict):
            raise ConstructError("sky must be {diameter_m, distance_m, azimuth?, elevation?}")
        p["sky"] = args["sky"]
        p.pop("at", None)
        p.pop("scale", None)
        p.pop("on", None)
    return p


def _temp_json(folder, prefix):
    """A new empty file for a child's spec, its handle closed at once: Windows cannot replace a file still open."""
    fd, name = tempfile.mkstemp(prefix=prefix, suffix=".json", dir=str(folder))
    os.close(fd)
    return Path(name)


def check(doc, folder, surfaces_of=None, arrange=None, settle=None):
    """The world checked by Construct (construct_hologram/world.py, in a child like every engine call): its
    placements as they stand, its audit and, for `surfaces_of`, where things can stand on that placement. With
    `arrange` (moves and turns made by hand on the page), the world after them: its document comes back as `doc`."""
    spec = _temp_json(folder, ".world-check-")
    try:
        body = {"doc": doc, "folder": str(folder), "surfaces_of": surfaces_of}
        if arrange is not None:
            body["arrange"] = arrange
        if settle:
            body["settle"] = list(settle)
        runtime.write_json(spec, body)
        code, out, err = runtime.run_child("world", str(spec), timeout=180, cwd=folder)
    finally:
        spec.unlink(missing_ok=True)
    if code != 0:
        raise ConstructError("Construct could not check the world: %s" % (err.strip().splitlines() or ["no answer"])[-1])
    try:
        return json.loads(out)
    except ValueError:
        raise ConstructError("Construct's check of the world was not readable")


def _save_checked(path, doc, folder, surfaces_of=None):
    """Check (a placement that cannot stand where it was put is refused) and write; the check's summary."""
    res = check(doc, folder, surfaces_of)
    if res.get("errors"):
        raise ConstructError("the world would not be valid:\n" + "\n".join(res["errors"]))
    runtime.write_json(path, doc)
    return res


def _gated(res, checked):
    """A world tool's result with the masterpiece gate the check found (child.world): NOT FINISHED, what is missing
    and the next command, while the recorded mode's rounds have not reached a stop rule."""
    mp = checked.get("masterpiece")
    if mp:
        res["masterpiece"] = mp
        if not mp.get("finished"):
            res["status"] = "NOT FINISHED"
            res["next"] = "NOT FINISHED (%s mode): %s. Next: %s" % (mp.get("mode"), "; ".join(mp.get("missing") or []),
                                                                    "; ".join(mp.get("next") or []))
    return res


def _summary(res):
    return {k: res[k] for k in ("placements", "counts", "warnings", "notes") if k in res}


def _rebuild(slug, folder, path, wait=None):
    build_id = runtime.new_id()
    out = folder / "builds" / build_id
    spec = {"scene": str(path), "out": str(out), "thumb": True, "asset_root": str(folder)}
    from . import jobs
    job_id = jobs.start("build", "build", project=slug, label="build of world %s" % slug, cwd=folder, spec=spec,
                        finish={"slug": slug, "build": build_id, "out": str(out), "scene": str(path)})
    return tools._waited(job_id, "build", wait or tools.WAIT["build"], "build of world %s" % slug)


def _from_example(args, later=False):
    """A world that ships with the plugin, as the user's own project: its gallery constructs brought in by name (the
    plugin's own, or fetched from the gallery once), the constructs designed for it copied along."""
    shipped = runtime.example_worlds()
    name = args.get("example")
    if name not in shipped:
        raise ConstructError("no example world %r; examples: %s" % (name, ", ".join(sorted(shipped)) or "none"))
    src = shipped[name]["folder"]
    doc = json.loads((src / "world.json").read_text(encoding="utf-8"))
    title = args.get("title") if isinstance(args.get("title"), str) and args["title"].strip() else doc["title"]
    slug, folder = runtime.new_project(title)
    try:
        if (src / "constructs").is_dir():
            shutil.copytree(src / "constructs", folder / "constructs", dirs_exist_ok=True)
        for p in doc["placements"]:
            if not p["construct"].endswith(".json"):
                p["construct"] = _bring(folder, p["construct"], shipped=True)
        doc["id"], doc["title"] = slug.replace("_", "-")[:64], title.strip()
        path = folder / "world.json"
        if later:   # the page's Open: the world as it ships, written at once; its build checks it (Construct's
            # check of a large world, Dresden's 33 constructs, took 90 s on a busy Mac, past the host's 30 s for a
            # command) and fails with the check's own error, which the page shows on the world's card
            runtime.write_json(path, doc)
        else:
            checked = _save_checked(path, doc, folder, surfaces_of=doc["placements"][0]["id"])
        runtime.write_json(folder / "project.json", {"slug": slug, "title": title.strip(), "scene": "world.json",
                                                     "origin": "world", "from": "example:%s" % name,
                                                     "created": runtime.stamp_iso()})
    except Exception:
        runtime.remove_tree(folder)
        raise
    if later:   # opened from the Worlds page: the page follows the build itself
        build, job_id = _rebuild_later(slug, folder, path)
        return {"project": slug, "title": title.strip(), "build": build, "job_id": job_id}
    res = _rebuild(slug, folder, path, args.get("wait_seconds"))
    if isinstance(res, dict):
        res["world"] = _summary(checked)
        res["surfaces"] = checked.get("surfaces", [])
        res["next"] = "it is the user's own now: place, move or remove with the other ops; put the MEDIA line in your reply"
    return res


@tools.tool("construct_world")
def world(args):
    op = tools._choice(args, "op", OPS)
    if op is None:
        raise ConstructError("op is one of %s" % ", ".join(OPS))
    if op == "new" and args.get("example") is not None:
        return _from_example(args)
    if op == "new":
        title = args.get("title")
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            raise ConstructError("a new world needs a title (at most 120 characters)")
        slug, folder = runtime.new_project(title)
        try:
            doc = {"format": "construct-world", "version": 1, "id": slug.replace("_", "-"), "title": title.strip(),
                   "placements": []}
            if args.get("summary"):
                doc["summary"] = str(args["summary"])[:400]
            _record(doc, args)
            host = args.get("construct")
            if host is None:
                raise ConstructError("a new world starts from a construct to hold the rest (construct: your project, a "
                                     "shipped construct, or a path): a house, a street, a plinth")
            pid = args.get("id") or runtime.slugify(_source(host)[0])[:40]
            _gate(folder, [host])
            p = _placement_fields(args, {"id": pid, "construct": _bring(folder, host)})
            doc["placements"].append(p)
            path = folder / "world.json"
            checked = _save_checked(path, doc, folder, surfaces_of=pid)
            runtime.write_json(folder / "project.json", {"slug": slug, "title": title.strip(), "scene": "world.json",
                                                         "origin": "world", "created": runtime.stamp_iso()})
        except Exception:
            runtime.remove_tree(folder)
            raise
        res = _rebuild(slug, folder, path, args.get("wait_seconds"))
        if isinstance(res, dict):
            res["world"] = _summary(checked)
            res["surfaces"] = checked.get("surfaces", [])
            res["next"] = ("place constructs with op place (on one of `surfaces` to stand on it); put the MEDIA line in "
                           "your reply")
        return res
    slug = args.get("world")
    if not isinstance(slug, str):
        raise ConstructError("world must be the world's project id (from op new)")
    slug = runtime.project_id(slug)
    folder = runtime.project_dir(slug)
    path, doc = _load(folder)
    if op == "refresh":   # the constructs improved since they were placed, copied in again
        pid = args.get("id")
        if pid is not None and not isinstance(pid, str):
            raise ConstructError("id is one placement's id (leave it out to refresh every placed construct)")
        refreshed, skipped, checked = _refresh(slug, folder, doc, pid)
        if not any(r["changed"] for r in refreshed):
            return {"world": slug, "refreshed": refreshed, "skipped": skipped,
                    "next": "nothing changed since they were placed: the world is as it was (not rebuilt)"}
        with open(_edits(folder), "a", encoding="utf-8") as fh:  # no before-file: undo leaves a refresh alone
            fh.write(json.dumps({"id": runtime.new_id(), "op": "refresh", "by": "agent", "placement": pid or "",
                                 "constructs": [r["construct"] for r in refreshed if r["changed"]]}) + "\n")
        res = _rebuild(slug, folder, path, args.get("wait_seconds"))
        if isinstance(res, dict):
            res.update(world=_summary(checked), refreshed=refreshed, skipped=skipped)
        return res
    if op == "record":   # how the world is made (a world, or a measured world) and its sources: no rebuild
        if all(args.get(k) is None for k in ("approach", "sources", "members", "mode", "judged")):
            raise ConstructError("record takes approach {mode, place?, date?, fast?, data?}, sources [{id, kind, "
                                 "title, rights, ref?, date?, licence?, credit?}], members [project ids], mode "
                                 "(fast, masterpiece, timeboxed, unbounded) and/or judged ([\"all\"] or placement ids)")
        before = json.loads(path.read_text(encoding="utf-8"))
        _record(doc, args)
        checked = _save_checked(path, doc, folder)
        _log(folder, before, {"op": "record", "by": "agent", "placement": "",
                              "args": {k: v for k, v in args.items() if k in ("approach", "sources", "members", "mode",
                                                                              "judged")}})
        return _gated({"world": slug, "approach": _approach((doc.get("authoring") or {}).get("approach")),
                       "sources": [x["id"] for x in doc.get("sources", [])], **_summary(checked),
                       "next": "kept in the world's record: later changes read it (op list) and keep its mode"}, checked)
    if op == "list":
        got = check(doc, folder, args.get("id"))
        if got.get("errors"):
            return {"world": slug, "title": doc["title"], "errors": got["errors"]}
        res = {"world": slug, "title": doc["title"], **_summary(got)}
        if got.get("budget"):   # what its members have spent against the world's budget
            res["budget"] = got["budget"]["lines"]
        if (doc.get("authoring") or {}).get("approach"):   # the way it was made, chosen once: keep it
            res["approach"] = _approach(doc["authoring"]["approach"])
        if doc.get("sources"):
            res["sources"] = [{k: x.get(k) for k in ("id", "kind", "title", "credit", "licence") if x.get(k)} for x in doc["sources"]]
        if args.get("id"):
            res["surfaces"] = got.get("surfaces", [])
        return _gated(res, got)
    pid = args.get("id")
    if op == "tidy":   # the scratch work of a world archived: kept, off the Constructs page
        names = args.get("projects")
        if not isinstance(names, list) or not names or len(names) > 200 or not all(isinstance(n, str) and NAME.match(n) for n in names):
            raise ConstructError("projects is a list of project ids to archive")
        done = []
        for n in names:
            pf = runtime.projects_root() / n
            if n == slug or not (pf / "project.json").is_file():
                continue
            info = json.loads((pf / "project.json").read_text(encoding="utf-8"))
            info["archived"], info["for_world"] = True, info.get("for_world") or doc["title"]
            runtime.write_json(pf / "project.json", info)
            done.append(n)
        return {"world": slug, "archived": done, "next": "the Constructs page keeps them under Archived"}
    if op == "place":
        many = args.get("placements")
        if many is not None:   # several at once, checked together, one rebuild
            if not isinstance(many, list) or not 0 < len(many) <= MAX_BATCH or not all(isinstance(x, dict) for x in many):
                raise ConstructError("placements is a list of 1..%d placements, each {construct, id?, on?, at?, ...}"
                                     % MAX_BATCH)
        else:
            many = [args]
        added = []
        _gate(folder, [one.get("construct") for one in many])   # all of them before any is copied in
        for one in many:
            name = one.get("construct")
            rel = _bring(folder, name)
            pid = one.get("id") or runtime.slugify(_source(name)[0])[:40]
            base, n = pid, 2
            while any(p["id"] == pid for p in doc["placements"]):
                pid, n = "%s-%d" % (base, n), n + 1
            doc["placements"].append(_placement_fields(one, {"id": pid, "construct": rel}))
            added.append(pid)
        pid = ", ".join(added)
    elif op == "view":   # a named view of the world: a room, a group, one placement; shown as a button on the page
        vid = args.get("id")
        if not vid and isinstance(args.get("label"), str) and args["label"].strip():   # as the Desktop names it
            vid = runtime.slugify(args["label"])[:40]
        if not isinstance(vid, str) or not NAME.match(vid):
            raise ConstructError("a view needs an id or a label (id: lowercase letters, digits, - _ .)")
        pr = doc.setdefault("presentation", {})
        views = [v for v in pr.get("views", []) if v.get("id") != vid]
        if not tools._bool(args, "remove"):
            v = {"id": vid}
            for k in VIEW_KEYS:
                if args.get(k) is not None:
                    v[k] = args[k]
            t = v.get("target")
            if isinstance(t, str) and re.fullmatch(r"\s*-?[\d.]+\s*,\s*-?[\d.]+\s*,\s*-?[\d.]+\s*", t):
                v["target"] = [float(x) for x in t.split(",")]   # a point, written "x,y,z" as the command line does
            views.append(v)
        pr["views"] = views
        if not views:
            pr.pop("views")
        if not pr:
            doc.pop("presentation")
    elif op in ("move", "remove"):
        idx = next((i for i, p in enumerate(doc["placements"]) if p["id"] == pid), None)
        if idx is None:
            raise ConstructError("no placement %r in %s (placements: %s)" % (
                pid, slug, ", ".join(p["id"] for p in doc["placements"])))
        if op == "remove":
            if idx == 0 and len(doc["placements"]) > 1:
                raise ConstructError("%s holds the others; remove them first or start a new world" % pid)
            if any(p.get("on", "").split("/")[0] == pid for p in doc["placements"]):
                raise ConstructError("other placements stand on %s; move them first" % pid)
            doc["placements"].pop(idx)
        else:
            _placement_fields(args, doc["placements"][idx])
    before = json.loads(path.read_text(encoding="utf-8"))
    checked = _save_checked(path, doc, folder)
    stamp = _log(folder, before, {"op": op, "by": "agent", "placement": pid,
                                  "args": {k: v for k, v in args.items() if k not in ("world", "op")}})
    res = _rebuild(slug, folder, path, args.get("wait_seconds"))
    if isinstance(res, dict):
        res["world"] = _summary(checked)
        res["undo"] = "edits/%s-before.json" % stamp
    return res


APPROACH_OLD = {"picture": "standard", "researched": "measured"}   # the names before 1.4, read as the same


def _approach(a):
    """An approach block with an old mode name ("picture", "researched") read as the new one."""
    if isinstance(a, dict) and a.get("mode") in APPROACH_OLD:
        return dict(a, mode=APPROACH_OLD[a["mode"]])
    return a


def _record(doc, args):
    """approach into authoring.approach (merged), sources into sources (replaced by id, else added), members into
    authoring.members (the world's planned member projects, not placed yet: replaced; [] clears it)."""
    mem = args.get("members")
    if mem is not None:
        if not isinstance(mem, list) or len(mem) > 500 or not all(isinstance(x, str) and x.strip() for x in mem):
            raise ConstructError("members is a list of project ids: what is built for the world and not placed yet")
        auth = doc.setdefault("authoring", {})
        if mem:
            auth["members"] = list(dict.fromkeys(x.strip() for x in mem))
        else:
            auth.pop("members", None)
    a = args.get("approach")
    if a is not None:
        if not isinstance(a, dict):
            raise ConstructError("approach is {mode: \"standard\" (a world) or \"measured\" (a measured world), place?, "
                                 "date?, fast?, data?, note?}")
        auth = doc.setdefault("authoring", {})
        auth["approach"] = _approach(dict(auth.get("approach") or {}, **a))
    mode = args.get("mode")
    if mode is not None:   # the mode the world was asked for: a recorded fact the masterpiece gate reads
        if mode not in MODES:
            raise ConstructError("mode is one of %s" % ", ".join(MODES))
        auth = doc.setdefault("authoring", {})
        if auth.get("mode") in MODES[1:] and mode != auth["mode"]:
            raise ConstructError("the world was asked for in %s mode: only the owner changes that, from the command "
                                 "line (`construct world record <world> --mode M --accept-mode-change \"<why>\"`); "
                                 "this tool never does" % auth["mode"])
        auth["mode"] = mode
    judged = args.get("judged")
    if judged == ["all"]:
        judged = "all"
    if judged is not None:   # the members the user named: each gets its own rounds in masterpiece mode
        if judged != "all" and not (isinstance(judged, list) and len(judged) <= 500 and
                                    all(isinstance(x, str) and 0 < len(x.strip()) <= 120 for x in judged)):
            raise ConstructError("judged is [\"all\"] or a list of the members the user named (placement ids)")
        auth = doc.setdefault("authoring", {})
        if judged == "all" or judged:
            auth["judged"] = judged if judged == "all" else list(dict.fromkeys(x.strip() for x in judged))
        else:
            auth.pop("judged", None)
    srcs = args.get("sources")
    if srcs is not None:
        if not isinstance(srcs, list) or not all(isinstance(x, dict) and isinstance(x.get("id"), str) for x in srcs):
            raise ConstructError("sources is a list of {id, kind, title, rights, ref?, date?, licence?, credit?, note?}")
        have = doc.setdefault("sources", [])
        for x in srcs:
            i = next((k for k, y in enumerate(have) if y.get("id") == x["id"]), None)
            if i is None:
                have.append(dict(x))
            else:
                have[i] = dict(x)


def _edits(folder):
    (folder / "edits").mkdir(exist_ok=True)
    return folder / "edits" / "log.jsonl"


def _log(folder, before, entry):
    """Keep the world as it was (edits/<id>-before.json) and say what changed (edits/log.jsonl): every change undoes."""
    _edits(folder)
    stamp = runtime.new_id()
    runtime.write_json(folder / "edits" / ("%s-before.json" % stamp), before)
    with open(folder / "edits" / "log.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict({"id": stamp}, **entry)) + "\n")
    return stamp


def _rebuild_later(slug, folder, path):
    """Rebuild without waiting. The page that asked follows the job with /construct job <id>, which publishes the
    build (to the chat card and the Constructs page) once it has ended; no thread outlives the call."""
    build_id = runtime.new_id()
    out = folder / "builds" / build_id
    spec = {"scene": str(path), "out": str(out), "thumb": True, "asset_root": str(folder)}
    from . import jobs
    job_id = jobs.start("build", "build", project=slug, label="build of %s" % slug, cwd=folder, spec=spec,
                        finish={"slug": slug, "build": build_id, "out": str(out), "scene": str(path)})
    return build_id, job_id


def arrange_by_hand(slug, changes):
    """The user's own moves and turns, made on the world's page (its arrange mode) and sent by the Desktop half
    through /construct arrange: checked like any change, written, logged as the user's, and rebuilt."""
    if not isinstance(slug, str) or not NAME.match(slug):
        raise ConstructError("which world? /construct arrange <world> <changes>")
    folder = runtime.project_dir(slug)
    path, doc = _load(folder)
    res = check(doc, folder, arrange=changes)
    if res.get("errors"):
        raise ConstructError("the world would not be valid:\n" + "\n".join(res["errors"]))
    new, moved = res.pop("doc"), res.pop("moved")
    before = json.loads(path.read_text(encoding="utf-8"))
    runtime.write_json(path, new)
    stamp = _log(folder, before, {"op": "arrange", "by": "user", "placement": ", ".join(moved), "changes": changes})
    build, job_id = _rebuild_later(slug, folder, path)
    return dict(_summary(res), world=slug, moved=moved, build=build, job_id=job_id, undo="edits/%s-before.json" % stamp)


def copies_of_example(name):
    """The user's own copies of a shipped world (project.json says from example:<name>), newest first."""
    out = []
    root = runtime.projects_root()
    for folder in root.iterdir() if root.is_dir() else []:
        info = runtime.read_project(folder) if (folder / "project.json").is_file() else {}
        if info.get("from") == "example:%s" % name and (folder / "world.json").is_file():
            out.append((str(info.get("created") or ""), folder.name, folder))
    return [(slug, folder) for _, slug, folder in sorted(out, reverse=True)]


def _shown(slug):
    """Whether a project has a build on the Constructs and Worlds pages (a construct or world page, not a board)."""
    folder = runtime.shown_root() / slug
    for b in folder.iterdir() if folder.is_dir() else []:
        try:
            if b.is_dir() and runtime.BUILD.match(b.name) and \
                    json.loads((b / "card.json").read_text(encoding="utf-8")).get("kind") != "board":
                return True
        except (OSError, ValueError):
            continue
    return False


# what each kind of job the pages start must say to be published: what it made, and where
SETTLE = {"build": ("slug", "build", "out", "scene"), "board": ("slug", "build", "scene", "page"),
          "explain": ("slug", "scene", "out")}


def settle(projects=None, limit=60):
    """Publish what ended while no page was following it (a page closed, a second click started another, a board
    made with Open): each ended build, board or report job's finisher runs once. Returns the projects published or
    checked."""
    from . import jobs
    done = []
    for j in jobs.recent(limit):
        need = SETTLE.get(j["kind"])
        if not need or j["state"] == "running" or (projects is not None and j.get("project") not in projects):
            continue
        try:   # only what the page can publish: a job that says what it made and where (older or foreign records
            f = jobs.record(j["job_id"]).get("finish") or {}   # may not); one bad record never stops the rest
            if not all(isinstance(f.get(k), str) and f[k] for k in need):
                continue
            jobs.status(j["job_id"])
            done.append(j.get("project"))
        except Exception:
            continue
    return done


def copies_of_construct(name):
    """The user's own copies of a shipped construct (project.json: origin example, from <name>), newest first."""
    out = []
    root = runtime.projects_root()
    for folder in root.iterdir() if root.is_dir() else []:
        info = runtime.read_project(folder) if (folder / "project.json").is_file() else {}
        if info.get("origin") == "example" and info.get("from") == name:
            out.append((str(info.get("created") or ""), folder.name, folder))
    return [(slug, folder) for _, slug, folder in sorted(out, reverse=True)]


def _has_board(slug):
    folder = runtime.shown_root() / slug
    for b in folder.iterdir() if folder.is_dir() else []:
        try:
            if b.is_dir() and runtime.BUILD.match(b.name) and \
                    json.loads((b / "card.json").read_text(encoding="utf-8")).get("kind") == "board":
                return True
        except (OSError, ValueError):
            continue
    return False


def _board_running(slug):
    from . import jobs
    return next((j["job_id"] for j in jobs.recent(60) if j["kind"] == "board" and j["state"] == "running"
                 and j.get("project") == slug), None)


def open_shipped_construct(name, new=False):
    """A shipped construct opened from the Constructs page with no model turn. The user's own copy when there is one
    (the newest: shown, still building, or built again); a new copy only when there is none, or with `new`. A
    construct that brings what an evidence board reads (a then-and-now) gets its board made as part of Open, so
    every copy has its board when its view opens."""
    from . import jobs, tools
    if name not in runtime.examples():
        raise ConstructError("no shipped construct %r" % name)
    out = {"yours": False, "build": None, "job_id": None, "board_job": None}
    mine = [] if new else copies_of_construct(name)
    if mine:
        settle({slug for slug, _ in mine})
        slug, folder = mine[0]
        out.update(project=slug, yours=True)
        if not _shown(slug):
            running = next((j for j in jobs.recent(60) if j["kind"] == "build" and j["state"] == "running"
                            and j.get("project") == slug), None)
            if running:
                out.update(build=jobs.record(running["job_id"])["finish"].get("build"), job_id=running["job_id"])
            else:
                info = runtime.read_project(folder)
                out["build"], out["job_id"] = _rebuild_later(slug, folder, folder / (info.get("scene") or "scene.json"))
    else:
        r = json.loads(tools.start({"example": name}))
        if r.get("error"):
            raise ConstructError(r["error"])
        slug, folder = r["project"], runtime.project_dir(r["project"])
        out["project"] = slug
        out["build"], out["job_id"] = _rebuild_later(slug, folder, Path(r["scene"]))
    if runtime.examples()[name].get("evidence") and not _has_board(slug):   # a then-and-now: its board too
        out["board_job"] = _board_running(slug) or tools.board_later(slug)[1]
    return out


def open_example(name, new=False):
    """A shipped world opened from the Worlds page with no model turn. The user's own copy when there is one (the
    newest: shown, still building, or built again if its build was lost); a new copy only when there is none, or
    with `new`. Every build started here is published when it ends, whoever follows it (settle)."""
    if not isinstance(name, str) or not NAME.match(name):
        raise ConstructError("which world? /construct open-world <example>")
    if name not in runtime.example_worlds():
        raise ConstructError("no example world %r" % name)
    mine = [] if new else copies_of_example(name)
    if mine:   # the copy made last: shown, or still building; else an older one that is shown; else built again
        from . import jobs
        settle({slug for slug, _ in mine})
        slug, folder = mine[0]
        if _shown(slug):
            return {"project": slug, "yours": True, "build": None, "job_id": None}
        for j in jobs.recent(60):
            if j["kind"] == "build" and j["state"] == "running" and j.get("project") == slug:
                return {"project": slug, "yours": True, "build": jobs.record(j["job_id"])["finish"].get("build"),
                        "job_id": j["job_id"]}
        older = next((s for s, _ in mine[1:] if _shown(s)), None)
        if older:
            return {"project": older, "yours": True, "build": None, "job_id": None}
        build, job_id = _rebuild_later(slug, folder, folder / "world.json")
        return {"project": slug, "yours": True, "build": build, "job_id": job_id}
    return dict(_from_example({"example": name}, later=True), yours=False)


def place_by_hand(slug, name):
    """A construct put into a world by the user (the card's Add a construct): it stands on the world's first
    placement, in its middle, to be dragged where it belongs; checked, saved, logged as the user's and rebuilt."""
    if not isinstance(slug, str) or not NAME.match(slug):
        raise ConstructError("which world? /construct place <world> <construct>")
    if not isinstance(name, str) or not name or len(name) > 200:
        raise ConstructError("which construct? your project, a shipped construct or a gallery name")
    folder = runtime.project_dir(slug)
    path, doc = _load(folder)
    _gate(folder, [name])   # the user's own hand, the same rule: the override is the owner's, on the command line
    rel = _bring(folder, name)
    base = runtime.slugify(_source(name)[0])[:40] or "construct"
    pid, n = base, 2
    while any(p["id"] == pid for p in doc["placements"]):
        pid, n = "%s-%d" % (base, n), n + 1
    one = {"id": pid, "construct": rel}
    if doc["placements"]:
        one["on"] = doc["placements"][0]["id"]
    doc["placements"].append(one)
    before = json.loads(path.read_text(encoding="utf-8"))
    checked = check(doc, folder, settle=[pid])   # it lands on what is under it: a floor, the paving
    if checked.get("errors"):
        raise ConstructError("the world would not be valid:\n" + "\n".join(checked["errors"]))
    doc = checked.pop("doc", doc)
    checked.pop("moved", None)
    runtime.write_json(path, doc)
    stamp = _log(folder, before, {"op": "place", "by": "user", "placement": pid, "args": {"construct": name}})
    build, job_id = _rebuild_later(slug, folder, path)
    return dict(_summary(checked), world=slug, placed=pid, build=build, job_id=job_id, undo="edits/%s-before.json" % stamp)


def remove_by_hand(slug, pid):
    """A placement taken out of a world by the user (the card's Remove); what stood on it goes too only if the user
    asks again for each: it is refused while anything stands on it."""
    folder = runtime.project_dir(slug)
    path, doc = _load(folder)
    idx = next((i for i, p in enumerate(doc["placements"]) if p["id"] == pid), None)
    if idx is None:
        raise ConstructError("no placement %r in %s" % (pid, slug))
    if idx == 0:
        raise ConstructError("%s holds the others; it stays" % pid)
    on_it = [p["id"] for p in doc["placements"] if p.get("on", "").split("/")[0] == pid]
    if on_it:
        raise ConstructError("%s carries %s; take those off first" % (pid, ", ".join(on_it)))
    before = json.loads(path.read_text(encoding="utf-8"))
    doc["placements"].pop(idx)
    checked = _save_checked(path, doc, folder)
    stamp = _log(folder, before, {"op": "remove", "by": "user", "placement": pid})
    build, job_id = _rebuild_later(slug, folder, path)
    return dict(_summary(checked), world=slug, removed=pid, build=build, job_id=job_id, undo="edits/%s-before.json" % stamp)


def duplicate_by_hand(slug, pid):
    """Another of a placement's construct, set down beside it (the card's Duplicate), facing the same way."""
    folder = runtime.project_dir(slug)
    path, doc = _load(folder)
    src = next((p for p in doc["placements"] if p["id"] == pid), None)
    if src is None or "sky" in src:
        raise ConstructError("no placement %r to duplicate in %s" % (pid, slug))
    res = check(doc, folder)
    row = next(r for r in res["placements"] if r["id"] == pid)
    width = (row.get("size_m") or [1, 1, 1])[0]
    base, n = re.sub(r"-\d+$", "", pid), 2
    new_id = "%s-%d" % (base, n)
    while any(p["id"] == new_id for p in doc["placements"]):
        n += 1
        new_id = "%s-%d" % (base, n)
    twin = json.loads(json.dumps(src))
    twin["id"] = new_id
    twin.pop("note", None)
    at = list(twin.get("at") or [0.0, 0.0, 0.0])
    at[0] = round(at[0] + width + 0.4, 3)
    twin["at"] = at
    doc["placements"].append(twin)
    before = json.loads(path.read_text(encoding="utf-8"))
    checked = check(doc, folder, settle=[new_id])
    if checked.get("errors"):
        raise ConstructError("the world would not be valid:\n" + "\n".join(checked["errors"]))
    doc = checked.pop("doc", doc)
    checked.pop("moved", None)
    runtime.write_json(path, doc)
    stamp = _log(folder, before, {"op": "duplicate", "by": "user", "placement": new_id, "args": {"of": pid}})
    build, job_id = _rebuild_later(slug, folder, path)
    return dict(_summary(checked), world=slug, placed=new_id, build=build, job_id=job_id, undo="edits/%s-before.json" % stamp)


def _lens(fov):
    """A vertical field of view the page can draw: degrees strictly between 0 and 180 (scene.VIEW_FOV_RANGE)."""
    return isinstance(fov, (int, float)) and not isinstance(fov, bool) and 0 < fov < 180


def still(slug, build, camera):
    """A picture of a project's build from the given camera: <project>/stills/<id>.png, listed with its files."""
    if not re.match(r"^\d{8}-\d{6}-[0-9a-f]{4}$", str(build)):
        raise ConstructError("which build? (its id)")
    folder = runtime.project_dir(slug)
    page = runtime.shown_root() / slug / build / "construct.html"
    if not page.is_file():
        raise ConstructError("no build %s of %s" % (build, slug))
    cam = {k: camera.get(k) for k in ("target", "yaw", "pitch", "dist", "fov", "focus") if isinstance(camera, dict) and k in camera}
    if cam and not (isinstance(cam.get("target"), list) and len(cam["target"]) == 3 and all(isinstance(v, (int, float)) for v in cam["target"])):
        raise ConstructError("the camera is {target: [x, y, z], yaw, pitch, dist}")
    if "fov" in cam and not _lens(cam["fov"]):
        raise ConstructError("the camera's fov is its vertical field of view in degrees, more than 0 and less than 180")
    out = folder / "stills" / ("%s.png" % runtime.new_id())
    out.parent.mkdir(parents=True, exist_ok=True)
    spec = _temp_json(folder, ".still-")
    try:
        runtime.write_json(spec, {"page": str(page), "camera": cam, "out": str(out),
                                  "mode": camera.get("mode") if isinstance(camera, dict) else None,
                                  "solid": bool(camera.get("solid")) if isinstance(camera, dict) else False})
        code, _, err = runtime.run_child("still", str(spec), timeout=180, cwd=folder)
    finally:
        spec.unlink(missing_ok=True)
    if code != 0 or not out.is_file():
        raise ConstructError("the picture could not be made: %s" % ((err or "").strip().splitlines() or ["no browser"])[-1])
    runtime.record_item(slug, "file", out, title="Picture")
    return str(out)


def save_view(slug, name, camera):
    """The camera where someone left it, kept as a named view of the world (a button for the next visit, a shot)."""
    label = str(name).replace("-", " ").replace("_", " ").strip()[:48] or "View"
    vid = runtime.slugify(label)[:40] or "view"
    if not isinstance(camera, dict) or not (isinstance(camera.get("target"), list) and len(camera["target"]) == 3):
        raise ConstructError("the camera is {target: [x, y, z], yaw, pitch, dist}")
    args = {"op": "view", "world": slug, "id": vid, "label": label.capitalize()}
    folder = runtime.project_dir(slug)
    path, doc = _load(folder)
    pr = doc.setdefault("presentation", {})
    views = [v for v in pr.get("views", []) if v.get("id") != vid]
    views.append({"id": vid, "label": label.capitalize(), "target": [round(float(x), 3) for x in camera["target"]],
                  "yaw": round(float(camera.get("yaw", 0)) % 360, 2), "pitch": max(-89, min(89, round(float(camera.get("pitch", 15)), 2))),
                  "distance_m": max(0.05, round(float(camera.get("dist", 10)), 3))})
    fov = camera.get("fov")
    if _lens(fov) and fov != HOUSE_LENS:
        views[-1]["fov"] = round(float(fov), 2)   # a view's own lens goes with it; the house lens is the default
    pr["views"] = views
    before = json.loads(path.read_text(encoding="utf-8"))
    _save_checked(path, doc, folder)
    _log(folder, before, {"op": "view", "by": "user", "placement": vid, "args": {"camera": True}})
    build, job_id = _rebuild_later(slug, folder, path)
    return {"world": slug, "view": vid, "build": build, "job_id": job_id}


FINISH_NAMES = ("paint", "brushed", "chrome", "wood", "rubber", "plastic", "glass", "light")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
PATTERN = re.compile(r"^[A-Za-z0-9_.*?\[\]-]{1,120}$")


def _finish_target(folder, placement):
    """The scene whose map a colour goes into: a world's placement (its own copy, inside the world) or the
    project's own scene. Returns (scene path, the file that undo and the rebuild read: world.json or the scene)."""
    if (folder / "world.json").is_file():
        path, doc = _load(folder)
        p = next((q for q in doc["placements"] if q.get("id") == placement), None)
        if p is None:
            raise ConstructError("no placement %r in this world" % placement)
        c = str(p.get("construct") or "")
        scene = folder / c if c.endswith(".json") else folder / "constructs" / c / "scene.json"
        scene = scene.resolve()
        if not scene.is_file() or folder.resolve() not in scene.parents:
            raise ConstructError("%s is not kept in this world, so its colours cannot change here" % placement)
        if scene.name == "world.json":
            raise ConstructError("%s is a world of its own: open it to change its colours" % placement)
        return scene, path
    scene = Path(runtime.read_project(folder).get("scene") or "scene.json")
    scene = scene if scene.is_absolute() else folder / scene
    if not scene.is_file():
        raise ConstructError("project %s has no scene yet" % folder.name)
    return scene, scene


def finish_by_hand(slug, change):
    """A colour and a finish chosen on the card (its Finish mode), with no model turn: a rule at the top of the
    construct's own material map (scene.materials.json, or the map it already has), which the page's solid view and
    every export read. In a world it is the world's own copy of the construct, every placement of that copy. Logged
    as the user's and undone like any change; rebuilt."""
    if not isinstance(slug, str) or not NAME.match(slug):
        raise ConstructError("which project? /construct finish <project> <change>")
    if not isinstance(change, dict) or set(change) - {"placement", "parts", "material", "color", "finish"}:
        raise ConstructError("finish: {placement?, parts or material, color, finish}")
    material = change.get("material")
    if material is not None and (not isinstance(material, str) or not 0 < len(material) <= 120):
        raise ConstructError("finish: material is the name of one of the map's materials")
    parts = change.get("parts")
    parts = [parts] if isinstance(parts, str) else parts
    if material is None and (not isinstance(parts, list) or not 0 < len(parts) <= 64 or
                             not all(isinstance(x, str) and PATTERN.match(x) for x in parts)):
        raise ConstructError("finish: parts is a part id or pattern (tyre-*), or a list of them")
    color, fin = change.get("color"), change.get("finish")
    if not isinstance(color, str) or not HEX.match(color):
        raise ConstructError("finish: color is #rrggbb")
    if fin not in FINISH_NAMES:
        raise ConstructError("finish: finish is one of %s" % ", ".join(FINISH_NAMES))
    folder = runtime.project_dir(slug)
    scene, rebuild = _finish_target(folder, change.get("placement"))
    target = runtime.map_beside(scene) or scene.with_name("scene.materials.json")
    old = target.read_text(encoding="utf-8") if target.is_file() else None
    doc = json.loads(old) if old else {"about": "Colours chosen by hand on the card.", "materials": []}
    if not isinstance(doc.get("materials"), list):
        raise ConstructError("the map %s cannot be read" % target.name)
    if material is not None:   # a material changed whole (Freeborn Red: the body, the doors, the wings), where it is
        rule = next((r for r in doc["materials"] if r.get("name") == material), None)
        if rule is None:
            raise ConstructError("the map has no material called %r" % material)
        was = re.match(r"^Repainted by hand \(was (.+)\)$", material)
        rule.update({"color": color.lower(), "finish": fin,   # its name says it changed: Blender and exports show it
                     "name": "Repainted by hand (was %s)" % (was.group(1) if was else material)})
        for k in ("metallic", "roughness"):   # the new finish's own, not the old one's
            rule.pop(k, None)
        parts = [rule["parts"]] if isinstance(rule["parts"], str) else list(rule["parts"])
    else:
        same = sorted(parts)
        rules = [r for r in doc["materials"]
                 if sorted([r["parts"]] if isinstance(r.get("parts"), str) else (r.get("parts") or [])) != same]
        rule = {"parts": parts, "name": "Chosen by hand: %s %s" % (fin, color.lower()), "color": color.lower(), "finish": fin}
        doc["materials"] = [rule] + rules
    _edits(folder)
    stamp = runtime.new_id()
    where = target.resolve()
    runtime.write_json(folder / "edits" / ("%s-map-before.json" % stamp),
                       {"map": str(where.relative_to(folder.resolve()) if folder.resolve() in where.parents else where),
                        "content": old})
    runtime.write_json(target, doc)
    with open(folder / "edits" / "log.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"id": stamp, "op": "finish", "by": "user", "placement": change.get("placement") or "",
                             "parts": parts, "material": material, "color": color.lower(), "finish": fin}) + "\n")
    build, job_id = _rebuild_later(slug, folder, rebuild)
    return {"project": slug, "map": target.name, "rule": rule, "build": build, "job_id": job_id}


def undo(slug):
    """The world as it was before its last change (by the agent or by hand), rebuilt."""
    if not isinstance(slug, str) or not NAME.match(slug):
        raise ConstructError("which world? /construct undo <world>")
    folder = runtime.project_dir(slug)
    log = folder / "edits" / "log.jsonl"
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()] if log.is_file() else []
    undone = {r.get("undoes") for r in rows if r.get("op") == "undo"}
    kept = lambda r: (folder / "edits" / ("%s-%s.json" % (r["id"], "map-before" if r.get("op") == "finish" else "before"))).is_file()
    last = next((r for r in reversed(rows) if r.get("op") != "undo" and r["id"] not in undone and kept(r)), None)
    if last is None:
        raise ConstructError("nothing to undo in %s" % slug)
    if last.get("op") == "finish":   # a colour chosen by hand: the map as it was (or none, if there was none)
        saved = json.loads((folder / "edits" / ("%s-map-before.json" % last["id"])).read_text(encoding="utf-8"))
        target = Path(saved["map"])
        target = target if target.is_absolute() else folder / target
        if saved.get("content") is None:
            target.unlink(missing_ok=True)
        else:
            target.write_text(saved["content"], encoding="utf-8")
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"id": runtime.new_id(), "op": "undo", "by": "user", "undoes": last["id"],
                                 "placement": last.get("placement", "")}) + "\n")
        _, rebuild = _finish_target(folder, last.get("placement"))
        build, job_id = _rebuild_later(slug, folder, rebuild)
        return {"world": slug, "undid": "finish", "placement": last.get("placement", ""), "build": build, "job_id": job_id}
    path, doc = _load(folder)
    prior = json.loads((folder / "edits" / ("%s-before.json" % last["id"])).read_text(encoding="utf-8"))
    res = check(prior, folder)
    if res.get("errors"):
        raise ConstructError("the earlier world no longer checks:\n" + "\n".join(res["errors"]))
    runtime.write_json(path, prior)
    _log(folder, doc, {"op": "undo", "by": "user", "undoes": last["id"], "placement": last.get("placement", "")})
    build, job_id = _rebuild_later(slug, folder, path)
    return dict(_summary(res), world=slug, undid=last.get("op"), placement=last.get("placement", ""), build=build,
                job_id=job_id)


HANDLERS = {"construct_world": world}
