"""Build the examples gallery as a static site (for the gh-pages branch, served from its root).

    python3 scripts/build_site.py --out site --films DIR      # build the site into ./site
    python3 scripts/build_site.py --out site --no-films      # the same, without the film section
    python3 scripts/build_site.py --out site --films DIR --no-kits   # without the model kits (they take minutes)
    python3 scripts/build_site.py --set-url OWNER/REPO       # move every link to another repository
    python3 scripts/build_site.py --world-thumbs            # render the missing thumbnails of the worlds' own constructs

Every example in examples/ (listed in examples/examples.json) is compiled with this checkout's
compiler into a self-contained construct.html, beside its hero image and its own page. The films
(examples/films.json, their scenes in examples/films/) get a page each, with the video, its poster
and the live construct. The videos are not in the repository: they come from --films DIR, a folder
holding the files films.json names, and go only into the built site. The pictures (each example's
hero.jpg and thumb.jpg, each film's poster.jpg) are framed close to the construct by
scripts/gallery_images.py. "Beyond objects" (examples/beyond.json) lists pages made with Construct
that are more than one construct: each folder is published as it is, beside the construct built from
its scene, and keeps its own licence. The model kits (examples/kits.json) are made from their examples'
scenes, plans and paints with `construct kit`; each publishes its 3D guide and its booklet. The site uses
relative links only and needs no server code; the constructs load nothing from other hosts (a "beyond"
page may, as its README says).

The public addresses come from OWNER and REPO below and nowhere else: `--set-url` rewrites them
here and in the documents that link to the site.
"""

import argparse
import html
import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import database_site  # noqa: E402  (the database's entry pages and the browsing page: the site's constructs)

OWNER = "rtmandreyev"
REPO = "construct"
SITE_URL = "https://%s.github.io/%s/" % (OWNER, REPO)
REPO_URL = "https://github.com/%s/%s" % (OWNER, REPO)
KIT_ZIP = REPO_URL + "/releases/latest/download/construct-kit-%s.zip"   # scripts/build_kit_zips.py, on each release

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
LINKED = ["README.md", "PUBLISHING.md", "examples/README.md"]  # documents that link to the site, and docs/**/*.md
FILM_MAX_MB = 25  # a film larger than this is refused: re-encode it (see docs/FILM.md)

# a wireframe cube in the site's accent, on its ground
FAVICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" '
           'fill="#050205"/><g fill="none" stroke="#d16bd0" stroke-width="1.6" stroke-linejoin="round">'
           '<path d="M16 5 26 10.5v11L16 27 6 21.5v-11z"/><path d="M6 10.5 16 16l10-5.5M16 16v11" opacity=".7"/></g></svg>\n')

CSS = """
:root { color-scheme: dark; --bg: #050205; --panel: #0e0810; --line: #2a1d30; --ink: #f1e9f7; --dim: #a597b3;
        --accent: #d16bd0; --glow: rgba(209, 107, 208, .35); }
* { box-sizing: border-box; }
html, body { margin: 0; background: var(--bg); color: var(--ink);
             font: 16px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
a { color: var(--ink); }
a:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
header.site { padding: 48px 24px 24px; max-width: 1680px; margin: 0 auto; }
header.site p, header.site h1 { max-width: 900px; }
header.site .eyebrow { letter-spacing: .22em; font-size: 12px; color: var(--accent); text-transform: uppercase; }
header.site h1 { font-size: clamp(30px, 5vw, 48px); line-height: 1.1; margin: 10px 0 12px; font-weight: 650; }
header.site p { color: var(--dim); max-width: 760px; margin: 0 0 18px; }
.links { display: flex; flex-wrap: wrap; gap: 10px; }
.button { display: inline-block; padding: 9px 16px; border: 1px solid var(--line); border-radius: 999px;
          text-decoration: none; font-size: 14px; background: var(--panel); }
.button:hover { border-color: var(--accent); box-shadow: 0 0 18px var(--glow); }
main { max-width: 1680px; margin: 0 auto; padding: 0 24px 64px; }
.grid { display: grid; grid-template-columns: 1fr; gap: 18px; }
.grid > * { min-width: 0; }
h1, h2, p, .button { overflow-wrap: anywhere; }
@media (min-width: 700px) { .grid { grid-template-columns: repeat(2, 1fr); } }
@media (min-width: 1100px) { .grid { grid-template-columns: repeat(3, 1fr); } }
@media (min-width: 1700px) { .grid { grid-template-columns: repeat(4, 1fr); } }
@media (min-width: 1100px) { section.films .grid { grid-template-columns: repeat(3, 1fr); } }
@media (max-width: 480px) { header.site, main { padding-left: 16px; padding-right: 16px; } }
.card { display: block; text-decoration: none; background: var(--panel); border: 1px solid var(--line);
        border-radius: 14px; overflow: hidden; transition: border-color .15s, box-shadow .15s, transform .15s; }
.card:hover { border-color: var(--accent); box-shadow: 0 0 26px var(--glow); transform: translateY(-2px); }
.card img { display: block; width: 100%; height: auto; aspect-ratio: 16 / 10; object-fit: contain; background: #050205; }
.card .body { padding: 9px 13px 11px; }
.card h2 { font-size: 16px; margin: 0 0 2px; font-weight: 600; }
.card .prov { font-size: 12.5px; color: var(--dim); margin: 0; }
footer.site { max-width: 1680px; margin: 0 auto; padding: 24px 24px 48px; color: var(--dim); font-size: 13px;
              border-top: 1px solid var(--line); }
.viewer { display: flex; flex-direction: column; min-height: 100vh; }
.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px; padding: 12px 20px;
       border-bottom: 1px solid var(--line); background: var(--panel); }
.bar h1 { font-size: 18px; margin: 0; font-weight: 600; }
.bar .prov { color: var(--dim); font-size: 13px; margin: 0; flex: 1 1 260px; }
.bar nav { display: flex; gap: 8px; flex-wrap: wrap; }
.stage { position: relative; flex: 1 1 auto; min-height: 62vh; background: #000; }
.stage iframe { position: absolute; inset: 0; width: 100%; height: 100%; border: 0; }
.hint { padding: 10px 20px 18px; color: var(--dim); font-size: 13px; }
.viewer > .credit { padding: 12px 20px 22px; color: var(--dim); font-size: 12.5px; margin: 0; }
.with-legend { display: flex; flex-direction: column; flex: 1 1 auto; }
.legend { display: grid; gap: 11px; align-content: start; padding: 16px 20px; border-top: 1px solid var(--line);
          font-size: 12px; line-height: 1.5; color: var(--dim); }
.legend div { display: grid; grid-template-columns: 26px 1fr; gap: 10px; align-items: start; }
.legend svg { margin-top: 3px; }
.legend b { color: var(--ink); font-weight: 500; }
@media (min-width: 1000px) { .with-legend { flex-direction: row; } .with-legend .stage { flex: 1 1 auto; }
  .legend { width: 300px; flex: 0 0 300px; border-top: 0; border-left: 1px solid var(--line); padding: 22px 22px; } }
.hint kbd { border: 1px solid var(--line); border-radius: 4px; padding: 0 5px; font-size: 12px; color: var(--ink); }
h2.section { font-size: 22px; font-weight: 620; margin: 8px 0 6px; }
p.section { color: var(--dim); max-width: 760px; margin: 0 0 16px; }
section.films { margin-bottom: 44px; }
section.beyond { margin-top: 44px; }
.card.film { cursor: default; }
.card.film:hover { transform: none; }
.card h2 a { text-decoration: none; }
.card h2 a:hover { text-decoration: underline; }
.card .credit { font-size: 12.5px; color: var(--dim); margin: 4px 0 0; }
.card .choose { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.card .choose .button { font-size: 13px; padding: 7px 13px; }
.button.primary { border-color: var(--accent); }
.film-view { width: 100%; max-width: 1400px; margin: 0 auto; padding: 18px 24px 0; }
.tabs { display: flex; flex-wrap: wrap; gap: 10px; margin: 0 0 14px; }
.tabs input { position: absolute; opacity: 0; pointer-events: none; }
.tabs label { padding: 10px 18px; border: 1px solid var(--line); border-radius: 999px; background: var(--panel);
              cursor: pointer; font-size: 15px; }
.tabs label:hover { border-color: var(--accent); }
.tabs input:focus-visible + label { outline: 2px solid var(--accent); outline-offset: 3px; }
#watch:checked + label, #live:checked + label { border-color: var(--accent); box-shadow: 0 0 18px var(--glow); }
.pane { display: none; width: 100%; }
#watch:checked ~ .panes .pane.film, #live:checked ~ .panes .pane.live { display: block; }
.pane video { display: block; width: 100%; aspect-ratio: 16 / 9; background: #000; border-radius: 12px; }
.pane .stage { min-height: 0; aspect-ratio: 16 / 9; border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
.pane .hint { padding: 10px 0 0; }
.why { color: var(--dim); font-size: 14px; max-width: 820px; margin: 16px 0 28px; }
section.part { margin: 8px 0 56px; }
section.part .eyebrow, header.site .eyebrow { letter-spacing: .22em; font-size: 12px; color: var(--accent); text-transform: uppercase; }
header.site h1 em { font-style: normal; color: var(--accent); }
.part-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 18px; }
/* the constructs in the page's own flow: no scroller inside the page, so the wheel always scrolls the page */
.shelf { padding: 4px 0 8px; border-top: 1px solid var(--line); }
.shelf .grid { padding-top: 14px; }
@media (min-width: 1100px) { .shelf .grid { grid-template-columns: repeat(3, 1fr); } }
.shelf-count { color: var(--dim); font-size: 13px; margin: 10px 0 0; }
p.world-line { color: var(--dim); font-size: 14px; line-height: 1.5; margin: 6px 0 12px; }
main img.hero { width: 100%; height: auto; border-radius: 12px; display: block; margin: 8px 0 18px; }
main p.section kbd { border: 1px solid var(--line); border-radius: 4px; padding: 0 5px; font-size: 12px; color: var(--ink); }
.part p.section kbd { border: 1px solid var(--line); border-radius: 4px; padding: 0 5px; font-size: 12px; color: var(--ink); }
.feature { display: grid; grid-template-columns: 1fr; gap: 22px; align-items: center; background: var(--panel);
           border: 1px solid var(--line); border-radius: 16px; overflow: hidden; }
.feature-img img { display: block; width: 100%; height: auto; }
.feature-text { padding: 4px 22px 22px; }
.feature-text p { color: var(--dim); margin: 0 0 12px; }
.feature-text .credit { font-size: 13px; }
.steps { margin: 0 0 14px; padding-left: 20px; color: var(--dim); }
.steps li { margin: 4px 0; } .steps b { color: var(--ink); font-weight: 600; }
@media (min-width: 1000px) { .feature { grid-template-columns: 1.5fr 1fr; } .feature-text { padding: 22px 26px 22px 0; } }
@media (min-width: 900px) { .grid.models { grid-template-columns: repeat(3, 1fr); } }
.feature.live { margin: 8px 0 34px; }
.feature .kind { letter-spacing: .18em; font-size: 11px; color: var(--accent); text-transform: uppercase; margin-bottom: 6px; }
.feature h3 { margin: 0 0 10px; font-size: 22px; }
h3.sub { margin: 6px 0 4px; font-size: 18px; }
@media (max-width: 600px) { .part-head { align-items: flex-start; } }
/* a world's own constructs, below it: the gallery's cards, smaller */
section.made { margin: 34px 0 0; padding-top: 18px; border-top: 1px solid var(--line); }
.grid.compact { grid-template-columns: repeat(2, 1fr); gap: 12px; }
@media (min-width: 700px) { .grid.compact { grid-template-columns: repeat(3, 1fr); } }
@media (min-width: 1000px) { .grid.compact { grid-template-columns: repeat(4, 1fr); } }
@media (min-width: 1300px) { .grid.compact { grid-template-columns: repeat(5, 1fr); } }
@media (min-width: 1700px) { .grid.compact { grid-template-columns: repeat(6, 1fr); } }
.grid.compact .card { border-radius: 10px; }
.grid.compact .card .body { padding: 7px 10px 9px; }
.grid.compact .card h2 { font-size: 13.5px; line-height: 1.3; }
.grid.compact .card .prov { font-size: 12px; }
p.also { color: var(--dim); font-size: 14px; margin: 18px 0 0; }
"""


def _load_examples():
    return json.loads((EXAMPLES / "examples.json").read_text(encoding="utf-8"))["examples"]


def _load_films():
    path = EXAMPLES / "films.json"
    return json.loads(path.read_text(encoding="utf-8"))["films"] if path.exists() else []


def _load_beyond():
    path = EXAMPLES / "beyond.json"
    return json.loads(path.read_text(encoding="utf-8"))["beyond"] if path.exists() else []


WORLDS_ORDER = ["dresden-neumarkt", "rain-harbour", "stortorget", "villa-savoye-lived-in", "the-shed",
                "a-street-of-landmarks", "kestrel-at-saturn"]


def _load_worlds():
    """The worlds that ship (examples/worlds/<slug>/world.json): Dresden first, then the two from a picture."""
    found = {p.parent.name: p.parent for p in (EXAMPLES / "worlds").glob("*/world.json")}
    order = [s for s in WORLDS_ORDER if s in found] + sorted(s for s in found if s not in WORLDS_ORDER)
    out = []
    for slug in order:
        doc = json.loads((found[slug] / "world.json").read_text(encoding="utf-8"))
        crit = (doc.get("authoring") or {}).get("critic") or {}
        placed = {}
        for p in doc["placements"]:
            placed[p["construct"]] = placed.get(p["construct"], 0) + 1
        out.append({"slug": slug, "title": doc["title"], "summary": doc.get("summary", ""),
                    "placements": len(doc["placements"]),
                    "constructs": len(placed),
                    "rounds": len((doc.get("authoring") or {}).get("rounds") or []), "verdict": crit.get("verdict"),
                    "readme": (found[slug] / "README.md").exists(),
                    "own": _own_constructs(found[slug], placed), "gallery": [c for c in placed if "/" not in c]})
    return out


def _own_constructs(src, placed):
    """A world's own constructs, made for it (constructs/<name>/scene.json beside its world.json): each one's
    name, title (its scene's) and how many times the world places it, in the order the world first places them."""
    found = {p.parent.name: p for p in sorted(src.glob("constructs/*/scene.json"))}
    order = [c.split("/")[1] for c in placed if c.startswith("constructs/") and c.split("/")[1] in found]
    order += [name for name in found if name not in order]
    return [{"name": name, "title": json.loads(found[name].read_text(encoding="utf-8"))["title"],
             "placed": placed.get("constructs/%s/scene.json" % name, 0)} for name in order]


def _load_kits():
    path = EXAMPLES / "kits.json"
    return json.loads(path.read_text(encoding="utf-8"))["kits"] if path.exists() else []


WHY_FILM = ("Why a film? The film carries the music and plays the long, music-shaped assembly exactly as it was "
            "rendered. The live construct is the construct itself, to orbit, replay and read; but a page doesn't play "
            "the track, so to see the music driving the build, watch the film.")


def provenance(ex):
    """The one line every card, page and README carries: the mode and the model."""
    return "%s, %s" % (ex["mode"], ex["model"])


OG_HERO = ROOT / "docs" / "media" / "marketplace" / "hero.jpg"   # the index's link preview (2400 x 1200, 2:1)


def jpeg_size(path):
    """A JPEG's (width, height) from its frame header, or None."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


def social(title, description, path, image=None, size=None):
    """Link-preview tags (Open Graph and Twitter) for a page at SITE_URL + path. A platform ignores a relative
    picture, so `image` (a path in the site) is made absolute; with none, no picture is named."""
    e = lambda v: html.escape(str(v), quote=True)
    tags = [("property", "og:site_name", "Construct"), ("property", "og:type", "website"),
            ("property", "og:title", title), ("property", "og:description", description),
            ("property", "og:url", SITE_URL + path), ("name", "twitter:card", "summary_large_image" if image else "summary"),
            ("name", "twitter:title", title), ("name", "twitter:description", description)]
    if image:
        url = SITE_URL + image
        tags += [("property", "og:image", url)]
        if size:
            tags += [("property", "og:image:width", size[0]), ("property", "og:image:height", size[1])]
        tags += [("property", "og:image:alt", title), ("name", "twitter:image", url)]
    return "".join("<meta %s=\"%s\" content=\"%s\">\n" % (k, n, e(v)) for k, n, v in tags)


def one_line(text, limit=200):
    """The first sentence of a description, at most `limit` characters (cut at a word)."""
    text = " ".join(str(text or "").split())
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    text = m.group(1) if m and len(m.group(1)) >= 40 else text
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _page(title, body, depth, description, og=None):
    """A gallery page; `og` = {"path": its path in the site, "image": a picture's path in the site, "size": (w, h)}
    adds its link preview."""
    up = "../" * depth
    preview = social(title, description, og["path"], og.get("image"), og.get("size")) if og else ""
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>%s</title>\n<meta name=\"description\" content=\"%s\">\n%s"
            "<link rel=\"icon\" href=\"%sassets/favicon.svg\" type=\"image/svg+xml\">\n"
            "<link rel=\"stylesheet\" href=\"%sassets/site.css\">\n</head>\n<body>\n%s\n</body>\n</html>\n"
            % (html.escape(title), html.escape(description), preview, up, up, body))


def _beyond_buttons(b):
    """A "beyond" card's buttons: its own (label, path in its folder), or the live model and its construct."""
    buttons = b.get("buttons") or [["Open the live model", ""], ["The construct", "construct.html?rounds=0"]]
    return "".join("<a class=\"button%s\" href=\"examples/%s/%s\">%s</a>" % (" primary" if i == 0 else "", b["slug"],
                                                                         html.escape(href), html.escape(label))
                   for i, (label, href) in enumerate(buttons))


def index_page(examples, films=(), beyond=(), kits=(), worlds=(), og=None):
    """The landing page, in five parts: the full pipeline (from a hologram to a finished 3D model), the
    constructs (a compact scroller), model kits, film mode, and models come alive (a live simulation, then
    recorded runs). A part with nothing in it is left out."""
    kit_cards = [
        "<div class=\"card film\"><a href=\"examples/%s/kit/assembly.html\"><img src=\"examples/%s/kit-thumb.jpg\" "
        "alt=\"%s as a model kit, its 3D guide\" loading=\"lazy\" width=\"1200\" height=\"750\"></a><div class=\"body\">"
        "<h2><a href=\"examples/%s/kit/assembly.html\">%s</a></h2><p class=\"prov\">kit: %s, %d pieces, %d steps</p>"
        "<div class=\"choose\"><a class=\"button primary\" href=\"examples/%s/kit/assembly.html\">The kit in 3D</a>"
        "<a class=\"button\" href=\"examples/%s/kit/booklet.html\">The booklet</a>"
        "%s</div></div></div>"
        % (k["slug"], k["slug"], html.escape(k["title"]), k["slug"], html.escape(k["title"]), html.escape(k["scale"]),
           k["pieces"], k["steps"], k["slug"], k["slug"], "<a class=\"button\" href=\"%s\">Plates to print (.zip)</a>"
           % (KIT_ZIP % k["slug"]) if k.get("open", True) else "")
        for k in kits]
    number = iter(range(4 if worlds else 3, 7))
    world_cards = [
        "<div class=\"card film\"><a href=\"worlds/%s/\"><img src=\"worlds/%s/thumb.jpg\" alt=\"%s, a world of "
        "constructs\" loading=\"lazy\" width=\"1200\" height=\"750\"></a><div class=\"body\"><h2><a href=\"worlds/%s/\">%s"
        "</a></h2><p class=\"prov\">world: %d constructs, placed %d times%s</p>%s<p class=\"world-line\">%s</p>"
        "<div class=\"choose\"><a class=\"button primary\" href=\"worlds/%s/\">Open the world</a>%s</div></div></div>"
        % (w["slug"], w["slug"], html.escape(w["title"]), w["slug"], html.escape(w["title"]), w["constructs"],
           w["placements"], (", %d world rounds, %s" % (w["rounds"], w["verdict"])) if w["rounds"] and w["verdict"] else "",
           ("<p class=\"prov\"><a href=\"worlds/%s/#constructs\">%d construct%s made for it</a></p>"
            % (w["slug"], len(w["own"]), "" if len(w["own"]) == 1 else "s")) if w.get("own") else "",
           html.escape(w["summary"][:220] + ("…" if len(w["summary"]) > 220 else "")), w["slug"],
           ("<a class=\"button\" href=\"%s/tree/main/examples/worlds/%s\">How it was made</a>" % (REPO_URL, w["slug"]))
           if w["readme"] else "")
        for w in worlds]
    world_part = ("<section class=\"part films\" id=\"worlds\"><div class=\"eyebrow\">3. Worlds</div>"
                  "<h2 class=\"section\">Whole constructs, together in one place</h2><p class=\"section\">A world places "
                  "constructs at their real sizes, each still itself: its parts, its record, its joints. Two were made in "
                  "Hermes from a single picture each, in masterpiece rounds; the rest from the constructs above. "
                  "<a href=\"%s/blob/main/docs/for/worlds-walkthrough.md\">Worlds, step by step</a>.</p>"
                  "<div class=\"grid\">\n%s\n</div></section>" % (REPO_URL, "\n".join(world_cards))) if worlds else ""
    kit_part = ("<section class=\"part films\" id=\"kits\"><div class=\"eyebrow\">%d. Model kits</div>"
                "<h2 class=\"section\">A construct as a kit to print, glue and paint</h2><p class=\"section\">Each "
                "kit's steps in 3D, each piece dropping into place in its paint, its booklet, to print, as a kit "
                "sheet draws it, and its plates for your slicer. Made and checked by software and AI critics; none has yet been built by a person. "
                "<a href=\"%s/blob/main/docs/PRINTING.md#a-kit-revell-style\">Model kits</a>.</p>"
                "<div class=\"grid\">\n%s\n</div></section>" % (next(number), REPO_URL, "\n".join(kit_cards))) if kits else ""
    film_cards = [
        "<div class=\"card film\"><a href=\"films/%s/\"><img src=\"films/%s/poster.jpg\" alt=\"%s, the finished construct "
        "of its film\" loading=\"lazy\" width=\"1200\" height=\"750\"></a><div class=\"body\"><h2><a href=\"films/%s/\">%s</a>"
        "</h2><p class=\"prov\">film: %s</p><div class=\"choose\"><a class=\"button primary\" href=\"films/%s/\">Open the live "
        "construct</a><a class=\"button\" href=\"films/%s/#film\">Watch the film</a></div></div></div>"
        % (f["slug"], f["slug"], html.escape(f["title"]), f["slug"], html.escape(f["title"]),
           html.escape("%s, %s" % (f["mode"], f["model"])), f["slug"], f["slug"])
        for f in films]
    cards = [
        "<a class=\"card\" href=\"examples/%s/\"><img src=\"examples/%s/thumb.jpg\" alt=\"%s, a holographic construct\" "
        "loading=\"lazy\" width=\"1200\" height=\"750\"><div class=\"body\"><h2>%s</h2><p class=\"prov\">%s</p></div></a>"
        % (e["slug"], e["slug"], html.escape(e["title"]), html.escape(e["title"]), html.escape(provenance(e)))
        for e in examples]
    shelf = ("<section class=\"part\" id=\"constructs\"><div class=\"part-head\"><div><div class=\"eyebrow\">2. Constructs"
             "</div><h2 class=\"section\">Anything you can describe</h2><p class=\"section\">Each made by an AI agent from "
             "a description, in fast or masterpiece mode. Open one to watch it build itself; drag to turn it, "
             "<kbd>R</kbd> replays the assembly, <kbd>P</kbd> shows how each part is known, <kbd>S</kbd> shows it as a "
             "solid.</p></div></div>"
             "<div class=\"shelf\" id=\"shelf\"><div class=\"grid\">\n%s\n</div></div>"
             "<p class=\"shelf-count\">%d constructs</p></section>"
             % ("\n".join(cards), len(examples)))
    film_part = ("<section class=\"part films\" id=\"films\"><div class=\"eyebrow\">%d. Film mode</div>"
                 "<h2 class=\"section\">Constructs that assemble to music</h2><p class=\"section\">A construct can "
                 "assemble across a whole piece of music: the build pauses, surges and flares with it, and you get a "
                 "video with the music in it. Each opens on its live construct; the film is one click away. "
                 "<a href=\"%s/blob/main/docs/FILM.md\">Film mode</a>.</p>"
                 "<div class=\"grid\">\n%s\n</div></section>" % (next(number), REPO_URL, "\n".join(film_cards))) if films else ""
    pipe = [b for b in beyond if b.get("section") == "pipeline"]
    models = [b for b in beyond if b.get("section") != "pipeline"]
    live = [b for b in models if b.get("kind") == "simulation"]
    recorded = [b for b in models if b.get("kind") != "simulation"]
    pipeline = "".join(
        "<section class=\"part\" id=\"pipeline\"><div class=\"eyebrow\">1. The full pipeline</div>"
        "<h2 class=\"section\">From light to a finished 3D model</h2>"
        "<div class=\"feature\"><a class=\"feature-img\" href=\"examples/%s/\"><img src=\"examples/%s/hero.jpg\" alt=\"%s\" "
        "loading=\"lazy\" width=\"1440\" height=\"900\"></a><div class=\"feature-text\">"
        "<p>Every construct is also a 3D model. What the agent wrote (named parts in metres, joints, the order "
        "they assemble in) exports as one glTF file, and a material map finishes it.</p>"
        "<ol class=\"steps\"><li><b>Hologram.</b> Lines of light, as the agent built it.</li>"
        "<li><b>Plain model.</b> Every part a solid, named object; joints that open.</li>"
        "<li><b>Finished.</b> Paint, chrome, glass, wood: one map per object, kept beside it.</li></ol>"
        "<p>The page shows four gallery constructs as their exported files: the Land Cruiser FJ62, the James Webb "
        "Space Telescope, the Revox A77 and the MiniFreak. Slide each from hologram to plain to finished, open "
        "its joints, take it apart, and download it.</p>"
        "<p class=\"credit\">%s</p><div class=\"choose\"><a class=\"button primary\" href=\"examples/%s/\">See the four "
        "models in 3D</a><a class=\"button\" href=\"examples/%s/fj62.glb\">Download the FJ62 (.glb)</a>"
        "<a class=\"button\" href=\"%s/blob/main/hosts/blender/README.md\">Blender add-on</a>"
        "<a class=\"button\" href=\"%s/blob/main/docs/EXPORT.md\">3D export</a></div></div></div></section>"
        % (b["slug"], b["slug"], html.escape(b["title"]), html.escape(b["credit"]), b["slug"], b["slug"], REPO_URL, REPO_URL)
        for b in pipe)
    live_features = "".join(
        "<div class=\"feature live\"><a class=\"feature-img\" href=\"examples/%s/\"><img src=\"examples/%s/hero.jpg\" "
        "alt=\"%s running in the browser\" loading=\"lazy\" width=\"1440\" height=\"900\"></a><div class=\"feature-text\">"
        "<div class=\"kind\">A live simulation</div><h3>%s</h3>"
        "<p>The model itself runs on the page: rebuilt rule for rule in JavaScript, so you can build new networks, "
        "change the settings, run it tick by tick and compare a hundred runs with NetLogo's own, while the "
        "construct grows with the run.</p><p class=\"credit\">%s</p><div class=\"choose\">"
        "<a class=\"button primary\" href=\"examples/%s/\">Run the simulation</a>"
        "<a class=\"button\" href=\"examples/%s/construct.html?rounds=0\">The construct</a></div></div></div>"
        % (b["slug"], b["slug"], html.escape(b["title"]), html.escape(b["title"]), html.escape(b["credit"]),
           b["slug"], b["slug"])
        for b in live)
    model_cards = "\n".join(
        "<div class=\"card film\"><a href=\"examples/%s/\"><img src=\"examples/%s/thumb.jpg\" alt=\"%s, a construct of a "
        "model's run\" loading=\"lazy\" width=\"1200\" height=\"750\"></a><div class=\"body\"><h2><a href=\"examples/%s/\">%s</a>"
        "</h2><p class=\"prov\">%s</p><p class=\"credit\">%s</p><div class=\"choose\">%s</div></div></div>"
        % (b["slug"], b["slug"], html.escape(b["title"]), b["slug"], html.escape(b["title"]), html.escape(b["line"]),
           html.escape(b["credit"] + (", art direction: %s" % b["art"] if b.get("art") else "")), _beyond_buttons(b))
        for b in recorded)
    alive = ("<section class=\"part\" id=\"models\"><div class=\"eyebrow\">%d. Models come alive</div>"
             "<h2 class=\"section\">Agent-based models, two ways</h2><p class=\"section\">A NetLogo model can come "
             "into Construct as a live simulation you run on the page, or as one recorded run, drawn with time as "
             "height.</p>%s"
             "<h3 class=\"sub\">Recorded runs, drawn by the bridge</h3><p class=\"section\">No simulation runs on "
             "these pages. Each is one run, recorded in NetLogo by Construct's bridge and drawn from the "
             "recording, so its assembly replays the run; the data comes from the run, never from an AI. An AI "
             "art-direction pass adds the labels and milestones on top, and a data lock keeps it off the data. "
             "<a href=\"%s/blob/main/docs/NETLOGO.md\">The NetLogo bridge</a>.</p>"
             "<div class=\"grid models\">\n%s\n</div></section>" % (next(number), live_features, REPO_URL, model_cards)) if models else ""
    body = ("<header class=\"site\"><div class=\"eyebrow\">Construct examples</div>"
            "<h1>Describe a thing. Get a hologram, <em>a 3D model and its parts</em>.</h1>"
            "<p>Construct lets any AI agent build an animated holographic model of a thing from a description, and "
            "takes it further: into Blender and game engines as a 3D model with working parts, or, for a "
            "simulation, a model's whole run drawn in time.</p>"
            "<div class=\"links\"><a class=\"button\" href=\"%s\">Construct on GitHub</a>"
            "<a class=\"button\" href=\"#pipeline\">The full pipeline</a><a class=\"button\" href=\"#constructs\">"
            "Constructs</a>%s%s%s<a class=\"button\" href=\"#models\">Models come alive</a>"
            "<a class=\"button\" href=\"%s/blob/main/docs/HOW-IT-IS-MADE.md\">How they are made</a></div></header>"
            "<main>%s%s%s%s%s%s</main>"
            "<footer class=\"site\">Construct is Apache-2.0 licensed; its Blender add-on is GPL-3.0-or-later. Product and "
            "place names belong to their owners; each construct of a real thing is an independent reconstruction "
            "from public references, not an official model. %s"
            "<a href=\"%s\">Source and documentation</a>.</footer>"
            % (REPO_URL, "<a class=\"button\" href=\"#worlds\">Worlds</a>" if worlds else "",
               "<a class=\"button\" href=\"#kits\">Model kits</a>" if kits else "",
               "<a class=\"button\" href=\"#films\">Film mode</a>" if film_part else "",
               REPO_URL, pipeline, shelf, world_part, kit_part, film_part, alive,
               "The pages under Models come alive keep their own licences, given on each. " if models else "",
               REPO_URL))
    return _page("Construct examples", body, 0, INDEX_DESCRIPTION, og)


NAV = ('<a href="tour.html">Tour</a><a href="tour.html#worlds">Worlds</a><a href="tour.html#films">Films</a>'
       '<a href="tour.html#kits">Kits</a><a href="tour.html#models">Models come alive</a>')
# the landing page's old sections live in the tour now: an old link to one of them goes there
OLD_ANCHORS = ("<script>(function () { var h = location.hash; if (['#pipeline', '#worlds', '#kits', '#films', "
               "'#models'].indexOf(h) >= 0) location.replace('tour.html' + h); })();</script>\n")

INDEX_DESCRIPTION = ("Holographic constructs built by AI agents, the 3D models they export, and agent-based models "
                     "drawn in time.")


def _placed(n):
    return "placed once" if n == 1 else "placed %d times" % n if n else "not placed"


def _world_constructs(w, examples=(), thumbs=None):
    """The part of a world's page below the world: the constructs made for it (a compact grid, each card
    opening its own page under constructs/), then the gallery constructs it places, linked to their pages.
    `thumbs`: the names whose thumb.jpg exists (None: all); a card without one shows its title only."""
    titles = {e["slug"]: e["title"] for e in examples}
    own = w.get("own") or []
    gallery = [s for s in w.get("gallery") or () if not titles or s in titles]   # each with a page of its own
    if not own and not gallery:
        return ""
    cards = "\n".join(
        "<a class=\"card\" href=\"constructs/%s/\">%s<div class=\"body\"><h2>%s</h2><p class=\"prov\">%s</p></div></a>"
        % (c["name"], ("<img src=\"constructs/%s/thumb.jpg\" alt=\"%s, a holographic construct\" loading=\"lazy\" "
                       "width=\"1200\" height=\"750\">" % (c["name"], html.escape(c["title"])))
           if thumbs is None or c["name"] in thumbs else "", html.escape(c["title"]), _placed(c["placed"]))
        for c in own)
    links = ", ".join("<a href=\"../../examples/%s/\">%s</a>" % (s, html.escape(titles.get(s, s))) for s in gallery)
    return ("<section class=\"part made\" id=\"constructs\">%s%s</section>"
            % (("<h2 class=\"section\">Made for this world</h2><p class=\"section\">%d construct%s made for %s, each its "
                "own construct: open one to see it alone, with its parts and its record.</p>"
                "<div class=\"grid compact\">\n%s\n</div>" % (len(own), "" if len(own) == 1 else "s",
                                                             html.escape(w["title"]), cards)) if own else "",
               ("<p class=\"also\">%s %s.</p>" % ("Also placed from the gallery:" if own else "Placed from the gallery:",
                                                  links)) if gallery else ""))


def world_construct_page(w, c, og=None):
    """A construct made for a world: its live construct, as an example's page shows one, under the world's page."""
    body = ("<div class=\"viewer\"><div class=\"bar\"><h1>%s</h1><p class=\"prov\">made for %s, %s</p><nav>"
            "<a class=\"button\" href=\"../../\">%s</a>"
            "<a class=\"button\" href=\"../../../../\">All examples</a>"
            "<a class=\"button\" href=\"construct.html?rounds=0\">Full screen</a>"
            "<a class=\"button\" href=\"scene.json\">Scene</a>"
            "<a class=\"button\" href=\"%s/tree/main/examples/worlds/%s/constructs/%s\">Source</a></nav></div>"
            "<div class=\"stage\"><iframe src=\"construct.html?ui=0&amp;rounds=0\" title=\"%s, live construct\" "
            "allowfullscreen></iframe></div>"
            "<p class=\"hint\">Drag to orbit; click the construct, then scroll to zoom and <kbd>R</kbd> replays the "
            "assembly, <kbd>L</kbd> shows labels, <kbd>P</kbd> shows how each part is known, <kbd>S</kbd> shows it as a "
            "solid, <kbd>T</kbd> hides the text on its surfaces, <kbd>1</kbd>–<kbd>6</kbd> change the view and "
            "<kbd>space</kbd> pauses.</p></div>"
            % (html.escape(c["title"]), html.escape(w["title"]), _placed(c["placed"]), html.escape(w["title"]), REPO_URL,
               w["slug"], c["name"], html.escape(c["title"])))
    return _page("%s in %s, Construct" % (c["title"], w["title"]), body, 4,
                 "%s: a holographic construct made for %s, a Construct world." % (c["title"], w["title"]), og)


def world_page(w, examples=(), thumbs=None, og=None):
    """A world's own page: the live world, what it holds, and where it came from; below it, the constructs
    made for it and the gallery constructs it places."""
    body = ("<header class=\"site\"><div class=\"eyebrow\">World</div><h1>%s</h1><p>%s</p><div class=\"links\">"
            "<a class=\"button primary\" href=\"construct.html\">Open the world</a>%s"
            "<a class=\"button\" href=\"%s/blob/main/docs/for/worlds-walkthrough.md\">Worlds, step by step</a>"
            "<a class=\"button\" href=\"../../#worlds\">All worlds</a></div></header>"
            "<main><a href=\"construct.html\"><img class=\"hero\" src=\"hero.jpg\" alt=\"%s\" width=\"1600\" "
            "height=\"1000\"></a><p class=\"section\">%d constructs, placed %d times. Drag to turn it; the buttons are "
            "its views; <kbd>P</kbd> shows how each part is known, <kbd>S</kbd> shows it as a solid in its own colours."
            "</p>%s</main>"
            % (html.escape(w["title"]), html.escape(w["summary"]),
               ("<a class=\"button\" href=\"%s/tree/main/examples/worlds/%s\">How it was made</a>" % (REPO_URL, w["slug"]))
               if w["readme"] else "", REPO_URL, html.escape(w["title"]), w["constructs"], w["placements"],
               _world_constructs(w, examples, thumbs)))
    return _page("%s, Construct" % w["title"], body, 2, one_line(w["summary"], 160), og)


def example_page(ex, kit=None, og=None, line=None):
    """An example's page; `line` is its scene's own one-line summary, the description its link preview shows."""
    kit_buttons = ("<a class=\"button\" href=\"kit/assembly.html\">The kit in 3D</a>"
                   "<a class=\"button\" href=\"kit/booklet.html\">The kit's booklet</a>"
                   "<a class=\"button\" href=\"%s\">The kit's plates (.zip)</a>" % (KIT_ZIP % ex["slug"])) if kit else ""
    body = ("<div class=\"viewer\"><div class=\"bar\"><h1>%s</h1><p class=\"prov\">%s</p><nav>"
            "<a class=\"button\" href=\"../../\">All examples</a>"
            "<a class=\"button\" href=\"construct.html?rounds=0\">Full screen</a>%s"
            "<a class=\"button\" href=\"scene.json\">Scene</a>"
            "<a class=\"button\" href=\"%s/tree/main/examples/%s\">Source</a></nav></div>"
            "<div class=\"stage\"><iframe src=\"construct.html?ui=0&amp;rounds=0\" title=\"%s, live construct\" "
            "allowfullscreen></iframe></div>"
            "<p class=\"hint\">Drag to orbit; click the construct, then scroll to zoom and <kbd>R</kbd> replays the "
            "assembly, <kbd>L</kbd> shows labels, <kbd>P</kbd> shows how each part is known, <kbd>S</kbd> shows it as a "
            "solid, <kbd>T</kbd> hides the text on its surfaces, <kbd>1</kbd>–<kbd>6</kbd> change the view and "
            "<kbd>space</kbd> pauses.</p></div>"
            % (html.escape(ex["title"]), html.escape(provenance(ex)), kit_buttons, REPO_URL, ex["slug"],
               html.escape(ex["title"])))
    return _page("%s, Construct" % ex["title"], body, 2,
                 one_line(line) if line else "%s: a holographic construct. %s" % (ex["title"], provenance(ex)), og)


# a legend's glyphs, drawn in the viewer's own tones (the violet palette), as on the Simple Viral Marketing page
TONE_HEX = {"accent": "#d16bd0", "bright": "#f6eaff", "hairline": "#eadcf3", "structure": "#b7a4c8", "dust": "#9682d7",
            "identity": "#eadcf3", "data": "#8fd3ff", "faint": "#6f6080"}
GLYPHS = {
    "floor": '<rect x="2" y="4" width="22" height="7" fill="none" stroke="{c}"/>',
    "rise": '<line x1="3" y1="12" x2="22" y2="2" stroke="{c}" stroke-width="1.5"/>',
    "tracks": '<path d="M2 12 L9 9 L14 7 M5 13 L12 8 L22 3 M3 9 L10 6 L20 2" fill="none" stroke="{c}" stroke-width="1.1"/>',
    "loop": '<path d="M4 12 C1 6 10 1 14 5 C18 9 25 6 22 2" fill="none" stroke="{c}" stroke-width="1.5"/>',
    "shadow": '<path d="M3 10 C6 6 12 13 16 9 C19 6 23 9 23 9" fill="none" stroke="{c}"/>',
    "wall": '<path d="M2 11 L6 4 L9 10 L13 3 L16 9 L20 4 L24 10" fill="none" stroke="{c}" stroke-width="1.2"/>',
    "front": '<path d="M2 9 C5 4 8 12 12 7 C15 3 19 11 24 6" fill="none" stroke="{c}" stroke-width="1.4"/>',
    "ladder": '<path d="M8 13 L8 1 M18 13 L18 1 M8 10 L18 10 M8 6 L18 6 M8 2 L18 2" fill="none" stroke="{c}"/>',
    "ring": '<ellipse cx="13" cy="7" rx="11" ry="4" fill="none" stroke="{c}" stroke-dasharray="3 2"/>',
    "marker": '<circle cx="13" cy="7" r="3.2" fill="{c}"/>',
    "axis": '<path d="M5 13 L5 1 M5 9 L8 9 M5 5 L8 5" fill="none" stroke="{c}"/>',
    "frame": '<rect x="3" y="2" width="20" height="10" fill="none" stroke="{c}" stroke-dasharray="3 2"/>',
}


def _legend(items):
    """A legend: rows of [glyph, tone, lead, text], each glyph drawn in the construct's own tone."""
    rows = "".join(
        "<div><svg width=\"26\" height=\"14\" aria-hidden=\"true\">%s</svg><span><b>%s</b> %s</span></div>"
        % (GLYPHS[g].format(c=TONE_HEX[tone]), html.escape(lead), html.escape(text)) for g, tone, lead, text in items)
    return "<aside class=\"legend\" aria-label=\"Legend\">%s</aside>" % rows


def data_page(item, og=None, entry=None):
    """A "beyond" construct with no page of its own (a recorded NetLogo run): the live construct, its credit.
    An art-directed one (`"art"`: who directed it) opens with its labels on and credits the direction."""
    art = item.get("art")
    q = "rounds=0&amp;labels=1" if art else "rounds=0"
    body = ("<div class=\"viewer\"><div class=\"bar\"><h1>%s</h1><p class=\"prov\">%s, %s%s</p><nav>"
            "<a class=\"button\" href=\"../../\">All examples</a>%s"
            "<a class=\"button\" href=\"construct.html?%s\">Full screen</a>"
            "<a class=\"button\" href=\"scene.json\">Scene</a>"
            "<a class=\"button\" href=\"%s/tree/main/examples/%s\">Source and licence</a></nav></div>"
            "<div class=\"with-legend\"><div class=\"stage\"><iframe src=\"construct.html?ui=0&amp;%s\" title=\"%s, live "
            "construct\" allowfullscreen></iframe></div>%s</div>"
            "<p class=\"hint\">%s Drag to orbit; click it, then scroll to zoom; <kbd>R</kbd> replays the assembly, which rises with the "
            "run's ticks%s.</p></div>"
            % (html.escape(item["title"]), html.escape(item["label"]), html.escape(item["credit"]),
               html.escape(", art direction: %s" % art) if art else "",
               "<a class=\"button\" href=\"%s\">Its database entry</a>" % html.escape(entry) if entry else "", q, REPO_URL, item["slug"], q,
               html.escape(item["title"]), _legend(item["legend"]) if item.get("legend") else "", html.escape(item["line"]),
               "; click it, then <kbd>L</kbd> hides the art direction's labels" if art else ""))
    return _page("%s, Construct" % item["title"], body, 2, "%s: %s" % (item["title"], item["line"]), og)


def film_page(film, og=None, open_=True):
    body = ("<div class=\"viewer\"><div class=\"bar\"><h1>%s</h1><p class=\"prov\">%s</p><nav>"
            "<a class=\"button\" href=\"../../\">All constructs</a>"
            "<a class=\"button\" href=\"construct.html?rounds=0\">Live construct, full screen</a>"
            "%s<a class=\"button\" href=\"%s/tree/main/examples/films/%s\">Source</a></nav></div>"
            "<div class=\"film-view\"><div class=\"tabs\">"
            "<input type=\"radio\" name=\"view\" id=\"live\" checked><label for=\"live\">Open the live construct</label>"
            "<input type=\"radio\" name=\"view\" id=\"watch\"><label for=\"watch\">Watch the film</label>"
            "<div class=\"panes\" style=\"width: 100%%\">"
            "<div class=\"pane film\"><video controls preload=\"metadata\" playsinline poster=\"poster.jpg\" src=\"film.mp4\" "
            "aria-label=\"%s, a film\"></video></div>"
            "<div class=\"pane live\"><div class=\"stage\"><iframe src=\"construct.html?ui=0&amp;rounds=0\" "
            "title=\"%s, live construct\" allowfullscreen></iframe></div>"
            "<p class=\"hint\">Drag to orbit; click the construct, then scroll to zoom and <kbd>R</kbd> replays the "
            "assembly, <kbd>L</kbd> shows labels, <kbd>P</kbd> shows how each part is known and <kbd>S</kbd> shows it "
            "as a solid.</p></div>"
            "</div></div><p class=\"why\">%s</p></div></div>"
            "<script>(function () { var v = document.querySelector('video'), live = document.getElementById('live'),"
            " watch = document.getElementById('watch');"
            " live.addEventListener('change', function () { if (v) v.pause(); history.replaceState(null, '', location.pathname); });"
            " watch.addEventListener('change', function () { history.replaceState(null, '', '#film'); });"
            " function pick() { if (location.hash === '#film') watch.checked = true; else if (location.hash === '#live') live.checked = true; }"
            " pick(); addEventListener('hashchange', pick); })();</script>"
            % (html.escape(film["title"]), html.escape("%s, %s" % (film["mode"], film["model"])),
               "<a class=\"button\" href=\"scene.json\">Scene</a>" if open_ else "", REPO_URL, film["slug"],
               html.escape(film["title"]), html.escape(film["title"]), html.escape(WHY_FILM)))
    return _page("%s, a film, Construct" % film["title"], body, 2,
                 "%s assembling across a piece of music: a Construct film, and the live construct." % film["title"], og)


def _film(film, films_dir, out, studio, open_=True):
    """One film's folder on the site: the video as given, its poster, the live construct and the scene."""
    src, dst = EXAMPLES / "films" / film["slug"], out / "films" / film["slug"]
    video = Path(films_dir) / film["video"]
    if not video.is_file():
        raise SystemExit("missing film: %s" % video)
    if video.stat().st_size > FILM_MAX_MB * 1e6:
        raise SystemExit("%s is %.1f MB, more than %d MB: re-encode it" % (video, video.stat().st_size / 1e6, FILM_MAX_MB))
    dst.mkdir(parents=True)
    shutil.copyfile(video, dst / "film.mp4")
    shutil.copyfile(src / "poster.jpg", dst / "poster.jpg")  # framed close by scripts/gallery_images.py
    tmp = out / ".build" / ("film-" + film["slug"])
    studio.build(str(_public_scene(src / "scene.json", tmp.parent)), str(tmp), asset_root=str(src))
    shutil.copyfile(studio.page_in(tmp), dst / "construct.html")
    if open_:   # a proprietary film's scene is shown, never offered (database/LICENSE-PROPRIETARY)
        shutil.copyfile(src / "scene.json", dst / "scene.json")
    (dst / "index.html").write_text(film_page(film, og=_og("films/%s/" % film["slug"], dst / "poster.jpg", out),
                                              open_=open_), encoding="utf-8")


def _public_scene(path, tmp):
    """The scene the gallery compiles: the approved scene without its round history
    (`authoring.rounds`), so a published construct page never shows the round timeline, whatever
    its URL. The scene file in examples/ (and its copy on the site) stays as approved."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if not (doc.get("authoring") or {}).pop("rounds", None):
        return path
    tmp.mkdir(parents=True, exist_ok=True)
    scene = tmp / ("%s.scene.json" % Path(path).parent.name)
    scene.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return scene


def make_kit(spec, work):
    """Make one model kit (an entry of examples/kits.json) into `work` with this checkout's `construct kit`:
    its plates, booklet.html, assembly.html, img/ and kit.json. Returns kit.json, read."""
    src = EXAMPLES / spec["slug"]
    cmd = [sys.executable, "-m", "construct_hologram", "kit", str(src / spec.get("scene", "scene.json")),
           "--scale", str(spec["scale"]), "--printer", spec["printer"], "--out", str(work)]
    for flag in ("plan", "materials"):
        if spec.get(flag):
            cmd += ["--" + flag, str(src / spec[flag])]
    done = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    said = "\n".join(line for line in (done.stdout + done.stderr).splitlines() if not line.startswith("kit: "))
    if not all((Path(work) / name).exists() for name in ("assembly.html", "booklet.html", "kit.json")):
        raise SystemExit("kit %s failed:\n%s" % (spec["slug"], said[-2000:]))
    if done.returncode:   # made, with the check's notes (a gap under a millimetre, a merge in two pieces)
        print("kit %s:\n%s" % (spec["slug"], said))
    return json.loads((Path(work) / "kit.json").read_text(encoding="utf-8"))


def _kit(spec, out):
    """Make one model kit and publish its 3D guide and booklet beside its example: {"slug", "scale", "pieces",
    "steps"}."""
    work = out / ".build" / ("kit-" + spec["slug"])
    kit = make_kit(spec, work)
    dst = out / "examples" / spec["slug"] / "kit"
    dst.mkdir(parents=True)
    for name in ("assembly.html", "booklet.html"):
        shutil.copyfile(work / name, dst / name)
    shutil.copytree(work / "img", dst / "img")
    return {"slug": spec["slug"], "scale": kit["scale"], "pieces": len(kit["pieces"]), "steps": len(kit["steps"])}


KIT_MEMORY = 4 * 2 ** 30   # the largest kit's build peaks near this (the T1, 4.3 GB measured)


def kit_workers():
    """How many kits to make side by side: up to four, one for each KIT_MEMORY the machine has. A 7 GB CI runner
    makes them one at a time (four at once ran it out of memory); where the memory can't be read, up to the
    processor count."""
    n = min(4, os.cpu_count() or 1)
    try:
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, ValueError, OSError):   # Windows has no sysconf
        return n
    return max(1, min(n, memory // KIT_MEMORY))


def _og(path, picture, out):
    """A page's link preview: its path in the site, and a picture already copied into the site (`picture`, under
    `out`) with its size; no picture when there is none."""
    picture = Path(picture) if picture else None
    if picture is None or not picture.is_file():
        return {"path": path}
    return {"path": path, "image": picture.relative_to(out).as_posix(), "size": jpeg_size(picture)}


def _summary(scene_path):
    """A scene's own one-line description (subject.summary), or None."""
    try:
        doc = json.loads(Path(scene_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    summary = (doc.get("subject") or {}).get("summary")
    return summary if isinstance(summary, str) and summary.strip() else None


def build(out, films_dir=None, kits=False, jobs=3, cache=None):
    """The site in `out`: the database's browsing page and every entry's page (database_site), the gallery's old
    addresses sent on to them, the tour (tour.html: the full pipeline, worlds, kits, films, models come alive);
    with `films_dir` (the folder holding the videos films.json names) also the films, and with `kits` the model kits
    (examples/kits.json: a few minutes each, made side by side). `jobs` live pages are built at once; `cache` keeps
    them between builds."""
    sys.path.insert(0, str(ROOT))
    database_site.REPO_URL = REPO_URL
    recs = database_site.records()
    by_gallery = {r["entry"]["gallery"]: r for r in recs if r["entry"].get("gallery")}
    proprietary = {g for g, r in by_gallery.items() if not database_site.is_open(r)}
    studio = importlib.import_module("construct_hologram.studio")
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    (out / "assets" / "site.css").write_text(CSS.lstrip(), encoding="utf-8")
    (out / "assets" / "favicon.svg").write_text(FAVICON, encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")  # serve every file as it is
    examples = _load_examples()
    made = {}
    if kits:
        with ThreadPoolExecutor(max_workers=kit_workers()) as pool:
            made = {k["slug"]: k for k in pool.map(lambda spec: _kit(spec, out), _load_kits())}
    extras = {}
    old_files = []   # (an old address's folder, the entry's path): its scene and pictures are copied there at the end
    for ex in examples:   # each example's old address sends the reader on to its entry's page
        src, dst = EXAMPLES / ex["slug"], out / "examples" / ex["slug"]
        rec = by_gallery.get("examples/" + ex["slug"])
        if not rec:
            raise SystemExit("examples/%s is in the gallery but not in the database" % ex["slug"])
        dst.mkdir(parents=True, exist_ok=True)   # a kit may be there already
        target = "../../" + rec["path"]
        (dst / "index.html").write_text(database_site.redirect_page(target), encoding="utf-8")
        (dst / "construct.html").write_text(database_site.redirect_page(target + "construct.html"), encoding="utf-8")
        old_files.append((dst, rec["path"]))
        links = extras.setdefault(rec["path"], {"links": []})["links"]
        if ex["slug"] in made:
            links += [("The model kit in 3D", "examples/%s/kit/assembly.html" % ex["slug"]),
                      ("Kit booklet", "examples/%s/kit/booklet.html" % ex["slug"])]
            if (src / "kit-thumb.jpg").exists():
                shutil.copyfile(src / "kit-thumb.jpg", dst / "kit-thumb.jpg")
        if (src / "README.md").exists():
            links.append(("How it was made", "%s/tree/main/examples/%s" % (REPO_URL, ex["slug"])))
        for name in ("hero.jpg", "thumb.jpg"):   # the old picture addresses (and the tour's cards) keep working
            shutil.copyfile(src / name, dst / name)
        extras[rec["path"]]["head"] = social("%s, Construct" % rec["entry"]["title"], one_line(
            _summary(src / "scene.json") or rec["entry"]["title"], 160), rec["path"], rec["path"] + "hero.jpg",
            jpeg_size(rec["folder"] / "hero.jpg"))
    worlds = _load_worlds()
    world_mod = importlib.import_module("construct_hologram.world")
    for w in worlds:   # each world's live page, built from its world.json beside the gallery it names
        src, dst = EXAMPLES / "worlds" / w["slug"], out / "worlds" / w["slug"]
        dst.mkdir(parents=True)
        rec = by_gallery.get("examples/worlds/" + w["slug"])
        if rec:   # a world made as a world is a database entry: its old addresses send the reader on
            (dst / "index.html").write_text(database_site.redirect_page("../../" + rec["path"]), encoding="utf-8")
            (dst / "construct.html").write_text(database_site.redirect_page("../../%slive/index.html" % rec["path"]),
                                                encoding="utf-8")
            for name in ("thumb.jpg", "hero.jpg"):
                if (src / name).exists():
                    shutil.copyfile(src / name, dst / name)
            members = {m["rec"]["source"].name: m["rec"] for m in rec["members"] if not m["shared"]}
            for c in w["own"]:
                m = members.get(c["name"])
                if m:
                    (dst / "constructs" / c["name"]).mkdir(parents=True)
                    (dst / "constructs" / c["name"] / "index.html").write_text(
                        database_site.redirect_page("../../../../" + m["path"]), encoding="utf-8")
                    (dst / "constructs" / c["name"] / "construct.html").write_text(
                        database_site.redirect_page("../../../../%sconstruct.html" % m["path"]), encoding="utf-8")
                    old_files.append((dst / "constructs" / c["name"], m["path"]))
            continue
        tmp = out / ".build" / ("world-" + w["slug"])
        world_mod.build(src / "world.json", tmp)
        shutil.copyfile(tmp / "construct.html", dst / "construct.html")
        shutil.copyfile(src / "thumb.jpg", dst / "thumb.jpg")
        shutil.copyfile(src / ("hero.jpg" if (src / "hero.jpg").exists() else "thumb.jpg"), dst / "hero.jpg")
        thumbs = set()
        for c in w["own"]:   # each construct made for the world: its own live page, as an example gets
            csrc, cdst = src / "constructs" / c["name"], dst / "constructs" / c["name"]
            cdst.mkdir(parents=True)
            _world_construct_html(csrc, cdst / "construct.html", out / ".build" / ("scenes-" + w["slug"]))
            shutil.copyfile(csrc / "scene.json", cdst / "scene.json")
            if (csrc / "thumb.jpg").exists():   # rendered once by --world-thumbs, kept beside the scene
                shutil.copyfile(csrc / "thumb.jpg", cdst / "thumb.jpg")
                thumbs.add(c["name"])
            else:
                print("no thumb.jpg for %s/%s: run scripts/build_site.py --world-thumbs" % (w["slug"], c["name"]))
            cpage = "worlds/%s/constructs/%s/" % (w["slug"], c["name"])
            (cdst / "index.html").write_text(world_construct_page(w, c, og=_og(cpage, cdst / "thumb.jpg", out)),
                                             encoding="utf-8")
        (dst / "index.html").write_text(world_page(w, examples, thumbs, og=_og("worlds/%s/" % w["slug"], dst / "hero.jpg", out)),
                                        encoding="utf-8")
    films = _load_films() if films_dir else []
    for film in films:
        _film(film, films_dir, out, studio, open_="examples/films/" + film["slug"] not in proprietary)
        rec = by_gallery.get("examples/films/" + film["slug"])
        if rec:
            extras.setdefault(rec["path"], {"links": []})["links"].insert(0, ("Watch the film", "films/%s/#film" % film["slug"]))
    beyond = _load_beyond()
    for item in beyond:  # published as it is (its own licence), beside the construct built from its scene
        src, dst = EXAMPLES / item["slug"], out / "examples" / item["slug"]
        dst.mkdir(parents=True)
        for name in item["files"]:
            (dst / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src / name, dst / name)
        for name, spec in item.get("exports", {}).items():  # 3D models of gallery constructs, exported here
            export = importlib.import_module("construct_hologram.export")
            spec = spec if isinstance(spec, dict) else {"scene": spec}   # a scene folder, and a material map
            public = _public_scene(EXAMPLES / spec["scene"] / "scene.json", out / ".build" / ("export-" + Path(name).stem))
            export.export(studio.load(str(public)), dst / name,
                          materials=str(src / spec["materials"]) if spec.get("materials") else None)
        if (src / "scene.json").exists():
            tmp = out / ".build" / ("beyond-" + item["slug"])
            studio.build(str(_public_scene(src / "scene.json", tmp.parent)), str(tmp), asset_root=str(src))
            shutil.copyfile(studio.page_in(tmp), dst / "construct.html")
        rec = by_gallery.get("examples/" + item["slug"])
        if "index.html" not in item["files"]:
            pic = next((dst / n for n in ("hero.jpg", "thumb.jpg") if (dst / n).is_file()), None)
            (dst / "index.html").write_text(data_page(item, og=_og("examples/%s/" % item["slug"], pic, out),
                                                      entry="../../" + rec["path"] if rec else None), encoding="utf-8")
        if rec:   # a database entry with a page of its own here (a live simulation, a recorded run)
            extras.setdefault(rec["path"], {"links": []})["links"].insert(0, ("Its own page", "examples/%s/" % item["slug"]))
    shutil.rmtree(out / ".build", ignore_errors=True)
    kit_list = [dict(made[k["slug"]], title=next(e["title"] for e in examples if e["slug"] == k["slug"]),
                     open="examples/" + k["slug"] not in proprietary)   # a proprietary kit is shown, its plates not offered
                for k in _load_kits() if k["slug"] in made]
    shutil.copyfile(OG_HERO, out / "assets" / "preview.jpg")   # the index's link preview
    (out / "tour.html").write_text(index_page(examples, films, beyond, kit_list, worlds,
                                              og=_og("tour.html", out / "assets" / "preview.jpg", out)), encoding="utf-8")
    failed = database_site.build_live(recs, out, jobs, cache)
    if failed:
        raise SystemExit("%d live pages failed to build:\n%s" % (len(failed), "\n".join(
            "  %s: %s" % (k, v) for k, v in sorted(failed.items()))))
    for rec in recs:   # every other entry's page has a link preview too: its still, its scene's summary or its record
        extra = extras.setdefault(rec["path"], {"links": []})
        if "head" not in extra:
            hero = database_site._stills(rec)[0]
            text = _summary(rec["source"] / "scene.json") if rec["source"] and rec["kind"] != "world" else None
            extra["head"] = social("%s, Construct" % (rec["entry"].get("title") or rec["id"]),
                                   one_line(text or database_site.description(rec), 160), rec["path"],
                                   rec["path"] + hero if hero else None, jpeg_size(rec["folder"] / hero) if hero else None)
    database_site.write_assets(out)
    database_site.write_pages(recs, out, extras, nav=NAV)
    (out / "index.html").write_text(database_site.index_page(recs, nav=NAV, head_extra=social(
        "Construct", INDEX_DESCRIPTION, "", "assets/preview.jpg", jpeg_size(out / "assets" / "preview.jpg")) + OLD_ANCHORS),
        encoding="utf-8")
    for folder, path in old_files:   # an old address's scene and pictures keep working where the entry publishes them
        for name in ("scene.json", "thumb.jpg"):
            if (out / path / name).is_file() and not (folder / name).exists():
                shutil.copyfile(out / path / name, folder / name)
    follow_moved(out)
    (out / "404.html").write_text(_page("Not found, Construct", "<header class=\"site\"><h1>Not here</h1><p>That page "
                                        "does not exist.</p><a class=\"button\" href=\"%s\">All examples</a></header>"
                                        % SITE_URL, 0, "Page not found."), encoding="utf-8")
    return out


MOVED = re.compile(r'<meta http-equiv="refresh" content="0; url=([^"]+)">')
LINK = re.compile(r'href="([^"#?:]+)([?#][^"]*)?"')


def follow_moved(out):
    """Every link on the site to a page that has moved (an old address, now a redirect) goes straight to where it
    moved, keeping its query and anchor; the old addresses themselves keep working for links from elsewhere."""
    out = Path(out)
    moved = {}
    for page in out.rglob("*.html"):
        if page.stat().st_size < 4000:
            m = MOVED.search(page.read_text(encoding="utf-8"))
            if m:
                moved[page.resolve()] = m.group(1)
    for page in out.rglob("*.html"):
        if page.resolve() in moved or page.stat().st_size > 2_000_000:   # a live construct links to no page
            continue
        text = page.read_text(encoding="utf-8")

        def straight(m):
            link, rest = m.group(1), m.group(2) or ""
            target = page.parent / link
            stub = (target / "index.html" if link.endswith("/") or target.is_dir() else target).resolve()
            if stub not in moved:
                return m.group(0)
            to = moved[stub]
            dest = os.path.relpath(os.path.normpath(stub.parent / to), page.parent.resolve()).replace(os.sep, "/")
            return 'href="%s%s%s"' % (dest, "/" if to.endswith("/") else "", rest)
        new = LINK.sub(straight, text)
        if new != text:
            page.write_text(new, encoding="utf-8")


def _world_construct_html(src, page, tmp):
    """The live page of a construct made for a world (its folder `src`), written to `page`: the page
    `studio.build` makes from the public scene, with its artwork, without the build's audit report, which the
    site does not publish (a thousand-part spruce makes the audit's contact check take half an hour)."""
    studio, scene_mod, render = (importlib.import_module("construct_hologram." + m) for m in ("studio", "scene", "render"))
    scene = studio.load(str(_public_scene(src / "scene.json", tmp)))
    geometry = scene_mod.compile_scene(scene)
    text, notes = render.build_html(geometry, str(src), solid=render.solid_payload(scene, geometry))
    for note in notes:
        print("%s: %s" % (src.relative_to(EXAMPLES), note))
    Path(page).write_text(text, encoding="utf-8")


def world_thumbs():
    """Render the thumb.jpg (1200 x 750) of every construct made for a world that has none, beside its scene,
    exactly as scripts/gallery_images.py frames a gallery thumbnail (Construct's own viewer, its hero view,
    assembled and at rest), one browser at a time. One already there is kept. Needs a local Chromium-family
    browser and ffmpeg. Returns the files written."""
    import tempfile
    spec = importlib.util.spec_from_file_location("gallery_images", ROOT / "scripts" / "gallery_images.py")
    gi = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gi)
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        for w in _load_worlds():
            for c in w["own"]:
                src = EXAMPLES / "worlds" / w["slug"] / "constructs" / c["name"]
                if (src / "thumb.jpg").exists():
                    continue
                page, png = Path(tmp, "%s-%s.html" % (w["slug"], c["name"])), Path(tmp, "%s-%s.png" % (w["slug"], c["name"]))
                _world_construct_html(src, page, Path(tmp, "scenes-" + w["slug"]))
                try:
                    window, zoom = gi.shoot(page, png)
                except SystemExit:   # too large to frame even pulled back (a street): the whole render
                    gi.capture(page, png, 4.0, 1)
                    window, zoom = (0.0, 0.0, float(gi.W), float(gi.H)), 4.0
                gi.cut(png, window, src / "thumb.jpg", (1200, 750))
                made.append(src / "thumb.jpg")
                print("thumb %-24s %-28s zoom %.2f" % (w["slug"], c["name"], zoom), flush=True)
    return made


def set_url(owner_repo):
    """Point every public link at OWNER/REPO: the constants above and the documents that link to the site."""
    owner, repo = owner_repo.split("/", 1)
    new_site, new_repo = "https://%s.github.io/%s/" % (owner, repo), "https://github.com/%s/%s" % (owner, repo)
    docs = [str(p.relative_to(ROOT)) for p in list(EXAMPLES.glob("*/README.md")) + list((ROOT / "docs").rglob("*.md"))]
    for rel in LINKED + ["scripts/build_site.py", "scripts/database_site.py"] + docs:
        p = ROOT / rel
        if not p.exists():
            continue
        s = p.read_text(encoding="utf-8")
        t = s.replace(SITE_URL, new_site).replace(REPO_URL, new_repo).replace(
            "github.com/%s/%s.git" % (OWNER, REPO), "github.com/%s/%s.git" % (owner, repo)).replace(
            "raw.githubusercontent.com/%s/%s/" % (OWNER, REPO), "raw.githubusercontent.com/%s/%s/" % (owner, repo))
        if rel == "scripts/build_site.py":
            t = re.sub(r'^OWNER = ".*"$', 'OWNER = "%s"' % owner, t, flags=re.M)
            t = re.sub(r'^REPO = ".*"$', 'REPO = "%s"' % repo, t, flags=re.M)
        if t != s:
            p.write_text(t, encoding="utf-8")
            print("updated", rel)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="site", help="the folder to build into (it is replaced)")
    ap.add_argument("--films", metavar="DIR", help="the folder holding the film videos (kept outside the repository)")
    ap.add_argument("--no-films", action="store_true", help="build without the film section")
    ap.add_argument("--no-kits", action="store_true", help="build without the model kits")
    ap.add_argument("--jobs", type=int, default=3, help="live pages built at once (default 3)")
    ap.add_argument("--cache", metavar="DIR", help="keep the built live pages here, to reuse while nothing changed")
    ap.add_argument("--set-url", metavar="OWNER/REPO", help="move every public link to another repository")
    ap.add_argument("--world-thumbs", action="store_true", help="render the missing thumb.jpg of each construct made "
                    "for a world, beside its scene (needs a browser and ffmpeg), then stop")
    args = ap.parse_args(argv)
    if args.world_thumbs:
        print("%d thumbnails rendered" % len(world_thumbs()))
        return 0
    if args.set_url:
        set_url(args.set_url)
        return 0
    if _load_films() and not (args.films or args.no_films):
        ap.error("examples/films.json lists films: give --films DIR (the videos), or --no-films")
    out = build(args.out, None if args.no_films else args.films, kits=not args.no_kits, jobs=args.jobs, cache=args.cache)
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print("site: %s (%d database entries, %d films, %.1f MB)" % (out, len(database_site.records()),
                                                                0 if args.no_films else len(_load_films()), size / 1e6))
    return 0


if __name__ == "__main__":
    sys.exit(main())
