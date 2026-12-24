"""The construct database as the Construct site: one browsing page (search; filters by group, licence, period and
model; sort; the gallery view, the entries marked `featured`, or everything) and a page for every entry, with its
stills, its record and its live construct, loaded on request (a world's in pieces, nearest first).

    python3 scripts/database.py site --out FOLDER      # the database alone (scripts/build_site.py builds the whole site)

scripts/build_site.py calls `build` and `index_page` for the published site, and adds the films, kits and the tour.
An entry's live construct is built from its gallery folder when it has one (its artwork and any original render are
there), else from its database folder. A proprietary entry (database/LICENSE-PROPRIETARY) is shown, never offered:
its page says so, and carries no scene to download. The output is not part of the repository.

Standard library only; the pages load nothing from other hosts.
"""

import concurrent.futures
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import database as dbm  # noqa: E402

REPO_URL = "https://github.com/rtmandreyev/construct"   # build_site.set_url rewrites this line with its own
PROPRIETARY_NOTE = ("All rights reserved. You may view this construct here for personal, non-commercial use. It is "
                    "not under CC BY or any open licence: no redistribution, adaptation, use in other websites, films, "
                    "games, products or datasets, and no model training, without the author's written permission.")
PERIODS = [("ancient", "Before 500", None, 499), ("500-1799", "500 to 1799", 500, 1799),
           ("1800-1945", "1800 to 1945", 1800, 1945), ("1946-1999", "1946 to 1999", 1946, 1999),
           ("2000-", "2000 and later", 2000, None)]
MODELS = [(r"\bsol\b", "GPT-6.1 Sol"), (r"chatgpt|\bgpt(?!-6\.1 sol)", "ChatGPT"), (r"deepseek", "DeepSeek"),
          (r"gemini", "Gemini"), (r"claude|opus|sonnet", "Claude"), (r"grok", "Grok"),
          (r"^none|computed", "Computed from a run")]
MEMBERS_GROUP = "World members"
WORLDS_GROUP = "Worlds"
# the curated order opens on these (owner, 7 Dec: Dresden at the top, the Parthenon next): the worlds' group comes
# first, and in each group these lead in this order, the rest by title
LEAD = ("dresden-neumarkt", "parthenon-then-and-now", "apollo-at-corinth-then-and-now")
e = html.escape


def _period_key(p):
    if not p or p.get("from") is None:
        return None
    y = p["from"]
    for key, _, lo, hi in PERIODS:
        if (lo is None or y >= lo) and (hi is None or y <= hi):
            return key
    return None


def model_families(model):
    m = (model or "").lower()
    out = [label for pat, label in MODELS if re.search(pat, m)]
    return out or (["Other"] if m else ["Not recorded"])


def _sha(*paths):
    h = hashlib.sha256()
    for p in paths:
        if p and Path(p).is_file():
            h.update(Path(p).read_bytes())
    return h.hexdigest()


def _engine_stamp():
    """What the pages are built with: the engine's tree in git (or its files' times), so a cache is never stale."""
    try:
        return subprocess.run(["git", "rev-parse", "HEAD:construct_hologram"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return str(max(f.stat().st_mtime for f in (ROOT / "construct_hologram").rglob("*.py")))


# --- the records ---------------------------------------------------------------------------------------------------

def _gallery_member_folder(world_src, scene_sha):
    """A gallery world's own construct with the same scene bytes as a database member (its artwork lives there)."""
    for s in (world_src / "constructs").glob("*/scene.json") if world_src and (world_src / "constructs").is_dir() else []:
        if _sha(s) == scene_sha:
            return s.parent
    return None


def records(db=None):
    """Every entry as a record: {kind (construct, world or member), id, path (its page in the site, under db/), folder,
    entry, source (the folder its live page is built from), world, members}."""
    db = Path(db or dbm.DB)
    out, by_id = [], {}
    for f in dbm.entries(db):
        ent = json.loads((f / "entry.json").read_text(encoding="utf-8"))
        src = ROOT / ent["gallery"] if ent.get("gallery") and (ROOT / ent["gallery"]).is_dir() else dbm.source_folder(f)
        r = {"kind": "construct", "id": f.name, "path": "db/%s/" % f.name, "folder": f, "entry": ent, "source": src,
             "live": (src / "scene.json").is_file() or (src / "construct.html").is_file()}
        out.append(r)
        by_id[f.name] = r
    for w in dbm.worlds(db):
        ent = json.loads((w / "entry.json").read_text(encoding="utf-8"))
        src = ROOT / ent["gallery"] if ent.get("gallery") and (ROOT / ent["gallery"] / "world.json").is_file() \
            else dbm.source_folder(w)
        wr = {"kind": "world", "id": w.name, "path": "db/worlds/%s/" % w.name, "folder": w, "entry": ent, "source": src,
              "members": [], "live": (src / "world.json").is_file(), "pages": []}
        for i, row in enumerate(ent.get("pages") or []):   # a world published as several pages: the first is its own
            wr["pages"].append({"kind": "page", "id": row["id"], "index": i, "folder": w, "entry": row, "world": wr,
                                "source": src, "live": wr["live"],
                                "path": wr["path"] if i == 0 else "%spages/%s/" % (wr["path"], row["id"])})
        for row in ent.get("members") or []:
            ref = row.get("entry") or ""
            if ref.startswith("../../"):
                single = by_id.get(ref[6:])
                if single:
                    wr["members"].append({"shared": True, "rec": single, "placements": row.get("placements"),
                                          "note": row.get("note")})
                continue
            mf = w / ref
            if not (mf / "entry.json").is_file():
                continue
            ment = json.loads((mf / "entry.json").read_text(encoding="utf-8"))
            msrc = (_gallery_member_folder(src if src != dbm.source_folder(w) else None,
                                           _sha(dbm.source_folder(mf) / "scene.json")) or dbm.source_folder(mf))
            mr = {"kind": "member", "id": mf.name, "path": "db/worlds/%s/members/%s/" % (w.name, mf.name), "folder": mf,
                  "entry": ment, "source": msrc, "world": wr, "live": (msrc / "scene.json").is_file(), "placements": row.get("placements"), "note": row.get("note")}
            wr["members"].append({"shared": False, "rec": mr, "placements": row.get("placements"), "note": row.get("note")})
            out.append(mr)
        out.append(wr)
    return out


def licence_of(rec):
    """The licence that governs a record: a member takes its world's."""
    ent = rec["world"]["entry"] if rec["kind"] == "member" else rec["entry"]
    return (rec["entry"].get("licence") or ent.get("licence") or "").strip()


def is_open(rec):
    return licence_of(rec) != dbm.PROPRIETARY and (rec["kind"] != "member" or dbm.is_open(rec["world"]["entry"]))


# --- the live pages ------------------------------------------------------------------------------------------------

def _public_scene(path, tmp):
    """The scene the site compiles: without its round history (`authoring.rounds`), so a published page never shows
    the round timeline. The scene file itself stays as it is."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not (doc.get("authoring") or {}).pop("rounds", None):
        return Path(path)
    Path(tmp).mkdir(parents=True, exist_ok=True)
    scene = Path(tmp) / ("%s.scene.json" % Path(path).parent.name)
    scene.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return scene


def _build_one(job):
    """One live page (run in a worker process): (kind, source folder, destination folder, cache folder, stamp)."""
    kind, src, dest, cache, stamp = job[:5]
    folder, page = (job[5], job[6]) if len(job) > 5 else (None, None)   # a world's page: its database folder, its id
    src, dest = Path(src), Path(dest)
    sys.path.insert(0, str(ROOT))
    from construct_hologram import render, scene as scene_mod, studio, world as world_mod
    main = src / ("world.json" if kind == "world" else "scene.json")
    doc, members = None, []
    if kind == "world" and folder:
        if page is not None:
            spec = dbm.pages(folder)[page]
            doc = dbm.page_world(folder, spec)
            world_mod.WHOLE[0] = bool(spec.get("whole"))   # over the solid budget, built whole as the page asks
            if spec.get("detail") == "overview":   # a double-click opens a member's own page: the database's
                members = sorted({Path(q["construct"]).parent for q in doc["placements"]})
    key = None
    if cache:
        files = sorted(p for p in src.rglob("*") if p.is_file() and p.suffix in (".json", ".jpg", ".png", ".webp")
                       and "review" not in p.parts) if kind == "world" else [main, src / "scene.materials.json"]
        if doc:
            files += sorted({Path(q["construct"]) for q in doc["placements"]})
        key = hashlib.sha256((stamp + kind + str(page) + _sha(*files)).encode()).hexdigest()[:24]
        hit = Path(cache) / key
        if hit.is_dir():
            shutil.rmtree(dest / "live", ignore_errors=True)
            if kind == "world":
                shutil.copytree(hit, dest / "live")
            else:
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(hit / "construct.html", dest / "construct.html")
            return str(dest), None
    try:
        with tempfile.TemporaryDirectory(prefix="construct-site-") as tmp:
            tmp = Path(tmp)
            dest.mkdir(parents=True, exist_ok=True)
            if kind == "world":
                world_mod.build(main, tmp / "w", pieces=True, resolver=dbm.resolver(folder) if folder else None,
                                doc=doc, member_pages=False)
                shutil.rmtree(dest / "live", ignore_errors=True)
                shutil.copytree(tmp / "w" / "site", dest / "live")
                wdest, dbout = Path(job[7]), Path(job[8])
                for m in members:   # live/members/<folder>/construct.html sends the reader on to the database's page
                    here = dest / "live" / "members" / m.name
                    there = (wdest / dbm.MEMBERS / m.name if m.parent.name == dbm.MEMBERS else dbout / m.name)
                    here.mkdir(parents=True, exist_ok=True)
                    (here / "construct.html").write_text(redirect_page(
                        Path(os.path.relpath(there / "construct.html", here)).as_posix()), encoding="utf-8")
                made = dest / "live"
            elif (src / "construct.html").is_file():   # an original render kept in the gallery (see its README)
                shutil.copyfile(src / "construct.html", dest / "construct.html")
                made = dest / "construct.html"
            elif kind == "member":   # without the build's audit, which the site does not publish
                scene = world_mod.load(_public_scene(main, tmp))   # as its world reads it: past the 1 MiB reader
                geometry = scene_mod.compile_scene(scene)
                text, _ = render.build_html(geometry, str(src), solid=render.solid_payload(scene, geometry))
                (dest / "construct.html").write_text(text, encoding="utf-8")
                made = dest / "construct.html"
            else:
                studio.build(str(_public_scene(main, tmp)), str(tmp / "b"), asset_root=str(src))
                shutil.copyfile(studio.page_in(tmp / "b"), dest / "construct.html")
                made = dest / "construct.html"
    except Exception as exc:   # noqa: BLE001 (one page that will not build must not stop the site: say which)
        return str(dest), ("%s" % exc).strip().splitlines()[0][:200] if str(exc).strip() else type(exc).__name__
    if key:
        hit = Path(cache) / key
        shutil.rmtree(hit, ignore_errors=True)
        if made.is_dir():
            shutil.copytree(made, hit)
        else:
            hit.mkdir(parents=True)
            shutil.copyfile(made, hit / "construct.html")
    return str(dest), None


def build_live(recs, out, jobs=3, cache=None, log=sys.stdout):
    """Every record's live page, `jobs` at a time in separate processes. Returns {page folder: error}."""
    stamp = _engine_stamp()
    work = []
    for r in recs:
        if not r.get("live", True):
            continue
        job = ("world" if r["kind"] == "world" else r["kind"], str(r["source"]), str(Path(out) / r["path"]),
               str(cache) if cache else None, stamp)
        if r["kind"] != "world":
            work.append(job)
            continue
        wdest = str(Path(out) / r["path"])
        for pg in r.get("pages") or [None]:   # a world published as several pages: each one, the first its own
            work.append(job[:2] + (str(Path(out) / pg["path"]) if pg else job[2],) + job[3:] + (
                str(r["folder"]), pg["index"] if pg else None, wdest, str(Path(out) / "db")))
    work.sort(key=lambda j: j[0] != "world")   # the worlds first: the longest
    failed = {}
    with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, jobs)) as pool:
        for i, (dest, err) in enumerate(pool.map(_build_one, work), 1):
            log.write("[%d/%d] %s %s\n" % (i, len(work), os.path.relpath(dest, out), "ok" if not err else "FAILED: " + err))
            log.flush()
            if err:
                failed[dest] = err
    return failed


# --- the pages ------------------------------------------------------------------------------------------------------

def _stills(rec):
    names = [s for s in rec["entry"].get("stills") or [] if (rec["folder"] / s).is_file()]
    hero = next((s for s in names if s.startswith("hero")), names[0] if names else None)
    thumb = next((s for s in names if s.startswith("thumb")), hero)
    return hero, thumb, names


def _year(y):
    return "" if y is None else ("%d BC" % -y if y < 0 else str(y))


def _period_text(p):
    if not p:
        return ""
    yrs = "%s to %s" % (_year(p.get("from")), _year(p.get("to"))) if p.get("to") not in (None, p.get("from")) \
        else _year(p.get("from"))
    return p.get("label") or yrs


def _place_text(p):
    if not p:
        return ""
    return "%.4f %s, %.4f %s" % (abs(p["latitude"]), "N" if p["latitude"] >= 0 else "S", abs(p["longitude"]),
                                 "E" if p["longitude"] >= 0 else "W")


def card(rec, up, featured_view=True):
    """A card on the browsing page (HTML, its data in attributes the page's script filters and sorts on)."""
    ent = rec["entry"]
    _, thumb, _ = _stills(rec)
    made = ent.get("made_with") or {}
    group = ent.get("group") or (WORLDS_GROUP if rec["kind"] == "world" else MEMBERS_GROUP)
    lic = licence_of(rec)
    world = rec["world"]["entry"].get("title") if rec["kind"] == "member" else ""
    text = " ".join(str(x) for x in (ent.get("title"), rec["id"], ent.get("author"), made.get("model"), group, lic,
                                     _period_text(ent.get("period")), ent.get("category"), world) if x).lower()
    data = {"group": group, "licence": "proprietary" if lic == dbm.PROPRIETARY else lic,
            "period": _period_key(ent.get("period")) or "none", "models": "|".join(model_families(made.get("model"))),
            "featured": "1" if ent.get("featured") else "0", "kind": rec["kind"], "title": ent.get("title") or rec["id"],
            "added": ent.get("added") or "", "from": "" if not ent.get("period") or ent["period"].get("from") is None
            else str(ent["period"]["from"]), "text": text}
    attrs = " ".join('data-%s="%s"' % (k, e(v, quote=True)) for k, v in data.items())
    img = ('<img src="%s%s%s" alt="" loading="lazy" decoding="async" width="1200" height="750">'
           % (up, rec["path"], thumb)) if thumb else '<span class="noimg">no still yet</span>'
    sub = []
    if rec["kind"] == "world":
        sub.append("a world of %d constructs" % len(rec["members"]))
    elif rec["kind"] == "member":
        sub.append("in %s" % world)
    else:
        sub.append(group)
    if _period_text(ent.get("period")):
        sub.append(_period_text(ent.get("period")))
    badges = []
    if lic == dbm.PROPRIETARY:
        badges.append('<span class="badge b-prop">All rights reserved</span>')
    elif lic and lic != dbm.LICENCE:
        badges.append('<span class="badge">%s</span>' % e(lic))
    if ent.get("verdict"):
        badges.append('<span class="badge v-%s">%s</span>' % (e(ent["verdict"]), e(ent["verdict"])))
    return ('<a class="card" href="%s%s" %s><span class="img">%s<span class="badges">%s</span></span>'
            '<span class="body"><span class="t">%s</span><span class="s">%s</span><span class="m">%s</span></span></a>'
            % (up, rec["path"], attrs, img, "".join(badges), e(ent.get("title") or rec["id"]), e(" · ".join(sub)),
               e(" · ".join(x for x in (made.get("model"), made.get("tier")) if x))))


def _options(name, label, values):
    return '<label class="sel"><span>%s</span><select id="%s" aria-label="%s"><option value="">All</option>%s</select></label>' % (
        label, name, label, "".join('<option value="%s">%s</option>' % (e(v, quote=True), e(t)) for v, t in values))


def index_page(recs, nav="", head_extra="", intro=None):
    """The browsing page: the gallery view (featured) by default, or everything; every card is in the HTML, so it
    reads without its script, which filters, sorts and remembers the view in the address."""
    groups = [WORLDS_GROUP] + list(dbm.GROUPS) + [MEMBERS_GROUP]
    shown = [r for r in recs if r["kind"] != "member" or r["world"]["entry"].get("featured") or True]
    order = {g: i for i, g in enumerate(groups)}
    shown.sort(key=lambda r: (order.get(r["entry"].get("group") or (WORLDS_GROUP if r["kind"] == "world" else MEMBERS_GROUP), 99),
                              LEAD.index(r["id"]) if r["kind"] != "member" and r["id"] in LEAD else len(LEAD),
                              (r["entry"].get("title") or r["id"]).casefold()))
    licences = sorted({("proprietary" if licence_of(r) == dbm.PROPRIETARY else licence_of(r)) for r in shown} - {""})
    lic_opts = [(v, "All rights reserved (proprietary)" if v == "proprietary" else v) for v in licences]
    fams = sorted({f for r in shown for f in model_families((r["entry"].get("made_with") or {}).get("model"))})
    n_feat = sum(1 for r in shown if r["entry"].get("featured") and r["kind"] != "member")
    n_all = len(shown)
    sections = "".join('<section class="grp" data-group="%s"><h2>%s <span class="n"></span></h2><div class="grid">%s</div></section>'
                       % (e(g, quote=True), e(g), "".join(card(r, "") for r in shown if (r["entry"].get("group") or (
                           WORLDS_GROUP if r["kind"] == "world" else MEMBERS_GROUP)) == g)) for g in groups)
    intro = intro if intro is not None else (
        "<p class=\"lead\">Holographic models built by AI agents from a description, each with its honest record: who "
        "made it and with which model, the independent critic's verdict, its sources and photographs. Open one to "
        "turn it, take it apart and watch it build itself.</p>")
    body = ("<header class=\"top\"><div class=\"wrap\"><a class=\"mark\" href=\"./\">Construct <b>database</b></a>"
            "<nav>%s<a href=\"%s\">GitHub</a></nav></div></header>"
            "<main class=\"wrap\"><div class=\"hero\"><h1>Constructs</h1>%s</div>"
            "<div class=\"controls\" role=\"search\"><div class=\"seg\" role=\"group\" aria-label=\"View\">"
            "<button type=\"button\" data-view=\"gallery\" aria-pressed=\"true\">Gallery <span>%d</span></button>"
            "<button type=\"button\" data-view=\"all\" aria-pressed=\"false\">Everything <span>%d</span></button></div>"
            "<input type=\"search\" id=\"q\" placeholder=\"Search titles, makers, models, places  ( / )\" "
            "aria-label=\"Search\" autocomplete=\"off\">%s%s%s%s"
            "<label class=\"sel\"><span>Sort</span><select id=\"sort\" aria-label=\"Sort\"><option value=\"\">Curated</option>"
            "<option value=\"az\">A to Z</option><option value=\"new\">Newest</option><option value=\"old\">Oldest "
            "period</option></select></label><button type=\"button\" class=\"reset\" id=\"reset\" hidden>Clear</button>"
            "</div><p class=\"count\" id=\"count\" aria-live=\"polite\"></p>%s"
            "<p class=\"empty\" id=\"empty\" hidden>Nothing matches. <button type=\"button\" id=\"reset2\">Clear the "
            "search and filters</button></p></main>"
            "<footer class=\"wrap foot\">Entries are under CC BY 4.0 unless an entry says otherwise; the proprietary "
            "ones are all rights reserved (<a href=\"%s/blob/main/database/LICENSE-PROPRIETARY\">LICENSE-PROPRIETARY</a>). "
            "Reference photographs keep their own licences. Construct's code is Apache-2.0. Product and place names "
            "belong to their owners; each construct of a real thing is an independent reconstruction from public "
            "references. <a href=\"%s/blob/main/docs/DATABASE.md\">About the database</a>.</footer>"
            % (nav, REPO_URL, intro, n_feat, n_all,
               _options("group", "Group", [(g, g) for g in groups]),
               _options("licence", "Licence", lic_opts),
               _options("period", "Period", [(k, t) for k, t, _, _ in PERIODS] + [("none", "Timeless or fictional")]),
               _options("model", "Model", [(f, f) for f in fams]),
               sections, REPO_URL, REPO_URL))
    return _doc("Construct database", body, "", "Holographic constructs built by AI agents, each with its record: "
                "search, filter and open any of them live.", head_extra, script=INDEX_JS)


def _doc(title, body, up, description, head_extra="", script="", robots=None):
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n<title>%s</title>\n"
            "<meta name=\"description\" content=\"%s\">\n%s%s"
            "<link rel=\"icon\" href=\"%sassets/favicon.svg\" type=\"image/svg+xml\">\n"
            "<link rel=\"stylesheet\" href=\"%sassets/db.css\">\n</head>\n<body>\n%s\n%s</body>\n</html>\n"
            % (e(title), e(description, quote=True), "<meta name=\"robots\" content=\"%s\">\n" % robots if robots else "",
               head_extra, up, up, body, "<script>%s</script>\n" % script if script else ""))


def _scores(sc):
    if not sc:
        return ""
    return "<dl class=\"scores\">%s</dl>" % "".join(
        "<div><dt>%s</dt><dd><span class=\"bar\"><i style=\"width:%d%%\"></i></span>%s</dd></div>"
        % (e(k), round(100 * (v or 0) / 3), e(str(v))) for k, v in sc.items())


def _row(k, v):
    return "<div><dt>%s</dt><dd>%s</dd></div>" % (e(k), v) if v else ""


def _link(url):
    u = str(url or "").split(" : ")[0].strip()
    return u if re.match(r"^https?://", u) else None


def description(rec):
    """An entry's page in one line, from its record: its title, group and model (the page's meta description, and the
    link preview's when its scene has no summary of its own)."""
    ent = rec["entry"]
    return ("%s: %s, made with %s. Its record, its stills and the live %s." % (
        ent.get("title") or rec["id"], ent.get("group") or ("a world" if rec["kind"] == "world" else "a construct"),
        (ent.get("made_with") or {}).get("model") or "Construct",
        "world" if rec["kind"] == "world" else "construct"))[:300]


def entry_page(rec, extra=None, nav=""):
    """An entry's page: its still with the live construct a click away, its record beside it, then its sources,
    photographs, members and licence. `extra`: links the rest of the site adds (film, kit, a page of its own)."""
    ent, extra = rec["entry"], extra or {}
    depth = rec["path"].count("/")
    up = "../" * depth
    hero, _, names = _stills(rec)
    made = ent.get("made_with") or {}
    lic = licence_of(rec)
    prop = lic == dbm.PROPRIETARY
    live = "live/index.html" if rec["kind"] == "world" else "construct.html"
    kind_word = "world" if rec["kind"] == "world" else "construct"
    crumbs = ['<a href="%s">Constructs</a>' % up]
    if rec["kind"] == "member":
        crumbs.append('<a href="%s%s">%s</a>' % (up, rec["world"]["path"], e(rec["world"]["entry"].get("title"))))
    if not rec.get("live", True):   # a proprietary entry built without the private folder: its still, nothing live
        stage = ('<div class="stage nostill"><img src="%s" alt="%s, a still of the %s" width="1440" height="900">'
                 '<p class="notice">Live view not built here: the scene of this proprietary construct is not '
                 'in the public repository.</p></div>' % (e(hero), e(ent.get("title") or ""), kind_word)) if hero else (
            '<p class="notice">Live view not built here.</p>')
    else:
      stage = ('<div class="stage" id="stage" data-src="%s"><img src="%s" alt="%s, a still of the %s" width="1440" '
             'height="900"><button type="button" class="play" id="play"><span>Load the live %s</span><small>drag to '
             'turn it · R replays the assembly · S shows it solid</small></button></div>'
             % (live, e(hero), e(ent.get("title") or ""), kind_word, kind_word)) if hero else (
        '<div class="stage nostill" id="stage" data-src="%s"><button type="button" class="play" id="play"><span>Load '
        'the live %s</span></button></div>' % (live, kind_word))
    actions = ['<a class="btn primary" href="%s" id="open">Open full screen</a>' % live] if rec.get("live", True) else []
    for label, href in extra.get("links", []):
        actions.append('<a class="btn" href="%s%s">%s</a>' % ("" if href.startswith("http") else up, e(href), e(label)))
    if not prop:
        if rec["kind"] != "world":
            actions.append('<a class="btn" href="scene.json" download>Scene (.json)</a>')
        actions.append('<a class="btn" href="%s/tree/main/database/%s">Files</a>' % (REPO_URL, rec["path"][3:].rstrip("/")))
    rows = [
        _row("Author", e(ent.get("author") or "")),
        _row("Licence", ('<b class="prop">All rights reserved</b> (proprietary: <a href="%s/blob/main/database/'
                         'LICENSE-PROPRIETARY">licence</a>)' % REPO_URL) if prop else
             e(lic) + (" · may be used to train models" if dbm.for_training(ent) and is_open(rec) else
                       " · not for training")),
        _row("Model", e(made.get("model") or "not recorded")),
        _row("Made", e(", ".join(x for x in (made.get("tier") and "%s tier" % made["tier"],
                                              made.get("rounds") is not None and "%s round%s" % (
                                                  made["rounds"], "" if made["rounds"] == 1 else "s"),
                                              made.get("construct") and "Construct %s" % made["construct"]) if x))),
        _row("Critic", e(ent.get("verdict") or "no independent verdict recorded")),
        _row("Group", e(ent.get("group") or "")),
        _row("Period", e(_period_text(ent.get("period")))),
        _row("Place", e(_place_text(ent.get("place")))),
        _row("Category", e(", ".join(x for x in (ent.get("category"), ent.get("accuracy")) if x))),
        _row("World", '<a href="%s%s">%s</a>' % (up, rec["world"]["path"], e(rec["world"]["entry"].get("title")))
             if rec["kind"] == "member" else ""),
        _row("Placed", e("%s time%s in its world" % (rec.get("placements"), "" if rec.get("placements") == 1 else "s"))
             if rec["kind"] == "member" and rec.get("placements") else ""),
        _row("Added", e(ent.get("added") or "")),
    ]
    cur = ent.get("curation") or {}
    if cur:
        rows.append(_row("Curation", e("%s%s" % (cur.get("verdict", ""), ": " + cur["note"] if cur.get("note") else ""))))
    record = ("<aside class=\"record\"><p class=\"crumbs\">%s</p><h1>%s</h1>%s<div class=\"actions\">%s</div>"
              "<dl class=\"rec\">%s</dl>%s</aside>"
              % (" / ".join(crumbs), e(ent.get("title") or rec["id"]),
                 '<p class="notice">%s</p>' % e(PROPRIETARY_NOTE) if prop else "", "".join(actions), "".join(rows),
                 _scores(ent.get("scores"))))
    more = []
    if ent.get("notes"):
        more.append("<section><h2>Notes</h2><p>%s</p></section>" % e(ent["notes"]))
    if rec["kind"] == "world" and len(rec.get("pages") or []) > 1:
        more.append(pages_section(rec, up))
    if rec["kind"] == "world" and rec["members"]:
        more.append("<section><h2>Its constructs <span>%d</span></h2><div class=\"grid\">%s</div></section>" % (
            len(rec["members"]), "".join(card(m["rec"], up) for m in rec["members"])))
    others = [n for n in names if n != hero and not n.startswith("thumb")]   # (a thumb is the hero, smaller)
    if others:
        more.append("<section><h2>Stills</h2><div class=\"stills\">%s</div></section>" % "".join(
            '<a href="%s"><img src="%s" alt="" loading="lazy" width="1200" height="750"></a>' % (e(n), e(n)) for n in [hero] + others))
    src_rows = []
    for s in ent.get("sources") or []:
        u = _link(s.get("url"))
        src_rows.append("<li>%s%s</li>" % ('<a href="%s" rel="nofollow noopener">%s</a>' % (e(u), e(s.get("title") or u))
                                           if u else e(s.get("title") or ""), " <span>(%s)</span>" % e(s["kind"])
                                           if s.get("kind") else ""))
    if src_rows:
        more.append("<section><h2>Sources <span>%d</span></h2><ol class=\"src\">%s</ol></section>" % (len(src_rows), "".join(src_rows)))
    ph = []
    for p in ent.get("photos") or []:
        credit = ", ".join(x for x in (p.get("author"), p.get("licence"), p.get("date")) if x)
        u = _link(p.get("url"))
        label = '<a href="%s" rel="nofollow noopener">%s</a>' % (e(u), e(credit)) if u else e(credit)
        if p.get("file"):
            ph.append('<figure><a href="%s"><img src="%s" alt="" loading="lazy"></a><figcaption>%s%s</figcaption></figure>'
                      % (e(p["file"]), e(p["file"]), label, " · " + e(p["note"]) if p.get("note") else ""))
        else:
            ph.append('<figure class="cited"><figcaption>Cited, not published: %s%s</figcaption></figure>'
                      % (label, " · " + e(p.get("withheld")) if p.get("withheld") else ""))
    if ph:
        more.append("<section><h2>Photographs <span>%d</span></h2><div class=\"photos\">%s</div></section>" % (len(ph), "".join(ph)))
    body = ("<header class=\"top\"><div class=\"wrap\"><a class=\"mark\" href=\"%s\">Construct <b>database</b></a>"
            "<nav>%s<a href=\"%s\">All constructs</a></nav></div></header><main class=\"wrap\"><div class=\"entry\">%s%s</div>%s</main>"
            "<footer class=\"wrap foot\">%s Product and place names belong to their owners, and no endorsement is "
            "implied.</footer>"
            % (up, nav.replace('href="', 'href="' + up) if nav else "", up, stage, record, "".join(more),
               e(PROPRIETARY_NOTE) if prop else "%s by %s, from the Construct database, %s." % (
                   e(ent.get("title") or rec["id"]), e(ent.get("author") or ""), e(lic))))
    return _doc("%s, Construct database" % (ent.get("title") or rec["id"]), body, up, description(rec), extra.get("head", ""),
                script=ENTRY_JS, robots="noai, noimageai" if prop else None)


def _page_card(pg, up, here=False):
    row, still = pg["entry"], pg["entry"].get("still")
    src = ("%s%s%s" % (up, pg["path"], still)) if still else None
    img = ('<img src="%s" alt="" loading="lazy" decoding="async" width="1200" height="750">' % e(src)) if src else \
        '<span class="noimg">no still yet</span>'
    sub = "%d placements%s" % (row.get("placements") or 0, ", overview" if row.get("detail") == "overview" else "")
    return ('<a class="card%s" href="%s%s"%s><span class="img">%s</span><span class="body"><span class="t">%s</span>'
            '<span class="s">%s</span><span class="m">%s</span></span></a>'
            % (" here" if here else "", up, pg["path"], ' aria-current="page"' if here else "", img, e(row["title"]),
               e(sub), e("the world's own page" if pg["index"] == 0 else "a district page")))


def pages_section(world, up, current=None):
    """A world published as several pages: each page as a card, the one being read marked."""
    return "<section><h2>Its pages <span>%d</span></h2><div class=\"grid\">%s</div></section>" % (
        len(world["pages"]), "".join(_page_card(pg, up, pg is current) for pg in world["pages"]))


def page_page(pg, nav=""):
    """A district page of a world published as several: its still with its live page a click away, what it draws,
    and the world's other pages."""
    world, row = pg["world"], pg["entry"]
    went = world["entry"]
    up = "../" * pg["path"].count("/")
    prop = licence_of(world) == dbm.PROPRIETARY
    still = row.get("still")
    title = row["title"]
    if not pg.get("live", True):
        stage = ('<div class="stage nostill">%s<p class="notice">Live view not built here: the scene of this '
                 'proprietary world is not in the public repository.</p></div>'
                 % ('<img src="%s" alt="%s, a still" width="1440" height="900">' % (e(still), e(title)) if still else ""))
        actions = []
    else:
        stage = ('<div class="stage%s" id="stage" data-src="live/index.html">%s<button type="button" class="play" '
                 'id="play"><span>Load the live page</span><small>drag to turn it · R replays the assembly · S shows it '
                 'solid</small></button></div>' % ("" if still else " nostill", '<img src="%s" alt="%s, a still" '
                                                   'width="1440" height="900">' % (e(still), e(title)) if still else ""))
        actions = ['<a class="btn primary" href="live/index.html" id="open">Open full screen</a>']
    actions.append('<a class="btn" href="%s%s">The whole world</a>' % (up, world["path"]))
    rows = [_row("World", '<a href="%s%s">%s</a>' % (up, world["path"], e(went.get("title") or world["id"]))),
            _row("Draws", e("%d of the world's placements%s" % (row.get("placements") or 0, ", as an overview (each "
                            "construct without its detail parts; a double-click opens it whole)"
                            if row.get("detail") == "overview" else ", at full detail"))),
            _row("Author", e(went.get("author") or "")),
            _row("Licence", ('<b class="prop">All rights reserved</b> (proprietary: <a href="%s/blob/main/database/'
                             'LICENSE-PROPRIETARY">licence</a>)' % REPO_URL) if prop else e(licence_of(world)))]
    record = ("<aside class=\"record\"><p class=\"crumbs\"><a href=\"%s\">Constructs</a> / <a href=\"%s%s\">%s</a></p>"
              "<h1>%s</h1>%s<div class=\"actions\">%s</div><dl class=\"rec\">%s</dl></aside>"
              % (up, up, world["path"], e(went.get("title") or world["id"]), e(title),
                 '<p class="notice">%s</p>' % e(PROPRIETARY_NOTE) if prop else "", "".join(actions), "".join(rows)))
    more = ["<section><h2>Notes</h2><p>%s</p></section>" % e(row["note"])] if row.get("note") else []
    more.append(pages_section(world, up, pg))
    body = ("<header class=\"top\"><div class=\"wrap\"><a class=\"mark\" href=\"%s\">Construct <b>database</b></a>"
            "<nav>%s<a href=\"%s\">All constructs</a></nav></div></header><main class=\"wrap\"><div class=\"entry\">%s%s"
            "</div>%s</main><footer class=\"wrap foot\">%s</footer>"
            % (up, nav.replace('href="', 'href="' + up) if nav else "", up, stage, record, "".join(more),
               e(PROPRIETARY_NOTE) if prop else "%s, a page of %s by %s, from the Construct database, %s." % (
                   e(title), e(went.get("title") or ""), e(went.get("author") or ""), e(licence_of(world)))))
    return _doc("%s, Construct database" % title, body, up, "%s: a page of %s, in the Construct database." % (
        title, went.get("title") or world["id"]), script=ENTRY_JS, robots="noai, noimageai" if prop else None)


def write_pages(recs, out, extras=None, nav="", failed=None):
    """Each record's page, stills and (an open entry's) scene, into out/db/."""
    extras, failed = extras or {}, failed or {}
    for rec in recs:
        dest = Path(out) / rec["path"]
        dest.mkdir(parents=True, exist_ok=True)
        _, _, names = _stills(rec)
        for n in names:
            shutil.copyfile(rec["folder"] / n, dest / n)
        for p in rec["entry"].get("photos") or []:
            if p.get("file") and (rec["folder"] / p["file"]).is_file():
                (dest / p["file"]).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(rec["folder"] / p["file"], dest / p["file"])
        if is_open(rec) and rec["kind"] != "world":
            shutil.copyfile(rec["folder"] / "scene.json", dest / "scene.json")
        (dest / "index.html").write_text(entry_page(rec, extras.get(rec["path"]), nav), encoding="utf-8")
        for pg in rec.get("pages") or []:   # a world's pages: each one's still, and a page for each but its own
            pdest = Path(out) / pg["path"]
            pdest.mkdir(parents=True, exist_ok=True)
            if pg["entry"].get("still") and (rec["folder"] / pg["entry"]["still"]).is_file():
                shutil.copyfile(rec["folder"] / pg["entry"]["still"], pdest / pg["entry"]["still"])
            if pg["index"]:
                (pdest / "index.html").write_text(page_page(pg, nav), encoding="utf-8")


def write_assets(out):
    (Path(out) / "assets").mkdir(parents=True, exist_ok=True)
    (Path(out) / "assets" / "db.css").write_text(CSS.lstrip(), encoding="utf-8")
    fav = Path(out) / "assets" / "favicon.svg"
    if not fav.is_file():
        fav.write_text(FAVICON, encoding="utf-8")


def redirect_page(target):
    """A page that has moved: it sends the reader on, keeping the query and the anchor (a construct page's view)."""
    t = e(target, quote=True)
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><title>Moved</title>"
            "<link rel=\"canonical\" href=\"%s\"><meta name=\"robots\" content=\"noindex\">"
            "<meta http-equiv=\"refresh\" content=\"0; url=%s\">"
            "<script>location.replace(%s + location.search + location.hash)</script></head>"
            "<body><p>This page has moved: <a href=\"%s\">%s</a>.</p></body></html>\n"
            % (t, t, json.dumps(target), t, t))


def main(db, out, pages=True, jobs=3, cache=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(out / "db", ignore_errors=True)
    recs = records(db)
    failed = build_live(recs, out, jobs, cache) if pages else {}
    write_assets(out)
    write_pages(recs, out, failed=failed)
    (out / "index.html").write_text(index_page(recs), encoding="utf-8")
    sys.stdout.write("wrote %s: %d entries%s\n" % (out / "index.html", len(recs),
                     ", %d pages failed to build" % len(failed) if failed else ""))
    return 1 if failed else 0


FAVICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" '
           'fill="#050205"/><g fill="none" stroke="#d16bd0" stroke-width="1.6" stroke-linejoin="round">'
           '<path d="M16 5 26 10.5v11L16 27 6 21.5v-11z"/><path d="M6 10.5 16 16l10-5.5M16 16v11" opacity=".7"/></g></svg>\n')

CSS = r"""
:root { color-scheme: dark; --bg: #07060a; --bg2: #0e0c13; --bg3: #15131c; --rule: #2b2735; --rule2: #1d1a25;
  --ink: #eeeaf3; --ink2: #b3abc0; --ink3: #8d859e; --accent: #d16bd0; --accent-ink: #eaa9e9; --accent-dim: #4d2752;
  --good: #40e0ff; --improve: #ffb84d; --outstanding: #73ff9e; --prop: #ffb3c7;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --sans: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --serif: "Iowan Old Style", "Palatino Linotype", Georgia, serif; --gut: clamp(16px, 3.2vw, 44px); --r: 4px; }
* { box-sizing: border-box; }
html, body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.55 var(--sans); }
a { color: var(--accent-ink); }
img { max-width: 100%; display: block; }
.wrap { max-width: 1440px; margin: 0 auto; padding: 0 var(--gut); }
header.top { position: sticky; top: 0; z-index: 10; background: rgba(7, 6, 10, .92); backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--rule); }
header.top .wrap { display: flex; align-items: center; gap: 16px; min-height: 54px; flex-wrap: wrap; }
.mark { font: 500 .78rem/1 var(--mono); letter-spacing: .28em; text-transform: uppercase; color: var(--ink); text-decoration: none; }
.mark b { color: var(--accent); font-weight: 500; }
header nav { margin-left: auto; display: flex; gap: 4px 16px; flex-wrap: wrap; font: .78rem/1.4 var(--mono); letter-spacing: .08em; }
header nav a { color: var(--ink2); text-decoration: none; padding: 6px 0; }
header nav a:hover, header nav a:focus-visible { color: var(--ink); }
.hero { padding: 40px 0 18px; }
h1 { font: 400 clamp(2.1rem, 1.4rem + 2.8vw, 3.8rem)/1.05 var(--serif); margin: 0 0 12px; }
.lead { color: var(--ink2); max-width: 68ch; margin: 0; font-size: 1.05rem; }
.controls { position: sticky; top: 54px; z-index: 9; background: rgba(7, 6, 10, .94); backdrop-filter: blur(8px);
  display: flex; flex-wrap: wrap; gap: 8px 10px; align-items: end; padding: 12px 0; border-bottom: 1px solid var(--rule2); }
.seg { display: inline-flex; border: 1px solid var(--rule); border-radius: var(--r); overflow: hidden; }
.seg button { background: transparent; color: var(--ink2); border: 0; padding: 10px 14px; font: .78rem var(--mono);
  letter-spacing: .08em; cursor: pointer; }
.seg button + button { border-left: 1px solid var(--rule); }
.seg button span { color: var(--ink3); margin-left: 4px; }
.seg button[aria-pressed=true] { color: var(--ink); background: var(--accent-dim); }
.seg button[aria-pressed=true] span { color: var(--accent-ink); }
input[type=search] { flex: 1 1 260px; min-width: 0; background: var(--bg2); border: 1px solid var(--rule); color: var(--ink);
  padding: 10px 12px; font: inherit; border-radius: var(--r); }
.sel { display: flex; flex-direction: column; gap: 2px; font: .66rem var(--mono); letter-spacing: .12em; text-transform: uppercase; color: var(--ink3); }
select { background: var(--bg2); border: 1px solid var(--rule); color: var(--ink); padding: 8px 8px; font: .82rem var(--sans);
  border-radius: var(--r); max-width: 15rem; }
input:focus-visible, select:focus-visible, button:focus-visible, a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.reset, .empty button { background: transparent; color: var(--accent-ink); border: 1px solid var(--rule); border-radius: var(--r);
  padding: 9px 12px; font: .78rem var(--mono); cursor: pointer; }
.count { color: var(--ink3); font: .78rem var(--mono); margin: 14px 0 0; }
.grp h2, main section h2 { font: 500 .78rem var(--mono); letter-spacing: .22em; text-transform: uppercase; color: var(--ink2);
  margin: 30px 0 12px; }
.grp h2 .n, main section h2 span { color: var(--ink3); margin-left: 6px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 14px; }
.flat .grp h2 { display: none; }
.flat .grp { display: contents; }
.flat #groups { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 14px; margin-top: 18px; }
.flat .grp .grid { display: contents; }
.card { display: flex; flex-direction: column; background: var(--bg2); border: 1px solid var(--rule); border-radius: var(--r);
  overflow: hidden; color: inherit; text-decoration: none; transition: border-color .14s, transform .14s; }
.card:hover, .card:focus-visible { border-color: var(--accent); transform: translateY(-2px); }
.card.here { border-color: var(--accent); }
.card .img { position: relative; aspect-ratio: 16 / 10; background: #000; border-bottom: 1px solid var(--rule2); }
.card .img img { width: 100%; height: 100%; object-fit: cover; }
.noimg { position: absolute; inset: 0; display: grid; place-items: center; color: var(--ink3); font: .7rem var(--mono);
  letter-spacing: .12em; text-transform: uppercase; background: repeating-linear-gradient(135deg, var(--bg2) 0 8px, var(--bg3) 8px 16px); }
.badges { position: absolute; left: 8px; top: 8px; right: 8px; display: flex; gap: 6px; flex-wrap: wrap; }
.badge { font: .62rem var(--mono); letter-spacing: .1em; text-transform: uppercase; padding: 3px 6px; border: 1px solid currentColor;
  border-radius: 2px; background: rgba(7, 6, 10, .8); color: var(--ink2); }
.b-prop { color: var(--prop); } .v-good { color: var(--good); } .v-improve { color: var(--improve); } .v-outstanding { color: var(--outstanding); }
.card .body { display: flex; flex-direction: column; gap: 3px; padding: 11px 13px 13px; }
.card .t { font-weight: 600; line-height: 1.3; }
.card .s { color: var(--ink2); font-size: .86rem; }
.card .m { color: var(--ink3); font: .74rem var(--mono); }
.card[hidden], .grp[hidden] { display: none !important; }
.empty { color: var(--ink2); padding: 28px 0; }
.foot { color: var(--ink3); font-size: .84rem; padding-top: 40px; padding-bottom: 40px; border-top: 1px solid var(--rule2); margin-top: 48px; }
.entry { display: grid; grid-template-columns: minmax(0, 1.75fr) minmax(300px, 1fr); gap: 22px; padding-top: 22px; align-items: start; }
.stage { position: relative; aspect-ratio: 16 / 10; background: #000; border: 1px solid var(--rule); border-radius: var(--r); overflow: hidden; }
.stage img { width: 100%; height: 100%; object-fit: cover; }
.stage iframe { position: absolute; inset: 0; width: 100%; height: 100%; border: 0; background: #000; }
.play { position: absolute; inset: auto 50% 50% auto; transform: translate(50%, 50%); display: flex; flex-direction: column; align-items: center;
  gap: 6px; background: rgba(7, 6, 10, .82); color: var(--ink); border: 1px solid var(--accent); border-radius: 999px;
  padding: 14px 26px; font: 600 1rem var(--sans); cursor: pointer; box-shadow: 0 0 40px rgba(209, 107, 208, .35); }
.play small { font: .68rem var(--mono); color: var(--ink2); font-weight: 400; }
.play:hover { background: var(--accent-dim); }
.stage.on .play, .stage.on img { display: none; }
.record h1 { font-size: clamp(1.7rem, 1.2rem + 1.6vw, 2.5rem); }
.crumbs { margin: 0 0 6px; font: .74rem var(--mono); color: var(--ink3); }
.crumbs a { color: var(--ink2); }
.notice { border: 1px solid var(--prop); color: var(--prop); background: rgba(255, 179, 199, .06); padding: 10px 12px;
  border-radius: var(--r); font-size: .88rem; margin: 0 0 12px; }
.actions { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 14px; }
.btn { display: inline-block; border: 1px solid var(--rule); color: var(--ink); text-decoration: none; border-radius: var(--r);
  padding: 8px 12px; font: .8rem var(--mono); }
.btn.primary { border-color: var(--accent); background: var(--accent-dim); }
.btn:hover { border-color: var(--accent); }
dl.rec { margin: 0; display: grid; gap: 0; }
dl.rec div { display: grid; grid-template-columns: 7.5rem 1fr; gap: 10px; padding: 7px 0; border-top: 1px solid var(--rule2); }
dt { color: var(--ink3); font: .74rem var(--mono); letter-spacing: .08em; text-transform: uppercase; padding-top: 2px; }
dd { margin: 0; color: var(--ink); font-size: .92rem; overflow-wrap: anywhere; }
b.prop { color: var(--prop); }
dl.scores { margin: 14px 0 0; display: grid; grid-template-columns: 1fr 1fr; gap: 4px 14px; }
dl.scores div { display: grid; grid-template-columns: 6.8rem 1fr; align-items: center; }
dl.scores dt { font-size: .66rem; }
dl.scores dd { display: flex; align-items: center; gap: 6px; font: .74rem var(--mono); color: var(--ink2); }
.bar { flex: 1; height: 5px; background: var(--bg3); border-radius: 3px; overflow: hidden; }
.bar i { display: block; height: 100%; background: var(--accent); }
main section p { max-width: 80ch; color: var(--ink2); }
ol.src { padding-left: 1.4em; color: var(--ink2); font-size: .9rem; max-width: 100ch; }
ol.src li { margin: 3px 0; overflow-wrap: anywhere; } ol.src span { color: var(--ink3); }
.stills, .photos { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.stills img, .photos img { border: 1px solid var(--rule); border-radius: var(--r); aspect-ratio: 16 / 10; object-fit: cover; width: 100%; height: auto; }
figure { margin: 0; } figcaption { font-size: .78rem; color: var(--ink3); margin-top: 4px; overflow-wrap: anywhere; }
figure.cited { border: 1px dashed var(--rule); border-radius: var(--r); padding: 10px; }
@media (max-width: 900px) {
  .entry { grid-template-columns: 1fr; }
  dl.scores { grid-template-columns: 1fr; }
}
@media (max-width: 640px) {
  .controls { position: static; }
  .sel { flex: 1 1 calc(50% - 10px); } select { max-width: none; width: 100%; }
  .seg { flex: 1 1 100%; } .seg button { flex: 1; }
  .grid, .flat #groups { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .card .body { padding: 8px 9px 10px; } .card .m { display: none; } .card .t { font-size: .9rem; }
  .play { padding: 10px 18px; font-size: .92rem; } .play small { display: none; }
  dl.rec div { grid-template-columns: 6.4rem 1fr; }
}
@media (prefers-reduced-motion: reduce) { .card { transition: none; } .card:hover { transform: none; } }
"""

INDEX_JS = r"""
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var cards = Array.prototype.slice.call(document.querySelectorAll('.card'));
  cards.forEach(function (c, i) { c._i = i; });
  var groups = Array.prototype.slice.call(document.querySelectorAll('.grp'));
  var main = document.querySelector('main');
  var box = document.createElement('div'); box.id = 'groups';
  groups[0].parentNode.insertBefore(box, groups[0]); groups.forEach(function (g) { box.appendChild(g); });
  var view = 'gallery', sels = ['group', 'licence', 'period', 'model', 'sort'];
  var p = new URLSearchParams(location.search);
  if (p.get('view') === 'all') view = 'all';
  if (p.get('q')) $('q').value = p.get('q');
  sels.forEach(function (k) { if (p.get(k)) $(k).value = p.get(k); });
  function words(s) { return s.toLowerCase().split(/\s+/).filter(Boolean); }
  function render() {
    var q = words($('q').value), f = {}, n = 0, sort = $('sort').value;
    sels.forEach(function (k) { f[k] = $(k).value; });
    document.querySelectorAll('.seg button').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.view === view); });
    cards.forEach(function (c) {
      var d = c.dataset, ok = view === 'all' ? true : d.featured === '1' && d.kind !== 'member';
      if (ok && view === 'all' && d.kind === 'member' && !q.length && f.group !== 'World members') ok = false;
      if (ok && f.group && d.group !== f.group) ok = false;
      if (ok && f.licence && d.licence !== f.licence) ok = false;
      if (ok && f.period && d.period !== f.period) ok = false;
      if (ok && f.model && d.models.split('|').indexOf(f.model) < 0) ok = false;
      if (ok && q.length) ok = q.every(function (w) { return d.text.indexOf(w) >= 0; });
      c.hidden = !ok; if (ok) n++;
    });
    main.classList.toggle('flat', !!sort);
    groups.forEach(function (g) {
      var grid = g.querySelector('.grid'), vis = grid.querySelectorAll('.card:not([hidden])').length;
      g.hidden = !vis; g.querySelector('.n').textContent = vis;
    });
    var order = cards.slice();
    if (sort === 'az') order.sort(function (a, b) { return a.dataset.title.localeCompare(b.dataset.title); });
    else if (sort === 'new') order.sort(function (a, b) { return b.dataset.added.localeCompare(a.dataset.added) || a._i - b._i; });
    else if (sort === 'old') order.sort(function (a, b) {
      var x = a.dataset.from === '' ? 1e9 : +a.dataset.from, y = b.dataset.from === '' ? 1e9 : +b.dataset.from; return x - y || a._i - b._i; });
    else order.sort(function (a, b) { return a._i - b._i; });
    order.forEach(function (c, i) { c.style.order = i; });
    $('count').textContent = n + (n === 1 ? ' construct' : ' constructs') + (view === 'gallery' ? ' in the gallery' : ' in the database');
    $('empty').hidden = n > 0;
    var any = q.length || sels.some(function (k) { return f[k]; });
    $('reset').hidden = !any;
    var u = new URLSearchParams();
    if (view === 'all') u.set('view', 'all');
    if ($('q').value) u.set('q', $('q').value);
    sels.forEach(function (k) { if (f[k]) u.set(k, f[k]); });
    history.replaceState(null, '', (u.toString() ? '?' + u : location.pathname) + location.hash);
  }
  function reset() { $('q').value = ''; sels.forEach(function (k) { $(k).value = ''; }); render(); $('q').focus(); }
  document.querySelectorAll('.seg button').forEach(function (b) { b.onclick = function () { view = b.dataset.view; render(); }; });
  $('q').addEventListener('input', render);
  sels.forEach(function (k) { $(k).addEventListener('change', render); });
  $('reset').onclick = reset; $('reset2').onclick = reset;
  document.addEventListener('keydown', function (ev) {
    if (ev.key === '/' && document.activeElement !== $('q')) { ev.preventDefault(); $('q').focus(); }
    else if (ev.key === 'Escape' && document.activeElement === $('q')) { $('q').value = ''; render(); }
  });
  render();
})();
"""

ENTRY_JS = r"""
(function () {
  var stage = document.getElementById('stage'), play = document.getElementById('play');
  if (!stage || !play) return;
  function load() {
    if (stage.classList.contains('on')) return;
    var f = document.createElement('iframe');
    f.src = stage.dataset.src; f.title = 'The live construct'; f.allow = 'fullscreen';
    f.setAttribute('allowfullscreen', '');
    stage.appendChild(f); stage.classList.add('on'); f.focus();
  }
  play.onclick = load;
  document.addEventListener('keydown', function (ev) {
    if (ev.target === document.body && (ev.key === 'l' || ev.key === 'L')) load();
  });
  if (location.hash === '#live') load();
})();
"""
