#!/usr/bin/env python3
"""The construct database (docs/DATABASE.md): add a frozen construct or a world to database/, and check its entries.

    python3 scripts/database.py add PROJECT-OR-SCENE --author "Your Name" --group "Buildings and places" [--model ...] [--id ...]
    python3 scripts/database.py add WORLD-PROJECT-OR-WORLD.JSON --author "Your Name"
    python3 scripts/database.py check [ID ... | worlds/ID ...]     # the named entries (default: every entry)
    python3 scripts/database.py check --changed-since origin/main  # the entries a pull request adds or changes
    python3 scripts/database.py signoff origin/main                # every commit since has a Signed-off-by line
    python3 scripts/database.py site --out FOLDER                  # a browsable copy: every entry, its page built

The database holds finished, original constructs, each once. A single construct is database/<id>/; a world (made as
a world: its constructs built for it) is database/worlds/<id>/, its own constructs in members/<id>/, each an entry of
its own.

`add` copies a construct's scene, finish map, defects.md, one or two stills and its licensed reference photographs into
database/<id>/ and writes a draft entry.json from what the scene records (title, tier, rounds, the critic's verdict and
scores, sources, periods). Given a world, it adds the world and its members. Read the draft and fill in what it could
not know before you open a pull request.

`check` is the pull request's check: entry.json against construct_hologram/database-entry.schema.json (a world's against
database-world.schema.json), a licence (and LICENSE plus training: false for anything but CC BY 4.0), the id matching
its folder and unique, only the files an entry holds and within their sizes, a licence for every photograph in refs/,
`construct check` with no errors, and the solid-view gate passed: every solid-view warning fixed or given a reason in
the entry's defects.md (`- <part id> (<code>): <reason>`); and no construct twice (the same scene bytes in two entries).
A world passes when it compiles and every member passes. Every entry gets the quick checks; the named or changed ones also the
audit and the gate (a few seconds each). Standard library only.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from construct_hologram import audit, diagnose, export, studio, world as world_mod  # noqa: E402

DB = ROOT / "database"
SCHEMA = ROOT / "construct_hologram" / "database-entry.schema.json"
WORLD_SCHEMA = ROOT / "construct_hologram" / "database-world.schema.json"
WORLDS = "worlds"
MEMBERS = "members"
LICENCE = "CC BY 4.0"
# The owner's own constructs that are not open: all rights reserved, viewable on the Construct site only, never
# offered as CC BY, for download or for training (database/LICENSE-PROPRIETARY, which every such entry is under).
PROPRIETARY = "proprietary"
PROPRIETARY_LICENSE = "LICENSE-PROPRIETARY"
# The licence filter. Research keeps every photograph, drawing and reference with its source, date and licence when
# known; licences are checked when publishing, and the database is the publishing step. A file is published (copied
# into refs/) only under a licence that allows redistribution: public domain, CC0, CC BY or CC BY-SA, any version or
# port, with its attribution carried through. Anything else (non-commercial, no-derivatives, all rights reserved,
# Construct's own "permitted" or "reference only", or a licence not known) stays out: its row keeps the source (url
# and credit) and says why it was withheld, with no file.
_VERSION = r"(?: \d(?:\.\d)?)?(?: [a-z]{2,3})?"
OPEN_LICENCE = re.compile(r"^(?:public domain(?: mark" + _VERSION + r")?|pd|pdm" + _VERSION + r"|cc0" + _VERSION +
                          r"|cc zero|creative commons zero|cc by(?: sa)?" + _VERSION +
                          r"|creative commons attribution(?: share ?alike)?" + _VERSION + r")$")
RESTRICTED = re.compile(r"\b(nc|non ?commercial|nd|no ?deriv\w*|all rights reserved|fair use|reference only|"
                        r"reference_only|user private|user_private|permitted|permission|copyright(?:ed)?|proprietary|"
                        r"editorial)\b")
STILL_NAMES = ("hero.jpg", "thumb.jpg", "poster.jpg", "hero.png", "thumb.png")
FILES = {"scene.json", "scene.materials.json", "entry.json", "defects.md", "LICENSE"}
WORLD_FILES = {"world.json", "world.materials.json", "pages.json", "entry.json", "defects.md", "LICENSE"}
REFS = "refs"
# A proprietary entry's scene files (scene.json, scene.materials.json, world.json, world.materials.json, defects.md,
# a world's members' scenes) are not in this repository: they are in a private folder, CONSTRUCT_PRIVATE_DB (default
# ~/construct-private-db), laid out as <id>/ for a single entry and <world id>/ (with members/<id>/) for a world.
# The repository keeps the entry record, its stills and the licence.
PRIVATE_ENV = "CONSTRUCT_PRIVATE_DB"
PRIVATE_FILES = ("scene.json", "scene.materials.json", "world.json", "world.materials.json", "pages.json", "defects.md")
SYSTEM_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".svg")
MB = 1_000_000
LIMITS = {"scene.json": 2 * MB, "world.json": 2 * MB, "still": 1 * MB, "ref": 2 * MB, "other": MB // 2,
          "entry": 12 * MB, "world": 120 * MB, "refs": 40}
ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,78}[a-z0-9]$")


class DatabaseError(Exception):
    pass


# --- the schema (the keywords the database schemas use; standard library only) -----------------------------------------

def schema_errors(inst, sch, root=None, path="$"):
    """`inst` against the JSON Schema `sch`: a list of "path: problem" (empty when it holds)."""
    root = root or sch
    if "$ref" in sch:
        return schema_errors(inst, root["$defs"][sch["$ref"].split("/")[-1]], root, path)
    kinds = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}

    def is_type(v, t):
        if t == "integer":
            return isinstance(v, int) and not isinstance(v, bool)
        if t == "number":
            return isinstance(v, (int, float)) and not isinstance(v, bool)
        return isinstance(v, kinds[t])
    if "type" in sch:
        ts = sch["type"] if isinstance(sch["type"], list) else [sch["type"]]
        if not any(is_type(inst, t) for t in ts):
            return ["%s: should be %s" % (path, " or ".join(ts))]
    errs = []
    if "if" in sch:
        branch = "else" if schema_errors(inst, sch["if"], root, path) else "then"
        errs += schema_errors(inst, sch.get(branch, {}), root, path)
    if "const" in sch and inst != sch["const"]:
        errs.append("%s: should be %s" % (path, json.dumps(sch["const"])))
    if "enum" in sch and inst not in sch["enum"]:
        errs.append("%s: %s is not one of %s" % (path, json.dumps(inst), json.dumps(sch["enum"])))
    if isinstance(inst, (int, float)) and not isinstance(inst, bool):
        if "minimum" in sch and inst < sch["minimum"] or "maximum" in sch and inst > sch["maximum"]:
            errs.append("%s: %s is outside %s to %s" % (path, inst, sch.get("minimum"), sch.get("maximum")))
    if isinstance(inst, str):
        if "minLength" in sch and len(inst) < sch["minLength"]:
            errs.append("%s: is empty" % path if sch["minLength"] == 1 else "%s: too short" % path)
        if "maxLength" in sch and len(inst) > sch["maxLength"]:
            errs.append("%s: longer than %d characters" % (path, sch["maxLength"]))
        if "pattern" in sch and not re.search(sch["pattern"], inst):
            errs.append("%s: %s does not match %s" % (path, json.dumps(inst), sch["pattern"]))
    if isinstance(inst, dict):
        for k in sch.get("required", []):
            if k not in inst:
                errs.append("%s: %s is missing" % (path, k))
        props = sch.get("properties", {})
        extra = sch.get("additionalProperties", True)
        for k, v in inst.items():
            if k in props:
                errs += schema_errors(v, props[k], root, "%s.%s" % (path, k))
            elif extra is False:
                errs.append("%s: %s is not a field of an entry" % (path, k))
            elif isinstance(extra, dict):
                errs += schema_errors(v, extra, root, "%s.%s" % (path, k))
    if isinstance(inst, list):
        if "minItems" in sch and len(inst) < sch["minItems"] or "maxItems" in sch and len(inst) > sch["maxItems"]:
            errs.append("%s: %d items (%s to %s)" % (path, len(inst), sch.get("minItems", 0), sch.get("maxItems", "any")))
        if "items" in sch:
            for i, v in enumerate(inst):
                errs += schema_errors(v, sch["items"], root, "%s[%d]" % (path, i))
    return errs


def load_schema(world=False):
    return json.loads((WORLD_SCHEMA if world else SCHEMA).read_text(encoding="utf-8"))


# The schema is the one list of curated groups, in display order (not the engine's subject categories).
GROUPS = tuple(load_schema()["properties"]["group"]["enum"])


# --- add ----------------------------------------------------------------------------------------------------------------

def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return s[:80].strip("-") or "construct"


def _normal_licence(text):
    s = (text or "").lower().replace("_", " ").replace("-", " ").replace("/", " ")
    s = re.sub(r"[(),;:]", " ", s)
    s = re.sub(r"\b(licen[cs]e|international|unported|generic|universal|deed|legal ?code|version|only)\b", " ", s)
    s = re.sub(r"\bv(?=\d)", "", s)
    s = re.sub(r"\bsharealike\b", "share alike", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s.replace("cc by share alike", "cc by sa").replace("cc by attribution", "cc by")


def licence_status(licence):
    """("open", None) when a licence allows redistributing the file (with attribution where it asks for it), else
    ("restricted" or "unknown", why it is withheld)."""
    raw = (licence or "").strip()
    s = _normal_licence(raw)
    if not s or s in ("unknown", "none", "n a", "na", "?"):
        return "unknown", "no licence recorded"
    if RESTRICTED.search(s) and not OPEN_LICENCE.match(s):
        return "restricted", "%s does not allow free redistribution (commercial use and changes)" % raw
    if OPEN_LICENCE.match(s):
        return "open", None
    return "unknown", "%s is not a licence known to allow redistribution" % raw


def needs_attribution(licence):
    s = _normal_licence(licence)
    return s.startswith(("cc by", "creative commons attribution"))


def open_photo_licence(licence):
    return licence_status(licence)[0] == "open"


def _year(token, bc):
    y = int(token)
    return -y if bc else y


def period_of(doc):
    """A historical scene's or world's periods as an entry's period: their labels, from the first period's first year
    to the last period's (the end of its first range). None for one without periods."""
    periods = ((doc.get("history") or {}).get("periods")) or []
    if not periods:
        return None
    label = " / ".join("%s (%s)" % (p.get("label") or p.get("id"), p["date"]) if p.get("date")
                       and p["date"] not in (p.get("label") or "") else (p.get("label") or p.get("id")) for p in periods)
    out = {"label": label[:200]}
    rng = re.compile(r"(\d{1,4})(?:\s*[\u2013\u2014-]\s*(\d{1,4}))?\s*(BCE|BC)?")
    first = rng.search(periods[0].get("date") or "")
    last = rng.search(periods[-1].get("date") or "")
    if first:
        out["from"] = _year(first.group(1), first.group(3))
    if last:
        out["to"] = _year(last.group(2) or last.group(1), last.group(3))
    return out


def private_root():
    return Path(os.environ.get(PRIVATE_ENV) or Path.home() / "construct-private-db").expanduser()


def private_folder(folder):
    """Where a proprietary entry's scene files live: the private folder's <id>/ (a world's member:
    <world id>/members/<id>/)."""
    parts = Path(folder).parts
    i = max((k for k, x in enumerate(parts) if x == WORLDS), default=-1)
    return private_root().joinpath(*parts[i + 1:]) if i >= 0 else private_root() / parts[-1]


def source_folder(folder):
    """The folder an entry's scene files are read from: itself when it holds them, else its private folder when that is
    there, else itself (so a check of a copy without the private folder finds nothing to read)."""
    folder = Path(folder)
    if any((folder / n).is_file() for n in ("scene.json", "world.json")):
        return folder
    q = private_folder(folder)
    return q if any((q / n).is_file() for n in ("scene.json", "world.json")) else folder


def has_source(folder):
    return any((source_folder(folder) / n).is_file() for n in ("scene.json", "world.json"))


PLACED = re.compile(r"^(members|\.\./\.\.)/([a-z0-9][a-z0-9-]*)/scene\.json$")


def resolver(world_folder):
    """How a database world's placements are read, wherever its files are: `members/<id>/scene.json` is its member's
    scene and `../../<id>/scene.json` the single entry's, each from its own source folder (the repository's, or the
    private folder's for a proprietary entry). Read relative to the private copy of world.json, `../../<id>` would
    leave the private folder: its worlds sit one level higher there than in database/worlds/. Anything else as the
    world module reads it."""
    world_folder = Path(world_folder)
    db = world_folder.parent.parent

    def resolve(name, base_dir):
        m = PLACED.match(str(name))
        if m:
            entry = world_folder / MEMBERS / m.group(2) if m.group(1) == MEMBERS else db / m.group(2)
            scene = source_folder(entry) / "scene.json"
            if scene.is_file():
                return scene
        return world_mod.default_resolver(name, base_dir)
    return resolve


def privatise(folder):
    """Move a proprietary entry's scene files (and a world's members') out of the repository into the private folder
    (a local git repository, never pushed). The record, stills and licence stay. Returns the files moved."""
    folder = Path(folder)
    moved = []
    targets = [folder] + sorted(d for d in (folder / MEMBERS).iterdir() if d.is_dir()) if (folder / MEMBERS).is_dir() \
        else [folder]
    root = private_root()
    for d in targets:
        q = private_folder(d)
        for n in PRIVATE_FILES:
            if (d / n).is_file():
                q.mkdir(parents=True, exist_ok=True)
                shutil.move(str(d / n), str(q / n))
                moved.append("%s/%s" % (q.relative_to(root).as_posix(), n))
    if moved and not (root / ".git").is_dir():
        subprocess.run(["git", "init", "-q"], cwd=root, check=False, capture_output=True)
    return moved


PAGES_FORMAT = "construct-world-pages"


def pages(folder):
    """A world published as several pages (pages.json beside its world.json, in its source folder): [] when it has
    one page. Each page {id, title, summary, detail (full or overview), whole, placements (ids, in the order the page
    draws them; all of the world's when absent), views (view objects, or ids of the world's own views)}. The first
    is the world's own page (a city's overview, say), the others its district pages."""
    f = source_folder(folder) / "pages.json"
    if not f.is_file():
        return []
    doc = json.loads(f.read_text(encoding="utf-8"))
    return list(doc.get("pages") or []) if isinstance(doc, dict) else []


def page_world(folder, page):
    """One page of a world published as several, as a world document its build reads: the page's placements, each
    construct named by its full path (resolver()), a placement standing on one not on this page keeping its place
    without its host, and the page's views and detail."""
    folder = Path(folder)
    doc = json.loads((source_folder(folder) / "world.json").read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in doc.get("placements") or []}
    ids = page.get("placements") or list(by_id)
    resolve, base = resolver(folder), source_folder(folder)
    out = []
    for i in ids:
        q = json.loads(json.dumps(by_id[i]))
        q["construct"] = str(Path(resolve(q["construct"], str(base))).resolve())
        out.append(q)
    keep = set(ids)
    for q in out:
        if q.get("on") and q["on"].split("/")[0] not in keep:
            q.pop("on")
        g = q.get("ground")
        if isinstance(g, dict) and g.get("on") and str(g["on"]).split("/")[0] not in keep:
            q.pop("ground")
    pres = dict(doc.get("presentation") or {})
    views = {v.get("id"): v for v in pres.get("views") or [] if isinstance(v, dict)}
    if page.get("views") is not None:
        pres["views"] = [views[v] if isinstance(v, str) else v for v in page["views"] if not isinstance(v, str) or v in views]
    pres["world_detail"] = page.get("detail") or pres.get("world_detail") or "full"
    page_doc = {k: v for k, v in doc.items() if k not in ("placements", "presentation", "animation")}
    page_doc.update({"id": "%s-%s" % (doc.get("id") or folder.name, page["id"]), "title": page.get("title") or doc.get("title"),
                     "placements": out, "presentation": pres})
    if page.get("summary"):
        page_doc["summary"] = page["summary"]
    return page_doc


def _pages_problems(folder, entry, doc):
    """pages.json against world.json and the entry's pages rows."""
    p = []
    try:
        listed = pages(folder)
    except (ValueError, UnicodeDecodeError) as exc:
        return ["pages.json is not JSON: %s" % exc]
    rows = [r for r in entry.get("pages") or [] if isinstance(r, dict)]
    if not listed:
        return ["pages: the entry lists pages, and its folder has no pages.json"] if rows else []
    raw = json.loads((source_folder(folder) / "pages.json").read_text(encoding="utf-8"))
    if raw.get("format") != PAGES_FORMAT:
        p.append("pages.json: format is %r, not %r" % (raw.get("format"), PAGES_FORMAT))
    ids = [pg.get("id") for pg in listed]
    for dup in sorted({i for i in ids if ids.count(i) > 1}, key=str):
        p.append("pages.json: page %s is listed twice" % dup)
    placed = [pl.get("id") for pl in doc.get("placements") or []]
    on_a_page = set()
    for pg in listed:
        if not isinstance(pg.get("id"), str) or not ID.match(pg["id"]):
            p.append("pages.json: a page's id %r: lowercase letters, digits and hyphens" % pg.get("id"))
            continue
        if pg.get("detail") not in (None, "full", "overview"):
            p.append("pages.json: page %s: detail is full or overview" % pg["id"])
        ids_here = pg.get("placements") or placed
        for i in sorted(set(ids_here) - set(placed), key=str):
            p.append("pages.json: page %s draws %s, which world.json does not place" % (pg["id"], i))
        if len(set(ids_here)) != len(ids_here):
            p.append("pages.json: page %s draws a placement twice" % pg["id"])
        on_a_page |= set(ids_here)
    for i in [x for x in placed if x not in on_a_page]:
        p.append("pages.json: placement %s is on no page" % i)
    if [r.get("id") for r in rows] != ids:
        p.append("pages: the entry lists %s, pages.json %s (the same pages, in the same order)" % (
            ", ".join(str(r.get("id")) for r in rows) or "none", ", ".join(map(str, ids))))
    else:
        for r, pg in zip(rows, listed):
            n = len(pg.get("placements") or placed)
            if r.get("placements") != n:
                p.append("pages: %s says %s placements, pages.json has %d" % (r["id"], r.get("placements"), n))
            if r.get("still") and not (Path(folder) / r["still"]).is_file():
                p.append("pages: %s's still %s is not in the folder" % (r["id"], r["still"]))
    return p


def _is_world(path):
    return studio._is_world_file(str(path))


def _scene_in(src):
    src = Path(src)
    if src.is_dir():
        for name in ("scene.json", "scene.params.json", "world.json"):
            if (src / name).is_file():
                return src / name
        raise DatabaseError("%s holds no scene.json or world.json" % src)
    if not src.is_file():
        raise DatabaseError("%s is not there" % src)
    return src


def _stills_beside(folder):
    found = [folder / n for n in STILL_NAMES if (folder / n).is_file()]
    if not found:   # a project: the newest review's hero
        heroes = sorted(folder.glob("review/**/hero.png"), key=lambda p: p.stat().st_mtime, reverse=True)
        found = heroes[:1]
    return found[:2]


def snap(scene_path, out_jpg, width=1200, height=750, quality=82):
    """A still of a construct or a world: built, assembled and opened, from its hero view, as a JPEG. Needs a
    Chromium-family browser (render.find_browser)."""
    from construct_hologram import render
    with tempfile.TemporaryDirectory() as d:
        studio.build(str(scene_path), d)
        html = Path(d, "construct.html")
        b = render.open_browser(render._url(html, ui=0, capture=1, t="0"), width, height, 1.0)
        try:
            tl = json.loads(b.evaluate("JSON.stringify(HOLO.timeline())"))
            end = max(tl["assembly"]["end"], tl.get("settled", 0.0))
            b.open(render._url(html, t="%.3f" % (end + 2.0), view="hero", camera="still", ui=0, capture=1))
            b.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(1))))")
            import base64
            data = b.call("Page.captureScreenshot", format="jpeg", quality=quality, captureBeyondViewport=False)["data"]
            Path(out_jpg).write_bytes(base64.b64decode(data))
        finally:
            b.close()
    return Path(out_jpg)


def _copy_stills(stills, folder, dest, scene_path, render_still, todo):
    names = []
    for s in [Path(p) for p in stills] if stills else _stills_beside(folder):
        if s.stat().st_size > LIMITS["still"]:
            todo.append("%s: %.1f MB, over the still limit; not copied" % (s.name, s.stat().st_size / MB))
            continue
        name = s.name if s.suffix.lower() in (".jpg", ".jpeg", ".png") else s.stem + ".jpg"
        if name in names or name in FILES:
            name = "still-%d%s" % (len(names) + 1, s.suffix.lower())
        shutil.copyfile(s, dest / name)
        names.append(name)
    if not names and render_still:
        try:
            snap(scene_path, dest / "hero.jpg")
            names.append("hero.jpg")
        except Exception as exc:   # noqa: BLE001 (no browser, or the page would not draw: say so, carry on)
            todo.append("no still: rendering one failed (%s)" % str(exc).splitlines()[0][:120])
    if not names:
        todo.append("add a still (hero.jpg, from `construct review`) and list it in stills")
    return names


def _photos(folder, refs_dir, dest):
    """The reference photographs beside a construct (dossier/photos/ or --refs, each listed in its credits.json): an
    openly licensed one is copied into refs/, any other is kept as a cited URL. Returns (rows, notes)."""
    rows, notes = [], []
    folder = Path(refs_dir) if refs_dir else folder / "dossier" / "photos"
    credits = folder / "credits.json"
    if not credits.is_file():
        if refs_dir:
            raise DatabaseError("%s has no credits.json: each photograph needs its author and licence" % folder)
        return rows, notes
    listed = set()
    for c in json.loads(credits.read_text(encoding="utf-8")):
        name = Path(c.get("file") or "").name
        listed.add(name)
        row = {"author": (c.get("author") or "").strip() or "unknown", "licence": (c.get("licence") or "").strip()}
        for key, src_key in (("url", "page"), ("url", "url"), ("date", "date"), ("note", "viewpoint"),
                             ("note", "note"), ("modified", "modified")):
            if c.get(src_key) and key not in row:
                row[key] = str(c[src_key])[:300 if key != "url" else 1000]
        status, why = licence_status(row["licence"])
        if not row["licence"]:
            row["licence"] = "unknown"
        on_disk = bool(name) and (folder / name).is_file()
        if on_disk and status == "open" and (folder / name).stat().st_size <= LIMITS["ref"]:
            (dest / REFS).mkdir(exist_ok=True)
            shutil.copyfile(folder / name, dest / REFS / name)
            row = {"file": "%s/%s" % (REFS, name), **row}
        elif on_disk and status == "open":
            row["withheld"] = "over %d MB (resize it to include it)" % (LIMITS["ref"] // MB)
            notes.append("%s: over %d MB; kept as a cited source only" % (name, LIMITS["ref"] // MB))
        elif status != "open":
            row["withheld"] = why[:200]
            notes.append("%s: %s; kept as a cited source only, the file not published" % (name or row.get("url"), why))
        if "file" in row or row.get("url") or row.get("withheld"):
            rows.append(row)
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() in IMAGE_SUFFIXES and p.name not in listed:
            notes.append("%s: not in credits.json, so not copied (no licence)" % p.name)
    return rows, notes


def _record(doc, a, title, entry_id, author, licence, training, model, tier, rounds, period, place, featured,
            gallery, construct_version, notes, added, fmt):
    critic = a.get("critic") or {}
    n_rounds = rounds if rounds is not None else (len(a["rounds"]) if isinstance(a.get("rounds"), list) and a["rounds"]
                                                  else a.get("review_rounds"))
    entry = {"format": fmt, "version": 1, "id": entry_id, "title": (title or doc.get("title") or entry_id)[:160],
             "author": author or "", "licence": licence,
             "training": (licence == LICENCE) if training is None else bool(training) and licence != PROPRIETARY}
    subject = doc.get("subject") or {}
    if fmt == "construct-database-entry":
        if subject.get("category"):
            entry["category"] = str(subject["category"])[:60]
        if subject.get("accuracy"):
            entry["accuracy"] = str(subject["accuracy"])[:60]
    made = {"model": model, "tier": tier or a.get("tier"), "rounds": n_rounds if isinstance(n_rounds, int) else None}
    if construct_version:
        made["construct"] = construct_version
    entry["made_with"] = made
    entry["verdict"] = critic.get("verdict")
    entry["scores"] = critic.get("scores") or None
    entry["period"] = period if period is not None else period_of(doc)
    entry["place"] = place
    entry["sources"] = [{k: v for k, v in (("id", s.get("id")), ("title", (s.get("title") or s.get("id") or "")[:600]),
                                           ("url", s.get("ref") or s.get("url")), ("kind", s.get("kind"))) if v}
                        for s in doc.get("sources") or [] if isinstance(s, dict) and (s.get("title") or s.get("id"))][:400]
    entry["photos"] = []
    entry["stills"] = []
    entry["featured"] = bool(featured)
    if gallery:
        entry["gallery"] = gallery
    entry["added"] = added or datetime.date.today().isoformat()
    if notes:
        entry["notes"] = notes[:2000]
    return entry


def add(src, db=None, entry_id=None, author=None, licence=LICENCE, training=None, model=None, tier=None,
        rounds=None, period=None, place=None, featured=False, gallery=None, stills=None, refs=None, title=None,
        construct_version=None, notes=None, added=None, force=False, world=None, render_still=False,
        scene_doc=None, group=None):
    """Copy a frozen construct into the database as <db>/<id>/ with a draft entry.json (a world: add_world). Returns
    (folder, entry, what is left to fill in or look at). `scene_doc` replaces the scene's text (an edited copy)."""
    db = Path(db or DB)
    scene_path = _scene_in(src)
    if _is_world(scene_path):
        if world:
            raise DatabaseError("%s is a world: a world's member is a construct" % scene_path)
        return add_world(scene_path, db, entry_id, author, licence, training, model, tier, rounds, period, place,
                         featured, gallery, stills, refs, title, notes, added, force, render_still)
    if group is None and not world:
        raise DatabaseError("a single construct requires --group")
    if group is not None and group not in GROUPS:
        raise DatabaseError("unknown group %r; choose one of %s" % (group, ", ".join(GROUPS)))
    scene = scene_doc if scene_doc is not None else json.loads(scene_path.read_text(encoding="utf-8"))
    folder = scene_path.parent
    entry_id = entry_id or slug(folder.name if Path(src).is_dir() else (scene.get("id") or scene.get("title")))
    if not ID.match(entry_id) or (entry_id == WORLDS and not world):
        raise DatabaseError("id %r: lowercase letters, digits and hyphens, 3 to 80 characters (not %r)" % (entry_id, WORLDS))
    dest = db / entry_id
    if dest.exists():
        if not force:
            raise DatabaseError("%s is already there (--force replaces it)" % dest)
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    todo = []
    try:
        if scene_doc is not None:
            (dest / "scene.json").write_text(json.dumps(scene_doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            shutil.copyfile(scene_path, dest / "scene.json")
        finish = export.map_beside(scene_path)
        if finish:
            shutil.copyfile(finish, dest / "scene.materials.json")
        defects = (folder / "defects.md").read_text(encoding="utf-8") if (folder / "defects.md").is_file() else ""
        if defects.strip():
            (dest / "defects.md").write_text(defects, encoding="utf-8")
        if licence not in (LICENCE, PROPRIETARY) and not world:
            if (folder / "LICENSE").is_file():
                shutil.copyfile(folder / "LICENSE", dest / "LICENSE")
            else:
                todo.append("add a LICENSE file: the entry is under %s, not %s" % (licence, LICENCE))
        names = _copy_stills(stills, folder, dest, dest / "scene.json", render_still, todo)
        photos, photo_notes = _photos(folder, refs, dest)
        todo += photo_notes
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    entry = _record(scene, scene.get("authoring") or {}, title, entry_id, author, licence, training, model, tier,
                    rounds, period, place, featured, gallery, construct_version, notes, added,
                    "construct-database-entry")
    if group is not None:
        entry["group"] = group
    if world:
        entry = {**{k: entry[k] for k in list(entry)[:5]}, "world": world, **{k: entry[k] for k in list(entry)[5:]}}
    entry["photos"], entry["stills"] = photos, names
    write_entry(dest, entry)
    if not author:
        todo.insert(0, "fill in author: who made it, as they want to be credited")
    if model is None:
        todo.append("made_with.model is null: name the model(s) that wrote the scene, if any did")
    if entry["place"] is None and not world and (scene.get("subject") or {}).get("category") in (
            "architecture", "landmark", "building", "place"):
        todo.append("place is null: a building can carry where it stands (latitude, longitude, height, heading)")
    if licence == PROPRIETARY and not world:
        privatise(dest)
    return dest, entry, todo


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def single_index(db):
    """{sha256 of scene.json: id} for every single entry: a world places one of these by name, never a copy."""
    return {_sha(source_folder(f) / "scene.json"): f.name for f in entries(db)
            if (source_folder(f) / "scene.json").is_file()}


def add_world(src, db=None, world_id=None, author=None, licence=LICENCE, training=None, model=None, tier=None,
              rounds=None, period=None, place=None, featured=False, gallery=None, stills=None, refs=None, title=None,
              notes=None, added=None, force=False, render_still=False, members=None, member_models=None,
              member_titles=None, member_notes=None, resolver=None):
    """A world made as a world into <db>/worlds/<id>/: world.json with its placements pointing at
    members/<m>/scene.json (each construct built for it, added as an entry) or ../../<id>/scene.json (a single entry
    already in the database, the same bytes: named, never copied), its finish map, stills, photographs and entry.json
    listing every member. A world that only places constructs already in the database is refused: it is an
    arrangement, not a world of its own. `members` renames members ({default id: id}). Returns (folder, entry, todo)."""
    db = Path(db or DB)
    src = _scene_in(src)
    if not _is_world(src):
        raise DatabaseError("%s is not a world" % src)
    doc = json.loads(src.read_text(encoding="utf-8"))
    folder = src.parent
    world_id = world_id or slug(folder.name if src.name == "world.json" else doc.get("id") or doc.get("title"))
    if not ID.match(world_id):
        raise DatabaseError("id %r: lowercase letters, digits and hyphens, 3 to 80 characters" % world_id)
    singles = single_index(db)
    resolve = resolver or world_mod.default_resolver
    paths = []
    for p in doc.get("placements") or []:
        if p.get("kind") == "world":
            raise DatabaseError("placement %s is a world: a world in a world is not an entry" % p.get("id"))
        paths.append(Path(resolve(p["construct"], str(folder))).resolve())
    if paths and all(_sha(x) in singles for x in paths):
        raise DatabaseError("%s only places constructs already in the database: an arrangement of them, not a world "
                            "made as a world" % src)
    dest = db / WORLDS / world_id
    if dest.exists():
        if not force:
            raise DatabaseError("%s is already there (--force replaces it)" % dest)
        shutil.rmtree(dest)
    (dest / MEMBERS).mkdir(parents=True)
    member_models, member_titles, member_notes = member_models or {}, member_titles or {}, member_notes or {}
    todo, rows, by_path = [], {}, {}
    try:
        for p, path in zip(doc.get("placements") or [], paths):
            if path not in by_path:
                sha = _sha(path)
                if sha in singles:
                    mid, ref = singles[sha], "../../%s" % singles[sha]
                else:
                    name = p["construct"]
                    mid = slug(Path(name).parent.name if name.endswith(".json") else name)
                    mid = (members or {}).get(mid, mid)
                    while any(r["id"] == mid for r in rows.values()):
                        mid += "-2"
                    _, mentry, mtodo = add(path.parent if path.name == "scene.json" else path, dest / MEMBERS, mid,
                                           author, licence, training, member_models.get(mid, model), None, None, None,
                                           None, False, None, None, None, member_titles.get(mid), None, None, added,
                                           False, world_id, render_still)
                    todo += ["%s: %s" % (mid, t) for t in mtodo if not t.startswith(("fill in author", "made_with.model"))]
                    ref = "%s/%s" % (MEMBERS, mid)
                mdoc = json.loads(path.read_text(encoding="utf-8"))
                by_path[path] = mid
                rows[mid] = {"id": mid, "title": (member_titles.get(mid) or mdoc.get("title") or mid)[:200],
                             "entry": ref, "placements": 0}
                if member_notes.get(mid):
                    rows[mid]["note"] = member_notes[mid][:400]
            mid = by_path[path]
            rows[mid]["placements"] += 1
            p["construct"] = "%s/scene.json" % rows[mid]["entry"]
        (dest / "world.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        if (folder / "world.materials.json").is_file():
            shutil.copyfile(folder / "world.materials.json", dest / "world.materials.json")
        if (folder / "defects.md").is_file():
            shutil.copyfile(folder / "defects.md", dest / "defects.md")
        if licence not in (LICENCE, PROPRIETARY):
            if (folder / "LICENSE").is_file():
                shutil.copyfile(folder / "LICENSE", dest / "LICENSE")
            else:
                todo.append("add a LICENSE file: the world is under %s, not %s" % (licence, LICENCE))
        names = _copy_stills(stills, folder, dest, dest / "world.json", render_still, todo)
        photos, photo_notes = _photos(folder, refs, dest)
        todo += photo_notes
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    if place is None and isinstance(doc.get("origin"), dict) and "lat" in doc["origin"] and "lon" in doc["origin"]:
        o = doc["origin"]
        place = {"latitude": o["lat"], "longitude": o["lon"], "source": "the world's own origin"}
        if isinstance(o.get("alt_m"), (int, float)):
            place = {"latitude": o["lat"], "longitude": o["lon"], "height": o["alt_m"], "source": "the world's own origin"}
    entry = _record(doc, doc.get("authoring") or {}, title, world_id, author, licence, training, model, tier, rounds,
                    period, place, featured, gallery, None, notes, added, "construct-database-world")
    entry["photos"], entry["stills"] = photos, names
    entry["members"] = list(rows.values())
    write_entry(dest, entry)
    if not author:
        todo.insert(0, "fill in author: who made it, as they want to be credited")
    if licence == PROPRIETARY:
        privatise(dest)
    return dest, entry, todo


def write_entry(folder, entry):
    Path(folder, "entry.json").write_text(json.dumps(entry, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


# --- check --------------------------------------------------------------------------------------------------------------

def _is_image(path):
    head = Path(path).read_bytes()[:12]
    return head.startswith(b"\xff\xd8\xff") or head.startswith(b"\x89PNG\r\n\x1a\n") or (
        head[:4] == b"RIFF" and head[8:12] == b"WEBP") or Path(path).suffix.lower() == ".svg"


def _read_entry(folder):
    ef = Path(folder) / "entry.json"
    if not ef.is_file():
        return None, ["entry.json is missing"]
    try:
        return json.loads(ef.read_text(encoding="utf-8")), []
    except (ValueError, UnicodeDecodeError) as exc:
        return None, ["entry.json is not JSON: %s" % exc]


def is_open(entry):
    """Whether an entry's own files are offered for reuse (CC BY, or its own open LICENSE): a proprietary entry never
    is, whatever else it says. The site offers downloads only for these, and the training set only those under CC BY
    4.0 with training: true."""
    return (entry.get("licence") or "").strip() != PROPRIETARY


def for_training(entry):
    return is_open(entry) and (entry.get("licence") or "").strip() == LICENCE and entry.get("training") is True


def _proprietary_licence(folder):
    """database/LICENSE-PROPRIETARY above an entry's folder (a world's member sits two levels deeper), or None."""
    for d in [Path(folder).resolve()] + list(Path(folder).resolve().parents)[:5]:
        if (d / PROPRIETARY_LICENSE).is_file():
            return d / PROPRIETARY_LICENSE
    return None


def _licence(entry, folder, inherited=None):
    p = []
    lic = (entry.get("licence") or "").strip()
    if lic == PROPRIETARY:
        if not _proprietary_licence(folder):
            p.append("licence proprietary: database/%s is missing" % PROPRIETARY_LICENSE)
        if entry.get("training") is not False:
            p.append("licence proprietary: a proprietary entry is marked training: false")
        if inherited and inherited[0] != PROPRIETARY:
            p.append("licence proprietary: a member of a %s world takes the world's licence" % inherited[0])
        return p
    if inherited and inherited[0] == PROPRIETARY:
        p.append("licence %s: a member of a proprietary world is proprietary too" % (lic or "missing"))
    if lic and lic != LICENCE:
        if not (Path(folder) / "LICENSE").is_file() and not (inherited and inherited[0] == lic):
            p.append("licence %s: an entry not under %s carries its own LICENSE file" % (lic, LICENCE))
        if entry.get("training") is not False:
            p.append("licence %s: an entry not under %s is marked training: false" % (lic, LICENCE))
    return p


def _files(folder, entry, own, main, skip_dirs=()):
    """Only the files an entry holds, within their sizes; its stills and photographs. Returns (problems, bytes)."""
    folder = Path(folder)
    p = []
    stills = [s for s in entry.get("stills") or [] if isinstance(s, str)]
    total = 0
    for f in sorted(folder.rglob("*")):
        rel = f.relative_to(folder).as_posix()
        if f.is_dir() or f.name in SYSTEM_FILES or rel.split("/")[0] in skip_dirs:
            continue
        size = f.stat().st_size
        total += size
        if rel in stills:
            kind = "still"
        elif rel.startswith(REFS + "/"):
            kind = "ref"
            if "/" in rel[len(REFS) + 1:]:
                p.append("%s: refs/ holds files only, no folders" % rel)
        elif rel in own:
            kind = main if rel == main else "other"
        else:
            p.append("%s: not a file an entry holds (%s, its stills and refs/)" % (rel, ", ".join(sorted(own))))
            continue
        if size > LIMITS[kind]:
            p.append("%s: %.1f MB, over the %.1f MB a%s %s may be" % (rel, size / MB, LIMITS[kind] / MB,
                                                                     "n" if kind[0] in "aeio" else "", kind))
        if kind in ("still", "ref") and not _is_image(f):
            p.append("%s: not a JPEG, PNG, WebP or SVG picture" % rel)
    for s in stills:
        if not (folder / s).is_file():
            p.append("stills: %s is not in the folder" % s)
    photos = [r for r in entry.get("photos") or [] if isinstance(r, dict)]
    listed = {r["file"] for r in photos if r.get("file")}
    for r in photos:
        if r.get("file"):
            if not (folder / r["file"]).is_file():
                p.append("photos: %s is not in the folder" % r["file"])
            status, why = licence_status(r.get("licence"))
            if status != "open":
                p.append("the licence filter: %s would be published, but %s. Take the file out of refs/ and keep its "
                         "row as a cited source (url and credit) with \"withheld\" saying why; public domain, CC0, "
                         "CC BY and CC BY-SA can be published" % (r["file"], why))
            elif r.get("withheld"):
                p.append("photos: %s is published but its row says it is withheld" % r["file"])
            elif needs_attribution(r.get("licence")):
                author = (r.get("author") or "").strip()
                if not author or author.lower() == "unknown":
                    p.append("attribution: %s is under %s, which asks for credit: name its author" % (r["file"], r.get("licence")))
                elif not r.get("url") and author != (entry.get("author") or "").strip():
                    p.append("attribution: %s is under %s, which asks for credit: give its source url" % (
                        r["file"], r.get("licence")))
        elif not r.get("url") and not r.get("withheld"):
            p.append("photos: a row with no file names its source (url) or why it is withheld")
    refs = sorted(x.relative_to(folder).as_posix() for x in (folder / REFS).glob("*")
                  if x.is_file() and x.name not in SYSTEM_FILES) if (folder / REFS).is_dir() else []
    for r in refs:
        if r not in listed:
            p.append("%s: a photograph with no row in photos (its author and licence)" % r)
    if len(refs) > LIMITS["refs"]:
        p.append("refs/ holds %d photographs, more than %d" % (len(refs), LIMITS["refs"]))
    return p, total


LOCAL_PATH = re.compile(r"(?<![\w.:/-])(/Users/|/home/|[A-Za-z]:\\\\Users\\\\|[A-Za-z]:\\Users\\)[^\s\"'<>]+")
TEXT_SUFFIXES = (".json", ".md", ".txt", "")


def _embedded(scene_path):
    """A scene that embeds an image (an asset whose path is a data: URI) publishes it: only one Construct generated
    (rights synthetic) may be embedded. An asset named by a path is never published: its file stays out."""
    try:
        doc = json.loads(Path(scene_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return []
    return ["the licence filter: scene.json embeds asset %s (rights %s, %s): only a generated picture (rights "
            "synthetic) may be published inside a scene" % (a.get("id"), a.get("rights"), a.get("provenance"))
            for a in doc.get("assets") or [] if isinstance(a, dict) and str(a.get("path") or "").startswith("data:")
            and a.get("rights") != "synthetic"]


def _local_paths(folder, skip_dirs=()):
    """No file names a path on someone's computer (a home folder): it would publish a private path."""
    p = []
    for f in sorted(Path(folder).rglob("*")):
        rel = f.relative_to(folder).as_posix()
        if f.is_dir() or rel.split("/")[0] in skip_dirs or f.suffix.lower() not in TEXT_SUFFIXES \
                or f.name in SYSTEM_FILES:
            continue
        m = LOCAL_PATH.search(f.read_text(encoding="utf-8", errors="replace"))
        if m:
            p.append("%s: names a path on a computer (%s...): take it out" % (rel, m.group(0)[:24]))
    return p


def quick(folder, schema=None, world=None, inherited=None):
    """The checks that need no audit: the entry against the schema, its id, licence, files, sizes and photographs.
    `world`: the world a member belongs to; `inherited`: (licence, where) a member may take its LICENSE from.
    Returns (problems, entry or None)."""
    folder = Path(folder)
    entry, p = _read_entry(folder)
    if entry is None:
        return p, None
    p += ["entry.json %s" % e for e in schema_errors(entry, schema or load_schema())]
    if not isinstance(entry, dict):
        return p, None
    if entry.get("id") != folder.name:
        p.append("the id %r is not its folder's name %r" % (entry.get("id"), folder.name))
    if world and entry.get("world") != world:
        p.append("world: a member of %s says %r" % (world, entry.get("world")))
    if not world and entry.get("world"):
        p.append("world: %r, but it is a single entry (a member lives in database/worlds/<world>/members/)" % entry["world"])
    p += _licence(entry, folder, inherited)
    if entry.get("featured") and entry.get("gallery") and not (ROOT / entry["gallery"]).is_dir():
        p.append("gallery %s is not a folder in examples/" % entry["gallery"])
    prop = (entry.get("licence") or "").strip() == PROPRIETARY or bool(inherited and inherited[0] == PROPRIETARY)
    src = source_folder(folder)
    if prop:
        p += ["%s: a proprietary entry's scene files are in the private folder (CONSTRUCT_PRIVATE_DB), not in the "
              "repository" % n for n in PRIVATE_FILES if (folder / n).is_file()]
    elif not (folder / "scene.json").is_file():
        p.append("scene.json is missing")
    fp, total = _files(folder, entry, FILES, "scene.json")
    p += fp
    if total > LIMITS["entry"]:
        p.append("the entry is %.1f MB, over the %d MB an entry may be" % (total / MB, LIMITS["entry"] // MB))
    p += _embedded(src / "scene.json")
    if (src / "scene.materials.json").is_file():
        try:
            m = json.loads((src / "scene.materials.json").read_text(encoding="utf-8"))
            if not isinstance(m, dict) or not isinstance(m.get("materials"), list):
                p.append("scene.materials.json: a finish map is an object with a materials list")
        except (ValueError, UnicodeDecodeError):
            p.append("scene.materials.json is not JSON")
    p += _local_paths(folder)
    if src != folder:
        p += _local_paths(src)
    return p, entry


def quick_world(folder, schemas=None, singles=None):
    """A world's quick checks: its entry, files and sizes, every member's quick checks, the member list against its
    folders and its placements, and no member a copy of a single entry. Returns (problems, entry or None)."""
    folder = Path(folder)
    wschema, eschema = schemas or (load_schema(world=True), load_schema())
    entry, p = _read_entry(folder)
    if entry is None:
        return p, None
    p += ["entry.json %s" % e for e in schema_errors(entry, wschema)]
    if not isinstance(entry, dict):
        return p, None
    if entry.get("id") != folder.name:
        p.append("the id %r is not its folder's name %r" % (entry.get("id"), folder.name))
    p += _licence(entry, folder)
    if entry.get("featured") and entry.get("gallery") and not (ROOT / entry["gallery"]).is_dir():
        p.append("gallery %s is not a folder in examples/" % entry["gallery"])
    prop = (entry.get("licence") or "").strip() == PROPRIETARY
    wsrc = source_folder(folder)
    if prop:
        p += ["%s: a proprietary world's files are in the private folder (CONSTRUCT_PRIVATE_DB), not in the "
              "repository" % n for n in PRIVATE_FILES if (folder / n).is_file()]
    elif not (folder / "world.json").is_file():
        return p + ["world.json is missing"], entry
    page_stills = [r["still"] for r in entry.get("pages") or [] if isinstance(r, dict) and isinstance(r.get("still"), str)]
    fp, total = _files(folder, dict(entry, stills=list(entry.get("stills") or []) + page_stills), WORLD_FILES,
                       "world.json", skip_dirs=(MEMBERS,))
    p += fp + _local_paths(folder, skip_dirs=(MEMBERS,))
    if wsrc != folder:
        p += _local_paths(wsrc, skip_dirs=(MEMBERS,))
    rows = [r for r in entry.get("members") or [] if isinstance(r, dict)]
    by_entry = {r.get("entry"): r for r in rows if r.get("entry")}
    ids = [r.get("id") for r in rows]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        p.append("members: %s is listed twice" % dup)
    member_dirs = sorted(d for d in (folder / MEMBERS).iterdir() if d.is_dir()) if (folder / MEMBERS).is_dir() else []
    singles = singles if singles is not None else single_index(folder.parent.parent)
    lic = (entry.get("licence") or "").strip()
    for d in member_dirs:
        rel = "%s/%s" % (MEMBERS, d.name)
        if rel not in by_entry:
            p.append("%s: a member folder the entry does not list" % rel)
        mp, me = quick(d, eschema, world=entry.get("id"), inherited=(lic, folder))
        p += ["%s: %s" % (rel, x) for x in mp]
        total += sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
    for r in rows:
        e = r.get("entry") or ""
        if e.startswith("../../"):
            ee, _ = _read_entry(folder / e)
            if not (source_folder(folder / e) / "scene.json").is_file() and not (
                    isinstance(ee, dict) and not is_open(ee)):
                p.append("members: %s places %s, which is not a single entry" % (r.get("id"), e[6:]))
        elif not (folder / e).is_dir():
            p.append("members: %s is not in the folder" % e)
    if rows and all((r.get("entry") or "").startswith("../../") for r in rows):
        p.append("members: every one is a single entry: an arrangement of constructs already here, not a world made "
                 "as a world")
    try:
        if not (wsrc / "world.json").is_file():   # a proprietary world without its private folder: nothing to read
            return p, entry
        doc = json.loads((wsrc / "world.json").read_text(encoding="utf-8"))
        counts = {}
        for pl in doc.get("placements") or []:
            c = str(pl.get("construct") or "")
            m = re.match(r"^((?:members/|\.\./\.\./)[a-z0-9-]+)/scene\.json$", c)
            if not m or m.group(1) not in by_entry:
                p.append("world.json: placement %s names %r: a world in the database places members/<id>/scene.json "
                         "or ../../<id>/scene.json, as its entry lists them" % (pl.get("id"), c))
                continue
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
        for e, r in by_entry.items():
            if r.get("placements") is not None and counts.get(e, 0) != r["placements"]:
                p.append("members: %s says %d placements, world.json has %d" % (r.get("id"), r["placements"], counts.get(e, 0)))
        p += _pages_problems(folder, entry, doc)
    except (ValueError, UnicodeDecodeError) as exc:
        p.append("world.json is not JSON: %s" % exc)
    if total > LIMITS["world"]:
        p.append("the world is %.1f MB, over the %d MB a world may be" % (total / MB, LIMITS["world"] // MB))
    return p, entry


def audited(folder):
    """`construct check` with no errors, and the solid-view gate: every solid-view warning fixed or given a reason
    in defects.md. Returns problems."""
    src = source_folder(folder)
    scene_path = src / "scene.json"
    if not scene_path.is_file():
        return []
    text = scene_path.read_text(encoding="utf-8")
    if _is_world(scene_path):
        return ["scene.json is a world: a world is database/worlds/<id>/world.json"]
    report = diagnose.diagnose_text(text)
    where = Path(folder).relative_to(DB).as_posix() if Path(folder).is_relative_to(DB) else Path(folder).name
    if src != Path(folder):
        where = "(private) " + where
    if not report["ok"]:
        errs = [d for d in report.get("diagnostics") or [] if d.get("severity") == "error"]
        shown = "; ".join("%s %s" % (d.get("code"), d.get("message", ""))[:160] for d in errs[:5])
        return ["construct check: %d error%s (%s); run `construct check database/%s/scene.json`" % (
            len(errs) or report.get("errors", 0), "" if len(errs) == 1 else "s", shown or "it does not compile", where)]
    # read as a world reads its members: a scene up to the database's 2 MB, past the single-file reader's 1 MiB
    rows = audit.open_solid_view(world_mod.load(scene_path), audit.read_reasons(src / "defects.md"))
    if rows:
        return ["the solid-view gate: " + audit.gate_text(rows, "database/%s/defects.md" % where)]
    return []


def audited_world(folder, entry=None):
    """A world passes when it compiles with no errors (`construct check` of world.json) and every member passes."""
    folder = Path(folder)
    p = []
    wsrc = source_folder(folder)
    if (wsrc / "world.json").is_file():
        rep = world_mod.check(str(wsrc / "world.json"), resolver=resolver(folder))
        errs = [d for d in rep.get("diagnostics") or [] if d.get("severity") == "error"]
        if not rep.get("ok"):
            p.append("construct check of world.json: %d error%s (%s)" % (len(errs), "" if len(errs) == 1 else "s",
                     "; ".join(("%s %s" % (d.get("code"), d.get("message")))[:160] for d in errs[:4])))
    for d in sorted((folder / MEMBERS).iterdir()) if (folder / MEMBERS).is_dir() else []:
        if d.is_dir():
            p += ["%s/%s: %s" % (MEMBERS, d.name, x) for x in audited(d)]
    return p


def entries(db=None):
    """The single entries: database/<id>/ (worlds aside)."""
    db = Path(db or DB)
    return sorted(p for p in db.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name != WORLDS) \
        if db.is_dir() else []


def worlds(db=None):
    w = Path(db or DB) / WORLDS
    return sorted(p for p in w.iterdir() if p.is_dir() and not p.name.startswith(".")) if w.is_dir() else []


def changed(base, db=None, cwd=None):
    """The entries a branch adds or changes since `base` (a git ref): their ids (a world's as worlds/<id>), those still
    there."""
    db = Path(db or DB)
    rel = db.resolve().relative_to(Path(cwd or ROOT).resolve()).as_posix()
    out = subprocess.run(["git", "diff", "--name-only", "%s...HEAD" % base, "--", rel], cwd=cwd or ROOT,
                         capture_output=True, text=True, check=True).stdout
    ids = []
    for line in out.splitlines():
        parts = line[len(rel) + 1:].split("/")
        if parts[0] == WORLDS and len(parts) > 2:
            key = "%s/%s" % (WORLDS, parts[1])
        elif parts[0] != WORLDS and len(parts) > 1:
            key = parts[0]
        else:
            continue
        if key not in ids and (db / key).is_dir():
            ids.append(key)
    return ids


def check(ids=None, db=None, gate=True, out=None):
    """Every entry's quick checks; the named ones (default: all; a world as worlds/<id>) also the audit and the gate.
    Returns {id: [problems]} for the entries with any."""
    db = Path(db or DB)
    out = out or sys.stdout
    schema, wschema = load_schema(), load_schema(world=True)
    folders = entries(db)
    wfolders = worlds(db)
    names = [f.name for f in folders] + ["%s/%s" % (WORLDS, f.name) for f in wfolders]
    full = names if ids is None else list(ids)
    found = {}
    for i in full:
        if i not in names:
            found[i] = ["database/%s is not there" % i]
    seen = {}
    for f in folders:
        problems, entry = quick(f, schema)
        key = f.name.lower()
        if key in seen:
            problems.append("the id is also %s's (ids are unique, whatever their case)" % seen[key])
        seen[key] = f.name
        if f.name in full:
            problems += audited(f) if gate else []
            out.write("%-52s %s\n" % (f.name, "ok" if not problems else "%d problem%s" % (
                len(problems), "" if len(problems) == 1 else "s")))
            out.flush()
        if problems:
            found[f.name] = problems
    singles = single_index(db)
    for f in wfolders:
        key = "%s/%s" % (WORLDS, f.name)
        problems, entry = quick_world(f, (wschema, schema), singles)
        if key in full:
            problems += audited_world(f, entry) if gate else []
            out.write("%-52s %s\n" % (key, "ok" if not problems else "%d problem%s" % (
                len(problems), "" if len(problems) == 1 else "s")))
            out.flush()
        if problems:
            found[key] = problems
    for key, problem in duplicates(db).items():
        found.setdefault(key, []).extend(problem)
    return found


def duplicates(db=None):
    """One entry per construct: every scene.json in the database (single entries and worlds' members) by its bytes.
    Returns {entry key: [problems]} for each copy after the first, in the order entries are listed."""
    db = Path(db or DB)
    where = []
    for f in entries(db):
        if (source_folder(f) / "scene.json").is_file():
            where.append((f.name, f.name, source_folder(f) / "scene.json"))
    for w in worlds(db):
        for m in sorted((w / MEMBERS).iterdir()) if (w / MEMBERS).is_dir() else []:
            if (source_folder(m) / "scene.json").is_file():
                where.append(("%s/%s" % (WORLDS, w.name), "%s/%s/%s/%s" % (WORLDS, w.name, MEMBERS, m.name),
                              source_folder(m) / "scene.json"))
    first, out = {}, {}
    for key, label, path in where:
        sha = _sha(path)
        if sha in first:
            out.setdefault(key, []).append("%s: the same construct as %s (one entry per construct: %s)" % (
                label, first[sha], "a world places a single entry as ../../<id>/scene.json, never a copy"
                if label.startswith(WORLDS + "/") and "/" not in first[sha] else "keep one of them"))
        else:
            first[sha] = label
    return out


def licence_report(db=None):
    """What the database publishes and what the licence filter keeps out, per entry (a world's members under it):
    {key: {"published": [(file, licence)], "withheld": [(source, licence, why)], "refused": [problem]}}."""
    db = Path(db or DB)
    folders = [(f.name, f) for f in entries(db)]
    for w in worlds(db):
        folders.append(("%s/%s" % (WORLDS, w.name), w))
        for m in sorted((w / MEMBERS).iterdir()) if (w / MEMBERS).is_dir() else []:
            folders.append(("%s/%s/%s/%s" % (WORLDS, w.name, MEMBERS, m.name), m))
    out = {}
    for key, f in folders:
        e, _ = _read_entry(f)
        if not isinstance(e, dict):
            continue
        rows = [r for r in e.get("photos") or [] if isinstance(r, dict)]
        rep_ = {"published": [(r["file"], r.get("licence")) for r in rows if r.get("file")],
                "withheld": [(r.get("url") or "(no url)", r.get("licence"), r.get("withheld") or licence_status(
                    r.get("licence"))[1] or "cited only") for r in rows if not r.get("file")],
                "refused": [x for x in _files(f, e, FILES | WORLD_FILES, "scene.json",
                                              skip_dirs=(MEMBERS,))[0] if "licence filter" in x or "attribution" in x]
                + _embedded(source_folder(f) / "scene.json")}
        if not is_open(e):
            rep_["proprietary"] = True
        if any(rep_.values()):
            out[key] = rep_
    return out


def training_set(out, db=None):
    """The entries offered for training, copied into `out`: only those under CC BY 4.0 marked training: true (a
    proprietary entry, or one under another licence, never), each folder's construct files and entry.json (no
    reference photographs: they keep their own licences), and credits.json naming each entry's author and licence.
    Returns the ids copied."""
    db, out = Path(db or DB), Path(out)
    if out.exists() and any(out.iterdir()):
        raise DatabaseError("%s is not empty" % out)
    out.mkdir(parents=True, exist_ok=True)
    folders = [(f.name, f, None) for f in entries(db)]
    for w in worlds(db):
        we, _ = _read_entry(w)
        folders.append(("%s/%s" % (WORLDS, w.name), w, None))
        for m in sorted((w / MEMBERS).iterdir()) if (w / MEMBERS).is_dir() else []:
            folders.append(("%s/%s/%s/%s" % (WORLDS, w.name, MEMBERS, m.name), m, we))
    credits = []
    for key, f, parent in folders:
        e, _ = _read_entry(f)
        if not isinstance(e, dict) or not for_training(e) or (parent is not None and not for_training(parent)):
            continue
        dest = out / key
        dest.mkdir(parents=True)
        for name in ("scene.json", "scene.materials.json", "world.json", "world.materials.json", "entry.json"):
            if (f / name).is_file():
                shutil.copyfile(f / name, dest / name)
        credits.append({"entry": key, "title": e.get("title"), "author": e.get("author"), "licence": e["licence"],
                        "credit": "%s by %s, from the Construct database, CC BY 4.0" % (e.get("title"), e.get("author"))})
    (out / "credits.json").write_text(json.dumps(credits, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return [c["entry"] for c in credits]


# --- signoff ------------------------------------------------------------------------------------------------------------

SIGNED = re.compile(r"^Signed-off-by:\s*(.+?)\s*<([^<>@\s]+@[^<>\s]+)>\s*$", re.M)


def unsigned(base, cwd=None):
    """The commits since `base` (merges aside) with no Signed-off-by line, or none matching the author's email."""
    log = subprocess.run(["git", "log", "--no-merges", "--format=%H%x1f%ae%x1f%s%x1f%B%x1e", "%s..HEAD" % base],
                         cwd=cwd or ROOT, capture_output=True, text=True, check=True).stdout
    bad = []
    for rec in log.split("\x1e"):
        if not rec.strip():
            continue
        sha, email, subject, body = rec.strip("\n").split("\x1f", 3)
        signs = [m.group(2).lower() for m in SIGNED.finditer(body)]
        if email.lower() not in signs:
            bad.append((sha[:10], subject, "no sign-off" if not signs else "signed off by another email than the author's"))
    return bad


# --- command line -------------------------------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    sub = ap.add_subparsers(dest="command", required=True)
    a = sub.add_parser("add", help="copy a frozen construct (or a world and its members) into the database with a "
                                   "draft entry.json", allow_abbrev=False)
    a.add_argument("source", help="a project folder (its scene.json or world.json), a scene.json or a world.json")
    a.add_argument("--id", help="the entry's id and folder name (default: from the folder's name)")
    a.add_argument("--title", help="default: the scene's title")
    a.add_argument("--group", choices=GROUPS, help="required for a single construct: its curated browsing group")
    a.add_argument("--author", help="who made it, as they want to be credited")
    a.add_argument("--licence", default=LICENCE, help="default: CC BY 4.0 (any other needs a LICENSE beside the scene)")
    a.add_argument("--not-for-training", action="store_true", help="training: false (implied by any licence but CC BY 4.0)")
    a.add_argument("--model", help="the AI model or models that wrote the scene")
    a.add_argument("--tier", help="default: the scene's authoring tier")
    a.add_argument("--rounds", type=int, help="default: the rounds the scene's authoring block records")
    a.add_argument("--construct-version", help="the Construct version it was made or last checked with")
    a.add_argument("--period", help="when the thing shown stands, in words (default: a historical scene's periods)")
    a.add_argument("--from", dest="year_from", type=int, help="the period's first year (negative before the common era)")
    a.add_argument("--to", dest="year_to", type=int, help="the period's last year")
    a.add_argument("--place", nargs="+", type=float, metavar="N",
                   help="LATITUDE LONGITUDE [HEIGHT [HEADING]]: where its origin stands (WGS84, metres, degrees)")
    a.add_argument("--place-source", help="where the position comes from")
    a.add_argument("--still", action="append", default=[], help="a still to include (up to two; default: hero.jpg and "
                                                                 "thumb.jpg beside the scene, else the newest review hero)")
    a.add_argument("--render-still", action="store_true", help="with no still found, render one (needs a browser)")
    a.add_argument("--refs", help="a folder of reference photographs with credits.json (default: dossier/photos)")
    a.add_argument("--featured", action="store_true", help="it is also in the gallery")
    a.add_argument("--gallery", help="its gallery folder, e.g. examples/garden-shed")
    a.add_argument("--notes", help="anything a reader should know")
    a.add_argument("--db", default=str(DB), help="the database folder (default: database/ in this checkout)")
    a.add_argument("--force", action="store_true", help="replace an entry already there")
    c = sub.add_parser("check", help="check entries as a pull request is checked", allow_abbrev=False)
    c.add_argument("ids", nargs="*", help="the entries to audit, a world as worlds/<id> (default: every entry)")
    c.add_argument("--changed-since", metavar="REF", help="audit the entries changed since this git ref")
    c.add_argument("--no-gate", action="store_true", help="skip the audit and the gate (the quick checks only)")
    c.add_argument("--db", default=str(DB))
    c.add_argument("--json", action="store_true", help="print the problems as JSON")
    s = sub.add_parser("signoff", help="every commit since REF carries a Signed-off-by line (the DCO)", allow_abbrev=False)
    s.add_argument("base", help="the git ref the branch starts from, e.g. origin/main")
    lr = sub.add_parser("licences", help="what the database publishes and what the licence filter keeps out",
                        allow_abbrev=False)
    lr.add_argument("--db", default=str(DB))
    lr.add_argument("--json", action="store_true")
    t = sub.add_parser("training-set", help="copy the entries offered for training (CC BY 4.0, training: true; never "
                                            "a proprietary one) into a folder, with their credits", allow_abbrev=False)
    t.add_argument("--out", required=True)
    t.add_argument("--db", default=str(DB))
    w = sub.add_parser("site", help="a browsable copy of the database: every entry with its still and its page built",
                       allow_abbrev=False)
    w.add_argument("--out", required=True, help="the folder to write (it is not part of the repository)")
    w.add_argument("--db", default=str(DB))
    w.add_argument("--no-pages", action="store_true", help="the index and stills only, no built pages (fast)")
    w.add_argument("--jobs", type=int, default=4, help="pages built at once (default 4)")
    args = ap.parse_args(argv)

    if args.command == "licences":
        rep_ = licence_report(args.db)
        if args.json:
            sys.stdout.write(json.dumps(rep_, indent=1, ensure_ascii=False) + "\n")
        else:
            for key, r in rep_.items():
                sys.stdout.write("%s: %d published, %d withheld%s\n" % (key, len(r["published"]), len(r["withheld"]),
                                 ", %d REFUSED" % len(r["refused"]) if r["refused"] else ""))
                for f, lic in r["published"]:
                    sys.stdout.write("  published  %s (%s)\n" % (f, lic))
                for src, lic, why in r["withheld"]:
                    sys.stdout.write("  withheld   %s (%s): %s\n" % (src, lic, why))
                for x in r["refused"]:
                    sys.stdout.write("  REFUSED    %s\n" % x)
                if r.get("proprietary"):
                    sys.stdout.write("  proprietary: all rights reserved (database/%s); its own files are viewable "
                                     "on the Construct site only, never offered for reuse or training\n"
                                     % PROPRIETARY_LICENSE)
            pub = sum(len(r["published"]) for r in rep_.values())
            wh = sum(len(r["withheld"]) for r in rep_.values())
            ref = sum(len(r["refused"]) for r in rep_.values())
            sys.stdout.write("\n%d files published, %d sources withheld, %d refused, in %d entries\n" % (pub, wh, ref, len(rep_)))
        return 1 if any(r["refused"] for r in rep_.values()) else 0

    if args.command == "training-set":
        try:
            ids = training_set(args.out, args.db)
        except (DatabaseError, OSError) as exc:
            sys.stderr.write("training-set: %s\n" % exc)
            return 1
        sys.stdout.write("wrote %s: %d entries offered for training, with credits.json\n" % (args.out, len(ids)))
        return 0

    if args.command == "site":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import database_site
        return database_site.main(Path(args.db), Path(args.out), pages=not args.no_pages, jobs=args.jobs)

    if args.command == "add":
        place = None
        if args.place:
            if len(args.place) < 2 or len(args.place) > 4:
                ap.error("--place takes LATITUDE LONGITUDE [HEIGHT [HEADING]]")
            place = dict(zip(("latitude", "longitude", "height", "heading"), args.place))
            if args.place_source:
                place["source"] = args.place_source
        period = None
        if args.period:
            period = {"label": args.period}
            if args.year_from is not None:
                period["from"] = args.year_from
            if args.year_to is not None:
                period["to"] = args.year_to
        try:
            if args.group is None and not _is_world(_scene_in(args.source)):
                ap.error("a single construct requires --group")
            dest, entry, todo = add(args.source, args.db, args.id, args.author, args.licence,
                                    False if args.not_for_training else None, args.model, args.tier, args.rounds,
                                    period, place, args.featured, args.gallery, args.still[:2] or None, args.refs,
                                    args.title, args.construct_version, args.notes, force=args.force,
                                    render_still=args.render_still, group=args.group)
        except (DatabaseError, OSError, ValueError, world_mod.WorldError) as exc:
            sys.stderr.write("add: %s\n" % exc)
            return 1
        sys.stdout.write("wrote %s: %s, %d still%s, %d photograph%s%s\n" % (
            dest, entry["title"], len(entry["stills"]), "" if len(entry["stills"]) == 1 else "s",
            len(entry["photos"]), "" if len(entry["photos"]) == 1 else "s",
            ", %d members" % len(entry["members"]) if "members" in entry else ""))
        for t in todo:
            sys.stdout.write("  - %s\n" % t)
        sys.stdout.write("then: python3 scripts/database.py check %s%s\n" % (
            "%s/" % WORLDS if "members" in entry else "", entry["id"]))
        return 0

    if args.command == "signoff":
        try:
            bad = unsigned(args.base)
        except subprocess.CalledProcessError as exc:
            sys.stderr.write("signoff: git: %s\n" % (exc.stderr or exc).strip())
            return 2
        for sha, subject, why in bad:
            sys.stdout.write("%s %s: %s\n" % (sha, subject, why))
        if bad:
            sys.stdout.write("\n%d commit%s without a matching Signed-off-by line. Sign off each one (git commit -s; "
                             "for those already made, git rebase --signoff %s) to certify the Developer Certificate of "
                             "Origin (CONTRIBUTING.md).\n" % (len(bad), "" if len(bad) == 1 else "s", args.base))
            return 1
        sys.stdout.write("every commit since %s is signed off\n" % args.base)
        return 0

    ids = args.ids or None
    if args.changed_since:
        try:
            ids = changed(args.changed_since, args.db)
        except subprocess.CalledProcessError as exc:
            sys.stderr.write("check: git: %s\n" % (exc.stderr or exc).strip())
            return 2
        if not ids:
            sys.stdout.write("no database entry changed since %s; the quick checks still ran on every entry\n"
                             % args.changed_since)
    found = check(ids, args.db, gate=not args.no_gate)
    if args.json:
        sys.stdout.write(json.dumps(found, indent=1, ensure_ascii=False) + "\n")
    else:
        for i, problems in found.items():
            sys.stdout.write("\ndatabase/%s:\n" % i)
            for p in problems:
                sys.stdout.write("  - %s\n" % p)
    n, nw = len(entries(args.db)), len(worlds(args.db))
    sys.stdout.write("\n%d entr%s and %d world%s; %s\n" % (n, "y" if n == 1 else "ies", nw, "" if nw == 1 else "s",
                     "all pass" if not found else "%d with problems" % len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
