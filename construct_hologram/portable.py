"""Portable work: a construct or a world packed whole, and resumed later by another agent, provider, harness or
workflow with nothing lost (docs/PORTABLE.md).

    construct pack FOLDER [--out X.zip | --out DIR] [--attach NOTES.md ...]
    construct resume PACK [--into DIR]

A pack holds the project's folder as it is (project/), for a world each member's own project (members/<name>/: where
its rounds ran), any notes given with --attach (attachments/), a generated HANDOFF.md for whoever resumes, human or
model, and manifest.json: the pack's format and version, the engine's version and commit, a checksum of every file,
and the state of each member (rounds, best round and scores, status, open warnings and ledger items, the next
action), the sources with their rights, the decisions recorded, the budget and the usage so far. Packing reads only:
nothing in the source changes. Caches and build products that can be made again (builds/, review/, exports/,
films/, stills/, metrics.html...) stay out, and the manifest says which and how to make them again. Free-form notes
(a coordinator's PRAGUE-STATE.md) are carried byte for byte as attachments, never read for meaning.

Resume checks every checksum (a changed, missing or added file is refused), refuses a pack from a newer engine,
upgrades one from an older engine through the migrations below after a verified backup, restores the project (and
its members beside it, as a projects folder holds them) and says where to start. A run that was going on resumes
paused (resumed.json beside its state: the first `rounds` command takes it), never finished.
"""

import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import time
import zipfile
from pathlib import Path

from . import procenv, product, usage

FORMAT = "construct-pack"
VERSION = 1
MANIFEST = "manifest.json"
HANDOFF = "HANDOFF.md"
RESUMED = "resumed.json"
ATTACHMENTS = "attachments"   # a pack's notes, restored beside the project: carried, never interpreted
# made again from what the pack holds: left out, and said so
EXCLUDED = {"builds": "construct build makes it again", "review": "construct review captures it again",
            "exports": "construct export writes it again", "films": "construct video renders it again",
            "stills": "the page's still button takes it again", "work": "scratch: a command's working files",
            "__pycache__": "Python's cache", "kit": "construct kit makes it again"}
EXCLUDED_FILES = {"metrics.html": "construct metrics --html writes it again", ".DS_Store": "the Finder's cache"}
KEEP_UNDER = ("checkpoints", "packets")   # the run's memory: everything kept, whatever its name
# a project's own files: everything else at its top that is text for people is a note, carried as an attachment
OWN = {"scene.json", "scene.params.json", "scene.materials.json", "world.json", "project.json", "state.json",
       "ledger.json", "rounds.md", "metrics.json", "defects.md", "budget.json", ".source.json", HANDOFF, RESUMED}
NOTE_SUFFIXES = (".md", ".txt", ".markdown")


class PackError(ValueError):
    pass


# ---------------------------------------------------------------------------- the engine

def engine_commit():
    """The commit this engine was built from: the checkout's HEAD when it runs from one, else None."""
    root = Path(__file__).resolve().parent.parent
    if not (root / ".git").exists():
        return None
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10,
                           env=procenv.minimal())
    except (OSError, subprocess.SubprocessError):
        return None
    v = r.stdout.strip()
    return v if r.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", v) else None


def engine():
    return {"name": product.NAME, "version": product.VERSION, "commit": engine_commit(), "contract": product.CONTRACT}


def version_tuple(v):
    nums = [int(x) for x in re.findall(r"\d+", str(v or ""))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


# ---------------------------------------------------------------------------- what a project holds

def _json(path):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return doc if isinstance(doc, dict) else None


def kind_of(folder):
    folder = Path(folder)
    if (folder / "world.json").is_file():
        return "world"
    if any((folder / n).is_file() for n in ("scene.json", "scene.params.json", "project.json", "state.json")):
        return "construct"
    return None


def scene_path(folder):
    """The folder's working scene: its run's, its project's, else scene.json (or the parameter document)."""
    folder = Path(folder)
    run = usage.run_dir(folder)
    st = _json(run / "state.json") if run else None
    if st and st.get("format") == "construct-rounds" and isinstance(st.get("scene"), str):
        return run / st["scene"]
    info = _json(folder / "project.json") or {}
    if isinstance(info.get("scene"), str):
        p = Path(info["scene"])
        return p if p.is_absolute() else folder / p
    for n in ("world.json", "scene.json", "scene.params.json"):
        if (folder / n).is_file():
            return folder / n
    return None


def _inside(path, folder):
    try:
        Path(path).resolve().relative_to(Path(folder).resolve())
        return True
    except ValueError:
        return False


def _project_of(path):
    """The project folder a source path names: a scene's folder, or the project above a checkpoint's scene."""
    p = Path(path)
    f = p if p.is_dir() else p.parent
    if f.name.startswith("round-") and f.parent.name == "checkpoints":
        f = f.parent.parent
    return f


def _planned(world, name, why):
    """A member the world plans but has not placed yet (a placeholder stands in): its own project, packed with the
    world. `why`: how it came in (the world's own plan, authoring.members, or `pack --with`)."""
    p = Path(name).expanduser()
    f = p if p.is_absolute() else Path(world).parent / name
    f = _project_of(f) if f.exists() else f
    m = {"key": f.name, "construct": None, "placements": [], "copy": None, "origin": name, "kind": "planned",
         "folder": None, "scene": None, "placed": False, "planned_by": why}
    if f.is_dir() and kind_of(f):
        m["folder"] = str(f.resolve())
        sp = scene_path(f)
        m["scene"] = str(sp) if sp else None
    else:
        m["kind"] = "planned-missing"
    sc = _json(m["scene"]) if m["scene"] else None
    m["title"] = (sc or {}).get("title") or m["key"]
    return m


def members(world, extra=()):
    """A world's placed constructs, one per copy: {key, construct, placements, title, copy, origin, kind, folder,
    scene}. kind: project (its own project, where its rounds ran: packed beside the world), inside (it lives in the
    world's folder), shipped (a construct the engine or the gallery ships), copy (no source recorded: it came with
    the world), missing (its source is not on this machine: only the world's copy travels)."""
    world = Path(world).resolve()
    doc = _json(world / "world.json") or {}
    groups = {}
    for p in doc.get("placements") or []:
        c = p.get("construct") if isinstance(p, dict) else None
        if isinstance(c, str):
            groups.setdefault(c, []).append(p.get("id"))
    out = []
    for c, ids in groups.items():
        copy = (world / c).parent
        rec = _json(copy / ".source.json")
        origin = rec.get("origin") if rec else None
        m = {"key": copy.name, "construct": c, "placements": ids, "copy": str(copy), "origin": origin,
             "kind": "copy", "folder": None, "scene": str(world / c)}
        if isinstance(origin, str) and origin.startswith("shipped:"):
            m["kind"] = "shipped"
        elif isinstance(origin, str) and origin:
            o = Path(origin).expanduser()
            src = o if o.is_absolute() else world.parent / origin
            if src.exists():
                f = _project_of(src)
                m.update(kind="project", folder=str(f.resolve()))
                m["scene"] = str(src if src.is_file() else (scene_path(f) or f / "scene.json"))
                if _inside(f, world):
                    m["kind"] = "inside"
            elif not o.is_absolute() and "/" not in origin and not origin.endswith(".json"):
                m["kind"] = "shipped"   # a name, not a path: the plugin's own or the gallery's construct
            else:
                m["kind"] = "missing"
        if m["kind"] in ("copy", "shipped", "missing") and usage.run_dir(copy):
            m.update(kind="inside", folder=str(copy.resolve()))   # its rounds ran in the world's copy
        sc = _json(m["scene"]) or {}
        m["title"] = sc.get("title") or m["key"]
        m["placed"] = True
        out.append(m)
    # planned and not placed yet: the world's own plan (authoring.members), then any named at packing (`--with`)
    seen = {str(Path(m["folder"]).resolve()) for m in out if m.get("folder")} | {str(world)}
    planned = (doc.get("authoring") or {}).get("members") if isinstance(doc.get("authoring"), dict) else None
    for name, why in [(n, "the world's plan (authoring.members)") for n in (planned if isinstance(planned, list) else [])
                      if isinstance(n, str) and n.strip()] + [(n, "named at packing (--with)") for n in extra]:
        m = _planned(world, name.strip(), why)
        if m["folder"] in seen or (m["folder"] is None and any(x["origin"] == m["origin"] for x in out)):
            continue
        if m["folder"]:
            seen.add(m["folder"])
        out.append(m)
    return out


def _tokens(name):
    return [t for t in re.split(r"[-_.\s]+", name.lower()) if t]


def related_left_out(world, packed):
    """Projects beside the world that look like part of it but are not in the pack (never taken in silently):
    sharing the world's name's first words (prague-christmas-2023-*), or recorded as built for it (project.json
    for_world)."""
    world = Path(world).resolve()
    doc = _json(world / "world.json") or {}
    names = {str(x).strip().lower() for x in (doc.get("title"), doc.get("id"), world.name) if x}
    wt = _tokens(world.name)
    out = []
    try:
        sibs = sorted(p for p in world.parent.iterdir() if p.is_dir() and not p.name.startswith("."))
    except OSError:
        return out
    for p in sibs:
        r = p.resolve()
        if r == world or str(r) in packed or not kind_of(p):
            continue
        why = []
        pt = _tokens(p.name)
        common = 0
        while common < min(len(wt), len(pt)) and wt[common] == pt[common]:
            common += 1
        if common >= 2:
            why.append("its name shares the world's \"%s-\"" % "-".join(wt[:common]))
        info = _json(p / "project.json") or {}
        fw = info.get("for_world")
        if isinstance(fw, str) and fw.strip().lower() in names:
            why.append("recorded as built for this world (project.json for_world)")
        if why:
            out.append({"project": p.name, "why": "; ".join(why), "archived": bool(info.get("archived")),
                        "state": state_of(p, audit_it=False)["status"]})
    return out


def _run_json(folder):
    """A folder's round state, wherever its rounds keep it (the folder, or its run folder); {} when none."""
    run = usage.run_dir(folder)
    return (_json(run / "state.json") or {}) if run else {}


def _where(where, state):
    """The folder a next action names: the run's own folder when the rounds keep their state in one."""
    return "%s/%s" % (where, state["run"]) if state.get("run") else where


def _ledger_open(folder):
    led = _json(Path(folder, "ledger.json")) or {}
    return [{"id": i.get("id"), "status": i.get("status"), "severity": i.get("severity"), "title": i.get("title")}
            for i in led.get("items") or [] if isinstance(i, dict) and i.get("status") in ("open", "regressed")]


STATUSES = ("accepted", "placed", "in progress", "paused", "plateaued", "budget-blocked", "not started")


def run_status(st, resumed=False, in_world=True):
    """A run's status in plain words: accepted (a quality stop), placed (it ended on its cap or a time ceiling: as it
    stands; `finished` outside a world), in progress, paused (paused, or resumed from a pack and not yet taken up),
    plateaued (rounds in a row without a win), budget-blocked (paused at its budget), not started (no rounds)."""
    if not st:
        return "not started"
    s = st.get("status")
    if s == "paused":
        return "budget-blocked" if (st.get("pause") or {}).get("kind") == "budget" else "paused"
    if s == "running":
        return "paused" if (resumed or st.get("paused")) else "in progress"
    stop = str(st.get("stop") or "")
    if stop.startswith("every criterion at 3"):
        return "accepted"
    if "did not beat" in stop:
        return "plateaued"
    return "placed" if in_world else "finished"


NEXT = {"authoring": "edit the scene on at most 4 ledger items, tag each edit (`construct rounds change ID \"what\"`), "
                     "then `construct rounds packet`",
        "checkpointed": "the round is checked in: `construct rounds packet` writes its critic packet",
        "packet": "give the waiting packet (packets/round-NN/) to ONE fresh critic, then `construct rounds record "
                  "answer.json`",
        "recorded": "the next round: edit, tag, `construct rounds packet`"}


def next_action(status, st, where, gate=0, stale=False):
    """The next thing to do, as a command with the folder named (`where`: as the resumer will see it)."""
    d = "--dir %s" % where
    if status == "not started":
        out = "start its rounds: `construct rounds start %s/scene.json --mode masterpiece %s`" % (where, d)
    elif status == "budget-blocked":
        out = ("its budget is spent (%s): only the person raises it (`construct budget <folder> --rounds N`); then "
               "`construct rounds status %s` resumes it" % ((st.get("pause") or {}).get("why", "the budget"), d))
    elif status in ("paused", "in progress"):
        out = "`construct rounds status %s` (it resumes the run, the time since not counted), then %s" % (
            d, NEXT.get(st.get("step"), "continue"))
    elif status == "accepted":
        out = "nothing: accepted (every criterion at 3)"
    elif str(st.get("stop") or "").startswith("stopped at the person's request"):
        out = "nothing: %s" % st.get("stop")
    elif status == "plateaued":
        out = "plateaued (%s): the person decides; more only at their request (`construct rounds extend`)" % st.get("stop")
    else:
        out = "as it stands (%s): more rounds only at the person's request (`construct rounds extend --rounds N %s`)" % (
            st.get("stop") or "ended", d)
    if gate:
        out += "; first answer its %d open solid-view warning%s (fix each, or a reason in defects.md)" % (
            gate, "" if gate == 1 else "s")
    if stale:
        out += "; its project is newer than the world's copy: `construct world refresh` brings it in"
    return out


def state_of(folder, scene=None, audit_it=True, in_world=True):
    """A run's state, read only (the files as they are; nothing is ticked or saved): rounds, best round and its
    scores, status, open ledger items, open audit warnings by code and the solid-view rows the gate asks a reason for."""
    folder = Path(folder)
    run = usage.run_dir(folder) or folder   # its rounds' own folder (rounds start --dir run), else the folder
    st = _json(run / "state.json")
    st = st if st and st.get("format") == "construct-rounds" else None
    resumed = (run / RESUMED).is_file()
    hist = (st or {}).get("history") or []
    best = (st or {}).get("best_round")
    best_h = next((h for h in hist if isinstance(h, dict) and h.get("round") == best), None)
    out = {"status": run_status(st, resumed, in_world), "rounds": len(hist), "best_round": best,
           "scores": (best_h or {}).get("scores"), "tier": (st or {}).get("tier"),
           "round": (st or {}).get("round"), "step": (st or {}).get("step"), "stop": (st or {}).get("stop"),
           "open_items": _ledger_open(run) if st else [], "warnings": None, "gate": None,
           "run": run.relative_to(folder).as_posix() if run != folder else None}
    if st and st.get("status") == "paused":
        out["pause"] = st.get("pause")
    sp = Path(scene) if scene else scene_path(folder)
    if audit_it and sp is not None and sp.is_file() and sp.name != "world.json":
        out.update(_audit(sp))
    return out


def _audit(sp):
    from . import audit, scene as scene_mod, studio
    try:
        doc = studio.load(str(sp))
        rep = audit.audit(doc, scene_mod.compile_scene(doc))
    except Exception as exc:   # noqa: BLE001 (a scene that does not compile is what the resumer must hear first)
        return {"warnings": {"does-not-compile": 1}, "gate": [], "audit_error": str(exc).splitlines()[0][:200]}
    counts = {}
    for w in rep["warnings"]:
        counts[w["code"]] = counts.get(w["code"], 0) + 1
    reasons = audit.read_reasons(Path(sp).parent / "defects.md")
    gate = []
    if (doc.get("subject") or {}).get("category") == "architecture":
        gate = [{"part": w.get("part"), "code": w["code"], "fix": w.get("fix")}
                for w in audit.open_solid_view(doc, reasons)]
    errors = [e["code"] for e in rep["errors"]]
    return {"warnings": counts, "gate": gate, "errors": errors}


def _sources(doc, where):
    out = []
    for s in doc.get("sources") or []:
        if isinstance(s, dict):
            row = {k: s[k] for k in ("id", "kind", "title", "rights", "licence", "credit", "ref", "date") if s.get(k)}
            row["in"] = where
            out.append(row)
    return out


def _decisions(folder, label):
    """What was decided and recorded in the project, with where it is kept."""
    folder = Path(folder)
    out = []
    from . import audit
    for key, why in sorted(audit.read_reasons(folder / "defects.md").items()):
        out.append({"in": label, "what": "a warning stays: %s" % key, "why": why, "kept": "defects.md"})
    w = _json(folder / "world.json") or {}
    a = w.get("authoring") or {}
    if isinstance(a.get("approach"), dict):
        out.append({"in": label, "what": "how the world is made: %s" % a["approach"].get("mode", "standard"),
                    "why": json.dumps(a["approach"], ensure_ascii=False)[:300], "kept": "world.json authoring.approach"})
    for acc in a.get("accepted_open_warnings") or []:
        if isinstance(acc, dict):
            out.append({"in": label, "what": "the owner accepted open warnings on %s: %s" % (
                acc.get("construct"), ", ".join(acc.get("warnings") or [])), "why": acc.get("why"),
                "kept": "world.json authoring.accepted_open_warnings"})
    st = _run_json(folder)
    if st.get("extension_reason"):
        out.append({"in": label, "what": "the run was extended", "why": st["extension_reason"], "kept": "state.json"})
    if st.get("gate"):
        out.append({"in": label, "what": "a quality stop held back (round %s)" % st["gate"].get("round"),
                    "why": st["gate"].get("text"), "kept": "state.json"})
    b = _json(folder / "budget.json")
    if b:
        out.append({"in": label, "what": "a budget: %s" % ", ".join("%s %s" % (b[k], k) for k in ("rounds", "tokens")
                                                                  if b.get(k)), "why": "set by the person",
                    "kept": "budget.json"})
    return out


def _usage(folder):
    """The usage so far, as recorded (metrics.json) or, while usage is on, read now (read only)."""
    from . import metrics, usage
    m = _json(Path(folder) / "metrics.json") or {}
    out = {"time": metrics.measure(folder)}
    u = m.get("usage") if isinstance(m.get("usage"), dict) else None
    if u and u.get("tokens"):
        out["tokens"] = usage.total(u["tokens"])
        out["recorded"] = u.get("read_at")
    elif usage.enabled():
        try:
            got = usage.measure(folder).get("usage")
        except Exception:   # noqa: BLE001 (a host's records that cannot be read: the pack says so)
            got = None
        if got and got.get("tokens"):
            out["tokens"] = usage.total(got["tokens"])
            out["recorded"] = "read at packing"
    if "tokens" not in out:
        out["tokens"] = None
        out["note"] = "usage was off (opt-in): only the time and the rounds"
    return out


# ---------------------------------------------------------------------------- pack

def _walk(folder, prefix):
    """The files a folder carries, [(pack path, source path)], and what stays out, [{path, why, bytes}]."""
    folder = Path(folder)
    files, out = [], []
    for root, dirs, names in os.walk(folder, followlinks=False):
        rel_root = Path(root).relative_to(folder)
        kept_tree = rel_root.parts and rel_root.parts[0] in KEEP_UNDER
        for d in sorted(dirs):
            full = Path(root, d)
            why = None
            if full.is_symlink():
                why = "a link: not carried (what it points to is not this project's)"
            elif not kept_tree and d in EXCLUDED:
                why = EXCLUDED[d]
            elif d.startswith((".refresh-", ".construct-resume-", ".construct-backup-")):
                why = "a half-done step's temporary folder"
            if why:
                out.append({"path": "%s/%s/" % (prefix, (rel_root / d).as_posix()), "why": why,
                            "bytes": _size(full) if not full.is_symlink() else 0})
                dirs.remove(d)
        dirs.sort()
        for n in sorted(names):
            full = Path(root, n)
            rel = (rel_root / n).as_posix()
            why = None
            if full.is_symlink():
                why = "a link: not carried"
            elif n == HANDOFF and not rel_root.parts:
                why = "an earlier pack's handoff: this pack writes its own"
            elif n in EXCLUDED_FILES:
                why = EXCLUDED_FILES[n]
            elif n.endswith(".tmp") or re.match(r"^\..*\.tmp(-\d+)?$", n) or ".tmp-" in n:
                why = "a half-written file"
            if why:
                out.append({"path": "%s/%s" % (prefix, rel), "why": why, "bytes": 0 if full.is_symlink() else full.stat().st_size})
                continue
            files.append(("%s/%s" % (prefix, rel), full))
    return files, out


def _size(folder):
    n = 0
    for root, _, names in os.walk(folder, followlinks=False):
        for f in names:
            try:
                n += Path(root, f).lstat().st_size
            except OSError:
                pass
    return n


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _notes(folder, prefix):
    """The free-form notes at a folder's top (a coordinator's PRAGUE-STATE.md) and in its attachments/ (an earlier
    pack's, restored there): carried, never interpreted."""
    out = []
    folder = Path(folder)
    for p in sorted(folder.iterdir()):
        if p.is_file() and not p.is_symlink() and p.name not in OWN and p.suffix.lower() in NOTE_SUFFIXES:
            out.append("%s/%s" % (prefix, p.name))
    if (folder / ATTACHMENTS).is_dir() and not (folder / ATTACHMENTS).is_symlink():
        for p in sorted((folder / ATTACHMENTS).rglob("*")):
            if p.is_file() and not p.is_symlink():
                out.append("%s/%s" % (prefix, p.relative_to(folder).as_posix()))
    return out


def _with(target, names, globs):
    """The projects named at packing to come with a world (`--with NAME|PATH`, `--with-glob 'prague-2023-*'`)."""
    out = []
    for n in names or ():
        p = Path(n).expanduser()
        f = p if p.is_absolute() else target.parent / n
        if not (f.is_dir() and kind_of(f)):
            raise PackError("--with %s: no construct project there (a name beside the world, or a path)" % n)
        out.append(str(f) if p.is_absolute() else n)
    for g in globs or ():
        hits = sorted(p.name for p in target.parent.iterdir() if p.is_dir() and fnmatch.fnmatch(p.name, g)
                      and p.resolve() != target and kind_of(p))
        if not hits:
            raise PackError("--with-glob %s: no project beside the world matches" % g)
        out += hits
    return list(dict.fromkeys(out))


def plan(target, attach=(), audit_it=True, with_=(), with_glob=()):
    """What a pack of `target` holds, without writing: the manifest (no checksums yet) and the files."""
    target = Path(target).expanduser().resolve()
    kind = kind_of(target)
    if kind is None:
        raise PackError("%s holds no construct or world (no scene.json, world.json, project.json or state.json)" % target)
    if kind != "world" and (with_ or with_glob):
        raise PackError("--with and --with-glob bring a world's unplaced members; %s is not a world" % target.name)
    folders = [("project", target)]
    mems = members(target, _with(target, with_, with_glob)) if kind == "world" else []
    used = set()
    for m in mems:
        if m["kind"] not in ("project", "planned") or not m.get("folder"):
            continue
        name = Path(m["folder"]).name
        base, n = name, 2
        while name in used or name == target.name:
            name, n = "%s-%d" % (base, n), n + 1
        used.add(name)
        if not any(Path(f) == Path(m["folder"]) for _, f in folders):
            folders.append(("members/" + name, Path(m["folder"])))
        m["packed"] = next(p for p, f in folders if Path(f) == Path(m["folder"]))
    files, excluded, notes = [], [], []
    for prefix, f in folders:
        got, out = _walk(f, prefix)
        files += got
        excluded += out
        notes += _notes(f, prefix)
    for a in attach:
        a = Path(a).expanduser()
        if not a.is_file():
            raise PackError("--attach %s is not a file" % a)
        dest = "attachments/%s" % a.name
        if any(p == dest for p, _ in files):
            raise PackError("two attachments named %s" % a.name)
        files.append((dest, a.resolve()))
        notes.append(dest)
    main_scene = scene_path(target)
    title = (_json(target / "world.json") or _json(main_scene) if main_scene else None) or {}
    title = title.get("title") if isinstance(title, dict) else None
    sources, decisions = [], []
    for prefix, f in folders:
        sp = scene_path(f)
        doc = _json(sp) if sp else None
        if doc:
            sources += _sources(doc, prefix)
        decisions += _decisions(f, prefix)
    rows = []
    if kind == "world":
        for m in mems:
            row = {k: m[k] for k in ("key", "title", "placements", "kind", "origin")}
            row["construct"], row["placed"] = m["construct"], m.get("placed", True)
            if m["kind"] in ("planned", "planned-missing"):
                row["planned_by"] = m["planned_by"]
                if not m.get("folder"):
                    row.update(status="missing", packed=None, rounds=0,
                               next="not placed yet, and its project (%s) is not on this machine: not in the pack"
                                    % m["origin"])
                    rows.append(row)
                    continue
                row["packed"] = m["packed"]
                s = state_of(m["folder"], m["scene"], audit_it)
                s["next"] = next_action(s["status"], _run_json(m["folder"]),
                                        _where(Path(m["packed"]).name, s), len(s.get("gate") or [])) + (
                    "; not placed yet (a placeholder may stand in): `construct world place <world> --construct "
                    "<its folder>` when it is ready")
                row.update(s)
                rows.append(row)
                continue
            if m.get("packed"):
                row["packed"] = m["packed"]
                where = Path(m["packed"]).name
            else:
                inner = Path(m["folder"] or m["copy"]).relative_to(target).as_posix()
                row["packed"] = "project/" + inner
                where = "%s/%s" % (target.name, inner)
            if m.get("folder"):
                stale = False
                if m["kind"] == "project":
                    copy_scene, src = Path(m["copy"]) / Path(m["construct"]).name, Path(m["scene"])
                    stale = copy_scene.is_file() and src.is_file() and copy_scene.read_bytes() != src.read_bytes()
                s = state_of(m["folder"], m["scene"], audit_it)
                s["next"] = next_action(s["status"], _run_json(m["folder"]), _where(where, s),
                                        len(s.get("gate") or []), stale)
                s["copy_behind_project"] = stale
                row.update(s)
            else:
                row.update(state_of(m["copy"], m["scene"], audit_it))
                row["status"] = "placed" if m["kind"] in ("shipped", "copy") else "not started"
                row["next"] = ("nothing: %s" % ("a construct the engine or gallery ships" if m["kind"] == "shipped"
                                                else "it came with the world")) if m["kind"] in ("shipped", "copy") \
                    else "its source (%s) is not in this pack: only the world's copy travels" % m.get("origin")
            rows.append(row)
    own = state_of(target, None, audit_it and kind == "construct", in_world=False)
    own["next"] = next_action(own["status"], _run_json(target), _where(target.name, own), len(own.get("gate") or []))
    from . import budget
    man = {"format": FORMAT, "version": VERSION, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "kind": kind,
           "name": target.name, "title": title or target.name, "engine": engine(), "project": "project",
           "state": own, "members": rows, "sources": sources, "decisions": decisions,
           "budget": budget.summary(target), "usage": {p: _usage(f) for p, f in folders},
           "attachments": notes, "excluded": excluded,
           "related_left_out": related_left_out(target, {str(Path(f).resolve()) for _, f in folders})
           if kind == "world" else [],
           "how_to_regenerate": "construct build / review / export from the scene; nothing left out is needed to go on"}
    return man, files, [f for _, f in folders]


def pack(target, out=None, attach=(), audit_it=True, with_=(), with_glob=()):
    """Write the pack of `target` (a folder, or a .zip by its name) and return its manifest. The source is only read."""
    target = Path(target).expanduser().resolve()
    man, files, folders = plan(target, attach, audit_it, with_, with_glob)
    out = Path(out).expanduser() if out else Path.cwd() / ("%s.construct-pack.zip" % target.name)
    out = out.resolve()
    if out.exists():
        raise PackError("%s exists: name a new pack" % out)
    for f in folders:
        if _inside(out, f):
            raise PackError("the pack would be written inside %s, which it packs: put it elsewhere (--out)" % f)
    table = {}
    for p, src in files:
        st = src.stat()
        table[p] = {"sha256": _sha(src), "bytes": st.st_size, "mtime": round(st.st_mtime, 3)}
    handoff = handoff_text(man).encode("utf-8")
    table[HANDOFF] = {"sha256": hashlib.sha256(handoff).hexdigest(), "bytes": len(handoff)}
    man["files"] = dict(sorted(table.items()))
    text = (json.dumps(man, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
    if out.suffix.lower() == ".zip":
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name("." + out.name + ".tmp")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(_info(MANIFEST, time.time()), text)
            z.writestr(_info(HANDOFF, time.time()), handoff)
            for p, src in sorted(files):
                with open(src, "rb") as f, z.open(_info(p, src.stat().st_mtime), "w") as dst:
                    shutil.copyfileobj(f, dst, 1 << 20)
        tmp.replace(out)
    else:
        tmp = out.with_name("." + out.name + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        for p, src in files:
            d = tmp / p
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, d)
        (tmp / HANDOFF).write_bytes(handoff)
        (tmp / MANIFEST).write_bytes(text)
        tmp.replace(out)
    man["out"] = str(out)
    return man


def _info(name, mtime):
    t = time.localtime(max(mtime, 315532800))
    zi = zipfile.ZipInfo(name, date_time=t[:6])
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = 0o644 << 16
    return zi


# ---------------------------------------------------------------------------- HANDOFF.md

def _scores(s):
    return ", ".join("%s %s" % (k, v) for k, v in sorted((s or {}).items())) or "none yet"


def handoff_text(man):
    """The page for whoever resumes, human or model: what this is, where each part stands, what to do next."""
    L = ["# Handoff: %s" % man["title"], "",
         "A Construct %s packed %s by Construct %s%s. Everything needed to go on is here; what was left out can be made "
         "again (see the end)." % ("world" if man["kind"] == "world" else "construct", man["created"],
                                   man["engine"]["version"], " (commit %s)" % man["engine"]["commit"][:12]
                                   if man["engine"].get("commit") else ""), "",
         "## Resume", "",
         "1. `construct resume <this pack> --into <a folder>` checks every file, restores the %s%s and prints where to "
         "start." % ("world" if man["kind"] == "world" else "project",
                     " with each member's own project beside it" if man["kind"] == "world" else ""),
         "2. For each run below, `construct rounds status --dir <its folder>` first: a run that was going on resumes "
         "paused (the time since is not counted), never finished.",
         "3. Then the next action listed for it. The rules are the skill's: one fresh critic a round, at most 4 ledger "
         "items a round, every solid-view warning fixed or given a reason in defects.md.", ""]
    s = man["state"]
    if man["kind"] == "construct":
        L += ["## Where it stands", "",
              "- Status: **%s**%s" % (s["status"], " (%s)" % s["stop"] if s.get("stop") else ""),
              "- Rounds: %d recorded; best round %s, scores: %s" % (s["rounds"], s["best_round"], _scores(s["scores"])),
              "- Next: %s" % s["next"]]
        L += _open_lines(s)
        L.append("")
    else:
        L += ["## Members", "",
              "| member | status | rounds | best | where |", "|---|---|---|---|---|"]
        for m in man["members"]:
            L.append("| %s (%s) | %s%s | %s | %s | %s |" % (
                m["title"], m["key"], m["status"], "" if m.get("placed", True) else ", not placed yet",
                m.get("rounds", 0), m.get("best_round") or "-", m.get("packed") or "not in the pack"))
        L.append("")
        for m in man["members"]:
            L += ["### %s" % m["title"], "",
                  ("- Placed as: %s; source: %s" % (", ".join(str(i) for i in m["placements"]), m["kind"])
                   if m.get("placed", True) else "- Not placed yet (a member by %s)" % m.get("planned_by")),
                  "- Status: **%s**%s; best round %s, scores: %s" % (m["status"], " (%s)" % m["stop"] if m.get("stop")
                                                                     else "", m.get("best_round"), _scores(m.get("scores"))),
                  "- Next: %s" % m["next"]]
            L += _open_lines(m)
            L.append("")
        if s.get("rounds"):
            L += ["The world's own run: %s, %d rounds; next: %s" % (s["status"], s["rounds"], s["next"]), ""]
    if man.get("related_left_out"):
        L += ["## Not in this pack, though they look related", "",
              "Projects beside the world that look like part of it but were not packed (never taken in silently). "
              "If they belong to it, they are not here: ask whoever packed it.", ""]
        L += ["- %s (%s%s): %s" % (x["project"], x["state"], ", archived" if x["archived"] else "", x["why"])
              for x in man["related_left_out"]]
        L.append("")
    if man.get("budget"):
        L += ["## Budget", ""] + ["- " + x for x in man["budget"]["lines"]] + [""]
    L += ["## Sources and rights", ""]
    L += ["- %s (%s, %s): %s%s%s" % (x.get("title", x.get("id")), x.get("kind", "?"), x["in"], x.get("rights", "rights not "
                                                                                                      "recorded"),
                                     "; licence %s" % x["licence"] if x.get("licence") else "",
                                     "; credit %s" % x["credit"] if x.get("credit") else "") for x in man["sources"]] or \
        ["- none recorded"]
    L += ["", "## Decisions recorded", ""]
    L += ["- %s: %s, because %s (%s)" % (d["in"], d["what"], d.get("why") or "no reason given", d["kept"])
          for d in man["decisions"]] or ["- none"]
    L += ["", "## Usage so far", ""]
    for p, u in man["usage"].items():
        t = u.get("time") or {}
        L.append("- %s: %d rounds, %.1f active and %.1f critic minutes; %s" % (
            p, t.get("rounds", 0), (t.get("active_seconds") or 0) / 60, (t.get("critic_seconds") or 0) / 60,
            "{:,} tokens".format(u["tokens"]) if u.get("tokens") else u.get("note", "no tokens recorded")))
    L += ["", "## Attachments", "",
          "Notes carried as they were written, byte for byte. Construct does not read them: read them yourself."]
    L += ["- `%s`" % a for a in man["attachments"]] or ["- none"]
    L += ["", "## Left out (made again from what is here)", ""]
    L += ["- `%s`: %s" % (x["path"], x["why"]) for x in man["excluded"]] or ["- nothing"]
    return "\n".join(L) + "\n"


def _open_lines(s):
    out = []
    if s.get("open_items"):
        out.append("- Open ledger items: " + "; ".join("%s %s (%s)" % (i["id"], (i.get("title") or "")[:80], i["status"])
                                                       for i in s["open_items"][:12]))
    if s.get("gate"):
        out.append("- Open solid-view warnings (a reason in defects.md, or fixed): " + "; ".join(
            "%s (%s)" % (g["part"], g["code"]) for g in s["gate"][:12]))
    if s.get("warnings"):
        out.append("- Audit warnings: " + ", ".join("%s %d" % kv for kv in sorted(s["warnings"].items())))
    if s.get("errors"):
        out.append("- Audit ERRORS: " + ", ".join(s["errors"]))
    return out


# ---------------------------------------------------------------------------- resume

_UNSAFE_IN_NAME = re.compile(r"[\x00-\x1f\x7f/\\:]")


def safe_name(name):
    """A single safe folder name for a restored project: one path component, no separator, drive or control
    character, not hidden (no leading dot) and not padded with spaces. A pack's project and member names must be."""
    return (isinstance(name, str) and 0 < len(name) <= 255 and name == name.strip() and not name.startswith(".")
            and not _UNSAFE_IN_NAME.search(name))


def safe_member_path(name):
    """A pack's file name that stays inside the pack and inside whatever it is restored into: relative, written with
    forward slashes, no empty, `.` or `..` part, no drive, no NUL, and starting where a pack's files start (the
    manifest, the handoff, project/, members/<safe name>/, attachments/)."""
    if not isinstance(name, str) or not name or "\\" in name or "\x00" in name or name.startswith("/") \
            or re.match(r"^[A-Za-z]:", name):
        return False
    parts = name.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False
    if len(parts) == 1:
        return name in (MANIFEST, HANDOFF)
    if parts[0] == "members":
        return len(parts) >= 3 and safe_name(parts[1])
    return parts[0] in ("project", ATTACHMENTS)


def _no_links_below(root, name):
    """True when no part of root/name, below root, is a link (so reading it cannot leave root)."""
    p = Path(root)
    for part in name.split("/"):
        p = p / part
        if p.is_symlink():
            return False
    return True


def _check_paths(man):
    """Refuse a manifest whose names would put anything outside the folder it is resumed into."""
    if not safe_name(man.get("name")):
        raise PackError("refused: the pack's project name %r is not a single safe folder name" % (man.get("name"),))
    files = man.get("files")
    if not isinstance(files, dict):
        raise PackError("refused: the manifest lists no files")
    bad = [n for n in files if not safe_member_path(n)]
    for m in man.get("members") or []:
        if not isinstance(m, dict):
            bad.append(repr(m))
            continue
        p = m.get("packed")   # where a member's files are in the pack (its copy's .source.json is checked at relinking)
        if p is not None and not (isinstance(p, str) and safe_member_path(p + "/x")):
            bad.append(str(p))
    if bad:
        raise PackError("refused: the pack names files outside itself: %s" % ", ".join(bad[:4]))


def _directly_under(into, name):
    """into/name, refused unless it resolves to a folder directly under `into` (no link, no other place)."""
    d = into / name
    if d.is_symlink() or d.resolve().parent != into.resolve():
        raise PackError("refused: %s would not be restored directly under %s" % (name, into))
    return d

class _Pack:
    """A pack as a zip or a folder: its names and their bytes."""

    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        if self.path.is_dir():
            self.zip = None
            self._names = sorted(p.relative_to(self.path).as_posix() for p in self.path.rglob("*")
                                 if p.is_file() and not p.is_symlink())
        elif zipfile.is_zipfile(self.path):
            self.zip = zipfile.ZipFile(self.path)
            self._names = sorted(n for n in self.zip.namelist() if not n.endswith("/"))
        else:
            raise PackError("%s is not a pack (a folder or a .zip holding manifest.json)" % self.path)
        bad = [n for n in self._names if not safe_member_path(n)]
        if self.zip:   # a link stored in the zip is never followed or restored as one
            bad += [i.filename for i in self.zip.infolist() if stat.S_ISLNK(i.external_attr >> 16)]
        else:   # a folder pack holds no links: nothing in it may lead outside it
            bad += sorted(p.relative_to(self.path).as_posix() for p in self.path.rglob("*") if p.is_symlink())
        if bad:
            raise PackError("refused: the pack names files outside itself: %s" % ", ".join(bad[:4]))

    def names(self):
        return self._names

    def read(self, name):
        if not safe_member_path(name):
            raise PackError("refused: the pack names a file outside itself: %s" % name)
        if self.zip:
            return self.zip.read(name)
        if not _no_links_below(self.path, name):
            raise PackError("refused: the pack names a file outside itself: %s" % name)
        return (self.path / name).read_bytes()

    def close(self):
        if self.zip:
            self.zip.close()


def verify(pk, man, only=None):
    """Every file the manifest lists, with its checksum, and nothing else: [] when the pack is whole. `only`: the
    files under this prefix (one member's, for `resume --member`)."""
    problems = []
    listed = man.get("files") or {}
    names = set(pk.names()) - {MANIFEST}
    if only:
        listed = {n: r for n, r in listed.items() if n.startswith(only)}
        names = {n for n in names if n.startswith(only)}
    for n in sorted(set(listed) - names):
        problems.append("missing: %s" % n)
    for n in sorted(names - set(listed)):
        problems.append("not in the manifest: %s" % n)
    for n in sorted(set(listed) & names):
        data = pk.read(n)
        if hashlib.sha256(data).hexdigest() != listed[n].get("sha256") or len(data) != listed[n].get("bytes"):
            problems.append("changed: %s" % n)
    return problems


def _mig_format_ids(doc):
    changed = False
    for old, new in ((product.LEGACY_SCENE_FORMAT, product.SCENE_FORMAT),
                     (product.LEGACY_PARAMS_FORMAT, product.PARAMS_FORMAT)):
        if doc.get("format") == old:
            doc["format"], changed = new, True
    if doc.get("contract") == product.LEGACY_CONTRACT:
        doc["contract"], changed = product.CONTRACT, True
    return changed


def _mig_rounds_v2(doc):
    if doc.get("format") == "construct-rounds" and doc.get("version") == 1:
        doc["version"] = 2
        doc.setdefault("critic_seconds", 0.0)   # version 2 counts the critic's time apart
        return True
    return False


# the engine's existing upgrades, applied to an older pack's JSON files after a verified backup
MIGRATIONS = (("format-ids", "the Tessera-era format ids (read for one release) become Construct's", _mig_format_ids),
              ("rounds-state-v2", "a version 1 rounds state gains version 2's critic time", _mig_rounds_v2))


def _migrate(root):
    done = []
    for p in sorted(Path(root).rglob("*.json")):
        doc = _json(p)
        if doc is None:
            continue
        names = [name for name, _, fn in MIGRATIONS if fn(doc)]
        if names:
            mtime = p.stat().st_mtime
            p.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            os.utime(p, (mtime, mtime))
            done.append({"file": p.relative_to(root).as_posix(), "migrations": names})
    return done


def _needs_migration(root):
    for p in Path(root).rglob("*.json"):
        doc = _json(p)
        if doc is not None and any(fn(json.loads(json.dumps(doc))) for _, _, fn in MIGRATIONS):
            return True
    return False


def resume(pack_path, into=None, member=None):
    """Restore a pack into `into` (default: the current folder) as <into>/<name>/ and, for a world, each member's
    project beside it. Returns a report: where everything went, what was migrated, and where to start. `member`:
    only that member of a world's pack, as <into>/<member>/ (its files checked, the pack's handoff and attachments
    beside it), to take up one construct without restoring the whole world."""
    pk = _Pack(pack_path)
    try:
        if MANIFEST not in pk.names():
            raise PackError("%s holds no manifest.json: not a Construct pack" % pk.path)
        try:
            man = json.loads(pk.read(MANIFEST).decode("utf-8"))
        except ValueError as exc:
            raise PackError("the manifest cannot be read: %s" % exc)
        if not isinstance(man, dict) or man.get("format") != FORMAT:
            raise PackError("not a Construct pack (format %r)" % (man.get("format") if isinstance(man, dict) else None))
        _check_paths(man)
        if not isinstance(man.get("version"), int) or man["version"] > VERSION:
            raise PackError("this pack's format is version %s; this Construct reads up to %d: update Construct to "
                            "resume it" % (man.get("version"), VERSION))
        made = (man.get("engine") or {}).get("version")
        if version_tuple(made) > version_tuple(product.VERSION):
            raise PackError("this pack was made by Construct %s, newer than this one (%s): update Construct to resume "
                            "it (an older engine could lose what a newer one wrote)" % (made, product.VERSION))
        only = None
        if member:
            names = sorted({n.split("/")[1] for n in man["files"] if n.startswith("members/")})
            if man.get("kind") != "world" or member not in names:
                raise PackError("no member %r in this pack%s" % (member, " (its members: %s)" % ", ".join(names)
                                                                  if names else ": --member takes a member of a world's pack"))
            only = "members/%s/" % member
        problems = verify(pk, man, only)
        if problems:
            raise PackError("refused: the pack is not as it was made (%d problem%s): %s" % (
                len(problems), "" if len(problems) == 1 else "s", "; ".join(problems[:12])))
        into = Path(into).expanduser().resolve() if into else Path.cwd().resolve()
        into.mkdir(parents=True, exist_ok=True)
        tops = [only.rstrip("/")] if only else \
            sorted({"project"} | {"/".join(n.split("/")[:2]) for n in man["files"] if n.startswith("members/")})
        dest = {}
        for t in tops:
            name = man["name"] if t == "project" else t.split("/", 1)[1]
            dest[t] = _directly_under(into, name)
        taken = [str(d) for d in dest.values() if d.exists() or d.is_symlink()]
        if taken:
            raise PackError("refused: %s already exist%s; resume into another folder (--into), nothing is overwritten"
                            % (", ".join(taken), "s" if len(taken) == 1 else ""))
        stamp = time.strftime("%Y%m%dT%H%M%S")
        stage = into / (".construct-resume-%s" % stamp)
        stage.mkdir()
        try:
            for n, rec in man["files"].items():
                if n == HANDOFF or (only and not n.startswith(only)):
                    continue
                p = stage / n
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(pk.read(n))
                if rec.get("mtime"):
                    os.utime(p, (rec["mtime"], rec["mtime"]))
            report = {"pack": str(pk.path), "made_by": man.get("engine"), "into": str(into), "kind": man["kind"],
                      "restored": {t: str(d) for t, d in dest.items()}, "migrated": [], "backup": None}
            older = version_tuple(made) < version_tuple(product.VERSION)
            if older and _needs_migration(stage):
                backup = into / (".construct-backup-%s" % stamp)
                shutil.copytree(stage, backup, copy_function=shutil.copy2)
                bad = [n for n, rec in man["files"].items() if n != HANDOFF and (not only or n.startswith(only)) and
                       _sha(backup / n) != rec["sha256"]]
                if bad:
                    shutil.rmtree(backup, ignore_errors=True)
                    raise PackError("the backup before the upgrade did not verify (%s): nothing was changed" % bad[0])
                report["backup"] = str(backup)
                report["migrated"] = _migrate(stage)
            report["origins"] = [] if only else _relink(stage, man, dest)
            report["handoff_file"], report["attachments"] = _beside(pk, man, stage, dest, tops[0] if only else "project")
            resumed = {"format": "construct-resumed", "version": 1, "pack": Path(pk.path).name,
                       "packed": man.get("created"), "engine": man.get("engine"), "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
            report["paused"] = []
            for t in tops:
                for stf in sorted((stage / t).rglob("state.json")):
                    st = _json(stf)
                    if not (st and st.get("format") == "construct-rounds"):
                        continue
                    pkt = st.get("packet")
                    if isinstance(pkt, str) and pkt and not Path(pkt).is_dir():
                        pkt_name = Path(pkt.replace("\\", "/")).name
                        restored_pkt = stf.parent / "packets" / pkt_name
                        if restored_pkt.is_dir():
                            st["packet"] = str(dest[t] / stf.parent.relative_to(stage / t) / "packets" / pkt_name)
                        else:
                            st.pop("packet", None)
                        stf.write_text(json.dumps(st, indent=2) + "\n", encoding="utf-8")
                    if st.get("status") == "running":
                        (stf.parent / RESUMED).write_text(json.dumps(resumed, indent=2) + "\n", encoding="utf-8")
                        report["paused"].append(str(dest[t] / stf.parent.relative_to(stage / t)))
            for t, d in dest.items():
                (stage / t).replace(d)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        report["start"] = _start(man, dest)
        for r in report["start"]:   # what was going on resumed paused, never finished
            if r["folder"] in report["paused"]:
                r["status"] = "paused"
        report["handoff"] = report["handoff_file"]
        return report
    finally:
        pk.close()


def _beside(pk, man, stage, dest, top="project"):
    """The pack's HANDOFF.md and its attachments/, written into the restored project (its top), so whoever is given
    only the folder sees them: copied byte for byte, never read for meaning. Returns their paths as restored."""
    proj, main = stage / top, dest[top]
    name = HANDOFF if not (proj / HANDOFF).exists() else "HANDOFF.pack.md"
    (proj / name).write_bytes(pk.read(HANDOFF))
    att_dir = ATTACHMENTS
    taken = {n for n in man["files"] if n.startswith("%s/%s/" % (top, ATTACHMENTS))}
    if taken:   # the project has an attachments/ of its own (an earlier pack's): this pack's go beside it
        att_dir = "%s-%s" % (ATTACHMENTS, time.strftime("%Y%m%dT%H%M%S"))
    restored = []
    for n, rec in sorted(man["files"].items()):
        if not n.startswith(ATTACHMENTS + "/"):
            continue
        p = proj / att_dir / n[len(ATTACHMENTS) + 1:]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(pk.read(n))
        if rec.get("mtime"):
            os.utime(p, (rec["mtime"], rec["mtime"]))
        restored.append(str(main / p.relative_to(proj)))
    for a in man.get("attachments") or []:   # the notes that were in the folders: restored where they were
        top = "project" if a.startswith("project/") else "/".join(a.split("/")[:2])
        if top in dest:
            restored.append(str(dest[top] / Path(a).relative_to(top)))
    return str(main / name), restored


def _rel(path, base):
    """`path` below `base`, as written or as resolved (/var and /private/var are one folder), else None."""
    for a, b in ((path, base), (path.resolve(), base.resolve())):
        try:
            return a.relative_to(b)
        except ValueError:
            continue
    return None


def _relink(stage, man, dest):
    """A world's copies record where they were copied from: a member restored elsewhere (a path, or a new name)
    is pointed at where it is now, so `world refresh` finds it. Returns what was changed."""
    changed = []
    if man["kind"] != "world":
        return changed
    world = stage / "project"
    for m in man["members"]:
        if m["kind"] != "project" or not m.get("origin") or not m["packed"].startswith("members/"):
            continue
        new_folder = dest.get(m["packed"])
        src = world / Path(m["construct"]).parent / ".source.json"
        if new_folder is None or not _inside(src, world) or src.is_symlink():
            continue
        rec = _json(src)
        if not rec:
            continue
        o = Path(m["origin"]).expanduser()
        if o.is_absolute():
            rel = _rel(o, _project_of(o))
            new = str(new_folder / (rel if rel is not None else o.name))
        elif m["origin"] != new_folder.name:
            new = new_folder.name
        else:
            continue
        mtime = src.stat().st_mtime
        c = rec.get("construct")   # the name it was placed by: Hermes's refresh reads it, so it follows too
        if isinstance(c, str) and Path(c).expanduser().is_absolute():
            rel = _rel(Path(c).expanduser(), _project_of(o)) if o.is_absolute() else None
            rec["construct"] = str(new_folder / rel) if rel is not None else str(new_folder)
        elif c == m["origin"]:
            rec["construct"] = new
        rec["origin"] = new
        src.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.utime(src, (mtime, mtime))
        changed.append({"copy": m["key"], "from": m["origin"], "to": new})
    return changed


def _start(man, dest):
    """Where to start: each run's `rounds status` and its next action, with the folders as restored."""
    out = []
    main = dest.get("project")   # None: one member taken up alone (resume --member)
    s = man["state"]
    if main is not None and (man["kind"] == "construct" or s.get("rounds") or s.get("status") != "not started"):
        out.append({"what": man["title"], "folder": str(main), "status": s["status"],
                    "status_command": "construct rounds status --dir %s" % (usage.run_dir(main) or main),
                    "next": s["next"].replace("--dir %s" % man["name"], "--dir %s" % main)})
    for m in man.get("members") or []:
        p = m.get("packed")
        if main is None and p not in dest:
            continue
        if not p:
            out.append({"what": m["title"], "folder": None, "status": m["status"], "next": m.get("next", "")})
            continue
        folder = dest[p] if p in dest else main / Path(p).relative_to("project")
        row = {"what": m["title"], "folder": str(folder), "status": m["status"]}
        run = usage.run_dir(folder)
        if run:
            row["status_command"] = "construct rounds status --dir %s" % run
        nxt = m.get("next") or ""
        # function replacements: a Windows path's `\` would read as escapes in a replacement string
        nxt = re.sub(r"--dir [^\s`]+", lambda _m: "--dir %s" % (run or folder), nxt)
        nxt = re.sub(r"start [^\s`]+/scene\.json", lambda _m: "start %s/scene.json" % folder, nxt)
        row["next"] = nxt
        out.append(row)
    return out


def resume_text(report):
    L = ["resumed: %s (%s, made by Construct %s) into %s" % (Path(report["pack"]).name, report["kind"],
                                                             (report.get("made_by") or {}).get("version"), report["into"])]
    for t, d in report["restored"].items():
        L.append("  %s -> %s" % (t, d))
    if report.get("backup"):
        L.append("upgraded from an older engine after a verified backup (%s):" % report["backup"])
        L += ["  %s: %s" % (x["file"], ", ".join(x["migrations"])) for x in report["migrated"]]
    for o in report.get("origins") or []:
        L.append("  the world's copy %s now refreshes from %s" % (o["copy"], o["to"]))
    if report.get("handoff_file"):
        L.append("handoff: %s (read it first)" % report["handoff_file"])
    if report.get("attachments"):
        L.append("attachments, as they were written (Construct does not read them; you should): " +
                 ", ".join(report["attachments"]))
    for p in report.get("paused") or []:
        L.append("paused (it was going on when packed; the time since is not counted): %s" % p)
    L.append("")
    L.append("Where to start (read %s first):" % report.get("handoff", "HANDOFF.md in the pack"))
    for r in report["start"]:
        L.append("- %s: %s" % (r["what"], r["status"]))
        if r.get("status_command"):
            L.append("    %s" % r["status_command"])
        L.append("    next: %s" % r["next"])
    return "\n".join(L) + "\n"


def pack_text(man):
    n = len(man["files"])
    size = sum(f["bytes"] for f in man["files"].values())
    L = ["packed %s (%s) -> %s: %d files, %.1f MB" % (man["name"], man["kind"], man["out"], n, size / 1e6)]
    if man["kind"] == "world":
        L.append("members: " + "; ".join("%s %s" % (m["key"], m["status"]) for m in man["members"]))
    else:
        L.append("status: %s; next: %s" % (man["state"]["status"], man["state"]["next"]))
    planned = [m for m in man.get("members") or [] if not m.get("placed", True)]
    if planned:
        L.append("not placed yet, packed with it: %d (%s)" % (len(planned), ", ".join(
            "%s %s" % (m["key"], m["status"]) for m in planned[:8]) + (" ..." if len(planned) > 8 else "")))
    rel = man.get("related_left_out") or []
    if rel:
        L.append("WARNING: %d project%s beside the world look%s related but %s NOT in this pack: %s. If they belong "
                 "to it: pack again with --with NAME or --with-glob 'PATTERN', or declare them in the world "
                 "(`construct world record <world> --members a,b`)." % (
                     len(rel), "" if len(rel) == 1 else "s", "s" if len(rel) == 1 else "", "is" if len(rel) == 1 else "are",
                     ", ".join("%s (%s)" % (x["project"], x["why"]) for x in rel[:10]) + (" ..." if len(rel) > 10 else "")))
    if man["attachments"]:
        L.append("attachments (carried, not read): " + ", ".join(man["attachments"]))
    if man["excluded"]:
        L.append("left out, made again from the scene: %d (%.1f MB): %s" % (
            len(man["excluded"]), sum(x["bytes"] for x in man["excluded"]) / 1e6,
            ", ".join(x["path"] for x in man["excluded"][:6]) + (" ..." if len(man["excluded"]) > 6 else "")))
    L.append("HANDOFF.md inside says where everything stands; `construct resume %s --into DIR` restores it" % man["out"])
    return "\n".join(L) + "\n"
