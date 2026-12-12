"""The Evidence Board (docs/BOARD.md): one self-contained page that shows what a construct, a world or a historical
dossier stands on, drawn as a drawing sheet.

- The drawing is the construct's own glTF export (export.py), gzipped onto the page: each part's certainty, source,
  basis and history are its node extras. Line types say how a part is known: continuous (measured or traced),
  dashed (by analogy), phantom (a reconstruction: one scholar's proposal), dim (inferred).
- Numbered balloons are the sources; facts are drawn as dimensions where the model has the measured span; a title
  block holds what is shown, how sure it is and the revision table (the authoring rounds); notes sit beside it.
- A historical construct or world adds its periods (then and now, a date bar) and hypotheses; a dossier adds the
  figures by publication, the photographs placed where they were taken, the plans and open data with what each
  licence allows, the open questions and the held-out check, sealed until `calibrate` reports it.

Everything is read from Construct's own outputs: the scene (or world), the export, the dossier's build input
(`build/`), its photographs' credits, calibration.json and metrics.json. Nothing is fetched: a picture is on the
page only when it is already on disk (saved at research by construct fetch). The board never opens the held-out
truth (`heldout/`, `dossier/ground_truth.json`); it shows a check only as calibrate reported it.

three.js (r180, MIT: WebGLRenderer, GLTFLoader, OrbitControls) is the bundle the Hermes plugin ships
(viewer/three-bundle.min.js, the repository's one copy; the Hermes plugin build copies it). Python standard library
only; a headless browser, when there is one, shrinks photographs too large for the page.
"""

import base64
import gzip
import json
import math
import re
import tempfile
import urllib.parse
from pathlib import Path

from . import dossier as dossier_mod, history, scene as scene_mod

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "viewer" / "board.html"
THREE = HERE / "viewer" / "three-bundle.min.js"
IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
               ".gif": "image/gif", ".svg": "image/svg+xml"}
PHOTO_INLINE = 1_500_000     # a picture this size or smaller goes on the page as it is
PHOTO_EDGE = 1600            # a larger one is shrunk to this many pixels on its long side (in the headless browser)
PHOTOS_MAX = 60_000_000      # all pictures on one page together
THUMB_MAX = 400_000          # a world's construct thumbnail
DIMS_SHOWN = 4               # dimensions drawn at once; the others appear when their fact is chosen
LENGTH = {"m": 1.0, "cm": 0.01, "mm": 0.001}
WHOLE = re.compile(r"^(?:overall-|total-)?(?:length|width|height|depth|breadth)(?:-overall|-total)?$")
RECORDS = {"document", "report", "drawing", "dataset", "measurement", "observation", "reconstruction", "analogy",
           "user_supplied"}   # a construct resting on any of these stands on records, not only on pictures
PHOTOGRAPHY = 1826           # nothing photographed before this year: an older period is never what a photograph shows


class BoardError(ValueError):
    pass


# ---------------------------------------------------------------------------- finding what there is

def _json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def locate(target):
    """What a target holds: {kind: construct | world | dossier, main, folder, dossier, build, calibration, map,
    metrics, credits}. `target` is a project folder, a scene.json or a world.json."""
    p = Path(target).expanduser().resolve()
    if not p.exists():
        raise BoardError("no such file or folder: %s" % target)
    main = None
    if p.is_dir():
        folder = p
        for name in ("world.json", "scene.json"):
            if (p / name).is_file():
                main = p / name
                break
        else:
            proj = _json(p / "project.json", {})
            if isinstance(proj, dict) and isinstance(proj.get("scene"), str) and (p / proj["scene"]).is_file():
                main = p / proj["scene"]
            else:   # a project whose one construct sits in constructs/<name>/
                found = sorted(p.glob("constructs/*/scene.json"))
                if len(found) == 1 and not (p / "world.json").exists():
                    main = found[0]
    else:
        main, folder = p, p.parent
    # the project folder: where the dossier is (the scene's folder, or one or two above it)
    home = folder
    if main is not None:
        for cand in [main.parent] + list(main.parent.parents)[:2]:
            if (cand / "dossier").is_dir() or (cand / "build" / "facts.json").is_file():
                home = cand
                break
        folder = home
    doc = _json(main) if main else None
    if main and not isinstance(doc, dict):
        raise BoardError("%s is not a scene or a world (JSON)" % main)
    from . import world as world_mod
    kind = "world" if doc and world_mod.is_world(doc) else "construct" if doc else None
    d = folder / "dossier"
    if kind is None:
        if not d.is_dir():
            raise BoardError("%s holds no scene.json, world.json or dossier/: nothing to put on a board" % folder)
        kind = "dossier"
    first = lambda *names: next((folder / n for n in names if (folder / n).is_file()), None)
    cals = [folder / n for n in ("ground-truth/calibration.json", "verification/calibration.json", "calibration.json")
            if (folder / n).is_file()] or sorted(folder.glob("ground-truth/calibration-*.json"))
    return {"kind": kind, "main": main, "doc": doc, "folder": folder,
            "dossier": d if d.is_dir() else None,
            "build": folder / "build" if (folder / "build" / "facts.json").is_file() else None,
            "calibration": cals[0] if cals else None, "calibrations": cals,
            "map": first("ground-truth/map.json", "verification/map.json"),
            "metrics": first("metrics.json"),
            "credits": d / "photos" / "credits.json" if (d / "photos" / "credits.json").is_file() else None}



def _basis_keys(part):
    """The fact keys a part's basis names (an entry may also be an object: scene.BASIS_KINDS)."""
    return [b for b in part.get("basis") or [] if isinstance(b, str)]

# ---------------------------------------------------------------------------- words

def human(text):
    """A key in words: "stylobate-length" -> "Stylobate length"."""
    t = re.sub(r"[-_]+", " ", str(text or "")).strip()
    return t[:1].upper() + t[1:]


def cite(src):
    """A short citation for a source: its own `cite`, else "Author year" from its author/year or title, else its id
    in words."""
    if not isinstance(src, dict):
        return human(src)
    if src.get("cite"):
        return str(src["cite"])
    year = src.get("year") or history.year_of(str(src.get("date") or ""), last=False)
    author = src.get("author")
    if author:
        name = re.split(r"[,;&]| and ", str(author))[0].strip().split()
        if name:
            return "%s %s" % (name[-1], int(year)) if year and year > 0 else name[-1]
    title = str(src.get("title") or "")
    m = re.match(r"\s*([A-Z][^\s(),]+(?:\s+[A-Z][^\s(),]+)?)\s*(?:et al\.?\s*)?\((\d{4})", title)
    if m:
        return "%s %s" % (m.group(1).split()[-1], m.group(2))
    head = title.split(":", 1)[0].strip()
    if ":" in title and 2 <= len(head) <= 40:
        return head
    t = [x for x in re.split(r"[-_]|(?<=[a-z])(?=\d{4}\b)", str(src.get("id") or "")) if x]
    years = [x for x in t if re.fullmatch(r"\d{4}", x)]
    words = [w.upper() if len(w) <= 3 else w[:1].upper() + w[1:] for w in t if w not in years]
    return " ".join(words + years[:1]) or "source"


def use_of(rights, licence="", note=""):
    """What a licence lets you do with an item: trace it, print or exhibit it, use it commercially; share-alike."""
    t = "%s %s" % (licence or "", note or "")
    us = "United States" in (note or "")
    if rights in ("reference_only", "user_private") and not re.search(r"CC0|public domain|CC BY", t, re.I):
        return {"trace": "no", "repro": "no", "commercial": "no", "sa": "",
                "say": "Your own material." if rights == "user_private" else
                "Cite and link only; ask the rights holder for anything more."}
    if re.search(r"CC0|public domain", t, re.I) or rights == "public_domain":
        return {"trace": "yes", "repro": "yes, US" if us else "yes", "commercial": "yes, US" if us else "yes", "sa": "",
                "say": "Public domain in the United States; check the rules where you publish." if us else "Public domain."}
    if re.search(r"BY-SA|ShareAlike|share[- ]alike", t, re.I):
        return {"trace": "yes", "repro": "with credit", "commercial": "with credit", "sa": "yes",
                "say": "Reuse with credit; what you make from it must carry the same licence."}
    if re.search(r"ODbL|Open Database", t, re.I):
        return {"trace": "yes", "repro": "with credit", "commercial": "with credit", "sa": "data",
                "say": "Reuse with credit; a derived database must stay open (ODbL)."}
    if re.search(r"BY-NC|NonCommercial", t, re.I):
        return {"trace": "yes", "repro": "with credit", "commercial": "no", "sa": "",
                "say": "Reuse with credit, not commercially."}
    if re.search(r"CC BY|Open Licen[cs]e|OGL|open data|Etalab|DL-DE", t, re.I) or rights == "permitted":
        return {"trace": "yes", "repro": "with credit", "commercial": "with credit", "sa": "",
                "say": "Reuse with credit." if re.search(r"CC BY|Licen", t, re.I) else
                "Openly licensed; the licence is not named: read it before reuse."}
    return {"trace": "?", "repro": "?", "commercial": "?", "sa": "", "say": "Licence not recorded."}


# ---------------------------------------------------------------------------- facts and sources

FACT_GRADES = {"verified": "measured", "traced": "traced", "analogy": "reconstruction", "inferred": "inferred"}


def fact_row(f, kinds):
    """A fact as the board shows it: its plain label (the research step's `label`, else its quantity in words), the
    publication it was read in, how it is known, and the marks a printed table uses."""
    key, src = f.get("key"), f.get("source")
    qty = f.get("quantity") or f.get("dossier_key") or key
    if src and isinstance(qty, str) and qty.endswith("-" + src):
        qty = qty[:-len(src) - 1]
    text = "%s %s" % (key, f.get("note") or "")
    if f.get("grade") in FACT_GRADES:
        how = FACT_GRADES[f["grade"]]
    else:
        try:
            how = FACT_GRADES[dossier_mod.grade(f, kinds.get(src))[0]] if f.get("certainty") != "inferred" else "inferred"
        except (dossier_mod.DossierError, KeyError, TypeError):
            how = "inferred"
        if f.get("certainty") == "user_supplied":
            how = "supplied"
    flags = []
    if how == "reconstruction":
        flags.append("rec")
    if dossier_mod.SECONDHAND.search(text):
        flags.append("via")
    bound = f.get("bound") or ("upper" if dossier_mod.BOUND.search(text) else None)
    if bound:
        flags.append("lb" if bound == "lower" or re.search(r"lower[- ]bound|\bminimum\b", text, re.I) else "ub")
    if dossier_mod.ROUNDED.search(text):
        flags.append("approx")
    row = {k: f[k] for k in ("key", "value", "unit", "tolerance", "band", "source", "note", "date", "about")
           if f.get(k) is not None}
    src_words = set(re.split(r"[-_]+", str(src or "").lower())) | {"via"}
    row.update(quantity=qty, label=f.get("label") or plain_label(qty, f.get("note"), src_words), how=how, flags=flags)
    row["group"] = group_of("%s %s" % (qty, row["label"]), f.get("unit"), f.get("about"))
    return row


def _sources(scene, extra):
    """The scene's sources first, then the build input's (or dossier's) others, numbered."""
    out, seen = [], {}
    for s in list(scene.get("sources") or []) + list(extra or []):
        if isinstance(s, dict) and s.get("id"):
            if s["id"] in seen:   # the dossier's copy may say more (its author, year, licence)
                seen[s["id"]].update({k: v for k, v in s.items() if k not in seen[s["id"]]})
            else:
                seen[s["id"]] = dict(s)
                out.append(seen[s["id"]])
    rows, names = [], {}
    for s in out:
        names.setdefault(cite(s), []).append(s["id"])
    for i, s in enumerate(out):
        r = {k: s[k] for k in ("id", "kind", "title", "rights", "ref", "url", "date", "licence", "credit", "note",
                                 "author", "year") if s.get(k) is not None}
        r["ref"] = r.pop("ref", None) or r.pop("url", None)
        name = cite(s)
        if len(names[name]) > 1:   # two sources read alike: say which (Andrikou 2019, measure / reconstruction)
            word = [w for w in s["id"].split("-") if w.lower() not in name.lower()]
            name = "%s, %s" % (name, " ".join(word) or names[name].index(s["id"]) + 1)
        r.update(n=i + 1, cite=name, use=use_of(s.get("rights"), s.get("licence") or s.get("title", ""),
                                                     s.get("note") or ""))
        rows.append({k: v for k, v in r.items() if v is not None})
    return rows


def _rests(scene):
    """Each part's sources: its own, its history's, its basis facts' and its analogy's, in that order."""
    fsrc = {f.get("key"): f.get("source") for f in scene.get("facts") or [] if isinstance(f, dict)}
    sids = {s.get("id") for s in scene.get("sources") or [] if isinstance(s, dict)}
    out = {}
    for p in scene.get("parts") or []:
        got = []
        for s in ([p.get("source")] + list((p.get("history") or {}).get("sources") or []) +
                  [fsrc.get(k) for k in _basis_keys(p)] + [(p.get("analogy") or {}).get("of")]):
            if s in sids and s not in got:
                got.append(s)
        out[p["id"]] = got
    return out


def _rounds(authoring):
    a = authoring if isinstance(authoring, dict) else {}
    rounds = [{"round": r.get("round"), "result": r.get("result"), "minutes": r.get("minutes"),
               "changes": len(r.get("changes") or []), "summary": str(r.get("summary") or "")[:600]}
              for r in a.get("rounds") or [] if isinstance(r, dict)]
    crit = a.get("critic") if isinstance(a.get("critic"), dict) else None
    return {"tier": a.get("tier"), "outcome": a.get("outcome"), "next": a.get("next"), "rounds": rounds,
            "critic": {k: crit.get(k) for k in ("verdict", "defects", "round", "scores") if k in crit} if crit else None}


# ---------------------------------------------------------------------------- what a figure is about

# a fact or part is about the group whose words its `about`, key or label names first (a building's usual parts;
# the research step's `about` wins); the order is the drawing's (bottom to top), then dates and the rest
GROUPS = [
    ("platform", "Platform", r"stylobate|krepis|crepidoma|euthynteria|platform|podium|plinth|foundation|steps?\b|stair"),
    ("columns", "Columns", r"column|shaft|capital|abacus|echinus|flute|peristyle|colonnade|interaxial|intercolumn|pier\b|"
                           r"pilaster|entasis|spacing|interval|bay\b"),
    ("walls", "Walls and rooms", r"cella|naos|pronaos|opisthodomos|adyton|wall|door|chamber|room|nave|aisle|floor|"
                                 r"window|porch|cist|interior"),
    ("entablature", "Entablature", r"architrave|epistyle|frieze|cornice|triglyph|metope|entablature|geison|mutule"),
    ("roof", "Roof", r"roof|pediment|tympanum|tile|ridge|gable|sima|acroteri|pitch|dome|vault|spire|tower"),
    ("dates", "Dates", None),
]
DATE_UNITS = {"date", "year", "years", "century"}


def group_of(text, unit=None, about=None):
    """The group a fact or part is about: its own `about` (as written), else the first group its words name."""
    if about:
        return str(about)
    if unit in DATE_UNITS:
        return "dates"
    t = str(text or "").lower().replace("_", "-")
    for gid, _, rx in GROUPS:
        if rx and re.search(rx, t):
            return gid
    return None


PERIOD_WORDS = {"now": "today", "today": "today", "current": "today", "then": "as built", "original": "as built"}
ABBREV = {"diam": "diameter", "dia": "diameter", "ht": "height", "len": "length", "wd": "width", "w": "width",
          "h": "height", "l": "length", "no": "number", "num": "number", "max": "maximum", "min": "minimum",
          "approx": "approximately", "ne": "north-east", "nw": "north-west", "se": "south-east", "sw": "south-west"}
DROP = {"reconstructed", "reconstruction", "proposed", "upper", "lower-bound", "bound", "via", "rounded", "listed",
        "traditional"}
ORDINAL = {"first", "second", "third", "fourth", "fifth", "sixth", "1st", "2nd", "3rd"}


def plain_label(qty, note="", source_words=()):
    """A key in plain words for a reader: the period it describes in brackets ("(today)"), abbreviations spelt out,
    a spacing named as one, an ordinal as a bay; never the publication (its column says that)."""
    words = [w for w in re.split(r"[-_\s]+", str(qty or "").lower()) if w]
    year = next((w for w in words if re.fullmatch(r"(1[5-9]|20)\d\d", w)), None)
    words = [w for w in words if w not in source_words and not re.fullmatch(r"\d{4}", w)]
    when = None
    keep = []
    for w in words:
        if w in PERIOD_WORDS and len(words) > 1:
            when = PERIOD_WORDS[w]
        elif w in DROP and len(words) > 1:
            continue
        else:
            keep.append(ABBREV.get(w, w))
    named = any(w in keep for w in ("interaxial", "spacing", "interval", "intercolumniation"))
    keep = [w for w in keep if w not in ("interaxial", "intercolumniation")]
    spacing = named or bool(re.search(r"\binteraxial|\binterval|\bspacing|\baxis to axis|\baxes\b", str(note or ""), re.I))
    if spacing and keep and keep[-1] in ORDINAL:
        keep = keep[:-1] + [keep[-1] + " bay"]
    elif spacing and keep and keep[-2:-1] and keep[-2] in ORDINAL:
        pass
    if spacing and "spacing" not in keep:
        keep = ["spacing,"] + keep
    text = " ".join(keep).replace(" ,", ",")
    for o in ORDINAL:   # "central first bay" reads "central, first bay"
        text = re.sub(r"(\w) (%s bay)" % o, r"\1, \2", text)
    text = text[:1].upper() + text[1:]
    when = when or (("measured %s" % year) if year else None)
    return text + (" (%s)" % when if when else "")


def part_groups(scene, facts, questions):
    """The figures by what they are about, lettered as on the drawing: each group's facts, how many disagree
    between publications, the open questions about it, and the parts it is about (its words in a part's id or
    label, or a part sized by one of its facts)."""
    order = [g[0] for g in GROUPS]
    titles = {g[0]: g[1] for g in GROUPS}
    ids = []
    for x in list(facts) + list(questions):
        if x.get("group") and x["group"] not in ids:
            ids.append(x["group"])
    ids.sort(key=lambda g: order.index(g) if g in order else len(order) - 1.5)
    out = []
    for gid in ids:
        fs = [f for f in facts if f.get("group") == gid]
        by_q = {}
        for f in fs:
            if "ub" not in f["flags"] and "lb" not in f["flags"]:
                by_q.setdefault((f["quantity"], f.get("unit")), set()).add(str(f.get("value")))
        keys = {f["key"] for f in fs}
        parts = []
        rx = dict((g[0], g[2]) for g in GROUPS).get(gid)
        for p in scene.get("parts") or []:
            words = "%s %s" % (p.get("id"), p.get("label") or "")
            if (rx and re.search(rx, words.lower())) or (not rx and gid.lower() in words.lower()) \
                    or keys & set(_basis_keys(p)):
                if p.get("role") != "ground" and not p.get("context"):
                    parts.append(p["id"])
        out.append({"id": gid, "title": titles.get(gid) or human(gid), "facts": len(fs),
                    "disputed": sum(1 for v in by_q.values() if len(v) > 1),
                    "unsettled": sum(1 for q in questions if q.get("group") == gid), "parts": parts})
    n = 0
    for g in out:   # letters for what the drawing can show
        if g["parts"] and g["id"] != "dates":
            g["letter"] = chr(ord("A") + n)
            n += 1
    return out


def events(data, scene):
    """The dated events for the date bar: when it was built, the dated figures (a removal, a restoration), the
    sources' dates (excavations, surveys, publications) and the photographs'; periods are drawn apart."""
    out = []
    built = (scene.get("history") or {}).get("built") if isinstance(scene.get("history"), dict) else None
    if built and history.year_of(built, last=False) is not None:
        out.append({"year": history.year_of(built, last=False), "label": "built", "kind": "built"})
    for f in data.get("facts") or []:
        if f.get("group") == "dates" or f.get("unit") in DATE_UNITS:
            y = history.year_of(f.get("value") if isinstance(f.get("value"), str) else
                                (str(int(f["value"])) + (" BC" if f["value"] < 0 else "")) if isinstance(f.get("value"), (int, float)) else None, last=False)
            if isinstance(f.get("value"), (int, float)) and not isinstance(f.get("value"), bool):
                y = float(f["value"])
            if y is not None:
                out.append({"year": y, "label": f["label"], "kind": "fact"})
    for s in data.get("sources") or []:
        if s.get("kind") == "reference_image" or "commons.wikimedia" in str(s.get("ref") or ""):
            continue   # a photograph's date is its own tick
        y = history.year_of(str(s.get("date") or ""), last=False) if s.get("date") else s.get("year")
        if isinstance(y, (int, float)) and 1000 < y <= 2100:
            out.append({"year": float(y), "label": s["cite"], "kind": "source"})
    for ph in (data.get("dossier") or {}).get("photos") or []:
        if ph.get("year"):
            out.append({"year": ph["year"], "label": str(int(ph["year"])), "kind": "photo", "photo": ph["i"]})
    out.sort(key=lambda e: e["year"])
    return out


def _in_force(year, periods):
    """The state the scene has for a year: the latest period begun by then; a modern record (photography's era)
    never shows a period the scene dates before it (as a photograph never does); NOW at the end."""
    if year is not None and year >= PHOTOGRAPHY:
        return _photo_period(year, periods)
    best = periods[0] if periods else None
    for p in periods:
        if p.get("kind") != "now" and p.get("year") is not None and year is not None and p["year"] <= year:
            best = p
    return best and best.get("id")


def stops(data):
    """The timeline's discrete stops, earliest first: each period of the scene; each dated event (when it was
    built, a dated figure: a removal, a restoration), showing the state the scene has for it; each year with
    photographs, showing the state they show and standing at the first one that has a camera. Nothing between
    stops is drawn: the scene has no state there."""
    periods = data.get("periods") or []
    if not periods:
        return []
    out = []
    now_year = max([2026] + [int(e["year"]) for e in data.get("events") or [] if e.get("year")])
    for p in periods:
        y = p["year"] if p.get("kind") != "now" else None
        out.append({"kind": "period", "year": y, "sort": y if y is not None else now_year + 1,
                    "label": "As built" if p.get("kind") == "then" else "Today" if p.get("kind") == "now" else p.get("label"),
                    "date": p.get("date"), "period": p["id"]})
    seen = {(s["year"], s["label"]) for s in out}
    photos = {}
    for e in data.get("events") or []:
        if e["kind"] == "photo":
            photos.setdefault(int(e["year"]), []).append(e["photo"])
        elif e["kind"] in ("fact", "built"):
            if e["kind"] == "built" and any(s["kind"] == "period" and s["year"] == e["year"] for s in out):
                continue   # the as-built stop already says it
            label = "Built" if e["kind"] == "built" else e["label"]
            label = re.sub(r",?\s*(date|year)$", "", label, flags=re.I).strip()
            if (e["year"], label) in seen:
                continue
            seen.add((e["year"], label))
            out.append({"kind": "event", "year": e["year"], "sort": e["year"], "label": label,
                        "period": _in_force(e["year"], periods)})
    by_i = {ph["i"]: ph for ph in (data.get("dossier") or {}).get("photos") or []}
    for y, idx in sorted(photos.items()):
        first = next((i for i in idx if (by_i.get(i) or {}).get("stand")), idx[0])
        out.append({"kind": "photo", "year": float(y), "sort": float(y),
                    "label": "Photograph" if len(idx) == 1 else "%d photographs" % len(idx),
                    "photos": idx, "photo": first, "period": (by_i.get(first) or {}).get("period") or _in_force(y, periods)})
    out.sort(key=lambda s: (s["sort"], {"period": 0, "event": 1, "photo": 2}[s["kind"]]))
    for s in out:
        s.pop("sort")
    return out


# ---------------------------------------------------------------------------- dimensions

def _union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return {"min": [min(b["min"][k] for b in boxes) for k in range(3)],
            "max": [max(b["max"][k] for b in boxes) for k in range(3)]}


def _ends(box, axis, whole, m):
    """A dimension's ends on the part (the face toward the board's camera) and the offset that carries its line
    outside the whole construct, `m` beyond it: along x in front, along z on the left, a height at the back left."""
    lo, hi, W0, W1 = box["min"], box["max"], whole["min"], whole["max"]
    if axis == 0:
        a, b = [lo[0], lo[1], hi[2]], [hi[0], lo[1], hi[2]]
        off = [0, W0[1] - lo[1], W1[2] + m - hi[2]]
    elif axis == 2:
        a, b = [lo[0], lo[1], lo[2]], [lo[0], lo[1], hi[2]]
        off = [W0[0] - m - lo[0], W0[1] - lo[1], 0]
    else:   # at the back left, where it stands clear of the drawing
        a, b = [lo[0], lo[1], lo[2]], [lo[0], hi[1], lo[2]]
        off = [W0[0] - 0.7 * m - lo[0], 0, W0[2] - 0.7 * m - lo[2]]
    return a, b, off


def dimensions(scene, g, facts, mapping=None):
    """The facts the model has a span for, as dimensions: a length fact is drawn along the axis of the part (or the
    whole construct) it sizes, where that span is within 12 to 20% of it; the model's own figure goes beside the
    documented one when they differ by more than the fact's tolerance (at least 3 cm). Where the calibration map
    (ground-truth/map.json) names the parts and axis a quantity is measured on, that span is drawn."""
    parts = {p["id"]: p for p in scene.get("parts") or []}
    hist = history.is_historical(scene)
    pids = [None] + (history.period_ids(scene) if hist else [])
    default = history.default_period(scene) if hist else None
    hyp = history.default_hypothesis(scene) if hist else None
    boxes = {gp["id"]: _union(gp["instances"]) for gp in g["parts"]}

    def present(pid, period):
        return not hist or period is None or history.in_state(scene, parts[pid], period, hyp)

    def subject(period):
        return _union([boxes[i] for i in boxes if i in parts and present(i, period)
                       and not parts[i].get("context") and parts[i].get("role") != "ground"])

    whole = subject(default)
    if not whole:
        return []
    size = max(whole["max"][k] - whole["min"][k] for k in range(3))
    by_basis = {}
    for p in scene.get("parts") or []:
        for k in _basis_keys(p):
            by_basis.setdefault(k, []).append(p["id"])
    out = []
    for f in facts:
        v, unit = f.get("value"), f.get("unit")
        if unit not in LENGTH or not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
            continue
        val = v * LENGTH[unit]
        users = [i for i in by_basis.get(f["key"], []) if i in boxes]
        cands = []
        mp = (mapping or {}).get(f["quantity"]) or (mapping or {}).get(f["key"])
        if isinstance(mp, dict) and mp.get("measure", "extent") == "extent" and mp.get("axis") in ("x", "y", "z") \
                and isinstance(mp.get("parts"), str):
            period = mp.get("period") if mp.get("period") in pids else default
            hits = history._boxes(g, mp["parts"], period, scene, hyp)
            box = _union([b for _, b in hits])
            if box:
                ext = box["max"]["xyz".index(mp["axis"])] - box["min"]["xyz".index(mp["axis"])]
                if abs(ext - val) / val <= 0.2:
                    cands = [(box, 0.2, period, sorted({gp["id"] for gp, _ in hits}), "xyz".index(mp["axis"]))]
        if not cands and WHOLE.match(f["quantity"]):   # the whole construct's length, width or height
            cands.append((whole, 0.12, default, []))
        elif not cands and users:
            period = default if all(present(i, default) for i in users) else next(
                (p for p in pids[1:] if all(present(i, p) for i in users)), default)
            for i in users[:24]:
                gp = next(x for x in g["parts"] if x["id"] == i)
                cands += [(b, 0.05, period, [i]) for b in gp["instances"][:12]]
            cands.append((_union([boxes[i] for i in users]), 0.05, period, users))
        best = None
        for box, limit, period, ids, *only in cands:
            if not box:
                continue
            for axis in (only or range(3)):
                ext = box["max"][axis] - box["min"][axis]
                err = abs(ext - val) / val
                if err <= limit and (best is None or err < best[0]):
                    best = (err, box, axis, ext, period, ids)
        if not best:
            continue
        _, box, axis, ext, period, ids = best
        tol = max(LENGTH[unit] * float(f.get("tolerance") or 0), 0.03, 0.002 * val)
        # the whole construct's spans stand outside it; a part's beside the part
        # a part that spans most of the construct (a platform's length) stands outside it, like the whole's
        major = bool(ids) and ext >= 0.6 * (whole["max"][axis] - whole["min"][axis])
        m = 0.08 * size if not ids or major else 0.05 * size
        a, b, off = _ends(box, axis, whole if not ids or major else box, m)
        out.append({"m": round(m, 4), "key": f["key"], "label": f["label"], "value": v, "unit": unit, "metres": round(val, 4),
                    "model": round(ext, 4), "diff": abs(ext - val) > tol, "axis": "xyz"[axis],
                    "a": [round(x, 4) for x in a], "b": [round(x, 4) for x in b], "off": [round(x, 4) for x in off],
                    "period": period, "parts": ids, "whole": not ids, "mapped": bool(cands and len(cands[0]) > 4),
                    "major": major})
    by_key = {f["key"]: f for f in facts}
    # drawn at first: the whole construct's spans and the calibration map's, and of one quantity the reading the
    # model matches best; a part's own span appears when its figure is chosen
    order = sorted(range(len(out)), key=lambda i: (not out[i]["whole"], not (out[i]["mapped"] or out[i]["major"]),
                                                    by_key[out[i]["key"]]["quantity"],
                                                    abs(out[i]["model"] - out[i]["metres"]), -out[i]["metres"]))
    used, per_axis, qty = set(), {}, set()
    for i in order:   # at most DIMS_SHOWN at once, two along any axis, never one span or one quantity twice
        d = out[i]
        sig = (tuple(d["a"]), tuple(d["b"]))
        q = by_key[d["key"]]["quantity"]
        d["shown"] = ((d["whole"] or d["mapped"] or d["major"]) and len(used) < DIMS_SHOWN and sig not in used and d["period"] in (default, None)
                      and per_axis.get(d["axis"], 0) < 2 and q not in qty)
        if d["shown"]:
            used.add(sig)
            qty.add(q)
            per_axis[d["axis"]] = per_axis.get(d["axis"], 0) + 1
    for priority, i in enumerate(order):
        out[i]["priority"] = priority   # screen-space collisions keep the preferred reading first
    stack = {}
    for i in order:   # dimensions along one axis stand off one behind another, as on a drawing
        d = out[i]
        k = stack.get(d["axis"], 0)
        if d["shown"] and k:
            unit = math.sqrt(sum(x * x for x in d["off"])) or 1
            d["off"] = [round(x + x / unit * d["m"] * 1.4 * k, 4) for x in d["off"]]
            d["m"] = round(d["m"] * (1 + 0.7 * k), 4)
        if d["shown"]:
            stack[d["axis"]] = k + 1
    return out


# ---------------------------------------------------------------------------- photographs

DIRS = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0), "ne": (0.7071, -0.7071), "nw": (-0.7071, -0.7071),
        "se": (0.7071, 0.7071), "sw": (-0.7071, 0.7071)}
WORDS = {"north": "n", "south": "s", "east": "e", "west": "w", "northeast": "ne", "northwest": "nw",
         "southeast": "se", "southwest": "sw", "north-east": "ne", "north-west": "nw", "south-east": "se",
         "south-west": "sw"}
_DIR = re.compile(r"\b(north-?east|north-?west|south-?east|south-?west|north|south|east|west)(?:ern)?\b|"
                  r"\b(NE|NW|SE|SW|N|S|E|W)\b", re.I)


def _compass(text):
    def hit(m):
        w = (m.group(1) or "").lower()
        if w:
            return WORDS[w if w in WORDS else w.replace("-", "")]
        a = m.group(2)
        return a.lower() if a and a.isupper() else None
    t = str(text or "")
    m = re.search(r"\bfrom the\s+(.{0,30})", t, re.I)
    if m:
        for x in _DIR.finditer(m.group(1)):
            d = hit(x)
            if d:
                return d, False
    for x in _DIR.finditer(t):
        d = hit(x)
        if d:
            looking = re.search(r"\blooking\s+(?:to(?:wards?)?\s+)?(?:the\s+)?$", t[:x.start()], re.I)
            return d, bool(looking)
    return None, False


def stand(viewpoint, box):
    """Where a photograph was taken, from its viewpoint words, as a camera: {pos, aim, fov, how}; None for a
    drawing that is not a view (a section). Compass words put it outside the construct on that side at eye level (x
    east, z south, as worlds are laid out); "top", "plan" or "aerial" above it; "interior" inside. Approximate."""
    v = str(viewpoint or "")
    lo, hi = box["min"], box["max"]
    c = [(lo[k] + hi[k]) / 2 for k in range(3)]
    dx, dy, dz = (hi[k] - lo[k] for k in range(3))
    r = 0.5 * math.hypot(dx, dz)
    if re.search(r"\bsection\b|\belevation drawing\b|\bdetail drawing\b", v, re.I):
        return None
    if re.search(r"\btop\b|\bplan\b|\baerial\b|\bbird", v, re.I):
        return {"pos": [c[0], hi[1] + 2.2 * max(dx, dz), c[2] + 0.001], "aim": c, "fov": 40, "how": "above"}
    eye = lo[1] + min(1.6, 0.3 * dy + 0.4)
    if re.search(r"\binterior\b|\binside\b|\bcella\b", v, re.I):
        return {"pos": [c[0] - 0.3 * dx, eye, c[2]], "aim": [c[0] + 0.3 * dx, lo[1] + 0.4 * dy, c[2]], "fov": 64,
                "how": "inside"}
    d, opposite = _compass(v)
    if not d:
        return None
    ux, uz = DIRS[d]
    if opposite:
        ux, uz = -ux, -uz
    high = bool(re.search(r"\belevated\b|\bfrom above\b|\bhill\b", v, re.I))
    dist = r * 1.25 + 0.35 * max(dx, dz)
    return {"pos": [c[0] + ux * dist, (hi[1] + 0.6 * dist) if high else eye, c[2] + uz * dist],
            "aim": [c[0], lo[1] + 0.35 * dy, c[2]], "fov": 56, "how": "from the " + d.upper()}


def _photo_period(year, periods):
    """The period a photograph shows: the latest that began by its date, never one before photography; NOW
    (or the last) when it has no date."""
    best = None
    for p in periods:
        start = history.year_of(p.get("date"), last=False) if p.get("kind") != "now" else None
        if p.get("kind") == "now":
            if best is None:
                best = p
            continue
        if year is not None and start is not None and start <= year and start >= PHOTOGRAPHY:
            best = p
    now = next((p for p in periods if p.get("kind") == "now"), periods[-1] if periods else None)
    if year is None or best is None:
        return now and now.get("id")
    return best.get("id")


# ---------------------------------------------------------------------------- where a photograph was taken

VIEW_FOV = 34   # the construct page's vertical field of view for a view without its own `fov` (scene.VIEW_FOV)


def focal35(path):
    """A JPEG's 35 mm equivalent focal length from its EXIF (FocalLengthIn35mmFilm), or None."""
    import struct
    try:
        data = Path(path).read_bytes()[:131072]
    except OSError:
        return None
    i = data.find(b"Exif\0\0")
    if not data.startswith(b"\xff\xd8") or i < 0:
        return None
    tiff = data[i + 6:]
    if len(tiff) < 8 or tiff[:2] not in (b"II", b"MM"):
        return None
    e = "<" if tiff[:2] == b"II" else ">"

    def ifd(off):
        out = {}
        try:
            n = struct.unpack(e + "H", tiff[off:off + 2])[0]
            for k in range(min(n, 400)):
                tag, typ, cnt, val = struct.unpack(e + "HHI4s", tiff[off + 2 + 12 * k: off + 14 + 12 * k])
                out[tag] = (typ, val)
        except struct.error:
            pass
        return out
    try:
        top = ifd(struct.unpack(e + "I", tiff[4:8])[0])
        if 0x8769 not in top:
            return None
        exif = ifd(struct.unpack(e + "I", top[0x8769][1])[0])
        if 0xA405 in exif:
            v = struct.unpack(e + "H", exif[0xA405][1][:2])[0]
            return v if 8 <= v <= 1200 else None
    except struct.error:
        return None
    return None


def _view_camera(view, box, aspect=1.5, fov=VIEW_FOV):
    """A scene view (yaw, pitch, distance) as a camera fitted to `box` the way the construct page fits one: the
    eye, the point it looks at, its vertical field of view."""
    lo, hi = box["min"], box["max"]
    target = [(lo[k] + hi[k]) / 2 for k in range(3)]
    y, p = math.radians(view.get("yaw") or 0), math.radians(view.get("pitch") or 0)
    back = [math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p)]
    upw = [0, 0, -1] if abs(view.get("pitch") or 0) > 88 else [0, 1, 0]
    right = [upw[1] * back[2] - upw[2] * back[1], upw[2] * back[0] - upw[0] * back[2], upw[0] * back[1] - upw[1] * back[0]]
    n = math.sqrt(sum(x * x for x in right)) or 1
    right = [x / n for x in right]
    up = [back[1] * right[2] - back[2] * right[1], back[2] * right[0] - back[0] * right[2], back[0] * right[1] - back[1] * right[0]]
    tan_v = math.tan(math.radians(fov) / 2)
    tan_h, dist = tan_v * aspect, 1e-3
    for i in range(8):
        c = [hi[k] if i >> k & 1 else lo[k] for k in range(3)]
        d = [c[k] - target[k] for k in range(3)]
        x = abs(sum(d[k] * right[k] for k in range(3)))
        yy = abs(sum(d[k] * up[k] for k in range(3)))
        z = sum(d[k] * back[k] for k in range(3))
        dist = max(dist, z + x / (tan_h * 0.86), z + yy / (tan_v * 0.86))
    dist *= float(view.get("distance") or 1)
    eye = [target[k] + dist * back[k] for k in range(3)]
    # the marker: on the ground just outside the footprint, toward where the camera stands (its direction is
    # recorded, its distance is not)
    hx, hz = back[0], back[2]
    hn = math.hypot(hx, hz)
    reach = 0.6 * math.hypot(hi[0] - lo[0], hi[2] - lo[2]) + 0.04 * max(hi[k] - lo[k] for k in range(3))
    ground = [target[0] + hx / hn * reach, lo[1], target[2] + hz / hn * reach] if hn > 0.2 else None
    return {"pos": [round(x, 3) for x in eye], "aim": [round(x, 3) for x in target], "fov": round(fov, 2),
            "ground": [round(x, 3) for x in ground] if ground else None}


def _view_period(vid, periods):
    """The period a view belongs to, as the page reads it: its id is a period's, or begins with one and a dash."""
    for p in periods:
        if vid == p["id"] or str(vid).startswith(p["id"] + "-"):
            return p["id"]
    return None


def _solved_camera(cam, box):
    """A photograph record's own camera ({"eye": [x, y, z], "aim": [x, y, z], "fov": vertical degrees, "note": how it
    was found}), solved from points picked in the photograph, as a stand; None when it is missing or malformed."""
    if not isinstance(cam, dict):
        return None
    try:
        eye = [round(float(v), 3) for v in cam["eye"]]
        aim = [round(float(v), 3) for v in cam["aim"]]
        fov = float(cam["fov"])
    except (KeyError, TypeError, ValueError):
        return None
    if len(eye) != 3 or len(aim) != 3 or not 1.0 <= fov <= 170.0 or eye == aim:
        return None
    note = str(cam.get("note") or "solved from points picked in the photograph")
    return {"pos": eye, "aim": aim, "fov": round(fov, 3),
            "ground": [eye[0], round(box["min"][1], 3) if box else 0.0, eye[2]],
            "how": note, "view": None, "view_label": None, "lens": None, "recorded": True, "solved": True}


def _words(text):
    return set(re.findall(r"[a-z]+", str(text or "").lower().replace("north-", "north").replace("south-", "south")))


def photo_cameras(loc, scene, boxes, periods):
    """A function: a photograph's (file, viewpoint words, period) -> its camera, or None. In order: the view the
    builder matched the photograph to in the rounds (`references`: view=file, Construct's own record); else a scene
    view its viewpoint words name (a compass direction in the view's id or label, the photograph's period first);
    else, for a plan seen from above, a view looking down. Nothing is guessed beyond that."""
    from . import scene as scene_mod
    views = [v if "eye" not in v else dict(v, pitch=scene_mod.eye_camera(v["eye"], v["target"])["pitch"])
             for v in ((scene.get("presentation") or {}).get("views") or [])
             if isinstance(v, dict) and v.get("id") and ("yaw" in v and not v.get("distance_m") or
                                                         isinstance(v.get("eye"), list) and isinstance(v.get("target"), list))]
    part_boxes = boxes.get("parts") or {}
    refs = {}
    for cand in (loc["folder"] / "rounds" / "state.json", loc["folder"] / "state.json",
                 (loc["main"].parent / "state.json") if loc["main"] else None):
        st = _json(cand) if cand else None
        if isinstance(st, dict) and isinstance(st.get("references"), list):
            for r in st["references"]:
                if isinstance(r, str) and "=" in r:
                    vid, path = r.split("=", 1)
                    refs[Path(path).name] = vid
            break
    byid = {v["id"]: v for v in views}

    def camera(file, words, period, focal=None):
        how, view = None, None
        if refs.get(file) in byid:
            view, how = byid[refs[file]], "the view the builder compared it with"
        else:
            d, _ = _compass(words)
            if d:
                names = {"n": {"north", "n"}, "s": {"south", "s"}, "e": {"east", "e"}, "w": {"west", "w"},
                         "ne": {"northeast", "ne"}, "nw": {"northwest", "nw"}, "se": {"southeast", "se"},
                         "sw": {"southwest", "sw"}}[d]
                hits = [v for v in views if names & (_words(v["id"]) | _words(v.get("label")))]
                hits.sort(key=lambda v: (_view_period(v["id"], periods) != period, len(v["id"])))
                if hits:
                    view, how = hits[0], "the view its viewpoint words name"
            elif re.search(r"\btop\b|\bplan\b|\baerial\b", str(words or ""), re.I):
                tops = [v for v in views if abs(v.get("pitch") or 0) >= 70]
                if tops:
                    view, how = tops[0], "the view looking down on it"
        if not view:
            return None
        fov = round(math.degrees(2 * math.atan(12.0 / focal)), 2) if focal else view.get("fov") or VIEW_FOV
        lens = ("%d mm (35 mm equivalent) from the photograph's own record" % focal) if focal else None
        if "eye" in view:   # a view given as a camera stands where it says, looking where it says
            box = boxes.get(_view_period(view["id"], periods) or period) or boxes.get(period) or boxes.get(None)
            cam = {"pos": [round(float(x), 3) for x in view["eye"]], "aim": [round(float(x), 3) for x in view["target"]],
                   "fov": round(fov, 2), "ground": [round(float(view["eye"][0]), 3), round(box["min"][1], 3) if box else 0.0,
                                                    round(float(view["eye"][2]), 3)]}
            cam.update(how=how, view=view["id"], view_label=view.get("label") or view["id"], lens=lens,
                       recorded=how.startswith("the view the builder"))
            return cam
        if view.get("target"):   # a view of one part frames that part (or a placement's), as the page does
            tid = view["target"]
            box = _union([b for pid, b in part_boxes.items() if pid == tid or pid.startswith(tid + "/")])
        else:
            box = boxes.get(_view_period(view["id"], periods) or period) or boxes.get(period) or boxes.get(None)
        if not box:
            return None
        cam = _view_camera(view, box, 1.5, fov)
        cam.update(how=how, view=view["id"], view_label=view.get("label") or view["id"], lens=lens,
                   recorded=how.startswith("the view the builder"))
        return cam
    return camera


def photographs(loc, box, periods, images, notes, cameras=None):
    """The dossier's photographs and drawings from photos/credits.json: credit, licence, what it lets you do, where
    it was taken (a camera on the drawing) and the period it shows; the picture itself only when it is on disk."""
    credits = _json(loc["credits"], []) if loc["credits"] else []
    if not credits or not isinstance(credits, list):   # a dossier without photographs (an older one, say)
        return []
    base = loc["credits"].parent
    out = []
    for i, c in enumerate(credits):
        if not isinstance(c, dict) or not c.get("file"):
            continue
        name = str(c["file"])
        path = (base / name) if not name.startswith("photos/") else (base.parent / name)
        try:
            path.resolve().relative_to(base.parent.resolve())
        except ValueError:
            notes.append("photo %s is outside the dossier: left out" % name)
            continue
        year = history.year_of(str(c.get("date") or ""), last=False)
        vp = c.get("viewpoint") or ""
        drawing = bool(re.search(r"\bplan\b|\bsection\b|\bdrawing\b|\belevation\b|\bmap\b", "%s %s" % (vp, name), re.I))
        author = str(c.get("author") or "").strip()
        lic = str(c.get("licence") or c.get("license") or "")
        where = " via Wikimedia Commons" if "wikimedia" in str(c.get("page") or "") else ""
        row = {"i": i, "file": Path(name).name, "date": c.get("date"), "year": year, "viewpoint": vp,
               "author": author, "licence": lic, "licence_url": c.get("licence_url"), "page": c.get("page"),
               "shows": [str(s) for s in c.get("shows") or []][:12], "modified": c.get("modified"),
               "credit": c.get("credit") or ", ".join(x for x in (author, lic) if x) + where,
               "use": use_of("permitted" if lic else None, lic), "drawing": drawing,
               "img": None, "state": "missing"}
        row["period"] = _photo_period(year, periods) if periods else None
        pbox = (box or {}).get(row["period"]) or (box or {}).get(None)
        solved = _solved_camera(c.get("camera"), pbox)
        if solved:   # a camera solved from points picked in the photograph: where it stood, where it looked, its lens
            row["stand"] = solved
        elif drawing and not re.search(r"\btop\b|\bplan\b", vp, re.I):
            row["stand"] = None   # a section or an elevation drawing is not a view from anywhere
        elif cameras is not None:   # a construct: only a camera Construct's own record or the scene's views give
            row["stand"] = cameras(Path(name).name, vp, row["period"], focal35(path) if path.is_file() else None)
        else:   # a world: compass words read with x east and z south, as a world is laid out
            row["stand"] = stand(vp, pbox) if pbox else None
        if path.is_file() and row["use"]["trace"] != "yes":   # only an openly licensed picture goes on the page
            row["state"] = "not on the page: its licence is not recorded as an open one"
        elif path.is_file():
            row["state"] = "on disk"
            images.append((row, path))
        out.append(row)
    return out


def _shrink(paths):
    """Large pictures shrunk to PHOTO_EDGE pixels in a headless browser: {path: JPEG bytes}; {} without one."""
    from . import render
    if not paths or not render.find_browser():
        return {}
    out = {}
    with tempfile.TemporaryDirectory(prefix="construct-board-") as tmp:
        page = Path(tmp) / "shrink.html"
        page.write_text("<!doctype html><title>shrink</title><body data-ready=1></body>", encoding="utf-8")
        try:
            b = render.Browser(320, 240, 1.0)
        except Exception:   # no browser that starts: the large pictures stay links
            return {}
        try:
            try:
                b.open(page.as_uri())
            except Exception:
                return {}
            for p in paths:
                url = p.resolve().as_uri()
                try:
                    data = b.evaluate(
                        "(async () => { const im = new Image(); im.src = %s; await im.decode();"
                        " const k = Math.min(1, %d / Math.max(im.naturalWidth, im.naturalHeight));"
                        " const c = document.createElement('canvas'); c.width = Math.round(im.naturalWidth * k);"
                        " c.height = Math.round(im.naturalHeight * k); c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);"
                        " return c.toDataURL('image/jpeg', 0.82); })()" % (json.dumps(url), PHOTO_EDGE), timeout=90)
                except Exception:   # an image the browser cannot read stays a link
                    continue
                if isinstance(data, str) and data.startswith("data:image/jpeg;base64,"):
                    out[p] = base64.b64decode(data.split(",", 1)[1])
        finally:
            b.close()
    return out


def _embed(images, blobs, notes, shrink=True):
    """Put the pictures on the page: small ones as they are, large ones shrunk (when a browser can), within
    PHOTOS_MAX; the rest stay links with every credit."""
    big = [p for _, p in images if p.stat().st_size > PHOTO_INLINE and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    small = _shrink(big) if shrink else {}
    total = 0
    for row, p in images:
        mt = IMAGE_TYPES.get(p.suffix.lower())
        if not mt:
            row["state"] = "not an image the page can show"
            continue
        data = small.get(p)
        if data is not None:
            mt = "image/jpeg"
            row["shrunk"] = True
        elif p.stat().st_size <= PHOTO_INLINE or p.suffix.lower() in (".svg", ".gif"):
            data = p.read_bytes()
        else:
            row["state"] = "too large for the page (%.0f MB): open it from its folder" % (p.stat().st_size / 1e6)
            continue
        if total + len(data) > PHOTOS_MAX:
            row["state"] = "left off the page (the page holds %d MB of pictures)" % (PHOTOS_MAX // 1_000_000)
            continue
        total += len(data)
        bid = "img-%d" % len(blobs)
        blobs[bid] = "data:%s;base64,%s" % (mt, base64.b64encode(data).decode("ascii"))
        row["img"], row["state"] = bid, "on the page"
        row["bytes_on_disk"] = p.stat().st_size
    return total


# ---------------------------------------------------------------------------- the dossier's other notes

def _questions(path, source_ids, cites):
    """dossier/open_questions.md: one `- ` line each. A line the research step wrote as `- [about] A plain question?
    Where it stands.` gives its group, question and answer; any other line is shown as it is. Sources are the
    source ids (or short citations) it names."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        if not re.match(r"\s*[-*]\s+", line):
            continue
        t = re.sub(r"^\s*[-*]\s+", "", line).strip()
        about = None
        m = re.match(r"\[([^\]]{1,60})\]\s*(.*)$", t)
        if m:
            about, t = m.group(1).strip(), m.group(2)
        plain = re.sub(r"\*\*|`", "", t)
        q, a = None, plain
        k = plain.find("?")
        if 0 < k < 220:
            q, a = plain[:k + 1].strip(), plain[k + 1:].strip()
        ids = [s for s in source_ids if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(s), t)]
        ids += [s for s, c in cites.items() if s not in ids and len(c) > 3 and c in t]
        out.append({"about": about, "question": q, "answer": a, "sources": ids})
    return out


def _plans_and_data(sources, d):
    """Plans (drawings) and open data (datasets) with what their licences allow: the dossier's plans.json and
    open_data.json when the research step wrote them, else its sources of those kinds."""
    plans = _json(d / "plans.json", None) if d else None
    data = _json(d / "open_data.json", None) if d else None
    if not isinstance(plans, list):
        plans = [s for s in sources if s.get("kind") == "drawing"]
    if not isinstance(data, list):
        data = [s for s in sources if s.get("kind") == "dataset"]
    keep = ("id", "title", "author", "date", "scale", "rights", "licence", "ref", "url", "publisher", "what", "format",
            "crs", "attribution", "credit", "note", "source", "cite", "n")
    def row(x):
        r = {k: x[k] for k in keep if isinstance(x, dict) and x.get(k) is not None}
        r["ref"] = r.pop("ref", None) or r.pop("url", None)
        r["use"] = x.get("use") or use_of(x.get("rights"), x.get("licence") or x.get("title", ""), x.get("note") or "")
        return {k: v for k, v in r.items() if v is not None}
    return [row(x) for x in plans if isinstance(x, dict)], [row(x) for x in data if isinstance(x, dict)]


def _check(loc):
    """The held-out check as calibrate reported it; else sealed (how many figures are held out, from the import
    report: the held-out file itself is never opened)."""
    keep = ("key", "truth", "unit", "truth_tolerance", "source", "construct", "difference", "band",
            "effective_band", "inside", "status", "blindness", "blind", "blind_reason", "lineage", "period",
            "endpoints", "note")
    reports = []
    for path in loc.get("calibrations") or ([loc["calibration"]] if loc["calibration"] else []):
        cal = _json(path)
        if isinstance(cal, dict) and isinstance(cal.get("checks"), list):
            rows = [{k: c[k] for k in keep if k in c} for c in cal["checks"] if isinstance(c, dict)]
            reports.append({"state": "reported", "hypothesis": cal.get("hypothesis"), "checked": cal.get("checked"),
                            "inside": cal.get("inside"), "rate": cal.get("rate"), "rows": rows,
                            "unmapped": cal.get("unmapped") or [],
                            "file": path.relative_to(loc["folder"]).as_posix()})
    if reports:   # each calibration calibrate wrote (one per hypothesis, say), the first shown first
        return dict(reports[0], others=reports[1:])
    rep = _json(loc["build"] / "import-report.json", {}) if loc["build"] else {}
    if isinstance(rep, dict) and rep:
        return {"state": "sealed", "held_out": rep.get("held_out"), "truth_checks": rep.get("truth_checks"),
                "no_holdout": rep.get("no_holdout")}
    return {"state": "none"}


def _metrics(loc):
    m = _json(loc["metrics"], {}) if loc["metrics"] else {}
    t = m.get("time") if isinstance(m, dict) else None
    return {k: t[k] for k in ("rounds", "best_round", "active_seconds", "critic_seconds", "status", "builds", "tier")
            if k in t} if isinstance(t, dict) else None


# ---------------------------------------------------------------------------- the drawing (glTF)

def _glb(data, blobs):
    bid = "glb-%d" % len(blobs)
    blobs[bid] = base64.b64encode(gzip.compress(data, 6)).decode("ascii")
    return bid


def _periods(doc):
    rows = []
    for p in history.periods(doc):
        row = {k: p.get(k) for k in ("id", "label", "date", "kind")}
        row["year"] = history.year_of(p.get("date"), last=False) if p.get("kind") != "now" else None
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------- collect

def collect(target, images=True, shrink=True):
    """The board's data and its blobs (gzipped glTF, pictures): (data, blobs)."""
    loc = locate(target)
    blobs, notes, pics = {}, [], []
    d, kind = loc["dossier"], loc["kind"]
    build_sources = _json(loc["build"] / "sources.json", []) if loc["build"] else []
    build_facts = _json(loc["build"] / "facts.json", []) if loc["build"] else []
    data = {"format": "construct-board", "version": 1, "kind": kind, "notes": notes}
    if kind == "world":
        _world(loc, data, blobs, notes)
        box = data.pop("_box", None)
        scene = {"sources": loc["doc"].get("sources") or [], "facts": []}
    elif kind == "construct":
        scene = loc["doc"]
        box = _construct(loc, scene, data, blobs, build_facts)
    else:
        scene, box = {"sources": [], "facts": []}, None
        data.update(title=human(loc["folder"].name), summary=None, historical=False)
    # the dossier's sources: the build input's (every source but those only the held-out check cites), else the
    # dossier's own when nothing is held out yet (or this is the dossier alone)
    extra = list(build_sources or [])
    in_build = {s.get("id") for s in extra if isinstance(s, dict)} | {s.get("id") for s in scene.get("sources") or []
                                                                      if isinstance(s, dict)}
    dossier_sources = (_json(d / "sources.json", []) or []) if d else []
    extra += [s for s in dossier_sources if isinstance(s, dict)]
    data["sources"] = _sources(scene, extra if isinstance(extra, list) else [])
    if loc["build"]:   # a dossier source the build input left out (the import keeps all but the check's own)
        for s in data["sources"]:
            if s["id"] not in in_build:
                s["outside_build"] = True
    kinds = {s["id"]: s.get("kind") for s in data["sources"]}
    facts, seen = [], set()
    pool = list(scene.get("facts") or []) + list(build_facts if isinstance(build_facts, list) else [])
    if kind == "dossier" and not build_facts and d and not (d / "ground_truth.json").exists():
        pool += _json(d / "facts.json", []) or []   # nothing held out yet, so nothing can leak
    elif kind == "dossier" and not build_facts:
        notes.append("the figures appear once `construct dossier import` has split the held-out check from the "
                     "build input")
    for f in pool:
        if isinstance(f, dict) and f.get("key") and f["key"] not in seen:
            seen.add(f["key"])
            facts.append(fact_row(f, kinds))
    data["facts"] = facts
    if kind == "construct":
        mapping = _json(loc["map"]) if loc["map"] else None
        data["dims"] = dimensions(scene, data.pop("_g"), facts, mapping if isinstance(mapping, dict) else None)
    data["periods"] = data.get("periods") or []
    if d or loc["credits"]:
        cams = photo_cameras(loc, scene, box, data["periods"]) if kind == "construct" and box else None
        photos = photographs(loc, box, data["periods"], pics, notes, cams)
        plans, open_data = _plans_and_data(data["sources"], d)
        cites = {s["id"]: s["cite"] for s in data["sources"]}
        data["dossier"] = {"photos": photos, "plans": plans, "open_data": open_data,
                           "questions": _questions(d / "open_questions.md", list(cites), cites) if d else [],
                           "folder": "dossier"}
    else:
        plans, open_data = _plans_and_data(data["sources"], None)
        if open_data or plans:
            data["dossier"] = {"photos": [], "plans": plans, "open_data": open_data, "questions": [], "folder": None}
    pics += data.pop("_pics", [])
    qs = (data.get("dossier") or {}).get("questions") or []
    for q in qs:
        q["group"] = group_of("%s %s" % (q.get("question") or "", q.get("answer") or ""), None, q.get("about"))
    if kind != "world":
        data["part_groups"] = part_groups(scene, facts, qs)
    data["events"] = events(data, scene)
    data["stops"] = stops(data)
    data["check"] = _check(loc)
    data["metrics"] = _metrics(loc)
    data["images"] = {"on_page": 0, "on_disk": sum(p.stat().st_size for _, p in pics), "files": len(pics),
                      "removable": bool(pics)}
    if images and pics:
        data["images"]["on_page"] = _embed(pics, blobs, notes, shrink)
    elif pics:
        for row, _ in pics:
            row["state"] = "left off the page (--no-images)"
    data["references"] = [s["n"] for s in data["sources"] if s.get("kind") == "reference_image"]
    return data, blobs


def _construct(loc, scene, data, blobs, build_facts):
    from . import export
    g = scene_mod.compile_scene(scene)
    hist = history.is_historical(scene)
    sub = scene.get("subject") or {}
    data.update(id=scene.get("id"), title=scene.get("title"), summary=sub.get("summary"), accuracy=sub.get("accuracy"),
                category=sub.get("category"), historical=hist, parts=len(scene.get("parts") or []),
                rests=_rests(scene), _g=g, **_rounds(scene.get("authoring")))
    if hist:
        h = scene["history"]
        data.update(periods=_periods(scene), default=history.default_period(scene),
                    hypotheses=[{k: x.get(k) for k in ("id", "label", "confidence", "sources", "note")}
                                for x in h.get("hypotheses") or [] if isinstance(x, dict)],
                    default_hypothesis=history.default_hypothesis(scene), built=h.get("built"), claim=h.get("claim"),
                    measure={p: history.measure_scene(scene, g, p, history.default_hypothesis(scene))
                             for p in history.period_ids(scene)})
    else:
        data["measure"] = {"*": history.measure_scene(scene, g)}
    out, summary = export.render(scene, "glb", wire="edges", asset_root=str(loc["main"].parent))
    data["models"] = [{"blob": _glb(out["glb"], blobs), "period": None, "bytes": len(out["glb"])}]
    b = g["bounds"]
    boxes = {None: {"min": b["min"], "max": b["max"]}, "parts": {gp["id"]: _union(gp["instances"]) for gp in g["parts"]}}
    if hist:   # what stands in each period: a photograph's camera aims at that
        hyp = history.default_hypothesis(scene)
        parts = {p["id"]: p for p in scene["parts"]}
        for per in history.period_ids(scene):
            u = _union([_union(gp["instances"]) for gp in g["parts"] if gp["id"] in parts
                        and not parts[gp["id"]].get("context") and parts[gp["id"]].get("role") != "ground"
                        and history.in_state(scene, parts[gp["id"]], per, hyp)])
            if u:
                boxes[per] = u
    return boxes


def _thumb(folder, blobs):
    for name in ("thumb.jpg", "thumb.png", "hero.jpg"):
        p = folder / name
        if p.is_file() and p.stat().st_size <= THUMB_MAX:
            bid = "img-%d" % len(blobs)
            blobs[bid] = "data:%s;base64,%s" % (IMAGE_TYPES[p.suffix.lower()], base64.b64encode(p.read_bytes()).decode("ascii"))
            return bid
    return None


def _world(loc, data, blobs, notes):
    from . import world as world_mod
    path, doc = loc["main"], world_mod.load(loc["main"])
    g, cache = world_mod._compiled_all(doc, path.parent, None, False)
    groups, order = {}, []
    for rec, child in world_mod._sources(path, g, cache, None, False):
        key = rec["construct"]
        if key not in groups:
            src = child.get("_scene") or {}
            cg = {k: child[k] for k in ("parts", "bounds") if k in child}
            sub = src.get("subject") or {}
            folder = Path(child["_path"]).parent
            measure = None
            try:
                measure = history.measure_scene(src, child, history.default_period(src) if history.is_historical(src)
                                                else None, history.default_hypothesis(src) if history.is_historical(src) else None)
            except (KeyError, TypeError, ValueError):
                pass
            kinds = {s.get("id"): s.get("kind") for s in src.get("sources") or [] if isinstance(s, dict)}
            ks = set(kinds.values())
            rests_on = "records" if ks & RECORDS else "photographs" if "reference_image" in ks else "request"
            groups[key] = {"rests_on": rests_on, "construct": key, "title": src.get("title") or rec.get("title"), "summary": sub.get("summary"),
                           "accuracy": sub.get("accuracy"), "parts": len(src.get("parts") or cg.get("parts") or []),
                           "historical": history.is_historical(src), "measure": measure,
                           "periods": _periods(src) if history.is_historical(src) else [],
                           "sources": _sources(src, []), "facts": [fact_row(f, kinds) for f in src.get("facts") or []
                                                                    if isinstance(f, dict) and f.get("key")],
                           "placements": [], "thumb": _thumb(folder, blobs), **_rounds(src.get("authoring"))}
            order.append(key)
        groups[key]["placements"].append(rec["id"])
    recs = []
    wsrc = {s.get("id") for s in doc.get("sources") or [] if isinstance(s, dict)}
    rests = {}
    for r in g["world"]["placements"]:
        pv = r.get("provenance") or {}
        rec = {k: r.get(k) for k in ("id", "label", "title", "construct", "at", "yaw", "scale", "periods", "note")}
        rec["provenance"] = pv
        recs.append(rec)
        got = []
        for axis in ("position", "orientation", "footprint", "height", "identity"):
            s = (pv.get(axis) or {}).get("source") if isinstance(pv.get(axis), dict) else None
            if s in wsrc and s not in got:
                got.append(s)
        rests[r["id"]] = got
    hist = history.is_historical(doc)
    models = []
    with tempfile.TemporaryDirectory(prefix="construct-board-") as tmp:
        for p in (history.period_ids(doc) if hist else [None]):
            out = Path(tmp) / "world.glb"
            world_mod.export(path, out, period=p)
            data_b = out.read_bytes()
            models.append({"blob": _glb(data_b, blobs), "period": p, "bytes": len(data_b)})
    data.update(id=doc.get("id"), title=doc.get("title"), summary=doc.get("summary"), historical=hist,
                parts=len(g["parts"]), placements=recs, groups=[groups[k] for k in order], rests=rests,
                models=models, measure=g["world"].get("measure") or {"*": history.world_measure(doc, g)},
                **_rounds(doc.get("authoring")))
    if hist:
        data.update(periods=_periods(doc), default=history.default_period(doc), claim=doc["history"].get("claim"),
                    built=doc["history"].get("built"), hypotheses=[], default_hypothesis=None)
    b = g["bounds"]
    data["_box"] = {None: {"min": b["min"], "max": b["max"]}}
    # the photograph a world was built from, beside it (credited by the world's reference-image source)
    ref = next((s for s in doc.get("sources") or [] if isinstance(s, dict) and s.get("kind") == "reference_image"), None)
    if ref is None:   # else the reference picture most of its constructs cite
        seen = {}
        for g_ in groups.values():
            for s in g_["sources"]:
                if s.get("kind") == "reference_image":
                    k = s.get("ref") or s.get("title")
                    seen.setdefault(k, [0, s])[0] += len(g_["placements"])
        ref = max(seen.values(), key=lambda x: x[0])[1] if seen else {}
    data["world_images"], data["_pics"] = [], []
    for name in ("reference.jpg", "reference.jpeg", "reference.png", "reference.webp"):
        p = path.parent / name
        if p.is_file():
            lic = ref.get("licence") or ""
            row = {"i": 0, "file": name, "credit": ref.get("credit") or ref.get("title") or "The world's reference picture",
                   "licence": lic, "page": ref.get("ref"), "use": use_of(ref.get("rights"), lic or ref.get("title", ""),
                                                                         ref.get("note") or ""),
                   "img": None, "state": "on disk"}
            data["world_images"].append(row)
            data["_pics"].append((row, p))
            break


# ---------------------------------------------------------------------------- the palette

def _mix(a, b, k):
    """Colour a moved a share k of the way to b (hex)."""
    x, y = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x[i] + (y[i] - x[i]) * k) for i in range(3))


def palette():
    """The board's colours, read from the construct page itself (viewer/hologram.js's house palette and
    viewer/template.html's tokens), so the two never drift apart: near-black, the light tones, cyan, violet."""
    js = (HERE / "viewer" / "hologram.js").read_text(encoding="utf-8")
    tpl = (HERE / "viewer" / "template.html").read_text(encoding="utf-8")
    m = re.search(r'violet:\s*\{\s*tones:\s*\[([^\]]+)\],\s*base:\s*"(#[0-9a-fA-F]{6})"', js)
    tones = re.findall(r'"(#[0-9a-fA-F]{6})"', m.group(1))
    root = dict(re.findall(r"--(ink|dim|accent):\s*(#[0-9a-fA-F]{6})", tpl))
    bg = re.search(r"html, body \{[^}]*background:\s*(#[0-9a-fA-F]{6})", tpl).group(1)
    swatch = dict(re.findall(r"\.legend \.(\w+) \.swatch \{ background: (#[0-9a-fA-F]{6}); \}", tpl))
    warn = re.search(r"\.meta\.warn \{ color: (#[0-9a-fA-F]{6}); \}", tpl).group(1)
    base, dark = m.group(2), tones[7]
    return {"bg": bg, "sheet": base, "ink": root["ink"], "mid": root["dim"], "dim": dark, "bright": tones[1],
            "line": tones[6], "violet": tones[4], "accent": root["accent"], "conflict": warn,
            "ok": swatch.get("user_supplied", tones[6]),
            "rule": _mix(bg, dark, 0.45), "rule2": _mix(bg, dark, 0.7), "hi": _mix(bg, tones[4], 0.14),
            "hi2": _mix(bg, tones[4], 0.09), "fill": _mix(bg, tones[4], 0.06), "fillon": _mix(bg, tones[6], 0.16)}


# ---------------------------------------------------------------------------- the page

def page(data, blobs):
    """The board as one self-contained HTML page."""
    tpl = TEMPLATE.read_text(encoding="utf-8")
    three = THREE.read_text(encoding="utf-8")
    safe = lambda s: s.replace("</", "<\\/")
    blob_tags = "".join('<script type="text/plain" id="%s">%s</script>\n' % (k, v) for k, v in blobs.items())
    title = str(data.get("title") or "Evidence board")
    out = tpl.replace("<title>Evidence board</title>", "<title>%s, evidence board</title>" % _esc(title), 1)
    out = out.replace("/*__THREE_BUNDLE__*/", safe(three), 1)
    pal = palette()
    out = out.replace("/*__PALETTE__*/", " ".join("--%s: %s;" % kv for kv in pal.items()), 1)
    out = out.replace("/*__BOARD__*/", "window.BOARD_PALETTE = %s;\nwindow.BOARD = %s;" % (
        json.dumps(pal), safe(json.dumps(data, ensure_ascii=False))), 1)
    out = out.replace("<!--__BLOBS__-->", blob_tags, 1)
    return out


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def write(target, out=None, images=True, shrink=True):
    """Collect and write the board. Returns a summary."""
    data, blobs = collect(target, images, shrink)
    loc_folder = locate(target)["folder"]
    out = Path(out) if out else loc_folder / "board.html"
    if out.is_dir() or (not out.suffix and not out.exists()):
        out = out / "board.html"
    html = page(data, blobs)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    d = data.get("dossier") or {}
    return {"page": str(out), "bytes": len(html.encode("utf-8")), "kind": data["kind"], "title": data.get("title"),
            "sources": len(data["sources"]), "facts": len(data["facts"]), "dimensions": len(data.get("dims") or []),
            "periods": [p["id"] for p in data.get("periods") or []], "photos": len(d.get("photos") or []),
            "photos_on_page": sum(1 for p in d.get("photos") or [] if p.get("img")),
            "questions": len(d.get("questions") or []), "check": data["check"]["state"],
            "rounds": len(data.get("rounds") or []), "notes": data["notes"]}


def remove_images(target):
    """Delete the dossier's downloaded pictures (the files photos/credits.json lists, inside the dossier only),
    keeping credits.json: every link, credit, date and viewpoint stays, and the board shows links instead."""
    loc = locate(target)
    if not loc["credits"]:
        return {"removed": 0, "bytes": 0, "kept": "nothing to remove: no dossier/photos/credits.json"}
    base = loc["credits"].parent
    gone, freed = [], 0
    for c in _json(loc["credits"], []) or []:
        if not isinstance(c, dict) or not c.get("file"):
            continue
        name = str(c["file"])
        p = ((base / name) if not name.startswith("photos/") else (base.parent / name)).resolve()
        try:
            p.relative_to(base.resolve())
        except ValueError:
            continue
        if p.is_file() and p.suffix.lower() in IMAGE_TYPES:
            freed += p.stat().st_size
            p.unlink()
            gone.append(p.name)
    return {"removed": len(gone), "bytes": freed, "files": gone,
            "kept": "%s: every link, credit, date and viewpoint" % loc["credits"].relative_to(loc["folder"]).as_posix()}


# ---------------------------------------------------------------------------- the command

def add_parser(sub):
    p = sub.add_parser("board", help="the evidence board: one page that shows what a construct, a world or a "
                                     "historical dossier stands on (sources, facts as dimensions, certainty as line "
                                     "types, then and now, photographs where they were taken, the check)")
    p.add_argument("target", help="a project folder, a scene.json or a world.json")
    p.add_argument("--out", help="the page to write (default: board.html in the project folder)")
    p.add_argument("--no-images", action="store_true", help="leave the downloaded pictures off the page (links only)")
    p.add_argument("--no-shrink", action="store_true", help="never start a headless browser to shrink large pictures")
    p.add_argument("--remove-images", action="store_true",
                   help="delete the dossier's downloaded pictures (ask the user first); every link and credit stays")
    p.add_argument("--json", action="store_true", help="print the summary as JSON")


def main(args, out):
    try:
        if args.remove_images:
            res = remove_images(args.target)
        else:
            res = write(args.target, args.out, not args.no_images, not args.no_shrink)
    except (BoardError, scene_mod.SceneError, ValueError) as exc:
        out.write("error: %s\n" % exc)
        return 2
    if args.json:
        out.write(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    elif args.remove_images:
        out.write("removed %d pictures (%.1f MB); kept %s\n" % (res["removed"], res["bytes"] / 1e6, res["kept"]))
    else:
        out.write("board: %s (%.1f MB)\n" % (res["page"], res["bytes"] / 1e6))
        out.write("%s, %d sources, %d facts (%d drawn as dimensions), %d photographs (%d on the page), %d questions, "
                  "check %s\n" % (res["kind"], res["sources"], res["facts"], res["dimensions"], res["photos"],
                                  res["photos_on_page"], res["questions"], res["check"]))
        for n in res["notes"]:
            out.write("note: %s\n" % n)
    return 0
