"""Worlds: whole constructs placed in one scene.

A world places constructs (and other worlds) by reference. Each placed construct is kept whole: its parts, sources,
facts, provenance, critic record and articulations are its own, under its placement's id (`vespa/legshield`,
`vespa/photo-front`). A world is not a bigger construct: a construct stays within a construct's budgets and
checks, and a world has budgets of its own, for many constructs at once.

    {"format": "construct-world", "version": 1, "id": "my-villa", "title": "My Villa Savoye",
     "summary": "...", "origin": {"lat": 48.924, "lon": 2.028},
     "placements": [
       {"id": "villa", "construct": "villa-savoye"},
       {"id": "eames", "construct": "eames-lounge-chair", "on": "villa/salon-floor", "at": [3.2, 0, -1.5], "yaw": 30},
       {"id": "vespa", "construct": "constructs/vespa-gs150/scene.json", "on": "villa", "at": [4, 0, 6], "yaw": 90},
       {"id": "saturn", "construct": "saturn", "sky": {"diameter_m": 1.165e8, "distance_m": 3.84e8,
                                                       "azimuth": 120, "elevation": 25}},
       {"id": "district", "construct": "district.world.json", "at": [600, 0, 0]}],
     "presentation": {"framing": {"yaw": 30, "pitch": 18}, "views": [{"id": "salon", "target": "eames"}]},
     "animation": {"assembly": {"seconds": 40}}}

Placement: `at` (metres; with `on`, x and z are on the host and y is a lift above its top), `yaw` (degrees about
+Y), `rotate` (degrees, after yaw), `scale` (1 is real size; anything else is said wherever the construct is
shown), `on` (a placement, or a placement's part: it stands on that part's top), `floating` (it is meant to
hover: a ship, a lamp on a wire), `sky` (far away at its real angular size: a planet, a moon), `note` (why it is
there). A placement's construct is a path to a scene or a world (relative to the world's file), or a name a
resolver knows (the plugin's projects and stock constructs, the repository's gallery).

The compiled world has the shape of a construct's geometry, so the viewer, the solid view, provenance and the
exports read it as they read a construct; it adds `world` (the placements). Placements of the same construct
are compiled once.
"""

import json
import math
import shutil
from pathlib import Path

from . import scene as scene_mod

WORLD_FORMAT = "construct-world"
WORLD_VERSION = 1
MAX_PLACEMENTS = 4096
MAX_DEPTH = 8                 # worlds inside worlds: a city, its districts, their buildings, their rooms
WORLD_EXTENT = 1.0e6          # metres from the origin: a city with room to spare (a construct's own is 500 m)
# a world's page has no line, triangle or point cap: it carries every part, and the viewer draws what the camera
# needs (the pieces on screen, the parts a pixel or more). A memory guard would be measured first (the build's
# report gives what a page holds); none is set
WORLD_MAX_SOLID_TRIS = 2000000
# a person may ask for a world over that budget whole anyway (construct build --whole, construct export --whole: one
# page or one file that may be slow to open, or not open, on a smaller machine); the default refuses it, as before
WHOLE = [False]
SKY_RENDER = 6.0              # a sky placement is drawn this many world radii away, at its real angular size
TOP = {"format", "version", "id", "title", "summary", "origin", "placements", "presentation", "animation", "authoring",
       "sources", "history"}   # sources and history: historical worlds (docs/HISTORICAL.md)
PLACEMENT = {"id", "construct", "label", "at", "yaw", "rotate", "scale", "on", "floating", "sky", "note",
             "provenance", "periods", "period_map", "ground", "building"}
SKY = {"diameter_m", "distance_m", "azimuth", "elevation", "spin", "of"}
VIEW = {"id", "label", "target", "yaw", "pitch", "distance", "distance_m", "cutaway", "fit", "fov", "eye"}
MAX_VIEWS = 48


DETAILS = ("auto", "full", "overview")   # presentation.world_detail: how much of each member the world's page draws


class WorldError(ValueError):
    pass


def _ident(v):
    """A construct's id rule (scene.py): lowercase letters, digits, - _ . ; at most 64; no `/` (it joins paths)."""
    return isinstance(v, str) and 0 < len(v) <= 64 and v[0].isalnum() and \
        all(c.isalnum() or c in "-_." for c in v) and v == v.lower()


def is_world(doc):
    return isinstance(doc, dict) and doc.get("format") == WORLD_FORMAT


# ---------------------------------------------------------------------------- validation

def validate(doc):
    """Problems with a world document, as `where: message` strings (an empty list: it is valid)."""
    errs = []
    err = lambda where, msg: errs.append("%s: %s" % (where, msg))
    if not isinstance(doc, dict):
        return ["world: expected an object"]
    for k in sorted(set(doc) - TOP):
        err("world." + k, "unknown key (allowed: %s)" % ", ".join(sorted(TOP)))
    planned = (doc.get("authoring") or {}).get("members") if isinstance(doc.get("authoring"), dict) else None
    if planned is not None and not (isinstance(planned, list) and len(planned) <= 500 and all(
            isinstance(x, str) and 0 < len(x.strip()) <= 400 for x in planned)):
        err("world.authoring.members", "expected a list of the world's planned member projects (names beside the "
                                       "world, or paths): what is built for it and not placed yet (docs/PORTABLE.md)")
    auth = doc.get("authoring") if isinstance(doc.get("authoring"), dict) else {}
    if "mode" in auth and auth["mode"] not in ("fast", "masterpiece", "timeboxed", "unbounded"):
        err("world.authoring.mode", "expected fast, masterpiece, timeboxed or unbounded: the mode the world was asked "
                                    "for (`world new|record --mode`)")
    judged = auth.get("judged")
    if judged is not None and judged != "all" and not (isinstance(judged, list) and len(judged) <= 500 and all(
            isinstance(x, str) and 0 < len(x.strip()) <= 120 for x in judged)):
        err("world.authoring.judged", "expected \"all\" or the members the user named (placement ids or construct "
                                      "names): each gets its own rounds in masterpiece mode")
    if doc.get("format") != WORLD_FORMAT:
        err("world.format", "expected %r" % WORLD_FORMAT)
    if doc.get("version") != WORLD_VERSION:
        err("world.version", "expected %d" % WORLD_VERSION)
    for k in ("id", "title"):
        if not isinstance(doc.get(k), str) or not doc.get(k).strip():
            err("world." + k, "expected a non-empty string")
    if isinstance(doc.get("id"), str) and not _ident(doc["id"]):
        err("world.id", "expected a lowercase id (letters, digits, - _ .; at most 64)")
    o = doc.get("origin")
    if o is not None:
        if not isinstance(o, dict) or set(o) - {"lat", "lon", "alt_m"} or not _num(o.get("lat"), -90, 90) \
                or not _num(o.get("lon"), -180, 180) or ("alt_m" in o and not _num(o["alt_m"], -1e4, 1e5)):
            err("world.origin", "expected {lat: -90..90, lon: -180..180, alt_m?}")
    ps = doc.get("placements")
    if not isinstance(ps, list) or not 1 <= len(ps) <= MAX_PLACEMENTS:
        err("world.placements", "expected 1..%d placements" % MAX_PLACEMENTS)
        return errs
    seen = set()
    for i, p in enumerate(ps):
        w = "world.placements[%d]" % i
        if not isinstance(p, dict):
            err(w, "expected an object")
            continue
        for k in sorted(set(p) - PLACEMENT):
            err(w + "." + k, "unknown key (allowed: %s)" % ", ".join(sorted(PLACEMENT)))
        gd = p.get("ground")
        if gd is not None and not (isinstance(gd, dict) and isinstance(gd.get("on"), str) and set(gd) <= {"on", "height_m", "note"}):
            err(w + ".ground", "expected {on: the terrain placement's id, height_m, note} (construct footprints --ground)")
        pm = p.get("period_map")
        if pm is not None and not (isinstance(pm, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in pm.items())):
            err(w + ".period_map", "expected {world period id: the construct's period id}, e.g. {\"then\": \"as-built\"}")
        pid = p.get("id")
        if not _ident(pid):
            err(w + ".id", "expected a lowercase id (letters, digits, - _ .; at most 64)")
        elif pid in seen:
            err(w + ".id", "%r is placed twice; give each placement its own id" % pid)
        else:
            seen.add(pid)
        if not isinstance(p.get("construct"), str) or not p["construct"].strip():
            err(w + ".construct", "expected a construct's name or a path to its scene (or to a world)")
        if "at" in p and not _vec(p["at"], WORLD_EXTENT):
            err(w + ".at", "expected [x, y, z] in metres, within %g m of the origin" % WORLD_EXTENT)
        if "yaw" in p and not _num(p["yaw"], -3600, 3600):
            err(w + ".yaw", "expected degrees")
        if "rotate" in p and not _vec(p["rotate"], 3600):
            err(w + ".rotate", "expected [x, y, z] in degrees")
        if "scale" in p and not _num(p["scale"], 1e-6, 1e6, open_lo=True):
            err(w + ".scale", "expected a positive number (1 is real size)")
        if "floating" in p and not isinstance(p["floating"], bool):
            err(w + ".floating", "expected true or false")
        if "building" in p and not _ident(p["building"]):
            err(w + ".building", "expected an id the placements of one building share (a building built in pieces: "
                                 "shell closure checks across their seams)")
        if "note" in p and not isinstance(p["note"], str):
            err(w + ".note", "expected text")
        if "label" in p and not isinstance(p["label"], str):
            err(w + ".label", "expected text")
        if "on" in p:
            on = p["on"]
            host = on.split("/", 1)[0] if isinstance(on, str) else None
            if host is None or host not in seen or host == pid:
                err(w + ".on", "expected an earlier placement's id, or `placement/part-id`")
            if "sky" in p:
                err(w + ".on", "a sky placement stands on nothing")
        sky = p.get("sky")
        if sky is not None:
            if not isinstance(sky, dict) or set(sky) - SKY:
                err(w + ".sky", "expected {diameter_m, distance_m, of?, azimuth?, elevation?, spin?}")
            else:
                if not _num(sky.get("diameter_m"), 0, 1e22, open_lo=True):
                    err(w + ".sky.diameter_m", "expected the real diameter in metres")
                if not _num(sky.get("distance_m"), 0, 1e27, open_lo=True):
                    err(w + ".sky.distance_m", "expected the distance in metres")
                elif _num(sky.get("diameter_m"), 0, 1e22, open_lo=True) and sky["distance_m"] <= sky["diameter_m"]:
                    err(w + ".sky.distance_m", "expected a distance larger than the diameter")
                if "of" in sky and not (isinstance(sky["of"], str) and sky["of"].strip()):
                    err(w + ".sky.of", "expected the id of the part whose real diameter diameter_m is (a planet's globe)")
                for k, lo, hi in (("azimuth", -360, 360), ("elevation", -90, 90), ("spin", -3600, 3600)):
                    if k in sky and not _num(sky[k], lo, hi):
                        err(w + ".sky." + k, "expected degrees in %g..%g" % (lo, hi))
            if "at" in p or "scale" in p:
                err(w + ".sky", "a sky placement's place and size come from its distance and diameter: drop at/scale")
    an = doc.get("animation")
    if an is not None:
        asm = an.get("assembly", {}) if isinstance(an, dict) else None
        if not isinstance(an, dict) or not isinstance(asm, dict) or set(an) - {"assembly", "camera", "idle"}:
            err("world.animation", "expected {assembly?: {seconds?, order?}, camera?, idle?}")
        else:
            if "seconds" in asm and not _num(asm["seconds"], 1, 3600):
                err("world.animation.assembly.seconds", "expected 1..3600")
            if "order" in asm and (not isinstance(asm["order"], list) or set(asm["order"]) - seen):
                err("world.animation.assembly.order", "expected placement ids")
    pr = doc.get("presentation")
    if pr is not None:
        if not isinstance(pr, dict) or set(pr) - {"framing", "views", "world_detail", "instancing"}:
            err("world.presentation", "expected {framing?, views?, world_detail?, instancing?}")
        elif "world_detail" in pr and pr["world_detail"] not in DETAILS:
            err("world.presentation.world_detail", "expected one of %s" % ", ".join(DETAILS))
        elif "instancing" in pr and not isinstance(pr["instancing"], bool):
            err("world.presentation.instancing", "expected true or false (false: every copy written out)")
        else:
            views = pr.get("views", [])
            if not isinstance(views, list) or len(views) > MAX_VIEWS:
                err("world.presentation.views", "expected at most %d views" % MAX_VIEWS)
                views = []
            vids = set()
            for i, v in enumerate(views):
                vw = "world.presentation.views[%d]" % i
                if not isinstance(v, dict) or set(v) - VIEW or not _ident(v.get("id")):
                    err(vw, "expected {id, label?, target?, yaw?, pitch?, distance?, cutaway?, fit?, fov?} or a camera "
                            "{id, label?, eye, target, fov?, cutaway?}, with a lowercase id")
                    continue
                if v["id"] in vids:
                    err(vw + ".id", "%r is named twice" % v["id"])
                vids.add(v["id"])
                if "label" in v and not (isinstance(v["label"], str) and 0 < len(v["label"]) <= 48):
                    err(vw + ".label", "expected a short name (at most 48 characters)")
                t = v.get("target")
                if "fov" in v:
                    scene_mod.fov_check(v["fov"], vw + ".fov", err)
                if "eye" in v:   # a camera given as where the eye stands and the point it looks at
                    scene_mod.eye_check(v, vw, WORLD_EXTENT, err)
                elif isinstance(t, list):   # a camera saved where someone left it: the point it looked at, its distance
                    if not _vec(t, WORLD_EXTENT) or not _num(v.get("distance_m"), 0.01, 2 * WORLD_EXTENT):
                        err(vw + ".target", "a saved camera is a point [x, y, z] with distance_m (or with eye)")
                elif t is not None and not (isinstance(t, str) and t.split("/", 1)[0] in seen):
                    err(vw + ".target", "expected a placement id, `placement/part-id` or a point [x, y, z]")
                for k, lo, hi in (("yaw", -3600, 3600), ("pitch", -89, 89), ("distance", 0.01, 100)):
                    if k in v and not _num(v[k], lo, hi):
                        err(vw + "." + k, "expected %g..%g" % (lo, hi))
                if "cutaway" in v and not isinstance(v["cutaway"], bool):
                    err(vw + ".cutaway", "expected true or false (whether the solid view cuts away what stands in front)")
                if "fit" in v:
                    if v["fit"] != "current-period":
                        err(vw + ".fit", "expected 'current-period'")
                    if isinstance(t, list) or "distance_m" in v:
                        err(vw + ".fit", "current-period fit cannot be combined with a saved camera (point target or distance_m)")
    if "sources" in doc or "history" in doc or any(isinstance(p, dict) and ("provenance" in p or "periods" in p) for p in ps):
        from . import history
        history.world_validate(doc, err)
    return errs


def _num(v, lo, hi, open_lo=False):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and \
        (v > lo if open_lo else v >= lo) and v <= hi


def _vec(v, lim):
    return isinstance(v, list) and len(v) == 3 and all(_num(x, -lim, lim) for x in v)


# ---------------------------------------------------------------------------- resolving

def load(path):
    return _read_scene(path)


def default_resolver(name, base_dir):
    """A construct's scene (or a world) by path, else by name from the repository's gallery."""
    cand = []
    p = Path(name)
    if name.endswith(".json"):
        cand.append(p if p.is_absolute() else Path(base_dir) / p)
    else:
        root = Path(__file__).resolve().parent.parent
        for d in (root / "examples" / name, root / "examples" / "films" / name, root / "hosts" / "hermes" / "examples" / name,
                  Path(__file__).resolve().parent / "examples" / name, Path(base_dir) / name):
            for f in ("scene.json", "scene.params.json", "world.json"):
                cand.append(d / f)
    for c in cand:
        if c.is_file():
            return c
    raise WorldError("no construct %r (looked for %s)" % (name, ", ".join(str(c) for c in cand[:4]) + ("…" if len(cand) > 4 else "")))


def _read_scene(path):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    from . import params, rounds
    if params.is_params(doc):
        doc = params.expand(doc)
    try:
        return rounds.with_history(doc, path)
    except rounds.RoundsError as exc:
        raise WorldError(str(exc)) from exc


# ---------------------------------------------------------------------------- transforms

def _yaw_rot(yaw, rotate):
    r = scene_mod._rot([0.0, yaw, 0.0])
    if rotate:
        r2 = scene_mod._rot(rotate)
        r = [[sum(r[i][k] * r2[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return r


class _Xf:
    """p' = t + s * R p"""

    def __init__(self, rot, scale, t):
        self.r, self.s, self.t = rot, scale, t

    def p(self, v):
        m = scene_mod._mul(self.r, v)
        return [self.t[k] + self.s * m[k] for k in range(3)]

    def d(self, v):   # a direction
        m = scene_mod._mul(self.r, v)
        n = math.sqrt(sum(x * x for x in m)) or 1.0
        return [x / n for x in m]

    def box(self, lo, hi):
        cs = [self.p([x, y, z]) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        return [min(c[k] for c in cs) for k in range(3)], [max(c[k] for c in cs) for k in range(3)]


_r = scene_mod._r


# ---------------------------------------------------------------------------- compiling

def _authoring(doc, base_dir):
    """The world's authoring record as the build carries it: a masterpiece (timeboxed, unbounded) world whose rounds
    have not reached a stop rule reads outcome "unfinished", whatever was written there (rounds.gate)."""
    a = json.loads(json.dumps(doc["authoring"]))
    if base_dir is not None and isinstance(a, dict) and a.get("mode") in ("masterpiece", "timeboxed", "unbounded"):
        from . import rounds
        if not rounds.gate(Path(base_dir, "world.json"), doc)["finished"]:
            a["outcome"] = "unfinished"
    return a


def compile_world(doc, base_dir=".", resolver=None, solid=False, _depth=0, _stack=(), _cache=None, blind=False,
                  detail=None, instances=None):
    """The world as one geometry (the shape a construct compiles to, plus `world`). Raises WorldError.

    Blind builds strip run history before compiling every child, including nested worlds, so neither
    placement verdicts nor geometry hashes encode a sidecar timeline. The per-build cache is private.

    `detail` (else the world's presentation.world_detail, else auto; a solid compile, for exports, is full unless
    asked): full draws every member whole; overview, only when asked, draws each member without its `detail` parts
    (a part whose tone is identity stays), each member still compiled, and checked, whole; auto is full (it was an
    overview over a fixed budget: the page now draws what is on screen, so nothing is thrown away to fit).

    `instances`, a list, gets one record a placement (what it places and where its lines, fills and points went), so
    the page can draw a construct placed many times once, many times (instanced()).
    """
    from .critic import blind_scene
    if blind:
        doc = blind_scene(doc)
    errs = validate(doc)
    if errs:
        raise WorldError("\n".join(errs))
    if _depth > MAX_DEPTH:
        raise WorldError("worlds nested deeper than %d" % MAX_DEPTH)
    resolve = resolver or default_resolver
    cache = _cache if _cache is not None else {}
    out = _Empty()
    placements = doc["placements"]
    order = list(doc.get("animation", {}).get("assembly", {}).get("order", []))
    if not order and any(p.get("provenance") for p in placements):   # a historical world assembles in order of evidence
        from . import history
        order = [p["id"] for p in sorted(placements, key=history.placement_rank)]
    order = order or [p["id"] for p in placements]
    order += [p["id"] for p in placements if p["id"] not in order]
    weight = {pid: (3.0 if i == 0 else 1.0) for i, pid in enumerate(order)}
    total = sum(weight.values())
    start, acc = {}, 0.0
    for pid in order:
        start[pid] = acc / total
        acc += weight[pid]
    requested = detail or ("full" if solid else (doc.get("presentation") or {}).get("world_detail", "auto"))
    if requested not in DETAILS:
        raise WorldError("world_detail: expected one of %s" % ", ".join(DETAILS))

    def member(p, mode):
        """The construct or world a placement places, compiled whole (a world placed in a world: at `mode`)."""
        path = resolve(p["construct"], base_dir)
        where = (str(Path(path).resolve()), solid)
        if where in _stack:
            raise WorldError("placement %r: %s places itself" % (p["id"], p["construct"]))
        kind = ("kind",) + where
        if kind not in cache:
            src = _read_scene(path)
            cache[kind] = is_world(src)
            cache[("src",) + where] = blind_scene(src) if blind else src
        key = where + (mode,) if cache[kind] else where
        if key not in cache:
            src = cache.get(("src",) + where)
            if src is None:
                src = _read_scene(path)
                src = blind_scene(src) if blind else src
            if cache[kind]:
                g = compile_world(src, Path(path).parent, resolver, solid, _depth + 1, _stack + (where,), cache,
                                  blind=blind, detail=mode)
            else:
                try:
                    g = scene_mod.compile_scene(src, solid=solid)
                except scene_mod.SceneError as e:
                    raise WorldError("placement %r: %s does not compile:\n%s" % (p["id"], p["construct"], e))
                g = dict(g)
                g["_scene"] = src
            g["_path"] = str(path)
            cache[key] = g
        return cache[key]

    shown = "full" if requested == "auto" else requested
    inner = "overview" if shown == "overview" else requested if requested == "full" else "auto"
    records, sky_parts = [], set()
    for p in placements:
        whole = member(p, inner)
        g = whole if shown == "full" or whole.get("world") else _overview(whole)
        xf, info = _placement_xf(p, g, out)
        span = weight[p["id"]] / total
        before = (len(out.lines) // 9, len(out.fills) // 5, len(out.points) // 7, len(out.styles), len(out.parts))
        from . import history
        out.world_periods = history.periods(doc)   # the world's THEN and NOW drive each member's own periods
        out.period_map = p.get("period_map")
        out.world_default = history.default_period(doc) if history.periods(doc) else None
        _append(out, g, p["id"], xf, start[p["id"]], span, sky="sky" in p)
        if instances is not None:
            instances.append({"key": (id(whole), shown == "full" or bool(whole.get("world"))), "g": g, "xf": xf,
                              "start": start[p["id"]], "span": span, "at": before,
                              "end": (len(out.lines) // 9, len(out.fills) // 5, len(out.points) // 7)})
        rec = {"id": p["id"], "construct": p["construct"], "title": g["title"], "label": p.get("label", g["title"]),
               "subject": g.get("subject", {}), "at": [_r(x) for x in xf.t], "yaw": p.get("yaw", 0),
               "scale": _r(xf.s), "parts": len(g["parts"]), "kind": "world" if g.get("world") else "construct",
               "scene_sha256": g.get("scene_sha256"), **info}
        for k in ("rotate", "on", "floating", "note", "sky", "provenance", "periods", "ground"):
            if k in p:
                rec[k] = p[k]
        if g.get("history"):   # a historical construct: the period and hypothesis a world shows, and when it was built
            rec["history"] = {k: g["history"].get(k) for k in ("default", "default_hypothesis", "built") if g["history"].get(k)}
        critic = (g.get("provenance", {}).get("authoring") or {}).get("critic")
        if critic:
            rec["critic"] = {"verdict": critic.get("verdict"), "round": critic.get("round")}
        if g.get("world"):
            rec["placements"] = len(g["world"]["placements"])
        if shown == "overview":   # what the world draws of it, and what its own page draws (each member's whole)
            rec["detail"] = {"drawn": {k: g["counts"][k] for k in ("lines", "triangles")},
                             "whole": dict(whole.get("whole_counts") or {k: whole["counts"][k] for k in ("lines", "triangles")}),
                             "page": _member_page(p["construct"])}
        records.append(rec)
    n = len(out.lines) // 9, len(out.fills) // 15, len(out.points) // 7
    if solid and n[1] > WORLD_MAX_SOLID_TRIS:
        if not WHOLE[0]:
            raise WorldError("world budget exceeded: %d solid triangles (max %d). Build it at overview detail "
                             "(--world-detail overview: each construct whole on its own page), or, to have it whole "
                             "anyway, add --whole (one page or file that may be slow to open, or not open, on a smaller "
                             "machine)" % (n[1], WORLD_MAX_SOLID_TRIS))
        if _depth == 0:
            import sys
            sys.stderr.write("note: %d solid triangles, over the world budget of %d: built whole as asked (--whole); "
                             "it may be slow to open on a smaller machine\n" % (n[1], WORLD_MAX_SOLID_TRIS))
    g = _finish(doc, out, records, n, solid, base_dir if _depth == 0 else None)
    if shown == "overview":   # a world drawn whole is written as it always was
        g["world"]["detail"] = shown
        g["whole_counts"] = {k: sum(r["detail"]["whole"][k] for r in records) for k in ("lines", "triangles")}
    return g


IDENTITY_TONE = scene_mod.TONES.index("identity")


def _member_page(construct):
    """Where a world's build writes a member's own page, beside the world's (members/<its folder>/construct.html)."""
    q = Path(construct)
    name = q.parent.name if q.suffix == ".json" else q.name
    return "members/%s/construct.html" % (name or "member")


def _overview(g):
    """A construct's geometry without its `detail` parts (a part drawn in the identity tone stays): what a world's
    overview draws of it. Everything that names a left-out part goes with it; the rest is renumbered."""
    parts = g["parts"]
    toned = {row[6] for row in g["styles"] if row[0] == IDENTITY_TONE and row[6] >= 0}
    keep = [i for i, q in enumerate(parts) if q.get("role") != "detail" or i in toned]
    if len(keep) == len(parts):
        return g
    pmap = {old: new for new, old in enumerate(keep)}
    gone = {q["id"] for i, q in enumerate(parts) if i not in pmap}
    smap, styles, cols, light = {}, [], [], []
    sc, sl = g.get("style_colors"), g.get("style_light")
    for si, row in enumerate(g["styles"]):
        if row[6] >= 0 and row[6] not in pmap:
            continue
        r = list(row)
        if r[6] >= 0:
            r[6] = pmap[r[6]]
        smap[si] = len(styles)
        styles.append(r)
        if sc:
            cols.append(sc[si])
        if sl:
            light.append(sl[si])

    def keep_rows(a, stride, at):
        out = []
        for i in range(0, len(a), stride):
            s = int(a[i + at])
            if s in smap:
                row = a[i:i + stride]
                row[at] = smap[s]
                out.extend(row)
        return out
    lines, fills, points = keep_rows(g["lines"], 9, 6), keep_rows(g["fills"], 5, 3), keep_rows(g["points"], 7, 4)
    arts = []
    for a in g.get("articulations", []):
        q = dict(a, parts=[x for x in a["parts"] if x not in gone])
        q["instances"] = [[pmap[x] if isinstance(x, int) else x, i] for x, i in a.get("instances", [])
                          if (x in pmap if isinstance(x, int) else x not in gone)]
        arts.append(q)
    out = dict(g, parts=[parts[i] for i in keep], styles=styles, lines=lines, fills=fills, points=points,
               articulations=arts,
               artwork=[a for a in g.get("artwork", []) if a["part"] not in gone],
               labels=[a for a in g.get("labels", []) if a["part"] not in gone],
               annotations=[a for a in g.get("annotations", []) if a["part"] not in gone])
    if sc:
        out["style_colors"] = cols
    if sl:
        out["style_light"] = light
    out["counts"] = dict(g["counts"], lines=len(lines) // 9, triangles=len(fills) // 15, points=len(points) // 7,
                         labels=len(out["labels"]), instances=sum(len(q["instances"]) for q in out["parts"]))
    out["whole_counts"] = {k: g["counts"][k] for k in ("lines", "triangles")}
    return out


class _Empty:
    def __init__(self):
        self.parts, self.styles, self.style_colors, self.style_light = [], [], [], []
        self.lines, self.fills, self.points = [], [], []
        self.motions, self.arts, self.joints = [], [], []
        self.artwork, self.labels, self.annotations = [], [], []
        self.art_owner = {}   # a compiled construct -> the first placement that shows its artwork
        self.sources, self.facts, self.assets, self.checked = [], [], [], []
        self.first = None


def _bounds(parts, sky=False):
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for p in parts:
        if bool(p.get("sky")) != sky:
            continue
        for b in p["instances"]:
            for k in range(3):
                lo[k], hi[k] = min(lo[k], b["min"][k]), max(hi[k], b["max"][k])
    return (lo, hi) if lo[0] <= hi[0] else None


def _placement_xf(p, g, out):
    """Where a placement goes: its rotation, scale and translation, and what it stands on."""
    rot = _yaw_rot(p.get("yaw", 0.0), p.get("rotate"))
    info = {}
    if "sky" in p:
        sky = p["sky"]
        here = _bounds(out.parts) or ([-1, 0, -1], [1, 1, 1])
        c = [(here[0][k] + here[1][k]) / 2 for k in range(3)]
        rad = max(20.0, 0.5 * math.sqrt(sum((here[1][k] - here[0][k]) ** 2 for k in range(3))))
        dist = SKY_RENDER * rad
        az, el = math.radians(sky.get("azimuth", 0.0)), math.radians(sky.get("elevation", 30.0))
        d = [math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)]
        b = g["bounds"]
        model_d = max(b["max"][k] - b["min"][k] for k in range(3)) or 1.0
        if sky.get("of"):   # diameter_m is this part's (a planet's globe; its rings and moons come at the same scale)
            ob = [x for q in g["parts"] if q["id"] == sky["of"] for x in q["instances"]]
            if not ob:
                raise WorldError("placement %r: sky.of names no part %r of %s" % (p["id"], sky["of"], p["construct"]))
            model_d = max(max(x["max"][k] for x in ob) - min(x["min"][k] for x in ob) for k in range(3)) or 1.0
        ang = 2 * math.atan(sky["diameter_m"] / (2 * sky["distance_m"]))   # its real angular diameter
        scale = 2 * dist * math.tan(ang / 2) / model_d
        mid = [(b["min"][k] + b["max"][k]) / 2 for k in range(3)]
        m = scene_mod._mul(rot, mid)
        t = [c[k] + d[k] * dist - scale * m[k] for k in range(3)]
        info["angular_deg"] = _r(math.degrees(ang))
        return _Xf(rot, scale, t), info
    s = p.get("scale", 1.0)
    at = list(p.get("at", [0.0, 0.0, 0.0]))
    if "on" in p:
        host, _, part = p["on"].partition("/")
        prefix = host + "/" + (part if part else "")
        boxes = [b for q in out.parts if (q["id"] == prefix if part else q["id"].startswith(prefix)) and not q.get("sky")
                 for b in q["instances"]]
        if not boxes:
            raise WorldError("placement %r: nothing to stand on at %r" % (p["id"], p["on"]))
        lo = [min(b["min"][k] for b in boxes) for k in range(3)]
        hi = [max(b["max"][k] for b in boxes) for k in range(3)]
        b = g["bounds"]
        # its lowest point (rotated, scaled) on the host's top; x and z from `at` (else the host's middle)
        rlo, _ = _Xf(rot, s, [0, 0, 0]).box(b["min"], b["max"])
        top = hi[1]
        if part:   # a floor part: its top; a whole placement: the ground it stands on
            info["on_top"] = _r(top)
        else:
            top = lo[1]
        x = at[0] if "at" in p else (lo[0] + hi[0]) / 2
        z = at[2] if "at" in p else (lo[2] + hi[2]) / 2
        if "at" in p and not part:   # on a placement: `at` is relative to that placement's origin
            hrec = next(r for r in out.placed if r[0] == host)
            x, z = hrec[1][0] + at[0], hrec[1][2] + at[2]
        t = [x, top - rlo[1] + (at[1] if "at" in p else 0.0), z]
    else:
        t = at
    out.placed = getattr(out, "placed", []) + [(p["id"], t)]
    return _Xf(rot, s, t), info


def _pre(pid, s):
    return s if s is None else "%s/%s" % (pid, s)


def _locked_state(g, part, records, world_periods=(), explicit=None, world_default=None):
    """A child's state, carried through flattening: at its own default (`present`, `ghost`), and in each period
    (`periods`: {period id: {present, ghost}}). When the containing world has periods, the keys are the world's: its
    THEN and NOW drive each member's own lost, restored and surviving parts, through history.map_period (finding 36:
    a member was locked to its own default, so the world's NOW still showed the Parthenon whole). When it has none
    (a plain world between), the keys are the member's own, carried up for the world above to map."""
    from . import history
    if g.get("world"):
        own = g["world"]
        locked = part.get("world_state")
        if not own.get("history") and locked is None:
            return None
        rec = records[part["placement"]]
        if own.get("history"):
            inner = {"history": own.get("history")}
        else:   # a plain world: the periods its members carried up
            inner = {"history": {"periods": [{"id": k} for k in ((locked or {}).get("periods") or {})]}}

        def at(q):
            placed = q is None or rec.get("periods") is None or q in rec["periods"]
            st = ((locked or {}).get("periods") or {}).get(q, locked) if q is not None else locked
            return {"present": placed and (st is None or st["present"]), "ghost": placed and bool(st and st["ghost"])}
        out = at(history.default_period(inner) if own.get("history") else None)
        keys = world_periods or history.periods(inner)
        if keys:
            out["periods"] = {wp["id"]: at((history.map_period(wp, inner, explicit) if world_periods else wp["id"])
                                           if history.period_ids(inner) else None) for wp in keys}
            if world_default in out["periods"]:   # shown first: the world's own default, mapped
                out.update(out["periods"][world_default])
        return out
    if not g.get("history"):
        return None
    hyp = history.default_hypothesis(g)
    h = part.get("history") or {}
    ghost = h.get("state") == "lost" and (not h.get("hypothesis") or hyp is None or h["hypothesis"] == hyp)
    out = {"present": history.in_state(g, part, history.default_period(g), hyp), "ghost": ghost}
    keys = world_periods or history.periods(g)
    out["periods"] = {wp["id"]: {"present": history.in_state(
        g, part, history.map_period(wp, g, explicit) if world_periods else wp["id"], hyp), "ghost": ghost} for wp in keys}
    if world_default in out["periods"]:   # shown first: the world's own default, mapped
        out.update(out["periods"][world_default])
    return out


def _append(out, g, pid, xf, start, span, sky=False):
    po, so, mo, ao, jo = len(out.parts), len(out.styles), len(out.motions), len(out.arts), len(out.joints)
    out.index = getattr(out, "index", -1) + 1
    if out.first is None:
        out.first = g
    out.placed = getattr(out, "placed", [])
    if not any(r[0] == pid for r in out.placed):
        out.placed.append((pid, xf.t))
    phases = {}   # a construct's lines share a few dozen phases: each is worked out once

    def ph(v):
        if v not in phases:
            phases[v] = _r(start + span * min(1.0, max(0.0, v)))
        return phases[v]
    for st in g["styles"]:
        row = list(st)
        if row[6] >= 0:
            row[6] += po
        if row[7] >= 0:
            row[7] += mo
        if len(row) > 9 and row[9] >= 0:
            row[9] += jo
        if sky:   # far by design: the viewer's depth haze never fades it (a fade of -1)
            row[5] = -1
        out.styles.append(row)
    cols = g.get("style_colors") or [None] * len(g["styles"])
    out.style_colors.extend(cols)
    out.style_light.extend(g.get("style_light") or [bool(c) for c in cols])
    # every vertex through xf.p and _r, written out: the same arithmetic in the same order, without a call per number
    (r00, r01, r02), (r10, r11, r12), (r20, r21, r22) = xf.r
    s_, (t0, t1, t2) = xf.s, xf.t
    L, lines = g["lines"], out.lines
    for i in range(0, len(L), 9):
        x, y, z, u, v, w = L[i:i + 6]
        lines.extend((round(t0 + s_ * (r00 * x + r01 * y + r02 * z), 5) + 0.0,
                      round(t1 + s_ * (r10 * x + r11 * y + r12 * z), 5) + 0.0,
                      round(t2 + s_ * (r20 * x + r21 * y + r22 * z), 5) + 0.0,
                      round(t0 + s_ * (r00 * u + r01 * v + r02 * w), 5) + 0.0,
                      round(t1 + s_ * (r10 * u + r11 * v + r12 * w), 5) + 0.0,
                      round(t2 + s_ * (r20 * u + r21 * v + r22 * w), 5) + 0.0,
                      L[i + 6] + so, ph(L[i + 7]), ph(L[i + 8])))
    F = g["fills"]
    for i in range(0, len(F), 5):
        a = xf.p(F[i:i + 3])
        out.fills.extend([_r(a[0]), _r(a[1]), _r(a[2]), F[i + 3] + so, ph(F[i + 4])])
    P = g["points"]
    for i in range(0, len(P), 7):
        a = xf.p(P[i:i + 3])
        out.points.extend([_r(a[0]), _r(a[1]), _r(a[2]), P[i + 3], P[i + 4] + so, P[i + 5], ph(P[i + 6])])
    records = {r["id"]: r for r in (g.get("world") or {}).get("placements", [])}
    for p in g["parts"]:
        q = dict(p)
        q["id"] = _pre(pid, p["id"])
        q["placement"] = pid
        locked = _locked_state(g, p, records, getattr(out, "world_periods", ()), getattr(out, "period_map", None),
                               getattr(out, "world_default", None))
        if locked is not None:
            q["world_state"] = locked
        q["basis"] = [_pre(pid, x) for x in p.get("basis", [])]
        q["source"] = _pre(pid, p.get("source"))
        if p.get("analogy"):
            q["analogy"] = dict(p["analogy"], of=_pre(pid, p["analogy"]["of"]))
        if p.get("joint", -1) >= 0:
            q["joint"] = p["joint"] + jo
        if sky or p.get("sky"):
            q["sky"] = True
        q["stage"] = out.index
        insts = []
        for b in p["instances"]:
            lo, hi = xf.box(b["min"], b["max"])
            nb = {"min": [_r(x) for x in lo], "max": [_r(x) for x in hi],
                  "motion_slot": b["motion_slot"] + mo if b.get("motion_slot", -1) >= 0 else -1,
                  "joint": b["joint"] + jo if b.get("joint", -1) >= 0 else -1}
            if "open_min" in b:
                olo, ohi = xf.box(b["open_min"], b["open_max"])
                nb["open_min"], nb["open_max"] = [_r(x) for x in olo], [_r(x) for x in ohi]
            # the oriented box, carried through the placement (or made from the box, if the placement turns it)
            ob = b.get("obb") or [b["min"][0], b["min"][1], b["min"][2], b["max"][0] - b["min"][0], 0, 0,
                                  0, b["max"][1] - b["min"][1], 0, 0, 0, b["max"][2] - b["min"][2]]
            c0 = xf.p(ob[0:3])
            edges = [list(scene_mod._mul(xf.r, ob[3 + 3 * k:6 + 3 * k])) for k in range(3)]
            if b.get("obb") or any(sum(1 for x in e if abs(x) > 1e-9) > 1 for e in edges):
                nb["obb"] = [_r(x) for x in list(c0) + [v * xf.s for e in edges for v in e]]
            insts.append(nb)
        q["instances"] = insts
        if p.get("motion") is not None and isinstance(p["motion"], int):
            q["motion"] = p["motion"] + mo
        out.parts.append(q)
    for m in g["motions"]:
        q = dict(m)
        q["axis"] = [_r(x) for x in xf.d(m["axis"])]
        q["pivot"] = [_r(x) for x in xf.p(m["pivot"])]
        if "distance" in q:
            q["distance"] = _r(q["distance"] * xf.s)
        out.motions.append(q)
    for a in g["articulations"]:
        q = dict(a)
        q["id"] = _pre(pid, a["id"])
        q["axis"] = [_r(x) for x in xf.d(a["axis"])]
        if a.get("pivot") is not None:
            q["pivot"] = [_r(x) for x in xf.p(a["pivot"])]
        if a["type"] in ("slide", "lift"):
            q["amount"] = _r(a["amount"] * xf.s)
        q["parts"] = [_pre(pid, x) for x in a["parts"]]
        q["instances"] = [[_pre(pid, x) if isinstance(x, str) else x + po, i] for x, i in a.get("instances", [])]
        q["placement"] = pid
        out.arts.append(q)
    for ch in g["joints"]:
        out.joints.append([i + ao for i in ch])
    # a construct placed many times is compiled once; its artwork is embedded once too, under the first
    # placement that shows it (41 market stalls, one copy of their signs)
    owner = out.art_owner.setdefault(id(g), pid)
    for a in g.get("artwork", []):
        q = dict(a)
        q["part"] = _pre(pid, a["part"])
        q["asset_id"] = _pre(owner, a.get("asset_id"))
        q["corners"] = [[_r(x) for x in xf.p(c)] for c in a["corners"]]
        q["motion_slot"] = a["motion_slot"] + mo if a.get("motion_slot", -1) >= 0 else -1
        q["joint"] = a["joint"] + jo if a.get("joint", -1) >= 0 else -1
        q["phase"] = ph(a["phase"])
        out.artwork.append(q)
    for lb in g.get("labels", []):
        q = dict(lb)
        q["id"], q["part"] = _pre(pid, lb["id"]), _pre(pid, lb["part"])
        q["corners"] = [[_r(x) for x in xf.p(c)] for c in lb["corners"]]
        if lb.get("field"):
            q["field"] = _pre(pid, lb["field"])
        q["motion_slot"] = lb["motion_slot"] + mo if lb.get("motion_slot", -1) >= 0 else -1
        q["joint"] = lb["joint"] + jo if lb.get("joint", -1) >= 0 else -1
        q["phase"] = ph(lb["phase"])
        out.labels.append(q)
    for an in g.get("annotations", []):
        q = dict(an)
        q["id"], q["part"] = _pre(pid, an["id"]), _pre(pid, an["part"])
        q["anchor"] = [_r(x) for x in xf.p(an["anchor"])]
        q["joint"] = an["joint"] + jo if an.get("joint", -1) >= 0 else -1
        q["phase"] = ph(an["phase"])
        out.annotations.append(q)
    pv = g.get("provenance", {})
    for s in pv.get("sources", []):
        out.sources.append(dict(s, id=_pre(pid, s["id"]), placement=pid))
    for f in pv.get("facts", []):
        q = dict(f, key=_pre(pid, f["key"]), placement=pid)
        if f.get("source"):
            q["source"] = _pre(pid, f["source"])
        out.facts.append(q)
    for a in pv.get("assets", []):
        out.assets.append(dict(a, id=_pre(pid, a["id"]), placement=pid))
    for c in pv.get("checked", []):
        out.checked.append(dict(c, reference=_pre(pid, c["reference"])))


def _finish(doc, out, records, n, solid, base_dir=None):
    first = out.first
    main = _bounds(out.parts) or ([0, 0, 0], [1, 1, 1])
    every = [p for p in out.parts]
    lo, hi = main
    centre = [_r((lo[k] + hi[k]) / 2) for k in range(3)]
    radius = _r(0.5 * math.sqrt(sum((hi[k] - lo[k]) ** 2 for k in range(3))))
    olo, ohi = list(lo), list(hi)
    for p in every:
        if p.get("sky"):
            continue
        for b in p["instances"]:
            if "open_min" in b:
                for k in range(3):
                    olo[k], ohi[k] = min(olo[k], b["open_min"][k]), max(ohi[k], b["open_max"][k])
    bounds = {"min": [_r(x) for x in lo], "max": [_r(x) for x in hi], "center": centre, "radius": radius,
              "open_min": [_r(x) for x in olo], "open_max": [_r(x) for x in ohi]}
    sky = _bounds(out.parts, sky=True)
    if sky:   # how far the camera must see: the sky placements, past everything else
        bounds["sky_far"] = _r(max(math.sqrt(sum((sky[j][k] - centre[k]) ** 2 for k in range(3))) for j in (0, 1)) * 1.5)
    pr = json.loads(json.dumps(first["presentation"]))
    wp = doc.get("presentation", {})
    pr["framing"] = dict({"yaw": 30, "pitch": 18, "fit": 1.0}, **wp.get("framing", {}))
    views = []
    for v in wp.get("views", []):
        views.append(scene_mod.compiled_view(v))
    for r in records:   # a view of each placement, unless the world names its own
        if len(views) >= 48:
            break
        if not any(v["id"] == r["id"] for v in views) and "sky" not in r:
            views.append({"id": r["id"], "label": r["label"], "target": r["id"], "yaw": 35, "pitch": 18, "distance": 1.3})
    pr["views"] = views
    pr["labels"] = False
    anim = json.loads(json.dumps(first["animation"]))
    wa = doc.get("animation", {})
    # a world assembles in under a minute by default (Rain Harbour's 48 placements took 153 s at three seconds each);
    # a world that wants a longer ceremony, for a film, says so in animation.assembly.seconds
    secs = wa.get("assembly", {}).get("seconds", min(40.0, 8.0 + 0.5 * len(records)))
    anim["assembly"] = {"style": "ceremony", "seconds": secs, "interference": False}
    if "camera" in wa:
        anim["camera"] = dict(anim["camera"], **wa["camera"])
    else:
        anim["camera"]["tour"] = []
    if "idle" in wa:
        anim["idle"] = dict(anim["idle"], **wa["idle"])
    anchors = {"base": {"point": [centre[0], _r(lo[1]), centre[2]], "up": [0, 1, 0]}}
    g = {
        "format": first["format"], "version": first["version"], "generator": first["generator"],
        "contract": first["contract"], "frame": first["frame"],
        "id": doc["id"], "title": doc["title"],
        "subject": {"category": "world", "accuracy": "approximate", "synthetic": False,
                    "summary": doc.get("summary", "%d constructs placed together" % len(records))},
        "scene_sha256": scene_mod.canonical_sha256(doc),
        "provenance": {"sources": out.sources, "facts": out.facts, "assets": out.assets,
                       **({"authoring": _authoring(doc, base_dir)} if doc.get("authoring") else {}),
                       **({"checked": out.checked} if out.checked else {})},
        "bounds": bounds, "anchors": anchors,
        "stages": [{"stage": i, "index": i} for i in range(len(records))],
        "parts": out.parts, "styles": out.styles, "style_fields": first["style_fields"],
        **({"style_colors": out.style_colors, "style_light": out.style_light} if any(out.style_colors) else {}),
        "lines": out.lines, "line_stride": 9, "line_fields": first["line_fields"],
        "fills": out.fills, "fill_stride": 5, "fill_fields": first["fill_fields"],
        "points": out.points, "point_stride": 7, "point_fields": first["point_fields"],
        "motions": out.motions, "articulations": out.arts, "joints": out.joints,
        "artwork": out.artwork, "labels": out.labels, "annotations": out.annotations,
        "presentation": pr, "animation": anim,
        "counts": {"lines": n[0], "triangles": n[1], "points": n[2], "motions": len(out.motions),
                   "articulations": len(out.arts), "labels": len(out.labels),
                   "instances": sum(len(p["instances"]) for p in out.parts)},
        "world": {"format": WORLD_FORMAT, "version": WORLD_VERSION, "placements": records,
                  **({"origin": doc["origin"]} if doc.get("origin") else {}),
                  **({"sources": [dict(s) for s in doc["sources"]]} if doc.get("sources") else {}),
                  **({"history": json.loads(json.dumps(doc["history"]))} if doc.get("history") else {})},
    }
    if doc.get("history") or any(r.get("provenance") for r in records):   # the measure, for the page's headline
        from . import history
        pids = [p["id"] for p in (doc.get("history") or {}).get("periods", [])] or [None]
        g["world"]["measure"] = {p or "world": history.world_measure(doc, g, p) for p in pids}
    if solid:
        g["_scenes"] = True
    return g


# ---------------------------------------------------------------------------- checks

def audit(doc, g):
    """A world's own checks, beside each construct's: placements that collide, that stand on nothing, that are
    not at real size. Each placed construct's own audit is its own (it was checked where it was made)."""
    warnings, notes, hist_errors = [], [], []
    add = lambda code, pid, msg: warnings.append({"code": code, "part": pid, "message": msg})
    recs = {r["id"]: r for r in g["world"]["placements"]}
    # what takes up room: not the sky, and not a decorative cloud of points (motes, dust, a nebula's glow)
    solid = lambda p: not p.get("sky") and not (p.get("shape") == "points" and p.get("certainty") == "decorative")
    from . import history
    world_periods = history.period_ids({"history": g["world"].get("history")}) if g["world"].get("history") else []

    def stands(p, period):   # a part as the world shows it in a period (finding 37: overlap is checked per period)
        r = recs.get(p["placement"]) or {}
        if period is not None and r.get("periods") is not None and period not in r["periods"]:
            return False
        ws = p.get("world_state")
        if ws is None:
            return True
        return ((ws.get("periods") or {}).get(period, ws) if period is not None else ws)["present"]

    def gather(period, any_period=False):
        bx, po = {}, {}
        for p in g["parts"]:
            if not solid(p):
                continue
            if any_period:   # the other checks: every part that stands in some period, as before
                if world_periods and not any(stands(p, q) for q in world_periods):
                    continue
            elif not stands(p, period):
                continue
            for b in p["instances"]:
                lo, hi = bx.setdefault(p["placement"], [list(b["min"]), list(b["max"])])
                for k in range(3):
                    lo[k], hi[k] = min(lo[k], b["min"][k]), max(hi[k], b["max"][k])
                po.setdefault(p["placement"], []).append((p["id"], b["min"], b["max"], b.get("obb")))
        return bx, po
    boxes, parts_of = gather(None, any_period=True)
    ground = 0.0   # the world's ground plane (a construct's own foundations may go below it)
    # each placement's part boxes on a grid, so a box is tried only against those near it (a spruce's thousands of
    # ornaments against a market's stalls were millions of pairs)
    from .audit import BoxIndex

    def overlaps(bx, po):
        indexes = {}

        def meeting(pid, lo, hi, ob=None):   # placement pid's part boxes that meet (lo, hi): oriented where turned
            if pid not in indexes:
                indexes[pid] = BoxIndex([(blo, bhi) for _, blo, bhi, _ in po[pid]])
            own = po[pid]
            return [i for i in indexes[pid].near(lo, hi) if _meets((lo, hi), (own[i][1], own[i][2]))
                    and (not (ob or own[i][3]) or _oriented_meet((lo, hi, ob), own[i][1:]))]
        def host(r):   # what a placement stands on: its `on`, or the terrain its ground names (footprints --ground)
            on = r.get("on") or ((r.get("ground") or {}).get("on") if isinstance(r.get("ground"), dict) else None)
            return on.split("/")[0] if isinstance(on, str) and on else ""
        hosts = {host(r) for r in recs.values() if host(r)}
        ids = [r["id"] for r in g["world"]["placements"]]
        found = {}
        for i, a in enumerate(ids):
            if a not in bx:
                continue
            for b in ids[i + 1:]:
                if b not in bx or a in hosts and host(recs[b]) == a or b in hosts and host(recs[a]) == b:
                    continue   # a thing and what it stands on (a chair in its house, a house on its ground) share space by design
                A, B = bx[a], bx[b]
                if not _meets(A, B):
                    continue
                # their boxes cross; do their parts? (a scooter beside a shed shares the box of the shed's yard)
                pb = set(meeting(b, *A)) if b in po else set()
                hits = sum(1 for _, lo, hi, ob in po.get(a, []) if _meets((lo, hi), B) and pb.intersection(meeting(b, lo, hi, ob)))
                if hits:
                    found[(a, b)] = hits
        return found, meeting
    found, meeting = overlaps(boxes, parts_of)
    ids = [r["id"] for r in g["world"]["placements"]]
    if world_periods:   # each period on its own: a THEN copy and a NOW copy at one spot never overlap
        found = {}
        where = {}
        for period in world_periods:
            got, _ = overlaps(*gather(period))
            for pair, hits in got.items():
                found[pair] = max(found.get(pair, 0), hits)
                where.setdefault(pair, []).append(period)
    for (a, b), hits in found.items():
        note = "" if not world_periods or len(where[(a, b)]) == len(world_periods) else " in %s" % ", ".join(where[(a, b)])
        add("overlap", a, "%s and %s overlap%s (%d of %s's parts run into %s's)" % (a, b, note, hits, a, b))
    # a thing shares space with what it stands on (a chair in its house), but not with every part of it: a car
    # parked under a house must clear its columns. Each part's boxes against the host's, all but its support.
    for pid, r in recs.items():
        on = r.get("on")
        if not on or pid not in boxes:
            continue
        host, _, support = on.partition("/")
        A, hits = boxes[pid], []
        for hid, lo, hi, hob in parts_of.get(host, []):
            if support and hid == on or not _meets((lo, hi), A):
                continue
            if meeting(pid, lo, hi, hob):   # the host's part as it is turned (a lane at an angle), not its square box
                hits.append(hid)
        if hits:
            shown = sorted(set(hits))
            add("collides", pid, "%s runs into %s (%s%s): move it, or stand it on the part it rests on" % (
                pid, host, ", ".join(x.split("/", 1)[1] for x in shown[:3]),
                " and %d more" % (len(shown) - 3) if len(shown) > 3 else ""))
    # what opens (a door, a lid, a cowl) needs room: each part's open pose against the other placements' parts
    opens = {}
    for p in g["parts"]:
        if solid(p):
            for b in p["instances"]:
                if "open_min" in b:
                    opens.setdefault(p["placement"], []).append((p["id"], b["open_min"], b["open_max"]))
    for a, moving in opens.items():
        for b in ids:
            if b == a or b not in parts_of or b not in boxes:
                continue
            skip = {recs[b].get("on"), recs[a].get("on")}   # what one of them stands on is shared by design
            hit = sorted({mid for mid, lo, hi in moving if mid not in skip and _meets((lo, hi), boxes[b])
                          and any(parts_of[b][i][0] not in skip for i in meeting(b, lo, hi))})
            if hit:
                add("blocks", b, "%s is in the way of %s's %s when %s open%s: move it clear, unless that is never "
                    "opened" % (b, a, ", ".join(x.split("/", 1)[1] for x in hit[:3]),
                                "it" if len(hit) == 1 else "they", "s" if len(hit) == 1 else ""))
    for pid, r in recs.items():
        if "sky" in r:
            notes.append("%s: in the sky at its real angular size (%.4g°)" % (pid, r.get("angular_deg", 0)))
            continue
        if pid not in boxes:
            continue
        stands_on = ((r.get("ground") or {}).get("on")) if isinstance(r.get("ground"), dict) else None
        if stands_on and stands_on in recs:   # on a terrain placement, at the height of its surface (finding 40)
            continue
        if not r.get("on") and not r.get("floating") and boxes[pid][0][1] > ground + 0.05:
            msg = ("%s stands on nothing (its lowest point is %.2f m above the ground); give it `on`, or `floating: "
                   "true` if it hovers" % (pid, boxes[pid][0][1] - ground))
            if doc.get("history"):   # a historical world claims where things stood: nothing floats in it
                hist_errors.append({"code": "unsupported", "part": pid, "message": msg})
            else:
                add("unsupported", pid, msg)
        if abs(r["scale"] - 1.0) > 1e-9:
            add("scaled", pid, "%s is shown at %g× its construct's size" % (pid, r["scale"]))
    errors = list(hist_errors)
    from . import history
    hist = history.world_audit(doc, g, lambda code, pid, msg, error: (errors if error else warnings).append(
        {"code": code, "part": pid, "message": msg}))
    if hist:
        notes.extend("evidence measure, %s: %s (%.2f; %s)" % (k, m["grade"], m["value"], history._axes_text(m))
                     for k, m in hist["measure"].items() if m)
    for code, msg in history.approach_findings(doc, g["world"]["placements"]):   # a measured world: measured data on the placements, or say none
        warnings.append({"code": code, "part": None, "message": msg})
    b = g["bounds"]
    return {"ok": not errors, "errors": errors, "warnings": warnings, "counts": dict(g["counts"], placements=len(recs)),
            "info": {"parts": len(g["parts"]), "counts": g["counts"], "placements": len(recs), "notes": notes,
                     "dimensions_m": {"width": _r(b["max"][0] - b["min"][0]), "height": _r(b["max"][1] - b["min"][1]),
                                      "depth": _r(b["max"][2] - b["min"][2])}}}


# ---------------------------------------------------------------------------- arranging by hand

MAX_ARRANGE = 256
ARRANGE_KEYS = {"id", "move", "turn", "pivot"}


def _ry(deg):
    a = math.radians(deg)
    return [[math.cos(a), 0.0, math.sin(a)], [0.0, 1.0, 0.0], [-math.sin(a), 0.0, math.cos(a)]]


def arrange(doc, g, changes):
    """The world after placements were moved and turned by hand (the page's arrange mode): a new document.

    Each change is {id, move: [dx, dy, dz] metres, turn: degrees about +Y, pivot: [x, z]} in the frame the
    placement stood in before; what stands on a placement (on it, or on one of its parts) is carried along, as a
    table carries what is on it. Each placement's `at` and `yaw` are written back the way it was placed (absolute,
    or on its host), so the world reads the same afterwards. Sky placements stay where the sky puts them.
    Raises WorldError for a change that names nothing or carries no numbers."""
    if not isinstance(changes, list) or not 0 < len(changes) <= MAX_ARRANGE:
        raise WorldError("arrange: 1..%d changes" % MAX_ARRANGE)
    recs = {r["id"]: r for r in g["world"]["placements"]}
    edits = {}
    for c in changes:
        if not isinstance(c, dict) or set(c) - ARRANGE_KEYS or c.get("id") not in recs:
            raise WorldError("arrange: each change is {id, move, turn, pivot} for a placement of this world")
        if "sky" in recs[c["id"]]:
            raise WorldError("arrange: %s is in the sky; place it with its sky angles" % c["id"])
        move = c.get("move", [0, 0, 0])
        if not _vec(move, 10000.0) or not _num(c.get("turn", 0), -3600, 3600) or \
                not (isinstance(c.get("pivot"), list) and len(c["pivot"]) == 2 and all(_num(v, -WORLD_EXTENT, WORLD_EXTENT) for v in c["pivot"])):
            raise WorldError("arrange: %s needs move [dx, dy, dz] (metres), turn (degrees) and pivot [x, z]" % c["id"])
        edits[c["id"]] = ([float(v) for v in move], float(c.get("turn", 0)), [float(v) for v in c["pivot"]])
    out = json.loads(json.dumps(doc))
    # rigid motions: x -> R x + t, composed host first (a placement's host is always placed before it)
    motion, moved = {}, []
    for p in out["placements"]:
        host = p.get("on", "").split("/")[0] if p.get("on") else None
        R, t, turn = (motion[host] if host in motion else (_ry(0), [0.0, 0.0, 0.0], 0.0))
        if p["id"] in edits:
            d, a, (cx, cz) = edits[p["id"]]
            E = _ry(a)
            c = [cx, 0.0, cz]
            Ec = scene_mod._mul(E, c)
            et = [c[k] + d[k] - Ec[k] for k in range(3)]
            # M = M_host * E
            R2 = [[sum(R[i][k] * E[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
            Rt = scene_mod._mul(R, et)
            t = [Rt[k] + t[k] for k in range(3)]
            R, turn = R2, turn + a
        if host not in motion and p["id"] not in edits:
            continue
        motion[p["id"]] = (R, t, turn)
        if "sky" in p:
            continue
        r = recs[p["id"]]
        old = r["at"]
        Ro = scene_mod._mul(R, old)
        new = [Ro[k] + t[k] for k in range(3)]
        own_dy = edits[p["id"]][0][1] if p["id"] in edits else 0.0
        if p.get("on"):
            lift = (p.get("at") or [0.0, 0.0, 0.0])[1] + own_dy
            if "/" in p["on"]:
                at = [new[0], lift, new[2]]
            else:
                ho = recs[host]["at"]
                hm = motion.get(host)
                hn = [scene_mod._mul(hm[0], ho)[k] + hm[1][k] for k in range(3)] if hm else ho
                at = [new[0] - hn[0], lift, new[2] - hn[2]]
        else:
            at = new
        p["at"] = [_r(v) for v in at]
        if abs(turn) > 1e-9:
            y = (p.get("yaw", 0.0) + turn + 180.0) % 360.0 - 180.0
            p["yaw"] = _r(y)
        moved.append(p["id"])
    return out, moved


STEP_M = 0.6   # what a placement settles onto: the highest flat top under it within this height above its bottom


def _carried(doc, by):
    """The placements that stand, perhaps through others, on placement `by`."""
    on = {p["id"]: p.get("on", "").split("/")[0] for p in doc["placements"] if p.get("on")}
    out = set()
    for pid in on:
        cur, seen = pid, 0
        while cur in on and seen < 16:
            cur, seen = on[cur], seen + 1
            if cur == by:
                out.add(pid)
                break
    return out


def _flat(b):
    dx, dy, dz = (b["max"][k] - b["min"][k] for k in range(3))
    return dy < 0.6 * min(dx, dz) and dx * dz > 0.002


def settle(doc, g, ids, step=STEP_M):
    """Placements set down by hand land on what is under them: each of `ids` (not in the sky, not floating) stands on
    the highest flat top of any other placement (not one it carries) under the middle of its footprint, no higher
    than `step` above where it stands now: a floor, a deck, paving, a table, a roof it was lifted to. A new document
    and the ids that changed."""
    recs = {r["id"]: r for r in g["world"]["placements"]}
    out = json.loads(json.dumps(doc))
    changed = []
    for p in out["placements"]:
        if p["id"] not in ids or "sky" in p or p.get("floating") or p is out["placements"][0]:
            continue
        own = [b for q in g["parts"] if q.get("placement") == p["id"] and not q.get("sky") for b in q["instances"]]
        if not own:
            continue
        cx = (min(b["min"][0] for b in own) + max(b["max"][0] for b in own)) / 2
        cz = (min(b["min"][2] for b in own) + max(b["max"][2] for b in own)) / 2
        bottom = min(b["min"][1] for b in own)
        # what it stands on carries it: a top at least a quarter of its footprint (a hotel is not set on a van's floor)
        foot = (max(b["max"][0] for b in own) - min(b["min"][0] for b in own)) * (max(b["max"][2] for b in own) - min(b["min"][2] for b in own))
        skip = {p["id"]} | _carried(out, p["id"])
        best = None
        for q in g["parts"]:
            pl = q.get("placement")
            if not pl or pl in skip or q.get("sky") or q.get("shape") == "points":
                continue
            for b in q["instances"]:
                if not _flat(b) or not (b["min"][0] <= cx <= b["max"][0] and b["min"][2] <= cz <= b["max"][2]):
                    continue
                if (b["max"][0] - b["min"][0]) * (b["max"][2] - b["min"][2]) < 0.25 * foot:
                    continue
                top = b["max"][1]
                if top <= bottom + step and (best is None or top > best[0]):
                    best = (top, q["id"], pl)
        if best is None:
            continue
        top, part_id, owner = best
        target = "%s/%s" % (owner, part_id[len(owner) + 1:] if part_id.startswith(owner + "/") else part_id)
        if p.get("on") == target and abs(top - bottom) < 0.005:
            continue
        t = recs[p["id"]]["at"]
        p["on"], p["at"] = target, [_r(t[0]), 0.0, _r(t[2])]
        changed.append(p["id"])
    return out, changed


def drop_spot(doc, g, pid, margin=0.12):
    """Where a construct put into a world by hand first stands (it is then dragged where it belongs): on the widest
    floor of the world's first placement it fits on, at ground level or near it (a chair in a room, a car in a
    garage); else on clear ground in front of it (a car beside a shed). A new document."""
    recs = {r["id"]: r for r in g["world"]["placements"]}
    out = json.loads(json.dumps(doc))
    p = next(q for q in out["placements"] if q["id"] == pid)
    host = out["placements"][0]["id"]
    own = [b for q in g["parts"] if q.get("placement") == pid and not q.get("sky") for b in q["instances"]]
    hb = [b for q in g["parts"] if q.get("placement") == host and not q.get("sky") for b in q["instances"]]
    if not own or not hb or pid == host:
        return out
    lo = [min(b["min"][k] for b in own) for k in range(3)]
    hi = [max(b["max"][k] for b in own) for k in range(3)]
    w, d = hi[0] - lo[0], hi[2] - lo[2]
    centre = [(lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2]
    t = recs[pid]["at"]
    off = [centre[0] - t[0], centre[1] - t[2]]   # its middle from its origin, as it stands
    ground = min(b["min"][1] for b in hb)
    fits = []
    for q in g["parts"]:
        if q.get("placement") != host or q.get("sky"):
            continue
        for b in q["instances"]:
            sx, sz = b["max"][0] - b["min"][0], b["max"][2] - b["min"][2]
            if _flat(b) and b["max"][1] <= ground + 1.2 and sx >= w * (1 + margin) and sz >= d * (1 + margin):
                fits.append((sx * sz, q["id"], b))
    others = [(r_lo, r_hi) for q in g["world"]["placements"] if q["id"] not in (pid, host) and "sky" not in q
              for r_lo, r_hi in [_wbox(g, q["id"])] if r_lo]
    if fits:
        _, part, b = max(fits, key=lambda f: f[0])
        mx, mz = (b["min"][0] + b["max"][0]) / 2, (b["min"][2] + b["max"][2]) / 2
        # the middle of that floor, or the nearest spot on it clear of what already stands there (a second car in
        # the square is not parked inside the first)
        top, h = b["max"][1], hi[1] - lo[1]
        sx, sz = w + 0.6, d + 0.6
        spots = sorted(((i, j) for i in range(-8, 9) for j in range(-8, 9)), key=lambda ij: (ij[0] * sx) ** 2 + (ij[1] * sz) ** 2)
        for i, j in spots:
            x, z = mx + i * sx, mz + j * sz
            if not (b["min"][0] <= x - w / 2 and x + w / 2 <= b["max"][0] and b["min"][2] <= z - d / 2 and z + d / 2 <= b["max"][2]):
                continue
            box = ([x - w / 2, top, z - d / 2], [x + w / 2, top + h, z + d / 2])
            if not any(_meets(box, (a, b2), 0.0) for a, b2 in others):
                mx, mz = x, z
                break
        p["on"] = "%s/%s" % (host, part[len(host) + 1:])
        p["at"] = [_r(mx - off[0]), 0.0, _r(mz - off[1])]
        return out
    # outside, in front of the host, clear of everything placed
    hlo = [min(b["min"][k] for b in hb) for k in range(3)]
    hhi = [max(b["max"][k] for b in hb) for k in range(3)]
    z = hhi[2] + d / 2 + 0.6
    for i in range(12):
        x = (hlo[0] + hhi[0]) / 2 + (((i + 1) // 2) * (w + 0.6) * (1 if i % 2 else -1) if i else 0)
        box = ([x - w / 2, 0, z - d / 2], [x + w / 2, 1, z + d / 2])
        if not any(_meets((box[0], box[1]), (a, b2), 0.0) for a, b2 in others if a[1] < 2.5):
            break
    ht = recs[host]["at"]
    p["on"] = host
    p["at"] = [_r(x - off[0] - ht[0]), 0.0, _r(z - off[1] - ht[2])]
    return out


def _wbox(g, pid):
    bs = [b for q in g["parts"] if q.get("placement") == pid and not q.get("sky") for b in q["instances"]]
    if not bs:
        return None, None
    return [min(b["min"][k] for b in bs) for k in range(3)], [max(b["max"][k] for b in bs) for k in range(3)]


def _oriented_meet(a, b, tol=0.01):
    """Two boxes ((min, max, obb or None)) that interpenetrate by more than `tol`, the turned ones as oriented boxes
    (finding 38: a long diagonal wall's axis-aligned box ran into every building near it). Separating axes."""
    def frame(lo, hi, ob):
        if ob:
            c0, e = ob[0:3], [ob[3:6], ob[6:9], ob[9:12]]
        else:
            c0, e = lo, [[hi[0] - lo[0], 0, 0], [0, hi[1] - lo[1], 0], [0, 0, hi[2] - lo[2]]]
        half = [[x / 2 for x in v] for v in e]
        return [c0[k] + sum(v[k] for v in half) for k in range(3)], half
    ca, ha = frame(*a)
    cb, hb = frame(*b)
    d = [cb[k] - ca[k] for k in range(3)]
    dot = lambda u, v: u[0] * v[0] + u[1] * v[1] + u[2] * v[2]
    cross = lambda u, v: [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    axes = ha + hb + [cross(u, v) for u in ha for v in hb]
    for ax in axes:
        n = math.sqrt(dot(ax, ax))
        if n < 1e-9:
            continue
        ax = [x / n for x in ax]
        ra = sum(abs(dot(v, ax)) for v in ha)
        rb = sum(abs(dot(v, ax)) for v in hb)
        if abs(dot(d, ax)) >= ra + rb - tol:   # a gap (or only a touch) along this axis
            return False
    return True


def _meets(a, b, tol=0.01):
    """Two boxes ((min, max)) that interpenetrate by more than `tol` metres on every axis (touching is not meeting)."""
    return all(min(a[1][k], b[1][k]) - max(a[0][k], b[0][k]) > tol for k in range(3))


def _vol(b):
    return max(0.0, b[1][0] - b[0][0]) * max(0.0, b[1][1] - b[0][1]) * max(0.0, b[1][2] - b[0][2])


def check(world_path, resolver=None, shell=False):
    """`construct check` for a world: the shape of a scene's report (ok, errors, warnings, diagnostics with a code,
    a path, a message and a hint, stats), from the world's validation, compilation and audit; with `shell`, shell
    closure of every member and across the seams of members that form one building (shell.world)."""
    diags = []
    try:
        doc = load(world_path)
    except (OSError, ValueError, WorldError) as exc:
        doc, diags = None, [{"severity": "error", "code": "unreadable", "path": "world", "message": str(exc),
                             "hint": "a world is JSON with format construct-world (docs/WORLDS.md)"}]
    g = None
    if doc is not None:
        for e in validate(doc):
            where, _, msg = e.partition(": ")
            diags.append({"severity": "error", "code": "world", "path": where, "message": msg,
                          "hint": "see docs/WORLDS.md for each key"})
    if doc is not None and not diags:
        try:
            g = compile_world(doc, str(Path(world_path).parent), resolver)
        except WorldError as exc:
            diags.append({"severity": "error", "code": "placement", "path": "world.placements", "message": str(exc),
                          "hint": "name a construct that exists and a part that is there to stand on"})
    stats = None
    if g is not None:
        report = audit(doc, g)
        for x in report["errors"]:
            diags.append({"severity": "error", "code": x["code"], "path": "world.placements.%s" % x["part"] if x["part"]
                          else "world.history", "message": x["message"],
                          "hint": "claim at the strongest level the evidence supports, and no stronger (docs/HISTORICAL.md)"})
        for x in report["warnings"]:
            diags.append({"severity": "warning", "code": x["code"],
                          "path": "world.placements.%s" % x["part"] if x["part"] else "world.history",
                          "message": x["message"], "hint": {
                              "overlap": "move one of them (op move), or remove one",
                              "collides": "move it clear, or stand it on the part it rests on (on: host/part-id)",
                              "blocks": "move it out of the way of the door or lid, unless that is never opened",
                              "unsupported": "give it `on`, or `floating: true` if it hovers",
                              "scaled": "scale 1 is real size; leave it if the size is meant"}.get(x["code"])})
        b = g["bounds"]
        stats = dict(report["counts"], parts=len(g["parts"]),
                     size_m=[_r(b["max"][k] - b["min"][k]) for k in range(3)], notes=report["info"]["notes"])
    closure = None
    if g is not None and shell:
        from . import diagnose as diagnose_mod, shell as shell_mod
        try:
            closure = shell_mod.world(doc, str(Path(world_path).parent), g, resolver)
        except (OSError, ValueError, KeyError, TypeError, WorldError, scene_mod.SceneError) as exc:
            closure = {"error": "%s: %s" % (type(exc).__name__, exc)}
        hint = diagnose_mod.AUDIT_HINTS["shell-leak"]
        for pl, m in (closure.get("members") or {}).items():
            for x in m["leaks"]:
                code = "shell-court" if x.get("court") else "shell-leak"
                diags.append({"severity": "warning", "code": code, "path": "world.placements.%s" % pl,
                              "message": "%s (%s): %s" % (pl, m["construct"], shell_mod.describe(x)),
                              "hint": diagnose_mod.AUDIT_HINTS[code]})
            if m.get("more"):
                diags.append({"severity": "warning", "code": "shell-leak", "path": "world.placements.%s" % pl,
                              "message": "%s: %d more gaps in its shell" % (pl, m["more"]), "hint": hint})
        for sm in closure.get("seams") or []:
            for x in sm["leaks"]:
                code = "shell-court" if x.get("court") else "shell-leak"
                diags.append({"severity": "warning", "code": code, "path": "world.placements.%s" % sm["pair"][0],
                              "message": "the seam of %s and %s: %s" % (sm["pair"][0], sm["pair"][1],
                                                                        shell_mod.describe(x)),
                              "hint": diagnose_mod.AUDIT_HINTS[code]})
    errors = sum(d["severity"] == "error" for d in diags)
    out_shell = {} if closure is None else {"shell": closure if closure.get("error") else {
        "members": len(closure["members"]), "seams": len(closure["seams"]), "seconds": closure["seconds"],
        "leaks": sum(len(m["leaks"]) + m.get("more", 0) for m in closure["members"].values()) +
        sum(len(x["leaks"]) for x in closure["seams"]),
        "declared": sum(m["declared"] for m in closure["members"].values()) + sum(x["declared"] for x in closure["seams"])}}
    return {**out_shell, "ok": errors == 0, "needs_repair": errors > 0, "errors": errors,
            "warnings": sum(d["severity"] == "warning" for d in diags), "diagnostics": diags, "stats": stats,
            "world": True, "repair_text": "\n".join("%s: %s (%s)" % (d["path"], d["message"], d["hint"])
                                                    for d in diags if d["severity"] == "error")}


# ---------------------------------------------------------------------------- build and export

def _compiled_all(doc, base_dir, resolver, solid, blind=False, detail=None, instances=None):
    cache = {}
    g = compile_world(doc, base_dir, resolver, solid, _cache=cache, blind=blind, detail=detail, instances=instances)
    return g, cache


# a construct placed at least this many times is drawn by instancing: below it, the draws it adds cost more than the
# vertices it shares save (measured: Rain Harbour's constructs, two to six copies each, drew slower instanced; the
# 41 stalls of Stortorget and Prague's 34 faster)
INSTANCE_MIN = 8


def _groups(records, min_copies=INSTANCE_MIN):
    """The placements (their indices, in order) of each construct placed at least min_copies times."""
    by = {}
    for i, r in enumerate(records):
        by.setdefault(r["key"], []).append(i)
    return [ix for ix in by.values() if len(ix) >= min_copies]


def _copy(r):
    """A copy: the rotation times the scale (9, row by row), the offset (3), its first style, its assembly start
    and span, and where its first line, fill vertex and point were (3)."""
    (r00, r01, r02), (r10, r11, r12), (r20, r21, r22) = r["xf"].r
    s_ = r["xf"].s
    return ([_r(s_ * v) for v in (r00, r01, r02, r10, r11, r12, r20, r21, r22)] + [_r(v) for v in r["xf"].t] +
            [r["at"][3], _r(r["start"]), _r(r["span"])] + list(r["at"][:3]))


def instanced(page, records, min_copies=INSTANCE_MIN):
    """The page's geometry with each construct placed at least min_copies times drawn by the GPU, all its copies in
    one draw (stalls, lamps, trees): its own lines, fills and points once, untransformed, in `instanced`, and per
    placement a copy (_copy) the viewer applies, exactly as compile_world placed it. Every placement keeps its own
    parts, styles, audit and provenance; only the repeated vertices are shared. The geometry the audit and exports
    read is untouched: this is the page's alone."""
    groups = _groups(records, min_copies)
    if not groups:
        return page
    drop = {"lines": set(), "fills": set(), "points": set()}
    out = []
    for ix in groups:
        g = records[ix[0]]["g"]
        for i in ix:
            for k, j in (("lines", 0), ("fills", 1), ("points", 2)):
                drop[k].update(range(records[i]["at"][j], records[i]["end"][j]))
        out.append({"lines": list(g["lines"]), "fills": list(g["fills"]), "points": list(g["points"]),
                    "copies": [_copy(records[i]) for i in ix]})
    page = dict(page)
    for k, n in (("lines", 9), ("fills", 5), ("points", 7)):
        a, gone = page[k], drop[k]
        page[k] = [v for i in range(0, len(a), n) if i // n not in gone for v in a[i:i + n]]
    page["instanced"] = out
    return page


def instanced_solid(page, records, solid, solid_records, glass=(), mapped=(), min_copies=INSTANCE_MIN):
    """The solid view's surfaces with each construct placed at least min_copies times written once, in its own
    frame, and drawn for every placement in one draw (`instanced` in the payload: each its surfaces and its copies);
    the rest as before. The solid compile places the same constructs in the same order as the page's."""
    from . import render
    groups = _groups(records, min_copies) if len(solid_records) == len(records) else []
    skip = set()
    for ix in groups:
        for i in ix:
            skip.update(range(solid_records[i]["at"][1] // 3, solid_records[i]["end"][1] // 3))
    main = render.solid_payload(None, page, solid=solid, glass=glass, mapped=mapped, skip=skip)
    out = []
    for ix in groups:
        r0, s0 = records[ix[0]], solid_records[ix[0]]
        po, n = r0["at"][4], len(r0["g"]["parts"])
        local = render.solid_payload(None, r0["g"], solid=s0["g"], glass={pi - po for pi in glass if po <= pi < po + n},
                                     mapped={pi - po for pi in mapped if po <= pi < po + n})
        if local:
            local["copies"] = [_copy(records[i]) for i in ix]
            out.append(local)
    if not out:
        return main
    main = main or {"vertices": 0, "opaque": 0, "clear": 0}
    main["instanced"] = out
    return main
    drop = {"lines": set(), "fills": set(), "points": set()}
    out = []
    for rs in groups:
        g = rs[0]["g"]
        copies = []
        for r in rs:
            (r00, r01, r02), (r10, r11, r12), (r20, r21, r22) = r["xf"].r
            s_ = r["xf"].s
            copies.append([_r(s_ * v) for v in (r00, r01, r02, r10, r11, r12, r20, r21, r22)] +
                          [_r(v) for v in r["xf"].t] + [r["at"][3], _r(r["start"]), _r(r["span"])] + list(r["at"][:3]))
            for k, i in (("lines", 0), ("fills", 1), ("points", 2)):
                drop[k].update(range(r["at"][i], r["end"][i]))
        out.append({"lines": list(g["lines"]), "fills": list(g["fills"]), "points": list(g["points"]), "copies": copies})
    page = dict(page)
    for k, n in (("lines", 9), ("fills", 5), ("points", 7)):
        a, gone = page[k], drop[k]
        page[k] = [v for i in range(0, len(a), n) if i // n not in gone for v in a[i:i + n]]
    page["instanced"] = out
    return page


def _sources(path, g, cache, resolver, solid):
    """Each placement record with the compiled construct it places (from the compile's cache)."""
    for r in g["world"]["placements"]:
        where = Path((resolver or default_resolver)(r["construct"], path.parent)).resolve()
        src = next((c for key, c in cache.items() if key[0] not in ("kind", "src") and key[1] == solid and c.get("_path") and
                    Path(c["_path"]).resolve() == where), None)
        if src is not None:
            yield r, src


def _artwork(path, g, cache, resolver, solid):
    """Each placed construct's artwork, read from its own folder and checked as a construct's is, under its
    placement's id: ({"<placement>/<asset>": (media type, bytes)}, notes). A construct placed again shares the
    first placement's artwork, so it is read once."""
    images, notes = {}, []
    wanted = {a.get("asset_id") for a in g.get("artwork", [])}
    for r, src in _sources(path, g, cache, resolver, solid):
        if not src.get("artwork") or not any(str(k).startswith(r["id"] + "/") for k in wanted):
            continue
        a, n = scene_mod.read_assets(src, str(Path(src["_path"]).parent))
        images.update({"%s/%s" % (r["id"], k): v for k, v in a.items()})
        notes += ["%s: %s" % (r["id"], x) for x in n]
    return images, notes


def _glows(path, g, cache, resolver, solid):
    """Which placed parts glow (their artwork gives light in an export), by their world ids."""
    from . import export as export_mod
    out = {}
    for r, src in _sources(path, g, cache, resolver, solid):
        if src.get("_scene"):
            out.update(export_mod.artwork_glows(src["_scene"], r["id"] + "/"))
    return out


def build(world_path, out_dir, resolver=None, force=True, blind=False, detail=None, pieces=False, doc=None,
          member_pages=True):
    """A world's page, like a construct's (construct.html, geometry.json, audit.json and audit.txt). A world drawn
    as an overview (presentation.world_detail) also gets each member's own page, whole, in members/<its folder>/:
    the world's page opens it over the world when a member is double-clicked. `pieces`: the page also written as
    a folder a static web host serves (site/: index.html and one piece a placement, render.write_pieces). `doc`: the
    world document itself, read as if it were world_path (a page of a world published as several, its constructs
    named by full paths); `member_pages` false leaves the members' own pages to whoever publishes them (the database
    site, which has a page for each)."""
    from . import render
    path = Path(world_path)
    doc = load(path) if doc is None else doc
    if blind:
        from .critic import blind_scene
        doc = blind_scene(doc)
    inst = []
    g, cache = _compiled_all(doc, path.parent, resolver, False, blind=blind, detail=detail, instances=inst)
    report = audit(doc, g)
    images, notes = _artwork(path, g, cache, resolver, False)
    inst_solid = []
    solid_g, _ = _compiled_all(doc, path.parent, resolver, True, blind=blind, detail=g["world"].get("detail", "full"),
                               instances=inst_solid)
    # the solid view (S) in the colours an export gives: each placed construct's own finish map (materials())
    from . import export as export_mod
    try:
        map_skipped = []
        maps = materials(doc, path.parent, resolver, map_skipped)
        notes = notes + map_skipped
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        maps, notes = None, notes + ["a placed construct's finish map was not read (%s): the solid view draws "
                                     "without it" % exc]
    page, glass, map_notes, mapped = export_mod.page_colours(g, maps)
    notes = notes + map_notes
    if (doc.get("presentation") or {}).get("instancing", True):   # false: every copy written out, as before
        solid = instanced_solid(page, inst, solid_g, inst_solid, glass=glass, mapped=mapped)
        page = instanced(page, inst)
    else:
        solid = render.solid_payload(None, page, solid=solid_g, glass=glass, mapped=mapped)
    # the page carries its lines, fills and points packed (render.packed_page), not as JSON numbers
    packed, assets = render.packed_page(page), render.data_uris(images)
    html, _ = render.build_html(packed, None, solid=solid, assets=assets)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if pieces:
        if (out / "site").exists():
            shutil.rmtree(out / "site")
        files = render.write_pieces(packed, solid, assets, out / "site")
        js = [f for f in files[1:] if f[0].endswith(".json.gz")]
        bits = [f for f in files[1:] if not f[0].endswith(".json.gz")]
        big = max(bits, key=lambda f: f[1], default=None)
        notes = notes + ["written in pieces for a web host: site/index.html (%.1f MB), the page's JSON (%.1f MB gzip) "
                         "and %d piece%s (%.1f MB gzip in all%s); serve the folder over http (docs/WORLDS.md)"
                         % (files[0][1] / 1e6, sum(f[1] for f in js) / 1e6, len(bits), "" if len(bits) == 1 else "s",
                            sum(f[1] for f in bits) / 1e6, ", the largest %.1f MB" % (big[1] / 1e6) if big else "")]
    for name, text in (("geometry.json", json.dumps(g, separators=(",", ":")) + "\n"), ("construct.html", html),
                       ("audit.json", json.dumps(report, indent=2) + "\n")):
        _write(out / name, text, force)
    if g["world"].get("detail") == "overview" and member_pages:   # each member whole, on its own page (and checked so)
        from . import studio
        done = set()
        for r in g["world"]["placements"]:
            page = (r.get("detail") or {}).get("page")
            if not page or page in done:
                continue
            done.add(page)
            src = Path((resolver or default_resolver)(r["construct"], path.parent))
            _, member_report, _ = studio.build(str(src), str(out / Path(page).parent), resolver=resolver, force=True,
                                               blind=blind)
            if not member_report.get("ok", True):
                notes.append("%s (its own page, whole): the audit fails, %d errors (%s)"
                             % (r["id"], len(member_report.get("errors", [])), (out / Path(page).parent / "audit.txt")))
        w = g["world"]
        notes.insert(0, "drawn as an overview (%s): each construct without its detail parts, %d lines and %d triangles "
                        "of %d and %d whole; each one whole on its own page (members/), opened by a double-click"
                     % ("asked", g["counts"]["lines"], g["counts"]["triangles"], g["whole_counts"]["lines"],
                        g["whole_counts"]["triangles"]))
    text = format_report(report, g) + ("\n" + "\n".join("  note: " + n for n in notes) if notes else "")
    _write(out / "audit.txt", text + "\n", force)
    return g, report, text


def _write(path, text, force):
    if path.exists() and not force:
        raise WorldError("%s exists" % path)
    path.write_text(text, encoding="utf-8")


def format_report(report, g):
    recs = g["world"]["placements"]
    lines = ["world: %s (%d constructs placed)" % (g["title"], len(recs))]
    for r in recs:
        where = "in the sky, %.4g° across" % r.get("angular_deg", 0) if "sky" in r else \
            "at (%.2f, %.2f, %.2f) m%s" % (tuple(r["at"]) + (", on " + r["on"] if r.get("on") else "",))
        lines.append("  %-18s %-34s %s%s" % (r["id"], r["title"][:34], where,
                                              "" if abs(r["scale"] - 1) < 1e-9 else ", at %g×" % r["scale"]))
    c = report["counts"]
    lines.append("  %d parts' copies, %d lines, %d triangles, %d articulations" %
                 (c["instances"], c["lines"], c["triangles"], c["articulations"]))
    for w in report["warnings"]:
        lines.append("  warn [%s] %s" % (w["code"], w["message"]))
    for i in report["info"]["notes"]:
        lines.append("  info %s" % i)
    lines.append("world audit: %s (%d warnings)" % ("PASS" if report["ok"] else "FAIL", len(report["warnings"])))
    return "\n".join(lines)


def materials(doc, base_dir, resolver=None, notes=None):
    """One material map for the world: each placed construct's own map (beside its scene: maps/finish.json,
    scene.materials.json or materials.json), its patterns under its placement's id. A rule that cannot be read is
    left out and named in `notes` (with the finishes allowed), and the rest of the map still applies (finding 39:
    one member's "finish": "stone" dropped the whole world's finishes)."""
    from .export import ExportError, FINISHES, _load_materials, map_beside
    rules = []
    for p in doc["placements"]:
        path = Path((resolver or default_resolver)(p["construct"], base_dir))
        src = map_beside(path)
        if src is None:
            continue
        try:
            own = json.loads(src.read_text(encoding="utf-8")).get("materials", [])
        except (OSError, ValueError, AttributeError) as exc:
            if notes is not None:
                notes.append("%s's finish map (%s) was not read (%s): its parts draw without it" % (p["id"], src.name, exc))
            continue
        for i, r in enumerate(own if isinstance(own, list) else []):
            try:
                _load_materials({"materials": [r]})
            except (ExportError, TypeError, KeyError) as exc:
                if notes is not None:
                    notes.append("%s's finish map, rule %d, was left out (%s; a finish is one of %s, or give metallic "
                                 "and roughness): the rest of the map still applies"
                                 % (p["id"], i, str(exc).replace("materials[0]", "materials[%d]" % i), ", ".join(FINISHES)))
                continue
            pats = [r["parts"]] if isinstance(r["parts"], str) else r["parts"]
            q = {k: v for k, v in r.items() if k != "parts"}
            q["parts"] = ["%s/%s" % (p["id"], x) for x in pats]
            if "name" in q:
                q["name"] = "%s: %s" % (p["id"], q["name"])
            rules.append(q)
    return {"materials": rules} if rules else None


def _export_selection(doc, g, path, cache, resolver, period=None, carry=None):
    """Select the world's placements and, in each, the parts its construct shows in the world's period (mapped to
    the construct's own periods, as the viewer does: finding 36), without changing placement transforms.

    Compile first so removing an absent roof/support cannot move another placement. A nested world gets the world
    period mapped to its own periods in turn.
    """
    from . import history
    selected = period or history.default_period(doc)
    if period is not None and period not in history.period_ids(doc):
        raise WorldError("no world period %r (it has %s)" % (period, ", ".join(map(str, history.period_ids(doc))) or "none"))
    keep, placement_ids = set(), set()
    # a plain world between carries the outer world's period on to what it holds (`carry`: that period)
    wp = next((p for p in history.periods(doc) if p.get("id") == selected), None) or carry
    explicit = {p["id"]: p.get("period_map") for p in doc.get("placements", []) if isinstance(p, dict) and p.get("id")}
    for rec, child in _sources(path, g, cache, resolver, True):
        if selected is not None and rec.get("periods") is not None and selected not in rec["periods"]:
            continue
        placement_ids.add(rec["id"])
        if child.get("world"):
            child_doc = _read_scene(child["_path"])
            if wp and history.period_ids(child_doc):
                visible = _export_selection(child_doc, child, Path(child["_path"]), cache, resolver,
                                            history.map_period(wp, child_doc, explicit.get(rec["id"])))
            else:
                visible = _export_selection(child_doc, child, Path(child["_path"]), cache, resolver, None, wp)
            ids = {p["id"] for p in visible["parts"]}
        else:
            src = child["_scene"]
            own = history.map_period(wp, src, explicit.get(rec["id"])) if wp and history.period_ids(src) else \
                history.default_period(src)
            ids = {p["id"] for p in src["parts"] if history.in_state(src, p, own, history.default_hypothesis(src))}
        keep.update(_pre(rec["id"], pid) for pid in ids)

    # Keep packed style/joint slots stable, but remap the part indices after removing invisible parts.
    indices = {i: j for j, i in enumerate(i for i, p in enumerate(g["parts"]) if p["id"] in keep)}
    out = dict(g)
    out["styles"] = [list(st) for st in g["styles"]]
    for st in out["styles"]:
        st[6] = indices.get(int(st[6]), -1)
    for key, stride, style_at in (("lines", 9, 6), ("fills", 15, 3), ("points", 7, 4)):
        data = g[key]
        out[key] = [x for i in range(0, len(data), stride)
                    if int(g["styles"][int(data[i + style_at])][6]) in indices for x in data[i:i + stride]]
    records = [dict(r, parts=sum(pid.startswith(r["id"] + "/") for pid in keep))
               for r in g["world"]["placements"] if r["id"] in placement_ids]
    stages = {i: j for j, i in enumerate(i for i, r in enumerate(g["world"]["placements"])
                                       if r["id"] in placement_ids)}
    out["parts"] = [dict(p, stage=stages[p["stage"]]) for p in g["parts"] if p["id"] in keep]
    out["stages"] = [{"stage": i, "index": i} for i in range(len(records))]
    for key in ("artwork", "labels", "annotations"):
        out[key] = [a for a in g.get(key, []) if a["part"] in keep]
    out["articulations"] = []
    for a in g["articulations"]:
        instances = [[indices[pi] if isinstance(pi, int) else pi, instance]
                     for pi, instance in a.get("instances", [])
                     if (pi in indices if isinstance(pi, int) else pi in keep)]
        out["articulations"].append(dict(a, parts=[pid for pid in a["parts"] if pid in keep], instances=instances))
    lo, hi = _bounds(out["parts"]) or ([0, 0, 0], [0, 0, 0])
    out["bounds"] = dict(g["bounds"], min=lo, max=hi, center=[(lo[k] + hi[k]) / 2 for k in range(3)],
                         radius=0.5 * math.sqrt(sum((hi[k] - lo[k]) ** 2 for k in range(3))))
    out["counts"] = dict(g["counts"], lines=len(out["lines"]) // 9, triangles=len(out["fills"]) // 15,
                         points=len(out["points"]) // 7, labels=len(out["labels"]),
                         instances=sum(len(p["instances"]) for p in out["parts"]))
    out["world"] = dict(g["world"], placements=records, period=selected)
    return out


def export(world_path, out, fmt=None, wire="edges", pose="closed", materials_path=None, merge=False,
           colliders=False, pieces=False, resolver=None, period=None):
    """The world as one 3D file: one glTF (.glb) a game engine or Blender opens whole, every placed construct
    under its placement's id, its joints working; or OBJ."""
    from . import export as export_mod
    path = Path(world_path)
    doc = load(path)
    out = Path(out)
    fmt = fmt or out.suffix.lower().lstrip(".")
    g, cache = _compiled_all(doc, path.parent, resolver, True)
    original_world = g["world"]
    g = _export_selection(doc, g, path, cache, resolver, period)
    map_skipped = []
    mats = materials_path if materials_path else materials(doc, path.parent, resolver, map_skipped)
    # An absent first copy may own the shared artwork of a visible later copy. Resolve its image bytes
    # through all original records, but only for the selected geometry's artwork requests.
    images, notes = _artwork(path, dict(g, world=original_world), cache, resolver, True)
    notes = list(notes or []) + map_skipped
    art = {"images": images, "glow": _glows(path, g, cache, resolver, True), "notes": notes}
    if fmt == "glb":
        gdoc, binary, summary = export_mod.to_gltf(g, wire, pose, mats, None, merge, colliders, pieces, False, art)
        _world_nodes(gdoc, g)
        out.parent.mkdir(parents=True, exist_ok=True)
        data = export_mod.pack_glb(gdoc, binary)
        out.write_bytes(data)
        summary.update({"bytes": len(data), "files": [str(out)], "format": "glb", "pose": pose, "wire": wire})
    elif fmt == "obj":
        textures = {}
        text, mtl, counts = export_mod.to_obj(g, out.stem, wire, pose, mats, "y-up", None, art, textures)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        out.with_suffix(".mtl").write_text(mtl, encoding="utf-8")
        for name, data in textures.items():
            (out.parent / name).write_bytes(data)
        summary = {"parts": len(g["parts"]), **counts, "files": [str(out), str(out.with_suffix(".mtl"))]
                   + [str(out.parent / n) for n in textures], "format": "obj", "pose": pose, "wire": wire}
    else:
        raise WorldError("a world exports as .glb (glTF: Blender, Godot, Unity, Unreal, the web) or .obj")
    summary["placements"] = len(g["world"]["placements"])
    summary["period"] = g["world"]["period"]
    summary["quality"] = export_mod.triangle_quality(g)
    if notes:
        summary["notes"] = summary.get("notes") or notes
    return summary


def _world_nodes(gdoc, g):
    """Name the glTF's per-stage groups after the placements (a world's stage is its placement) and write the
    placements into the root's extras: Blender and Godot then see each construct as its own group."""
    recs = g["world"]["placements"]
    for node in gdoc.get("nodes", []):
        c = (node.get("extras") or {}).get("construct") or {}
        if "stage" in c and set(c) <= {"stage", "order"} and isinstance(c["stage"], int) and c["stage"] < len(recs):
            r = recs[c["stage"]]
            node["name"] = r["id"]
            node.setdefault("extras", {})["construct"] = {"placement": r["id"], "title": r["title"],
                                                         "construct": r["construct"], "scale": r["scale"]}
    root = next((n for n in gdoc.get("nodes", []) if (n.get("extras") or {}).get("construct", {}).get("scene_sha256")), None)
    if root is not None:
        root["extras"]["construct"]["world"] = {"placements": recs,
                                                 **({"period": g["world"]["period"]} if "period" in g["world"] else {})}
