"""What `check` holds a construct's claims to: the evidence saved in its project (docs/PROVENANCE.md).

Evidence is acquired by tools; the agent only points at it. `construct fetch` saves pictures and page snapshots and
writes their entries (fetch.py); here `check` notices an entry the tool did not write. Every finding is a warning,
and only with the scene's folder (`base`): the scene alone cannot say what was saved.
"""

import hashlib
import json
import re
import unicodedata
from pathlib import Path


def dossiers(base):
    """The dossier folders a construct reads: beside its scene, or one or two folders up (a world's member), the
    same places the face check looks (audit.saved_photos)."""
    if base is None:
        return []
    base = Path(base)
    seen, out = set(), []
    for d in (base, base.parent, base.parent.parent):
        p = d / "dossier"
        if p.is_dir() and p.resolve() not in seen:
            seen.add(p.resolve())
            out.append(p)
    return out


def _entries(path):
    try:
        doc = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    except (OSError, ValueError):
        return []
    return [e for e in doc if isinstance(e, dict)] if isinstance(doc, list) else []


def _file_of(listing, entry):
    """The file an entry names, inside its dossier; None when it names none or one outside it."""
    name = str(entry.get("file") or "")
    if not name:
        return None
    folder = listing.parent
    path = (folder.parent / name) if name.startswith(folder.name + "/") else (folder / name)
    try:
        if not path.resolve().is_relative_to(folder.parent.resolve()):
            return None
    except OSError:
        return None
    return path


def _sha(path):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def credit_problems(base):
    """(code, file, message) for each entry in dossier/photos/credits.json or dossier/pages/index.json that the fetch
    tool did not write (no fetched_at or sha256: `credit-unfetched`), or whose saved file no longer matches the hash
    it recorded (`credit-altered`). A file that is gone is not judged here (the board keeps credits whose pictures
    were removed; the face check asks for the picture)."""
    out = []
    for d in dossiers(base):
        for listing, hashed in ((d / "photos" / "credits.json", "sha256"), (d / "pages" / "index.json", "snapshot_sha256")):
            where = "%s/%s" % (listing.parent.name, listing.name)
            for e in _entries(listing):
                name = str(e.get("file") or "?")
                if not e.get("fetched_at") or not e.get("sha256") or (hashed != "sha256" and not e.get(hashed)):
                    out.append(("credit-unfetched", name,
                                "%s: its entry in %s was not written by construct fetch (no fetched_at or sha256): "
                                "what it records was typed, not acquired" % (name, where)))
                    continue
                path = _file_of(listing, e)
                if path is None or not path.is_file():
                    continue
                digest = _sha(path)
                if digest is not None and digest != e.get(hashed):
                    out.append(("credit-altered", name,
                                "%s: the file no longer matches the sha256 construct fetch recorded in %s: it was "
                                "changed after it was fetched" % (name, where)))
    return out


# ---------------------------------------------------------------------------- quoted facts

# the kinds of source a quote is never asked of: what the user said (the request is the record), and data a tool
# reads (an elevation model, coastlines, a recorded run), whose values are computed from the file, not stated in a
# sentence
UNQUOTED_KINDS = ("user_request", "user_supplied", "dataset")
QUOTE_CODES = ("fact-unquoted", "quote-missing", "number-not-in-quote")
LENGTHS = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "in": 0.0254, "ft": 0.3048}
UNIT_WORDS = {"mm": "mm", "millimetre": "mm", "millimetres": "mm", "millimeter": "mm", "millimeters": "mm",
              "cm": "cm", "centimetre": "cm", "centimetres": "cm", "centimeter": "cm", "centimeters": "cm",
              "m": "m", "metre": "m", "metres": "m", "meter": "m", "meters": "m", "km": "km",
              "in": "in", "inch": "in", "inches": "in", '"': "in", "″": "in", "ft": "ft", "foot": "ft",
              "feet": "ft", "'": "ft", "′": "ft"}
_NUM = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?)\s*(millimet(?:re|er)s?|centimet(?:re|er)s?|"
                  r"met(?:re|er)s?|inch(?:es)?|feet|foot|mm|cm|km|in|ft|m|\"|'|″|′)?(?![a-z])", re.I)
TOLERANCE = 0.005   # a quoted figure agrees with the fact within 0.5% (a converted unit rounds)


def norm(text):
    """Text compared as a quote: Unicode-normalised, case-folded, typographic quotes and dashes made plain, table cell
    separators dropped, whitespace collapsed."""
    t = unicodedata.normalize("NFKC", str(text)).casefold()
    t = t.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2013: "-", 0x2014: "-", 0x2212: "-",
                     ord("|"): " "})
    return re.sub(r"\s+", " ", t).strip()


def numbers(text):
    """[(value, unit or None)] for every figure in a text: thousands separators read, a decimal comma read as a
    point, units in words or symbols."""
    out = []
    for m in _NUM.finditer(unicodedata.normalize("NFKC", str(text))):
        raw, unit = m.group(1), m.group(2)
        if "," in raw and re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", raw):
            raw = raw.replace(",", "")
        else:
            raw = raw.replace(",", ".")
        try:
            out.append((float(raw), UNIT_WORDS.get(unit.lower()) if unit else None))
        except ValueError:
            continue
    return out


def _agrees(a, b):
    return abs(a - b) <= TOLERANCE * max(abs(a), abs(b), 1e-12)


def figure_in(value, unit, text):
    """Whether a numeric value appears in a text: the same figure (any unit, or none), or a length in another of
    in/ft/mm/cm/m/km converted, within 0.5%."""
    for n, u in numbers(text):
        if _agrees(n, value):
            return True
        if unit in LENGTHS and u in LENGTHS and _agrees(n * LENGTHS[u] / LENGTHS[unit], value):
            return True
    return False


def _url(u):
    u = str(u or "").strip()
    u = u.split("#", 1)[0]
    return u[:-1] if u.endswith("/") else u


def source_texts(source, base):
    """The saved texts of a source: the snapshots `construct fetch` saved of its `ref` (or `url`), and a document
    saved in the project that its ref names by path. [(file, text)]; [] when nothing is saved."""
    if not isinstance(source, dict):
        return []
    refs = [source.get(k) for k in ("ref", "url") if source.get(k)]
    want = {_url(r) for r in refs}
    out = []
    for d in dossiers(base):
        listing = d / "pages" / "index.json"
        for e in _entries(listing):
            if _url(e.get("page")) in want:
                path = _file_of(listing, e)
                # only a snapshot as the tool saved it: one typed or changed since holds no quote
                if path is not None and path.is_file() and e.get("snapshot_sha256") and _sha(path) == e["snapshot_sha256"]:
                    out.append((str(e.get("file")), _text(path)))
    roots = [Path(base)] + [d.parent for d in dossiers(base)] if base is not None else []
    for r in refs:
        if "://" in str(r):
            continue
        for root in roots:
            p = root / str(r)
            try:
                inside = p.resolve().is_relative_to((root / "dossier").resolve())
            except OSError:
                inside = False
            if inside and p.is_file():
                out.append((str(r), _text(p)))
                break
    return out


def _text(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if path.suffix == ".txt" and text.startswith("url: "):   # a snapshot: its header is not the page
        text = text.split("\n\n", 1)[1] if "\n\n" in text else ""
    return text


def quote_findings(fact, source, base, recorded=False):
    """(code, message) for a fact graded verified: no quote (`fact-unquoted`) and a quote not found in any saved
    text of its source (`quote-missing`), both only with the scene's folder (`base`: the scene alone cannot say what
    was saved, as for the faces); a numeric value not in its quote (`number-not-in-quote`). Facts from the user, from
    a dataset and the facts of a recorded run are not asked."""
    if not isinstance(fact, dict) or fact.get("certainty") != "verified" or recorded:
        return []
    kind = source.get("kind") if isinstance(source, dict) else None
    if kind in UNQUOTED_KINDS:
        return []
    key = fact.get("key")
    quote = fact.get("quote")
    if not isinstance(quote, str) or not quote.strip():
        if base is None:
            return []
        return [("fact-unquoted", "fact %s: verified, but it carries no \"quote\": the exact sentence or table row of "
                 "its source that gives it" % key)]
    out = []
    if base is not None:
        texts = source_texts(source, base)
        if not texts:
            out.append(("quote-missing", "fact %s: its source %s has no saved snapshot or document (construct fetch "
                        "saves one in dossier/pages/), so its quote cannot be found" % (key, fact.get("source"))))
        elif not any(norm(quote) in norm(t) for _, t in texts):
            out.append(("quote-missing", "fact %s: its quote is not in the saved text of %s (%s)" % (
                key, fact.get("source"), ", ".join(f for f, _ in texts[:3]))))
    v = fact.get("value")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        written = fact.get("as_written")
        if isinstance(written, str) and written.strip():
            if norm(written) not in norm(quote):
                out.append(("number-not-in-quote", "fact %s: as_written %r is not in its quote" % (key, written)))
            elif numbers(written) and not figure_in(v, fact.get("unit"), written) and \
                    any(u in LENGTHS for _, u in numbers(written)) and fact.get("unit") in LENGTHS:
                out.append(("number-not-in-quote", "fact %s: as_written %r is not %g %s" % (key, written, v, fact.get("unit"))))
        elif not figure_in(v, fact.get("unit"), quote):
            out.append(("number-not-in-quote", "fact %s: %g%s is not in its quote (as written, or converted between "
                        "in, ft, mm, cm and m within 0.5%%)" % (key, v, " " + fact["unit"] if fact.get("unit") else "")))
    return out


# ---------------------------------------------------------------------------- claims about shape: traces

TRACE_CODES = ("traced-no-trace", "trace-unbacked", "trace-edited")
# an outline built from fewer than this share of its trace's points (counted as construct trace keeps them, at most
# FIT_POINTS) was cut, not resampled: horns and cutaways come out with corners (the guitars: 240-point traces cut to
# 60-80). Corners the trace lacks are not looked for: telling them from the trace's own turns is not reliable cheaply.
COARSE_SHARE = 0.5
FIT_POINTS = 128
PHOTO_EXT = (".jpg", ".jpeg", ".png", ".gif", ".webp")


def trace_files(part):
    """The trace files a part's basis names: [{"kind": "trace", "file": ...}, ...] -> [file]."""
    return [str(b["file"]) for b in part.get("basis") or [] if isinstance(b, dict) and b.get("kind") == "trace"
            and isinstance(b.get("file"), str)]


def _vector(v):
    return isinstance(v, list) and 2 <= len(v) <= 5 and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                           for x in v)


def outline_points(shape):
    """How many outline points a shape is drawn from: the point lists its vocabulary takes (a lathe's or an
    extrusion's profile, a tube's or a battlement's path, a curve's points, a set of paths, a loft's sections), read
    from the form of its values, never from a list of types. 0 for a shape made from its dimensions alone (a box, a
    cylinder, a tower, a facade...), whose shape is its dimensions, and for terrain, a sampled height grid from data
    rather than an outline. A mesh counts its vertices: its triangles and edges are indices, not points."""
    if not isinstance(shape, dict) or shape.get("type") == "terrain":
        return 0
    if shape.get("type") == "mesh":
        return len(shape.get("vertices") or [])
    n = 0
    for v in shape.values():
        if not isinstance(v, list) or not v:
            continue
        if all(_vector(x) for x in v):
            n += len(v)
        elif all(isinstance(x, list) and x and all(_vector(y) for y in x) for x in v):
            n += sum(len(x) for x in v)
    return n


def shape_traced(part):
    """Whether a part's provenance says its shape is traced: certainty "traced", or {"shape": "traced"}."""
    c = part.get("certainty")
    return (c.get("shape") if isinstance(c, dict) else c) == "traced"


def saved_photo_hashes(base):
    """{sha256: path} of every picture saved in a dossier's photos/ (the dossiers the construct reads)."""
    out = {}
    for d in dossiers(base):
        folder = d / "photos"
        if not folder.is_dir():
            continue
        for p in sorted(folder.rglob("*")):
            if p.is_file() and p.suffix.lower() in PHOTO_EXT:
                h = _sha(p)
                if h:
                    out.setdefault(h, p)
    return out


def _load_trace(base, name):
    """(path, document) of a trace file named relative to the scene's folder (or a project folder above it), inside
    it; (None, None) when there is none."""
    roots = [Path(base)] + [d.parent for d in dossiers(base)]
    for root in roots:
        p = root / name
        try:
            if not p.resolve().is_relative_to(root.resolve()) or not p.is_file():
                continue
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and doc.get("format") != "construct-trace" and isinstance(doc.get("trace"), dict):
            doc = doc["trace"]   # what trace-image writes: the fit, with the model's trace inside it
        if isinstance(doc, dict) and doc.get("format") == "construct-trace":
            return p, doc
    return None, None


def traces_of(scene, base):
    """[(name, path, document)] of the traces a scene's parts name in their basis and of the construct-traces in the
    project's traces/ folder, each once; [] without the folder."""
    if base is None:
        return []
    names = []
    for p in scene.get("parts") or []:
        if isinstance(p, dict):
            names += [n for n in trace_files(p) if n not in names]
    folder = Path(base) / "traces"
    if folder.is_dir():
        names += [("traces/" + q.name) for q in sorted(folder.glob("*.json")) if ("traces/" + q.name) not in names]
    out = []
    for n in names:
        path, doc = _load_trace(base, n)
        if path is not None:
            out.append((n, path, doc))
    return out


def trace_photo(doc, trace_path, base, photos):
    """The saved photo a trace was read from: by its recorded sha256 among the saved photos, or by its recorded file
    when that file is one of them. None when no saved photo backs it."""
    rec = doc.get("photo") if isinstance(doc.get("photo"), dict) else {}
    if rec.get("sha256"):
        return photos.get(rec["sha256"])
    if rec.get("file"):
        for root in [trace_path.parent, trace_path.parent.parent, Path(base)] + [d.parent for d in dossiers(base)]:
            p = root / str(rec["file"])
            if p.is_file():
                h = _sha(p)
                if h in photos:
                    return photos[h]
    return None


def trace_findings(scene, base, verify=False, notes=None):
    """(code, part id, message) for the claims a scene's parts make about shape:
    `traced-no-trace`, a part whose outline (a shape drawn from points: outline_points) is graded traced but whose
    basis names no trace file in the project (without the folder: none at all; a box or a cylinder traced from a
    drawing's dimensions has no outline to trace); `trace-unbacked`, a trace it names whose photo matches no saved photo; with `verify`,
    `trace-edited`, a trace-photo trace whose outline its own tool, re-run with the recorded parameters, does not
    give again (a trace it cannot read again here is said in `notes`)."""
    out, seen = [], {}
    notes = [] if notes is None else notes
    photos = saved_photo_hashes(base) if base is not None else {}
    for p in scene.get("parts") or []:
        if not isinstance(p, dict):
            continue
        pid, files = p.get("id"), trace_files(p)
        found = []
        for name in files:
            if base is None:
                found.append(name)
                continue
            if name not in seen:
                seen[name] = _load_trace(base, name)
            path, doc = seen[name]
            if path is None:
                continue
            found.append(name)
        for name in found if base is not None else []:   # built from its trace: from its points, not a few of them
            doc = seen[name][1]
            have, want = outline_points(p.get("shape")), min(len(doc.get("outline") or []), FIT_POINTS)
            if have and have < COARSE_SHARE * want:
                out.append(("outline-coarse", pid,
                            "its outline has %d points against the %d its trace %s gives: build it from the trace's own "
                            "points, resampled smoothly (construct trace keeps up to %d), never cut to a few dozen" % (
                                have, len(doc.get("outline") or []), name, FIT_POINTS)))
        if shape_traced(p) and outline_points(p.get("shape")) and not found:
            out.append(("traced-no-trace", pid,
                        "its outline is graded traced, but no trace file backs it%s: trace the saved drawing or photo "
                        "and name the file in basis, or grade the shape inferred" % (
                            (" (%s not found)" % ", ".join(files)) if files else "")))
    if base is None:
        return out
    for name, (path, doc) in seen.items():
        if path is None:
            continue
        users = [p.get("id") for p in scene.get("parts") or [] if isinstance(p, dict) and name in trace_files(p)]
        photo = trace_photo(doc, path, base, photos)
        if photo is None:
            rec = doc.get("photo") if isinstance(doc.get("photo"), dict) else None
            out.append(("trace-unbacked", users[0] if users else None,
                        "the trace %s %s: no saved photo backs it" % (name, "records no photo" if not rec else
                        "names a photo (%s) that matches no picture saved in dossier/photos/" % (
                            rec.get("file") or rec.get("sha256", "")[:12]))))
            continue
        tracer = doc.get("tracer") if isinstance(doc.get("tracer"), dict) else {}
        if verify and tracer.get("tool") == "trace-photo":
            from . import tracephoto
            try:
                again = tracephoto.retrace(doc, photo)
            except tracephoto.TraceError as exc:   # a photo this host cannot read (no browser): said, never guessed
                notes.append("the trace %s was not read again: %s" % (name, exc))
                continue
            img = doc.get("image") or {}
            tol = max(2.0, 0.005 * max(img.get("width") or 0, img.get("height") or 0))
            gap = tracephoto.outline_gap([tuple(q) for q in doc.get("outline") or []], [tuple(q) for q in again])
            if gap > tol:
                out.append(("trace-edited", users[0] if users else None,
                            "the trace %s is not what trace-photo reads from %s with its recorded parameters: its "
                            "outline is up to %.0f px away (more than %.0f): it was edited by hand" % (
                                name, photo.name, gap, tol)))
    return out


# ---------------------------------------------------------------------------- designs built from real things

def principle_findings(scene, base):
    """(part id, message) for each "principle" basis entry with no quote, or (with the scene's folder) a quote not in
    any saved snapshot or document of its source: a design rule is held to the text it comes from, as a fact is."""
    sources = {s.get("id"): s for s in scene.get("sources") or [] if isinstance(s, dict)}
    out = []
    for p in scene.get("parts") or []:
        if not isinstance(p, dict):
            continue
        for b in p.get("basis") or []:
            if not isinstance(b, dict) or b.get("kind") != "principle":
                continue
            quote, sid = b.get("quote"), b.get("source")
            if not isinstance(quote, str) or not quote.strip():
                out.append((p.get("id"), "it rests on a principle from %s with no quote: quote the sentence of the saved "
                                         "page that states the rule" % sid))
            elif base is not None:
                texts = source_texts(sources.get(sid), base)
                if not any(norm(quote) in norm(t) for _, t in texts):
                    out.append((p.get("id"), "its principle's quote is not in %s" % (
                        "any saved text of %s" % sid if texts else "a saved snapshot: %s has none (construct fetch "
                        "saves one)" % sid)))
    return out
