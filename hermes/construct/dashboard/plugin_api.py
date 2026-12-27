"""The Desktop half's backend: the constructs, their files, the shipped examples and the tutorials.

Routes (mounted at /api/plugins/construct/):
    GET /projects                        the Constructs page: each project with its builds, kits and files, newest first
    GET /view?project=&build=            one build: its page (the full HTML), its loader and its card; a world too
                                         large to travel whole: its page in pieces (site/index.html) and "pieces"
    GET /piece?project=&build=&file=     one file of a world in pieces (site/pieces/<file>, gzip), as base64
    GET /thumb?project=&build=           its small still, as a data URL
    GET /kit?project=&kit=&page=         a model kit's page (assembly: its steps in 3D; booklet), its loader and card
    GET /item?project=&item=             a file a project made (an export, a film), as a data URL, with its summary
    GET /card?project=&build=            one build's card (light): whether a build the page waits for is there yet
    GET /job?id=                         one background job's state (an Open's build): running, ended, failed and why
    GET /examples                        the constructs the plugin ships to start from
    GET /example-worlds                  the worlds the plugin ships to start from
    GET /example-world-thumb?name=       one's still, as a data URL
    GET /gallery                         the gallery's constructs by name (what a world can place, fetched on demand)
    GET /example-thumb?name=             one's still, as a data URL
    GET /tutorials                       the Learn page's tutorials (skills/construct/tutorials/*.md)
    GET /metrics?project=                one project's time, rounds, tokens and cost (a world: with its constructs')
    GET /metrics-table                   every project's, for the Constructs page's table (behind its Metrics button)
    GET /history?project=                a historical construct's periods and grade, its check, its report, its board
    GET /board?project=&build=           its evidence board (the newest when no build is named), and whether it is stale
    GET /made?project=                   how it was made: Construct's own record always; usage only with the user's yes

A historical construct (one with periods) and a researched one (sources and facts) are marked on /projects too. The
board and the report are made on request by /construct board and /construct explain (jobs: this file only reads).

Built pages are read from <data>/shown/<project>/, by ids that must match their patterns. A project's files are found
through the index the plugin's tools write (shown/<project>/items.json), by item id, and only when the file lies in
that project's folder and is of a kind the page shows; a path is never taken from a request. Nothing here writes.
"""

import base64
import gzip
import json
import os
import re
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
BUILD = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")
PAGE_MAX = 192 * 1024 * 1024   # a page (a big world's is tens of megabytes; it travels gzipped)
# A world whose page is larger than this opens in pieces when its build has them (site/, written by the plugin's
# build: child.py's PIECES_FROM, the same number, which says how it was measured); a smaller page keeps the single page.
PIECES_FROM = 32 * 1024 * 1024
PIECE = re.compile(r"^(?:p\d{4}(?:-\d{1,4})?\.bin|geometry\.json\.gz|solid\.json\.gz)$")
PIECE_MAX = 25 * 1024 * 1024   # the engine splits a piece before 24 MiB (render.PIECE_FILE_MAX): every file under 25 MiB
THUMB_MAX = 2 * 1024 * 1024
ITEM_MAX = 48 * 1024 * 1024
LIST_MAX = 200
ITEM_TYPES = {".glb": "model/gltf-binary", ".obj": "text/plain", ".stl": "model/stl", ".3mf": "model/3mf",
              ".step": "model/step", ".stp": "model/step", ".fcstd": "application/zip", ".mp4": "video/mp4",
              ".jsonl": "application/json", ".json": "application/json", ".csv": "text/csv"}
CARD_KEYS = ("title", "parts", "counts", "size_m", "audit_ok", "created", "page", "has_thumb", "kind", "preview", "job_id",
             "ticks", "source", "placements", "scene", "warnings", "engine")


class NotFound(Exception):
    pass


class TooLarge(NotFound):
    """There, but too large to send to the chat (HTTP 413, so the card says so instead of 'no longer kept')."""


def data_dir():
    from plugins.plugin_storage import plugin_data_dir   # follows the profile the request acts for
    try:
        return Path(plugin_data_dir("construct"))
    except FileNotFoundError:   # newer Hermes: the profile was renamed or deleted
        raise NotFound("no such profile") from None


def _project_folder(root, project):
    if not isinstance(project, str) or not SLUG.match(project):
        raise NotFound("no such project")
    shown = (Path(root) / "shown").resolve()
    folder = (shown / project).resolve()
    if folder.parent != shown or not folder.is_dir():
        raise NotFound("no such project")
    return folder


def _child(folder, name):
    if not isinstance(name, str) or not BUILD.match(name):
        raise NotFound("no such build")
    target = (folder / name).resolve()
    if target.parent != folder.resolve() or not target.is_dir():
        raise NotFound("no such build")
    return target


def build_dir(root, project, build=None):
    """The shown folder of one build (the newest when `build` is None), checked to lie inside <root>/shown."""
    folder = _project_folder(root, project)
    if build is None:   # the newest construct page: an evidence board is shown in the chat, never as the project
        builds = sorted(p.name for p in folder.iterdir() if p.is_dir() and BUILD.match(p.name) and not _is_board(p))
        if not builds:
            raise NotFound("no build yet")
        build = builds[-1]
    return _child(folder, build)


def _is_board(folder):
    return _read_json(Path(folder) / "card.json", {}).get("kind") == "board"


def _read_json(path, default):
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def _card(folder):
    raw = _read_json(folder / "card.json", {})
    card = {k: raw.get(k) for k in CARD_KEYS}
    card.update(project=folder.parent.name, build=folder.name)
    if str(raw.get("scene") or "").endswith("world.json"):   # a world (built before builds said so too)
        card["kind"] = "world"
    card["changed_since"] = _changed(raw)
    return card


def _changed(raw):
    """Whether the scene changed after this build (its size or time differs from what the build recorded)."""
    scene, mtime = raw.get("scene"), raw.get("scene_mtime_ns")
    if not isinstance(scene, str) or not isinstance(mtime, int):
        return None
    try:
        st = Path(scene).stat()
    except OSError:
        return None
    return st.st_mtime_ns != mtime or st.st_size != raw.get("scene_bytes")


def _kit_card(folder):
    raw = _read_json(folder / "card.json", {})
    card = {k: raw.get(k) for k in ("title", "pieces", "plates", "steps", "has_3d", "size_mm", "scale", "created", "folder",
                                    "booklet")}
    card.update(project=folder.parent.parent.name, kit=folder.name, kind="kit")
    return card


def _items(folder):
    out = []
    for i in reversed(_read_json(folder / "items.json", [])):
        if not isinstance(i, dict) or not BUILD.match(str(i.get("id", ""))):
            continue
        row = {k: i.get(k) for k in ("id", "kind", "name", "title", "created", "bytes", "path")}
        summary = i.get("summary") if isinstance(i.get("summary"), dict) else {}
        row["summary"] = summary.get("summary") if isinstance(summary.get("summary"), str) else ""
        row["exists"] = isinstance(i.get("path"), str) and Path(i["path"]).is_file()
        out.append(row)
    return out


def project(root, name):
    """One project as the Constructs page shows it: its builds (newest first; a run's previews only until its final
    one), its kits, its files, and whether the scene changed since the newest build."""
    folder = _project_folder(root, name)
    builds = [_card(b) for b in sorted((p for p in folder.iterdir() if p.is_dir() and BUILD.match(p.name)
                                        and not _is_board(p)), key=lambda p: p.name, reverse=True)]
    final_jobs = {b.get("job_id") for b in builds if not b.get("preview")}
    builds = [b for b in builds if not (b.get("preview") and b.get("job_id") in final_jobs)]
    kits_dir = folder / "kits"
    kits = [_kit_card(k) for k in sorted((p for p in kits_dir.iterdir() if p.is_dir() and BUILD.match(p.name)),
                                         key=lambda p: p.name, reverse=True)] if kits_dir.is_dir() else []
    items = _items(folder)
    if not builds and not kits and not items:
        raise NotFound("nothing made yet")
    newest = builds[0] if builds else None
    stamps = [x.get("created") for x in builds + kits + items if x.get("created")]
    return {"project": name, "title": (newest or {}).get("title") or (kits[0]["title"] if kits else name),
            "created": min(stamps) if stamps else None, "updated": max(stamps) if stamps else None,
            "newest": newest, "builds": builds, "kits": kits, "items": items,
            "world": bool(newest and newest.get("kind") == "world"),
            "changed_since": bool(newest and newest.get("changed_since")),
            # only files so far (an export, no page): the Constructs page has it built once for its picture
            "unbuilt": not builds and (Path(root) / "projects" / name / "scene.json").is_file()}


GROUPS = {"architecture": "Buildings", "vehicle": "Vehicles", "machine": "Machines and instruments", "organism": "Living things"}
_subject_cache = {}
# what a thing is, from its words (a designed thing, or an older build with no scene to ask): first match wins
_KIND_WORDS = (
    ("Vehicles", r"car|taxi|van|bus|truck|lorry|scooter|motorbike|motorcycle|bike|bicycle|samba|vespa|skyline|cruiser|tram|"
                 r"train|locomotive|ship|boat|yacht|vessel|submarine|aircraft|airplane|plane|jet|helicopter|rocket|spacecraft|"
                 r"spaceship|starship|shuttle|pusher|tug|hovercraft|drone|rover"),
    ("Buildings", r"house|townhouse|tower|tenement|villa|basilica|cathedral|church|chapel|duomo|castle|palace|mansion|shed|"
                  r"building|hall|temple|bridge|lighthouse|station|cabin|pavilion|street|nave"),
    ("Machines and instruments", r"machine|instrument|synth|synthesizer|synthesiser|engine|clock|watch|orrery|robot|recorder|"
                                 r"radio|camera|console|device|computer|piano|guitar"),
    ("Living things", r"creature|animal|plant|tree|flower|fish|bird|jellyfish|insect|organism"),
)


def _kind_of_words(text):
    t = str(text or "").lower()
    for group, words in _KIND_WORDS:
        if re.search(r"\b(%s)s?\b" % words, t):
            return group
    return None


def _group_of(card):
    """A construct's group on the Constructs page, from its scene's subject (cached by the scene's mtime)."""
    if card.get("kind") == "world":
        return "Worlds"
    if card.get("kind") == "run" or card.get("ticks") is not None or card.get("source") == "netlogo":
        return "Simulations"
    scene = card.get("scene")
    try:
        st = Path(scene).stat()
        key = (scene, st.st_mtime_ns)
        if key not in _subject_cache:
            with open(scene, "r", encoding="utf-8") as fh:
                head = fh.read(4096)
            m = re.search(r'"category"\s*:\s*"([a-z-]+)"', head)
            summary = re.search(r'"summary"\s*:\s*"((?:[^"\\]|\\.){0,600})"', head)
            _subject_cache[key] = (m.group(1) if m else "", summary.group(1) if summary else "")
        cat, summary = _subject_cache[key]
    except (OSError, TypeError):
        cat, summary = "", ""
    if cat in GROUPS:
        return GROUPS[cat]
    # designed (fictional) things go with what they are (a designed ship with the vehicles); with no scene to ask
    # (an older build), the title is a fair guess
    return _kind_of_words(card.get("title")) or (_kind_of_words(summary) if cat == "fictional" else None) or "Objects"


def _example_group(row):
    if row.get("category") in GROUPS:
        return GROUPS[row["category"]]
    return _kind_of_words(row.get("title")) or _kind_of_words(row.get("line")) or "Objects"


_SCENE_ID = re.compile(rb'"id"\s*:\s*"([^"]{1,200})"')


def _scene_id(path):
    """A scene's own id from the head of its file (a scene starts with format, version, id): no full parse."""
    try:
        with open(path, "rb") as f:
            m = _SCENE_ID.search(f.read(2048))
    except OSError:
        return None
    return m.group(1).decode("utf-8", "replace") if m else None


def _parts_of_worlds(rows):
    """Which constructs were made for, or placed in, a world: {project: world title}. A placed copy is matched by its
    folder's name or by its scene's id (a copy may be renamed, the scene it came from keeps its id)."""
    out, ids = {}, {}
    for r in rows:
        if not r.get("world"):
            continue
        scene = (r.get("newest") or {}).get("scene")
        folder = Path(scene).parent / "constructs" if isinstance(scene, str) else None
        if folder and folder.is_dir():
            for d in folder.iterdir():
                out.setdefault(d.name, r["title"])
                sid = _scene_id(d / "scene.json")
                if sid:
                    ids.setdefault(sid, r["title"])
    if ids:
        for r in rows:
            scene = (r.get("newest") or {}).get("scene")
            if not r.get("world") and r["project"] not in out and isinstance(scene, str):
                sid = _scene_id(scene)
                if sid in ids:
                    out[r["project"]] = ids[sid]
    return out


def _project_info(card):
    """project.json beside the build's scene (read only): the user's title, favourite and archive marks."""
    scene = card.get("scene")
    if not isinstance(scene, str):
        return {}
    info = Path(scene).parent / "project.json"
    return _read_json(info, {}) if info.is_file() and info.stat().st_size < 65536 else {}


def projects(root):
    rows = []
    shown = Path(root) / "shown"
    if not shown.is_dir():
        return rows
    for p in shown.iterdir():
        if not p.is_dir() or not SLUG.match(p.name):
            continue
        try:
            rows.append(project(root, p.name))
        except NotFound:
            continue
    rows.sort(key=lambda r: r.get("updated") or "", reverse=True)
    rows = rows[:LIST_MAX]
    infos = {}
    for r in rows:
        # the user's own marks (a title, a favourite, the archive, a group, the world it was made for) live in the
        # project's folder; a build made from a round's scene inside it still finds them there
        own = {"scene": str(Path(root) / "projects" / r["project"] / "project.json")}
        info = infos[r["project"]] = _project_info(own)
        if isinstance(info.get("title"), str) and info["title"].strip():
            r["title"] = info["title"].strip()[:120]
    parts = _parts_of_worlds(rows)
    for r in rows:
        r["group"] = _group_of(r.get("newest") or {})
        info = infos[r["project"]]
        r["favourite"], r["archived"] = info.get("favourite") is True, info.get("archived") is True
        if isinstance(info.get("group"), str) and info["group"].strip():
            r["group"], r["own_group"] = info["group"].strip()[:40], True   # the user's own group (worlds have folders too)
        if not r.get("in_world") and not r.get("world") and isinstance(info.get("for_world"), str):
            fw = info["for_world"]   # made for a world (its id or name): kept with it
            r["in_world"] = next((w["title"] for w in rows if w.get("world") and fw in (w["project"], w["title"])), fw)
        if r["project"] in parts and not r.get("world"):
            r["in_world"] = parts[r["project"]]
        r.update(_marks(root, r))
    return rows


# ---------------------------------------------------------------------------- historical, researched, the board

DOC_MAX = 32 * 1024 * 1024     # a scene or world read whole (a historical construct's periods, sources and facts)
AUDIT_MAX = 8 * 1024 * 1024
_doc_cache = {}                # (path, mtime, size) -> the parsed document; the last few, in memory only
# what a check or a board reads beside the dossier: a change to any of them makes a board (or a report) stale
INPUTS = ("ground-truth/calibration.json", "verification/calibration.json", "calibration.json", "ground-truth/map.json",
          "build/facts.json", "build/sources.json", "build/import-report.json", "dossier/photos/credits.json",
          "dossier/open_questions.md", "defects.md")


def _doc(path):
    """A scene or a world, parsed (cached by its size and time); None when it is not there or not JSON."""
    try:
        st = Path(path).stat()
    except (OSError, TypeError):
        return None
    if st.st_size > DOC_MAX:
        return None
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _doc_cache:
        while len(_doc_cache) >= 64:
            _doc_cache.pop(next(iter(_doc_cache)))
        doc = _read_json(path, {})
        _doc_cache[key] = doc if doc else None
    return _doc_cache[key]


def home(scene):
    """The project folder a scene's dossier lives in: the scene's own, or one or two above it (as the board finds
    it: a construct placed in a world keeps its copy in constructs/<name>/)."""
    scene = Path(scene)
    for cand in [scene.parent] + list(scene.parent.parents)[:2]:
        if (cand / "dossier").is_dir() or (cand / "build" / "facts.json").is_file():
            return cand
    return scene.parent


def board_inputs(scene):
    """What a board (or a report) was made from, as one stamp: the scene and the dossier files beside it."""
    stamps = []
    for path in [Path(scene)] + [home(scene) / n for n in INPUTS] + sorted(home(scene).glob("ground-truth/calibration-*.json")):
        try:
            st = path.stat()
            stamps.append("%s:%d:%d" % (path.name, st.st_mtime_ns, st.st_size))
        except OSError:
            continue
    return "|".join(stamps)


def _periods(doc):
    h = doc.get("history") if isinstance(doc, dict) else None
    rows = h.get("periods") if isinstance(h, dict) else None
    out = []
    for x in rows if isinstance(rows, list) else []:
        if isinstance(x, dict) and isinstance(x.get("id"), str) and MEMBER.match(x["id"]):
            out.append({"id": x["id"], "label": str(x.get("label") or x["id"])[:60],
                        "date": str(x["date"])[:40] if x.get("date") else None,
                        "kind": x.get("kind") if x.get("kind") in ("then", "between", "now") else None})
    return out[:12]


def _audit_history(card):
    """The measure the audit computed for a build (audit.json beside its page): {period: grade}, its default."""
    page = card.get("page")
    if not isinstance(page, str):
        return {}, None
    audit = Path(page).parent / "audit.json"
    try:
        if audit.stat().st_size > AUDIT_MAX:
            return {}, None
    except OSError:
        return {}, None
    h = (_read_json(audit, {}).get("info") or {}).get("history")
    if not isinstance(h, dict):
        return {}, None
    measure = h.get("measure") if isinstance(h.get("measure"), dict) else {}
    grades = {k: v["grade"] for k, v in measure.items() if isinstance(v, dict) and isinstance(v.get("grade"), str)}
    return grades, h.get("default") if isinstance(h.get("default"), str) else None


def _boards(folder):
    """A project's evidence boards, newest first (each a build whose card says kind board)."""
    return [p for p in sorted((p for p in Path(folder).iterdir() if p.is_dir() and BUILD.match(p.name)),
                              key=lambda p: p.name, reverse=True) if _is_board(p)]


def _board_state(folder):
    """The newest board: {build, created, stale}, or None. Stale: the scene or the dossier changed after it."""
    boards = _boards(folder)
    if not boards:
        return None
    raw = _read_json(boards[0] / "card.json", {})
    scene = raw.get("scene")
    stale = isinstance(scene, str) and isinstance(raw.get("inputs"), str) and board_inputs(scene) != raw["inputs"]
    return {"build": boards[0].name, "created": raw.get("created"), "stale": bool(stale or _changed(raw)),
            "title": raw.get("title")}


def _marks(root, row):
    """A row's historical and researched marks for the Constructs page: periods, grade, board."""
    card = row.get("newest") or {}
    doc = _doc(card.get("scene")) if isinstance(card.get("scene"), str) else None
    if not isinstance(doc, dict):
        return {"historical": False, "researched": False, "history": None, "board": None}
    periods = _periods(doc)
    sources = doc.get("sources") if isinstance(doc.get("sources"), list) else []
    facts = doc.get("facts") if isinstance(doc.get("facts"), list) else []
    dossier = (home(card["scene"]) / "dossier").is_dir()
    out = {"historical": bool(periods), "researched": bool(periods) or dossier or bool(sources and facts),
           "history": None, "board": _board_state(_project_folder(root, row["project"]))}
    if periods:
        grades, default = _audit_history(card)
        h = doc.get("history") if isinstance(doc.get("history"), dict) else {}
        default = default or (h.get("default") if isinstance(h.get("default"), str) else None) or periods[0]["id"]
        out["history"] = {"periods": periods, "default": default, "grades": grades,
                          "grade": grades.get(default)}   # the audit's, never the scene's claim
    return out


def _board_making(root, name):
    """Whether an evidence board of the project is being made now (a board job that has not ended, started in the
    last half hour): the board view waits for it instead of offering to make another."""
    import time as _t
    jobs = Path(root) / "jobs"
    for d in jobs.iterdir() if jobs.is_dir() else []:
        rec = _read_json(d / "job.json", {})
        if rec.get("kind") == "board" and rec.get("project") == name and not (d / "exit.json").is_file() \
                and isinstance(rec.get("created"), (int, float)) and _t.time() - rec["created"] < 1800:
            return True
    return False


def _check(folder):
    """The held-out check, as calibrate reported it (never the held-out file): a line and its numbers."""
    folder = Path(folder)
    cals = [folder / n for n in ("ground-truth/calibration.json", "verification/calibration.json", "calibration.json")
            if (folder / n).is_file()] or sorted(folder.glob("ground-truth/calibration-*.json"))
    rows = []
    for path in cals:
        cal = _read_json(path, {})
        checked, inside = cal.get("checked"), cal.get("inside")
        if isinstance(checked, int) and isinstance(inside, int) and not isinstance(checked, bool):
            rows.append({"file": path.relative_to(folder).as_posix(), "hypothesis": cal.get("hypothesis"),
                         "checked": checked, "inside": inside,
                         "line": "%d of %d within band" % (inside, checked) if checked else "nothing was checked",
                         "unmapped": len(cal.get("unmapped") or [])})
    rep = _read_json(folder / "build" / "import-report.json", {})
    why = rep.get("no_holdout").strip()[:400] if isinstance(rep.get("no_holdout"), str) and rep["no_holdout"].strip() else None
    if rows and not any(r["checked"] for r in rows) and why:   # consistency checks only: no independent check
        return {"state": "none", "line": "No independent check", "why": why}
    if rows:
        return dict(rows[0], state="reported", others=rows[1:])
    if isinstance(rep.get("no_holdout"), str) and rep["no_holdout"].strip():
        return {"state": "none", "line": "No independent check", "why": rep["no_holdout"].strip()[:400]}
    if isinstance(rep.get("held_out"), int) and rep["held_out"] > 0:
        return {"state": "sealed", "line": "Not checked yet: %d held out, sealed until calibrate" % rep["held_out"],
                "held_out": rep["held_out"]}
    return {"state": "none", "line": "No independent check"}


def _report(root, name, scene):
    """The report /construct explain wrote (shown/<project>/explain.json), and whether it is stale."""
    doc = _read_json(_project_folder(root, name) / "explain.json", {})
    if not isinstance(doc.get("text"), str):
        return None
    return {"text": doc["text"][:200000], "created": doc.get("created"),
            "stale": isinstance(scene, str) and doc.get("inputs") != board_inputs(scene)}


def history(root, name):
    """The project view's historical actions: its periods and grades, the check, the report, the board."""
    row = next((r for r in projects(root) if r["project"] == name), None)
    if row is None:
        _project_folder(root, name)
        raise NotFound("nothing made yet")
    scene = (row.get("newest") or {}).get("scene")
    out = {"project": name, "title": row["title"], "historical": row["historical"], "researched": row["researched"],
           "history": row["history"], "board": row["board"], "check": None, "report": None,
           "board_making": not row["board"] and _board_making(root, name)}
    if row["historical"] and isinstance(scene, str):
        out["check"] = _check(home(scene))
        out["report"] = _report(root, name, scene)
    return out


def board(root, project, build=None):
    """An evidence board's page: the one named, else the newest; with its card and whether it is stale."""
    folder = _project_folder(root, project)
    if build is None:
        boards = _boards(folder)
        if not boards:
            raise NotFound("no evidence board yet")
        target = boards[0]
    else:
        target = _child(folder, build)
        if not _is_board(target):
            raise NotFound("not an evidence board")
    state = _board_state(folder)
    return dict(_page(target / "construct.html", target / "loader.html", target), card=_card(target), kind="board",
                stale=bool(state and state["build"] == target.name and state["stale"]))


GZ_FROM = 1024 * 1024          # a page larger than this travels gzipped (a world's is tens of megabytes of JSON)
_gz_cache = {}                 # (path, mtime, size) -> base64 of the gzipped page; the last few, in memory only


def _inside_no_symlink(path, allowed_roots):
    """True when `path` is a regular file (never a symlink, nor through a symlink inside an allowed root) lying under
    one of `allowed_roots`."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return False
    try:
        path_r = path.resolve()
    except OSError:
        return False
    for base in allowed_roots:
        if base is None:
            continue
        base = Path(base)
        try:
            base_r = base.resolve()
            if not path_r.is_relative_to(base_r):
                continue
        except OSError:
            continue
        # Reject any symlink component between the allowed root and the target file.
        matched = False
        for root_cand in (base, base_r):
            try:
                rel = path.relative_to(root_cand)
            except ValueError:
                continue
            cur = root_cand
            ok = True
            for part in rel.parts:
                cur = cur / part
                if cur.is_symlink():
                    ok = False
                    break
            if ok:
                matched = True
                break
        if matched:
            return True
    return False


def _page(path, loader, root_dir=None):
    """A page and its loader: {"html"} as text, or {"html_gz"} (gzip, base64) when it is large, which the Desktop
    half unpacks; a world's page is mostly numbers and shrinks about seven times."""
    path, loader = Path(path), Path(loader)
    if path.is_symlink() or loader.is_symlink() or not path.is_file() or not loader.is_file():
        raise NotFound("the page is not there")
    if root_dir is not None and not (_inside_no_symlink(path, [root_dir]) and _inside_no_symlink(loader, [root_dir])):
        raise NotFound("the page is not there")
    st = path.stat()
    if st.st_size > PAGE_MAX:
        raise TooLarge("too large to show here: the page is larger than %d MB" % (PAGE_MAX // 1048576))
    out = {"loader": _current_loader(loader.read_text(encoding="utf-8"))}
    if st.st_size <= GZ_FROM:
        out["html"] = path.read_text(encoding="utf-8")
        return out
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _gz_cache:
        while len(_gz_cache) >= 4:
            _gz_cache.pop(next(iter(_gz_cache)))
        _gz_cache[key] = base64.b64encode(gzip.compress(path.read_bytes(), compresslevel=5, mtime=0)).decode("ascii")
    out["html_gz"] = _gz_cache[key]
    return out


def _current_loader(stored):
    """The loader as this version of the plugin writes it, with the stored one's title and page: a card shown before
    an update gets the update's fixes (the loader holds the card's CSS and its relay to the host)."""
    template = HERE / "templates" / "loader.html"
    if not template.is_file():
        return stored
    title = re.search(r"<title>([^<]*)</title>", stored)
    page = re.search(r'data-page="([a-z.]+)"', stored)
    if not title or not page or page.group(1) not in ("construct.html", "assembly.html", "booklet.html"):
        return stored
    return template.read_text(encoding="utf-8").replace("__TITLE__", title.group(1)).replace("__PAGE__", page.group(1))


MEMBER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")


def view(root, project, build=None, member=None):
    """A build's page; `member`: a world drawn as an overview, one of its constructs whole (members/<member>/)."""
    folder = build_dir(root, project, build)
    if member is None:
        if _in_pieces(folder):   # its page in pieces: the card asks for each through /piece, nearest first
            return dict(_page(folder / "site" / "index.html", folder / "loader.html", folder), card=_card(folder), kind="construct",
                        pieces={"project": project, "build": folder.name})
        return dict(_page(folder / "construct.html", folder / "loader.html", folder), card=_card(folder),
                    kind="board" if _is_board(folder) else "construct")
    if not isinstance(member, str) or not MEMBER.match(member) or ".." in member:
        raise NotFound("no such member")
    page = folder / "members" / member / "construct.html"
    if not _inside_no_symlink(page, [folder / "members"]):
        raise NotFound("no such member")
    return dict(_page(page, folder / "loader.html", folder), card=_card(folder), kind="construct", member=member)


def _in_pieces(folder):
    """A build opened in pieces: its page over PIECES_FROM and its pieces beside it (site/index.html, site/pieces/)."""
    page, site = folder / "construct.html", folder / "site"
    if not (site / "index.html").is_file() or not (site / "pieces").is_dir() or (site / "index.html").is_symlink():
        return False
    return not page.is_file() or page.stat().st_size > PIECES_FROM


def piece(root, project, build, name):
    """One file of a world in pieces, by its name as the page asks for it (site/pieces/<name>): the gzip bytes as
    base64; the page unpacks them. Only a build opened in pieces, only a name of the pieces' own patterns, only a file
    inside its pieces folder, and none over PIECE_MAX."""
    if build is None:
        raise NotFound("no such build")
    folder = build_dir(root, project, build)
    if not isinstance(name, str) or not PIECE.match(name) or not _in_pieces(folder):
        raise NotFound("no such piece")
    pieces = (folder / "site" / "pieces").resolve()
    path = pieces / name
    if path.is_symlink() or not path.is_file() or path.resolve().parent != pieces:
        raise NotFound("no such piece")
    if path.stat().st_size > PIECE_MAX:
        raise TooLarge("too large to show here: a piece is larger than %d MB" % (PIECE_MAX // 1048576))
    return {"file": name, "data": base64.b64encode(path.read_bytes()).decode("ascii")}


def kit(root, project, kit_id, page="assembly"):
    if page not in ("assembly", "booklet"):
        raise NotFound("no such page")
    folder = _project_folder(root, project) / "kits"
    if not folder.is_dir():
        raise NotFound("no kit")
    target = _child(folder, kit_id)
    return dict(_page(target / (page + ".html"), target / "loader.html", target), card=_kit_card(target), kind=page)


def thumb(root, project, build=None):
    folder = build_dir(root, project, build)
    shot = folder / "thumb.png"
    if not _inside_no_symlink(shot, [folder]) or shot.stat().st_size > THUMB_MAX:
        raise NotFound("no thumbnail")
    return {"data_url": "data:image/png;base64," + base64.b64encode(shot.read_bytes()).decode("ascii")}


def _project_roots(root, project, folder):
    """Folders allowed to hold a project's exported/indexed items: shown/<project>, <data>/projects/<project>, any
    configured projects_folder/<project>, and a build card's recorded scene home folder when named after `project`."""
    roots = [folder, Path(root) / "projects" / project]
    try:
        from .. import runtime as _rt
        configured = _rt.setting("projects_folder", "")
        if isinstance(configured, str) and configured.strip():
            roots.append(Path(configured.strip()).expanduser() / project)
    except Exception:
        pass
    for p in folder.iterdir():
        if p.is_dir() and BUILD.match(p.name):
            sc = _card(p).get("scene")
            if isinstance(sc, str) and sc:
                h = home(sc)
                if h is not None and h.name == project:
                    roots.append(h)
    return roots


def item(root, project, item_id):
    """A file the project's tools made, by its id in the project's index; only a file inside that project's own
    folder (no symlinks) and of a kind the page shows."""
    folder = _project_folder(root, project)
    if not isinstance(item_id, str) or not BUILD.match(item_id):
        raise NotFound("no such file")
    entry = next((i for i in _read_json(folder / "items.json", []) if isinstance(i, dict) and i.get("id") == item_id), None)
    if not entry or not isinstance(entry.get("path"), str):
        raise NotFound("no such file")
    path = Path(entry["path"])
    if not _inside_no_symlink(path, _project_roots(root, project, folder)):
        raise NotFound("not a file this page shows")
    path = path.resolve()
    if path.suffix.lower() not in ITEM_TYPES:
        raise NotFound("not a file this page shows")
    if path.stat().st_size > ITEM_MAX:
        raise NotFound("too large to show here (%d MB); open it from its folder" % (path.stat().st_size // 1048576))
    mime = ITEM_TYPES[path.suffix.lower()]
    summary = entry.get("summary") if isinstance(entry.get("summary"), dict) else {}
    return {"name": path.name, "kind": entry.get("kind"), "summary": summary,
            "data_url": "data:%s;base64,%s" % (mime, base64.b64encode(path.read_bytes()).decode("ascii"))}


def examples(base=HERE, root=None):
    """The constructs the plugin ships; with `root`, each with the user's own copies of it (newest first), so Open
    opens yours instead of copying it again."""
    rows = _read_json(Path(base) / "examples" / "catalog.json", [])
    rows = [r for r in rows if isinstance(r, dict) and SLUG.match(str(r.get("name", "")))]
    copies = _construct_copies(root) if root is not None else {}
    for r in rows:
        r["group"] = _example_group(r)
        r["original"] = r.get("category") == "fictional" or r.get("accuracy") == "original"
        r["yours"] = copies.get(r["name"], [])
    return rows


def _construct_copies(root):
    """{shipped construct: [{project, created}]} from each project's project.json (origin example, from <name>)."""
    out = {}
    folder = Path(root) / "projects"
    for d in folder.iterdir() if folder.is_dir() else []:
        if not d.is_dir() or not SLUG.match(d.name):
            continue
        info = _read_json(d / "project.json", {})
        if info.get("origin") == "example" and isinstance(info.get("from"), str):
            out.setdefault(info["from"], []).append({"project": d.name, "created": info.get("created")})
    for v in out.values():
        v.sort(key=lambda x: (str(x.get("created") or ""), x["project"]), reverse=True)   # as world_tools orders them
    return out


def example_thumb(name, base=HERE):
    if not isinstance(name, str) or not SLUG.match(name):
        raise NotFound("no such example")
    shot = Path(base) / "examples" / name / "thumb.jpg"
    if not shot.is_file() or shot.stat().st_size > THUMB_MAX:
        raise NotFound("no still")
    return {"data_url": "data:image/jpeg;base64," + base64.b64encode(shot.read_bytes()).decode("ascii")}


def card(root, project, build):
    return _card(build_dir(root, project, build))


JOB = re.compile(r"^[0-9a-f]{12}$")
JOB_LOST_AFTER = 6 * 3600   # jobs.LOST_AFTER: a job without an end record after this long has stopped


def _last_lines(text, n=4, chars=600):
    lines = [x.strip() for x in str(text or "").splitlines() if x.strip()]
    return "\n".join(lines[-n:])[-chars:]


def _log_end(path, size=65536):
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - size))
            return fh.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (ValueError, TypeError):
        return False
    if pid <= 0:
        return False
    if os.name != "posix":   # os.kill(pid, 0) would end the process on Windows: ask the kernel, read only
        return _windows_pid_alive(pid)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _windows_pid_alive(pid):
    """Whether a Windows process still runs, without touching it. A build that was cancelled (or died) never writes
    its end record, so the page must see it gone (CI, 11 Dec: Windows showed a cancelled build as running)."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ctypes.get_last_error() == 5   # access denied: it exists, it is someone else's
    try:
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == 259   # STILL_ACTIVE
    finally:
        kernel.CloseHandle(handle)


def job(root, job_id):
    """One background job as a page follows it (an Open's build): running, ended (its result not made yet), or its
    result's state (done, warned, failed); how long it has run; and, ended badly, the last lines it wrote. Read only:
    a build is published, and its result made, by /construct job <id> in the gateway."""
    if not isinstance(job_id, str) or not JOB.match(job_id):
        raise NotFound("no such job")
    folder = Path(root) / "jobs" / job_id
    rec = _read_json(folder / "job.json", {})
    if not rec:
        raise NotFound("no such job")
    created = rec.get("created") if isinstance(rec.get("created"), (int, float)) else time.time()
    end = _read_json(folder / "exit.json", {})
    result = _read_json(folder / "result.json", {})
    finish = rec.get("finish") if isinstance(rec.get("finish"), dict) else {}
    out = {"job": job_id, "kind": rec.get("kind"), "project": rec.get("project"), "build": finish.get("build")}
    if result.get("state") in ("done", "warned", "failed"):
        out["state"] = result["state"]
    elif end:
        out["state"] = "ended"
    elif time.time() - created < JOB_LOST_AFTER and _pid_alive(rec.get("pid")):
        out["state"] = "running"
    else:
        out["state"] = "stopped"
    ended = end.get("ended") if isinstance(end.get("ended"), (int, float)) else None
    out["elapsed_s"] = round(max(0.0, (ended or time.time()) - created), 1)
    if out["state"] == "failed":
        out["error"] = _last_lines(result.get("error") or result.get("log") or _log_end(folder / "log.txt"))
    elif out["state"] == "stopped":
        out["error"] = "it stopped before it finished (cancelled, or Hermes restarted)"
    elif out["state"] == "ended" and end.get("code") not in (0, None):
        out["error"] = _last_lines(end.get("error") or _log_end(folder / "log.txt"))
    return out


def example_worlds(base=HERE, root=None):
    """The worlds the plugin ships; with `root`, each with the user's own copies of it (newest first, whether each
    has a build on the page yet), so Open can open yours instead of copying it again."""
    rows = _read_json(Path(base) / "examples" / "worlds.json", [])
    copies = _example_copies(root) if root is not None else {}
    out = []
    for r in rows:
        if isinstance(r, dict) and SLUG.match(str(r.get("name", ""))):
            row = {k: r.get(k) for k in ("name", "title", "summary", "constructs", "placements")}
            row["has_thumb"] = (Path(base) / "examples" / "worlds" / r["name"] / "thumb.jpg").is_file()
            row["yours"] = copies.get(r["name"], [])
            out.append(row)
    return out


def _example_copies(root):
    """{shipped world: [{project, title, created, shown}]} from each project's project.json ("from": example:<name>)."""
    out = {}
    folder = Path(root) / "projects"
    for d in folder.iterdir() if folder.is_dir() else []:
        if not d.is_dir() or not SLUG.match(d.name):
            continue
        info = _read_json(d / "project.json", {})
        src = info.get("from")
        if isinstance(src, str) and src.startswith("example:") and (d / "world.json").is_file():
            shown = Path(root) / "shown" / d.name
            has = shown.is_dir() and any(b.is_dir() and BUILD.match(b.name) and not _is_board(b) for b in shown.iterdir())
            out.setdefault(src[len("example:"):], []).append({"project": d.name, "title": str(info.get("title") or d.name)[:120],
                                                             "created": info.get("created"), "shown": has})
    for v in out.values():
        v.sort(key=lambda x: (str(x.get("created") or ""), x["project"]), reverse=True)   # as world_tools orders them
    return out


def gallery(base=HERE):
    """The gallery's constructs by name and title (fetched from this release when placed)."""
    g = _read_json(Path(base) / "examples" / "gallery.json", {})
    rows = g.get("constructs", []) if isinstance(g, dict) else []
    return [{"name": r["name"], "title": str(r.get("title", r["name"]))[:120]} for r in rows
            if isinstance(r, dict) and SLUG.match(str(r.get("name", "")))]


def example_world_thumb(name, base=HERE):
    if not isinstance(name, str) or not SLUG.match(name):
        raise NotFound("no such world")
    shot = Path(base) / "examples" / "worlds" / name / "thumb.jpg"
    if not shot.is_file() or shot.stat().st_size > THUMB_MAX:
        raise NotFound("no still")
    return {"data_url": "data:image/jpeg;base64," + base64.b64encode(shot.read_bytes()).decode("ascii")}


TUTORIAL_FILE = re.compile(r"^(\d{2})-([a-z0-9-]{1,60})\.md$")


def parse_tutorial(text):
    """A tutorial file: its front matter (key: value lines between ---) and its sections (## Prompt, ## Steps...)."""
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        return None
    meta = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep and re.match(r"^[a-z_]+$", k.strip()):
            meta[k.strip()] = v.strip()
    sections, name = {}, None
    for line in m.group(2).splitlines():
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            name = h.group(1).lower()
            sections[name] = []
        elif name:
            sections[name].append(line)
    return meta, {k: "\n".join(v).strip() for k, v in sections.items()}


def tutorials(base=HERE):
    folder = Path(base) / "skills" / "construct" / "tutorials"
    rows = []
    for p in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        m = TUTORIAL_FILE.match(p.name)
        got = parse_tutorial(p.read_text(encoding="utf-8")) if m else None
        if not got:
            continue
        meta, sections = got
        prompt = sections.get("prompt", "")
        if not meta.get("title") or not prompt:
            continue
        rows.append({"id": m.group(2), "file": "tutorials/" + p.name, "order": int(m.group(1)),
                     "title": meta["title"][:120], "summary": meta.get("summary", "")[:200],
                     "group": meta.get("group", "Everyday")[:60], "example": meta.get("example") or None,
                     "needs": [n.strip() for n in meta.get("needs", "").split(",") if n.strip()],
                     "time": meta.get("time", "")[:40], "status": meta.get("status", "ready"), "prompt": prompt[:1200]})
    return rows


_usage_mod = []


def _usage():
    """usage.py beside the plugin (loaded by path: this file is loaded on its own, not as part of the package)."""
    if not _usage_mod:
        import importlib.util
        spec = importlib.util.spec_from_file_location("construct_plugin_usage", HERE / "usage.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _usage_mod.append(mod)
    return _usage_mod[0]


def _world_members(rows, world):
    return [r["project"] for r in rows if r.get("in_world") == world["title"] and not r.get("world")]


def _measure(root, name, usage, owned, db, allowed):
    """A project's time and its session records from every host (Hermes by its Construct calls, by working folder or
    by recorded id; the other hosts by folder or id); no records when usage reading is off."""
    folder = Path(root) / "projects" / name
    return usage.time_of(folder), (usage.project_sessions(folder, name, db, attributed=owned, allowed=allowed)
                                   if any(allowed.values()) else [])


def _summary(usage, records, allowed):
    return usage.summarise(records) if any(allowed.values()) else None


def _reading(root, db_path=None):
    """(the active profile's Hermes database, the consent resolved for it, Hermes's attribution or {}): both from the
    profile this request acts for, and Hermes's database opened only with Hermes's own yes for that database."""
    usage = _usage()
    db = db_path or usage.state_db(root)
    allowed = usage.consent(db)
    return db, allowed, usage.hermes_attribute(db) if allowed.get("hermes") else {}


def metrics(root, name, db_path=None):
    """One project's metrics, live: its time and rounds from its folder, its tokens and money from this machine's
    host records (read only). A world adds its constructs' (those made for it or placed in it) as a sum."""
    _project_folder(root, name)
    usage = _usage()
    db, allowed, owned = _reading(root, db_path)
    t, records = _measure(root, name, usage, owned, db, allowed)
    own = _summary(usage, records, allowed)
    _, notes = usage.recorded(Path(root) / "projects" / name)
    rs = usage.rounds_of(Path(root) / "projects" / name)
    out = {"project": name, "time": t, "usage": own, "lines": usage.lines(t, own, notes, rs)}
    rows = projects(root)
    row = next((r for r in rows if r["project"] == name), None)
    if row and row.get("world"):
        members = _world_members(rows, row)
        times, every = [t], list(records)
        for m in members:
            mt, mr = _measure(root, m, usage, owned, db, allowed)
            times.append(mt)
            every += mr
        total_t, total = usage.add_times(times), _summary(usage, every, allowed)
        out["world"] = {"constructs": len(members), "time": total_t, "usage": total, "lines": usage.lines(total_t, total)}
        line = _budget_line(Path(root) / "projects" / name, total_t, total, usage)
        if line:
            out["world"]["lines"].append(line)
    else:
        line = _budget_line(Path(root) / "projects" / name, t, own, usage)
        if line:
            out["lines"].append(line)
    return out


def _budget_line(folder, t, u, usage):
    """What is spent against the project's (or the world's) budget, if the user set one (budget.json; the engine's
    budget.py pauses the run at it): one line for the Desktop's card, or None."""
    b = _read_json(folder / "budget.json", {})
    if not isinstance(b, dict) or b.get("format") != "construct-budget":
        return None
    bits = []
    if isinstance(b.get("rounds"), int):
        bits.append("%d of %d rounds" % (t.get("rounds") or 0, b["rounds"]))
    if isinstance(b.get("tokens"), int):
        bits.append("{:,} of {:,} tokens".format(usage.total(u["tokens"]), b["tokens"]) if u and u.get("tokens")
                    else "tokens not read (usage is off)")
    return ("Budget: %s." % "; ".join(bits)) if bits else None


# ---------------------------------------------------------------------------- how it was made

HOST_NAMES = {"hermes": "Hermes", "claude-code": "Claude Code", "codex": "Codex", "antigravity": "Antigravity"}
# what each host's records hold beyond new, cached and output tokens and tool calls (None in a row: not recorded)
HOST_RECORDS = {"hermes": {"reasoning", "cache_write", "api_calls", "subagents", "cost"},
                "claude-code": {"cache_write", "api_calls"},
                "codex": {"reasoning", "cache_write"},
                "antigravity": set()}
TOOLS_SHOWN = 12


def _state(folder):
    """A project's round state wherever its rounds keep it (the project, or its run folder: rounds start --dir run)."""
    st = _read_json((_usage().run_dir(folder) or Path(folder)) / "state.json", {})
    return st if st.get("format") == "construct-rounds" else {}


def _epoch_iso(ts):
    import time as _t
    try:
        return _t.strftime("%Y-%m-%dT%H:%M:%S%z", _t.localtime(float(ts))) if ts else None
    except (TypeError, ValueError, OverflowError):
        return None


def _own_record(root, name, row):
    """What Construct itself recorded of how a project was made: its mode, rounds, best round and scores, why it
    stopped, its time, the engine and the models by role. Nothing here needs the user's yes; what is missing is
    None (the panel says "not recorded")."""
    usage = _usage()
    folder = Path(root) / "projects" / name
    st = _state(folder)
    t = usage.time_of(folder)
    scene = (row.get("newest") or {}).get("scene") if row else None
    doc = _doc(scene) if isinstance(scene, str) else None
    authoring = doc.get("authoring") if isinstance(doc, dict) and isinstance(doc.get("authoring"), dict) else {}
    hist = [h for h in st.get("history") or [] if isinstance(h, dict)]
    best = next((h for h in hist if h.get("round") == st.get("best_round")), None)
    scores = best.get("scores") if best and isinstance(best.get("scores"), dict) else None
    status = st.get("status")
    stop = st.get("stop") if status == "stopped" else None
    if status == "paused":
        why = (st.get("pause") or {}).get("why") if isinstance(st.get("pause"), dict) else None
        stop = "paused" + (": " + str(why) if why else "")
    elif status == "running":
        stop = "still running"
    metrics = _read_json(folder / "metrics.json", {})
    run = usage.run_dir(folder)
    if not metrics.get("engine") and run and run != folder:   # the rounds write theirs beside their state
        metrics = dict(metrics, engine=_read_json(run / "metrics.json", {}).get("engine"))
    engine = metrics.get("engine") if isinstance(metrics.get("engine"), dict) else {}
    cards = [b for b in (row or {}).get("builds") or []]
    engine_v = engine.get("version") or next((c.get("engine") for c in cards if isinstance(c.get("engine"), str)), None)
    models = []
    def add(role, model, host=None, how="recorded"):
        if isinstance(model, str) and model.strip() and not any(m["role"] == role and m["model"] == model for m in models):
            models.append({"role": role, "model": model.strip()[:120], "host": host, "how": how})
    add("builder", st.get("builder_model"), how="the run")
    for h in hist:
        add("critic", h.get("critic_model"), how="the round's critic")
    for sess in usage.recorded(folder)[0]:
        add(sess.get("role") or "builder", sess.get("model"), sess.get("host"), "a recorded session")
    gaps = []
    if not st:
        gaps.append("No rounds were recorded here: it was built in one pass (fast or standard mode, which have no "
                    "rounds), or its rounds ran in another folder (a copy placed in a world keeps its own).")
    if not engine_v:
        gaps.append("The Construct version was not recorded: this project was built before Construct kept it "
                    "(metrics.json and build cards record it from 1.4).")
    if not models:
        gaps.append("No model was recorded for it: a run records its builder and critics when it starts and as it "
                    "goes, and a session can be recorded with construct metrics --session.")
    stamps = [x for x in (t.get("first_build"), (row or {}).get("created")) if x]
    lasts = [x for x in (t.get("last_build"), _epoch_iso(st.get("last_step_at")), (row or {}).get("updated")) if x]
    return {"mode": st.get("tier") or (authoring.get("tier") if isinstance(authoring.get("tier"), str) else None),
            "rounds": len(hist) if st else None, "best_round": st.get("best_round") if st else None,
            "best_scores": {k: v for k, v in scores.items() if isinstance(v, (int, float))} if scores else None,
            "best_verdict": str(best.get("verdict"))[:400] if best and best.get("verdict") else None,
            "stop": str(stop)[:400] if stop else None,
            "active_seconds": t.get("active_seconds") if st else None,
            "critic_seconds": t.get("critic_seconds") if st else None,
            "first_activity": min(stamps) if stamps else None, "last_activity": max(lasts) if lasts else None,
            "engine": engine_v, "engine_first": engine.get("first") if engine.get("first") != engine_v else None,
            "models": models, "gaps": gaps, "builds": len(cards)}


def _cost_words(host, g):
    """A row's money, labelled by where it comes from (never a guess)."""
    if host == "hermes":
        st = g.get("cost_status") or {}
        bits = []
        paid = [k for k in ("estimated", "actual") if st.get(k)]
        if g.get("host_usd") is not None and paid:
            bits.append({"usd": g["host_usd"], "label": "Hermes's own %s cost" % " and ".join(paid)})
        if st.get("included"):
            bits.append({"usd": None, "label": "included in a subscription (%d session%s)" % (
                st["included"], "" if st["included"] == 1 else "s")})
        if st.get("unknown"):
            bits.append({"usd": None, "label": "unknown: Hermes recorded no cost (%d session%s)" % (
                st["unknown"], "" if st["unknown"] == 1 else "s")})
        return bits or [{"usd": None, "label": "not recorded"}]
    if g.get("estimate_usd") is not None:
        return [{"usd": g["estimate_usd"], "label": "estimate at API list prices, not a bill"}]
    return [{"usd": None, "label": "no public list price: tokens only" if g.get("model") else "model not recorded"}]


def _host_block(usage, host, records):
    s = usage.summarise(records)
    k = s["tokens"]
    has = HOST_RECORDS.get(host, set())
    rows = []
    for g in s["by"]:
        t = g["tokens"]
        inp = t["new"] + t["cached"] + t["cache_write"] + t.get("cache_write_1h", 0)
        tools = [[k, n] for k, n in g.get("tools", {}).items()]
        rows.append({"model": g.get("model"), "role": g["role"], "sessions": g["sessions"],
                     "new": t["new"], "cached": t["cached"], "output": t["output"],
                     "reasoning": t["reasoning"] if "reasoning" in has else None,
                     "cache_write": t["cache_write"] + t.get("cache_write_1h", 0) if "cache_write" in has else None,
                     "api_calls": g.get("api_calls") if "api_calls" in has else None,
                     "api_calls_missing": g.get("api_calls_missing", 0) if "api_calls" in has else 0,
                     "tool_calls": g["tool_calls"], "tools": tools[:TOOLS_SHOWN],
                     "tools_other": sum(n for _, n in tools[TOOLS_SHOWN:]),
                     "tools_unnamed": max(0, g["tool_calls"] - sum(n for _, n in tools)),
                     "subagents": g.get("subagents", 0) if "subagents" in has else None,
                     "cache_hit": round(t["cached"] / inp, 4) if inp else None,
                     "cost": _cost_words(host, g)})
    return {"host": host, "name": HOST_NAMES.get(host, host), "sessions": k["sessions"], "tokens": usage.total(k),
            "rows": rows, "subagents": sum(r["subagents"] or 0 for r in rows) if "subagents" in has else None,
            "critic_subagents": sum(r["subagents"] or 0 for r in rows if r["role"] == "critic") if "subagents" in has else None,
            "cost_lines": usage.cost_lines(s["cost"]) if host != "hermes" else []}


def _usage_part(root, names, db):
    """The usage half: per host that may be read, its rows by model and role; per host that may not, what it would
    read and the question to ask. `names`: the project and, for a world, its constructs."""
    usage = _usage()
    consent = usage.consent(db)
    relevant = {"hermes"}
    for n in names:
        relevant |= {x["host"] for x in usage.recorded(Path(root) / "projects" / n)[0]}
    on = [h for h in usage.HOSTS if h in relevant and consent.get(h)]
    off = [{"host": h, "name": HOST_NAMES.get(h, h), "would_read": usage.HOST_FILES[h], "ask": usage.ask_text([h])}
           for h in usage.HOSTS if h in relevant and not consent.get(h)]
    blocks = []
    if on:
        owned = usage.hermes_attribute(db) if consent.get("hermes") else {}
        records = []
        for n in names:
            records += usage.project_sessions(Path(root) / "projects" / n, n, db, attributed=owned, allowed=consent)
        every = sum(usage.total(r["tokens"]) * r.get("share", 1.0) for r in records) or 0
        for h in on:
            mine = [r for r in records if r["host"] == h]
            b = _host_block(usage, h, mine)
            b["share"] = round(b["tokens"] / every, 4) if every else None
            blocks.append(b)
    return {"state": "on" if on and not off else "partial" if on else "off", "hosts": blocks, "off": off,
            "reads": "Construct's own record above needs nothing. The hosts' records are read only with your yes, "
                     "host by host, and only their usage numbers."}


def made(root, name, db_path=None):
    """How a project was made (the card's and the project view's info panel): Construct's own record, then the
    usage the user agreed may be read, host by host. A world adds its constructs' records."""
    _project_folder(root, name)
    rows = projects(root)
    row = next((r for r in rows if r["project"] == name), None)
    usage = _usage()
    db = db_path or usage.state_db(root)
    out = {"project": name, "title": (row or {}).get("title") or name, "world": bool(row and row.get("world")),
           "own": _own_record(root, name, row), "members": []}
    names = [name]
    if row and row.get("world"):
        for m in _world_members(rows, row):
            mrow = next((r for r in rows if r["project"] == m), None)
            rec = _own_record(root, m, mrow)
            out["members"].append({"project": m, "title": (mrow or {}).get("title") or m, "mode": rec["mode"],
                                   "rounds": rec["rounds"], "best_round": rec["best_round"],
                                   "active_seconds": rec["active_seconds"], "engine": rec["engine"]})
            names.append(m)
    out["usage"] = _usage_part(root, names, db)
    out["budget"] = _budget_line(Path(root) / "projects" / name, usage.time_of(Path(root) / "projects" / name), None, usage)
    return out


def metrics_table(root, db_path=None):
    """Every project's numbers in one table (a world's row with its constructs' added)."""
    usage = _usage()
    db, allowed, owned = _reading(root, db_path)
    rows = projects(root)
    out = []
    for r in rows:
        names = [r["project"]] + (_world_members(rows, r) if r.get("world") else [])
        times, records = [], []
        for n in names:
            t, rec = _measure(root, n, usage, owned, db, allowed)
            times.append(t)
            records += rec
        t, u = usage.add_times(times), usage.summarise(records)
        k, c = u["tokens"], u["cost"]
        out.append({"project": r["project"], "title": r["title"], "world": bool(r.get("world")),
                    "constructs": len(names) - 1, "rounds": t["rounds"], "active_seconds": t["active_seconds"],
                    "critic_seconds": t["critic_seconds"], "builds": t["builds"], "sessions": k["sessions"],
                    "new": k["new"], "cached": k["cached"], "output": k["output"], "paid_usd": c["paid_usd"],
                    "api_equivalent_usd": c["api_equivalent_usd"], "included_sessions": c["included_sessions"],
                    "unknown_sessions": c["unknown_sessions"], "unpriced_sessions": c["unpriced_sessions"],
                    "tool_calls": k.get("tool_calls", 0), "off": not any(allowed.values())})
    return out


try:
    from fastapi import APIRouter, HTTPException
except ImportError:   # outside Hermes (tests without FastAPI): the functions above still work
    APIRouter = None

if APIRouter is not None:
    router = APIRouter()

    def _answer(fn, *args):
        try:
            return fn(data_dir(), *args)
        except TooLarge as exc:
            raise HTTPException(status_code=413, detail=str(exc))
        except NotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.get("/projects")
    def get_projects():
        return {"projects": projects(data_dir())}

    @router.get("/project")
    def get_project(project: str):   # a card's round menu: the project's builds, newest first
        return _answer(globals()["project"], project)

    @router.get("/view")
    def get_view(project: str, build: str = None, member: str = None):
        return _answer(view, project, build, member)

    @router.get("/piece")
    def get_piece(project: str, build: str, file: str):
        return _answer(piece, project, build, file)

    @router.get("/thumb")
    def get_thumb(project: str, build: str = None):
        return _answer(thumb, project, build)

    @router.get("/kit")
    def get_kit(project: str, kit: str, page: str = "assembly"):
        return _answer(globals()["kit"], project, kit, page)

    @router.get("/item")
    def get_item(project: str, item: str):
        return _answer(globals()["item"], project, item)

    @router.get("/card")
    def get_card(project: str, build: str):
        return _answer(card, project, build)

    @router.get("/job")
    def get_job(id: str):   # an Open's build followed by the page: read here, published by /construct job
        return _answer(job, id)

    @router.get("/example-worlds")
    def get_example_worlds():
        return {"worlds": example_worlds(root=data_dir())}

    @router.get("/gallery")
    def get_gallery():
        return {"constructs": gallery()}

    @router.get("/example-world-thumb")
    def get_example_world_thumb(name: str):
        try:
            return example_world_thumb(name)
        except NotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.get("/examples")
    def get_examples():
        return {"examples": examples(root=data_dir())}

    @router.get("/example-thumb")
    def get_example_thumb(name: str):
        try:
            return example_thumb(name)
        except NotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @router.get("/tutorials")
    def get_tutorials():
        return {"tutorials": tutorials()}

    @router.get("/metrics")
    def get_metrics(project: str):
        return _answer(metrics, project)

    @router.get("/metrics-table")
    def get_metrics_table():
        return {"rows": metrics_table(data_dir())}

    @router.get("/history")
    def get_history(project: str):
        return _answer(history, project)

    @router.get("/board")
    def get_board(project: str, build: str = None):
        return _answer(board, project, build)

    @router.get("/made")
    def get_made(project: str):
        return _answer(made, project)
