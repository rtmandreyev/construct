"""Preview build and capture for compiled constructs.

build_html()  — one self-contained HTML file (the viewer, the geometry and any supplied,
                hash-checked artwork) that runs in any WebGL2 browser, offline.
Capture       — a headless Chromium driven over the DevTools protocol with a minimal
                standard-library WebSocket client: fixed frames, review contact sheets
                and video frames. ffmpeg (optional) turns frames into MP4/GIF.

Nothing here fetches from the network. The browser is launched with a throwaway profile,
loads a local file and is closed afterwards.
"""

import array
import atexit
import base64
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .scene import ART_RIGHTS, read_assets  # noqa: F401 (the page's artwork rules)

HERE = Path(__file__).resolve().parent
VIEWER = HERE / "viewer"


class CaptureError(Exception):
    pass


# ---------------------------------------------------------------------------- HTML

def _script_json(obj):
    # no "<" at all inside an inline script: scene text can never open or close an element
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")


PACKED = (("lines", 9), ("fills", 5), ("points", 7))


def packed_page(page):
    """A world page's lines, fills and points as little-endian Float32 in base64, one chunk per run of records
    that belong to one placement (`packed`: {kind: [[placement index or -1, base64], ...]}, in page order), in
    place of the JSON numbers, which the browser was slowest to read. The viewer turns them back into the same
    arrays before it reads the geometry; the GPU always received Float32, so what is drawn does not change. The
    page's other keys are kept as they are."""
    styles, parts = page["styles"], page["parts"]
    place = {}
    for i, p in enumerate(page.get("world", {}).get("placements", [])):
        place[p.get("id")] = i
    owner = [place.get(parts[int(s[6])].get("placement"), -1) if int(s[6]) >= 0 else -1 for s in styles]
    out = dict(page)
    out["packed"] = {}
    for k, n in PACKED:
        a = page[k]
        chunks, start = [], 0
        for i in range(0, len(a) + n, n):
            here = owner[int(a[i + (6 if k == "lines" else 3 if k == "fills" else 4)])] if i < len(a) else None
            if i and (i >= len(a) or here != prev):
                f32 = array.array("f", a[start:i])
                if sys.byteorder == "big":
                    f32.byteswap()
                chunks.append([prev, base64.b64encode(f32.tobytes()).decode("ascii")])
                start = i
            prev = here
        out["packed"][k] = chunks
        out[k] = []
    return out


PIECE_FILE_MAX = 24 * 1024 * 1024   # a static host's largest file is 25 MiB (Cloudflare Pages): a piece is split
                                    # before 24 MiB of raw bytes, so even incompressible bytes stay under it gzipped
SOLID_FIELDS = (("pos", 6), ("nrm", 4), ("sty", 2), ("pha", 2))   # bytes a vertex in solid_payload's arrays


def _owners(page):
    """Each style's placement (its index in the world's placements), -1 for none: what packed_page chunks by."""
    place = {p.get("id"): i for i, p in enumerate(page.get("world", {}).get("placements", []))}
    parts = page["parts"]
    return [place.get(parts[int(s[6])].get("placement"), -1) if int(s[6]) >= 0 else -1 for s in page["styles"]]


def _runs(owner_of, n):
    """[placement, first, count] for each run of consecutive elements (0..n-1) with the same placement."""
    out = []
    for i in range(n):
        k = owner_of(i)
        if out and out[-1][0] == k:
            out[-1][2] += 1
        else:
            out.append([k, i, 1])
    return out


def pieces(page, solid):
    """A packed world page (packed_page) and its solid payload split for a static host: every byte a placement owns
    (its runs of lines, fills and points, and of the solid view's vertices and triangles) moved into that
    placement's piece, everything else kept in the page. Returns (page, solid, {placement: [(array, byte offset,
    bytes)]}): in the page a moved chunk is [placement, null, its byte length]; in the solid payload each array is
    {"bytes": its length, "inline": [[byte offset, base64], ...]}. The viewer puts every byte back where it was
    (hologram.js, loadPieces), so the page it draws once every piece is in is the page drawn whole."""
    owner = _owners(page)
    out, moved = dict(page), {}
    out["packed"] = {}
    for k, _ in PACKED:
        chunks, off = [], 0
        for pl, b64 in page["packed"][k]:
            raw = base64.b64decode(b64)
            if pl is not None and pl >= 0:
                moved.setdefault(pl, []).append((k, off, raw))
                chunks.append([pl, None, len(raw)])
            else:
                chunks.append([pl, b64])
            off += len(raw)
        out["packed"][k] = chunks
    if not solid or not solid.get("vertices"):
        return out, solid, moved
    sd = dict(solid)
    raw = {f: base64.b64decode(solid[f]) for f, _ in SOLID_FIELDS + (("idx", 0),)}
    sty = array.array("H", raw["sty"])
    idx = array.array("I" if solid.get("wide") else "H", raw["idx"])
    if sys.byteorder == "big":
        sty.byteswap()
        idx.byteswap()
    vpl = [owner[s] for s in sty]
    tri = _runs(lambda t: vpl[idx[3 * t]], len(idx) // 3)
    ver = _runs(lambda v: vpl[v], len(sty))
    for f, size in SOLID_FIELDS + (("idx", 3 * idx.itemsize),):
        data, inline = raw[f], []
        if len(data) != (len(idx) // 3 if f == "idx" else len(sty)) * size:
            raise ValueError("the solid payload's %s is %d bytes, not %d a %s" % (f, len(data), size,
                                                                                 "triangle" if f == "idx" else "vertex"))
        for pl, first, n in (tri if f == "idx" else ver):
            a, b = first * size, (first + n) * size
            if pl >= 0:
                moved.setdefault(pl, []).append((f, a, data[a:b]))
            else:
                inline.append([a, base64.b64encode(data[a:b]).decode("ascii")])
        sd[f] = {"bytes": len(data), "inline": inline}
    sd["pieces"] = True
    return out, sd, moved


def write_pieces(page, solid, assets, out_dir, base="pieces/"):
    """A world written as a folder a static web host serves: index.html (the page's code), pieces/geometry.json.gz
    and solid.json.gz (the JSON the page carries, without the bytes its placements own) and one gzip file per
    placement in pieces/ (split past PIECE_FILE_MAX). The page draws as soon as its JSON is in and fills in nearest
    first; once every piece is in it is the single page's picture, pixel for pixel. Returns the files written (path,
    bytes)."""
    import gzip
    out = Path(out_dir)
    (out / base).mkdir(parents=True, exist_ok=True)
    page, solid, moved = pieces(page, solid)
    files, written = [], []
    for pl in sorted(moved):
        body, runs, part = bytearray(), [], 0

        def flush():
            nonlocal body, runs, part
            name = "p%04d%s.bin" % (pl, "-%d" % part if part else "")
            data = gzip.compress(bytes(body), 6, mtime=0)
            (out / base / name).write_bytes(data)
            files.append({"file": name, "placement": pl, "runs": runs})
            written.append((base + name, len(data)))
            body, runs, part = bytearray(), [], part + 1

        for arr, off, raw in moved[pl]:
            while raw:
                room = PIECE_FILE_MAX - len(body)
                if room <= 0:
                    flush()
                    continue
                take = raw[:room]
                runs.append([arr, off, len(take)])
                body += take
                off, raw = off + len(take), raw[len(take):]
        flush()
    page["pieces"] = {"base": base, "files": files}
    html, _ = build_html(page, None, solid=solid, assets=assets)
    # the JSON the page carries (a world's parts, styles and placements: 27 MB for Dresden's 33 buildings, over a
    # host's 25 MiB) goes in its own gzip file too, fetched first; the page's scripts then run in order, unchanged
    for name in ("geometry", "solid"):
        m = re.search(r'<script id="hologram-%s" type="application/json">(.*?)</script>' % name, html, re.S)
        data = gzip.compress(m.group(1).encode("utf-8"), 6, mtime=0)
        (out / base / ("%s.json.gz" % name)).write_bytes(data)
        written.append((base + "%s.json.gz" % name, len(data)))
        html = html[:m.start(1)] + html[m.end(1):]
    cut = html.index("</script>", html.index('<script id="hologram-solid"')) + len("</script>")
    html = html[:cut] + PIECES_LOADER.replace("__BASE__", json.dumps(base)) + \
        html[cut:].replace("<script>", '<script type="text/x-construct-later">')
    (out / "index.html").write_text(html, encoding="utf-8")
    written.insert(0, ("index.html", len(html.encode("utf-8"))))
    big = [f for f, n in written if n > PIECE_FILE_MAX + 1024 * 1024]
    if big:
        raise ValueError("over a static host's 25 MiB a file: %s" % ", ".join(big))
    return written


PIECES_LOADER = """
<script>
  // a world in pieces (render.write_pieces): the JSON the page carries arrives first, then its scripts run in their
  // order, as in the single page; the placements' bytes follow (hologram.js, loadPieces)
  (function () {
    const base = __BASE__;
    const get = (f) => fetch(base + f).then((r) => { if (!r.ok) throw new Error(base + f + ": " + r.status); return r.arrayBuffer(); })
      .then((b) => { const u = new Uint8Array(b);   // gzip, unless the host already took it off
        return u[0] === 0x1f && u[1] === 0x8b ? new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream("gzip"))).text()
                                              : new TextDecoder().decode(u); });
    Promise.all([get("geometry.json.gz"), get("solid.json.gz")]).then(([g, s]) => {
      document.getElementById("hologram-geometry").textContent = g;
      document.getElementById("hologram-solid").textContent = s;
      // the page's scripts run as while a page loads (the viewer, history, reading and film each wait for
      // DOMContentLoaded then), and then start in their order, as in the single page
      Object.defineProperty(document, "readyState", { configurable: true, get: () => "loading" });
      try {
        for (const old of Array.from(document.querySelectorAll('script[type="text/x-construct-later"]'))) {
          const e = document.createElement("script");
          e.textContent = old.textContent;
          old.replaceWith(e);
        }
      } finally { delete document.readyState; }
      document.dispatchEvent(new Event("DOMContentLoaded", { bubbles: true }));
    }, (err) => { document.body.setAttribute("data-error", String(err.message || err)); });
  })();
</script>"""


def data_uris(images):
    """{asset id: (media type, bytes)} as data URIs, for the page."""
    return {k: "data:%s;base64,%s" % (m, base64.b64encode(d).decode("ascii")) for k, (m, d) in images.items()}


def embed_assets(geometry, asset_root):
    """Data URIs for artwork whose bytes exist under asset_root and match the declared
    SHA-256. Anything else stays an empty slot; returns (assets, notes)."""
    images, notes = read_assets(geometry, asset_root)
    return data_uris(images), notes


def solid_payload(scene, geometry, phase_of=None, solid=None, glass=(), mapped=(), skip=()):
    """The construct's surfaces for the page's solid view (S): what a modelling program shows, from the same
    solid compile as the 3D export, packed small. Each vertex carries its part's style in `geometry` (so the
    opening, the stages and provenance colours move it as they move the lines), its build phase and a smooth
    normal; glass comes last, drawn see-through. None when the scene has no surfaces. `phase_of` (part id ->
    phase, or a function of a triangle's middle: a part made into several pieces) builds the parts in another
    order (a kit's steps: each piece whole, at once); a part it leaves out is never built. `glass` (part indices:
    what a finish map finishes as glass, export.page_colours) is drawn see-through too; `mapped` (the parts the map
    finishes at all) are see-through only if the map says glass: its word wins over a part's name. `skip`: the solid
    triangles (by index) left out (a world's constructs drawn by instancing, world.instanced_solid)."""
    from . import export as export_mod, scene as scene_mod
    solid = solid if solid is not None else scene_mod.compile_scene(scene, solid=True)   # a world gives its own
    styles, parts = geometry["styles"], geometry["parts"]
    style_of = {}
    for i, st in enumerate(styles):   # a part's first style in the page: the one its lines are drawn with
        style_of.setdefault(int(st[6]), i)
    by_part = {}
    f = solid["fills"]
    for i in range(0, len(f), 15):
        if skip and i // 15 in skip:
            continue
        pi = int(solid["styles"][int(f[i + 3])][6])
        if pi in style_of:
            by_part.setdefault(pi, []).append(tuple((f[i + 5 * j], f[i + 5 * j + 1], f[i + 5 * j + 2], f[i + 5 * j + 4])
                                                     for j in range(3)))
    if not by_part:
        return None
    # glass by its name (a window, a windscreen) when no finish map says what it is: `look.fill` "glass" is how the
    # light draws a part, not its material; a facade (a whole front, its openings drawn on it) is never glass by name
    glassy = {pi for pi in by_part if pi in glass or (pi not in mapped and parts[pi].get("shape") != "facade"
                                                       and export_mod.is_glass_name(parts[pi]["id"]))}
    corners = [c for tris in by_part.values() for t in tris for c in t]
    lo = [min(c[a] for c in corners) for a in range(3)]
    hi = [max(c[a] for c in corners) for a in range(3)]
    span = [max(hi[a] - lo[a], 1e-9) for a in range(3)]
    index, verts, opaque, clear = {}, [], [], []
    for pi in sorted(by_part, key=lambda p: p in glassy):
        tris = by_part[pi]
        normals = export_mod.smooth_normals([tuple(c[:3] for c in t) for t in tris])
        out = clear if pi in glassy else opaque
        own = phase_of.get(parts[pi]["id"], 1.0) if phase_of is not None else None
        for ti, t in enumerate(tris):
            ph = own(tuple(sum(c[a] for c in t) / 3 for a in range(3))) if callable(own) else own
            for j, c in enumerate(t):
                n = normals[3 * ti + j]
                key = (tuple(int(round((c[a] - lo[a]) / span[a] * 65535)) for a in range(3)),
                       tuple(max(-127, min(127, int(round(n[a] * 127)))) for a in range(3)),
                       style_of[pi], int(round(max(0.0, min(1.0, c[3] if ph is None else ph)) * 65535)))
                if key not in index:
                    index[key] = len(verts)
                    verts.append(key)
                out.append(index[key])
    pos = struct.pack("<%dH" % (3 * len(verts)), *(q for v in verts for q in v[0]))
    nrm = struct.pack("<%db" % (4 * len(verts)), *(q for v in verts for q in v[1] + (0,)))
    sty = struct.pack("<%dH" % len(verts), *(v[2] for v in verts))
    pha = struct.pack("<%dH" % len(verts), *(v[3] for v in verts))
    wide = len(verts) > 65535
    idx = struct.pack("<%d%s" % (len(opaque) + len(clear), "I" if wide else "H"), *(opaque + clear))
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    return {"lo": [round(x, 6) for x in lo], "hi": [round(x, 6) for x in hi], "vertices": len(verts),
            "opaque": len(opaque), "clear": len(clear), "wide": wide,
            "pos": b64(pos), "nrm": b64(nrm), "sty": b64(sty), "pha": b64(pha), "idx": b64(idx)}


def preview_tags(geometry):
    """A built page's link preview: its title and its own one-line summary (Open Graph and Twitter). No picture and
    no address: a page built here does not know where it will be published, and a platform ignores a relative
    picture (the gallery adds both for its pages)."""
    def e(v):
        return str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    title = geometry.get("title") or "Construct"
    summary = " ".join(str(((geometry.get("subject") or {}).get("summary")) or "").split())
    first = re.match(r"(.+?[.!?])(\s|$)", summary)
    if first and len(first.group(1)) >= 40:
        summary = first.group(1)
    if len(summary) > 200:
        summary = summary[:200].rsplit(" ", 1)[0].rstrip(",;:") + "\u2026"
    tags = [("property", "og:site_name", "Construct"), ("property", "og:type", "website"), ("property", "og:title", title),
            ("name", "twitter:card", "summary"), ("name", "twitter:title", title)]
    if summary:
        tags[3:3] = [("property", "og:description", summary)]
        tags += [("name", "twitter:description", summary), ("name", "description", summary)]
    return "".join('<meta %s="%s" content="%s">\n' % (k, n, e(v)) for k, n, v in tags)


def build_html(geometry, asset_root=None, film=False, solid=None, extra=None, assets=None):
    """The construct page. `film` also embeds film mode (viewer/film.js) after the viewer; without it the page
    is the stock viewer, unchanged. `solid` (solid_payload) gives the page its solid view (S)."""
    template = (VIEWER / "template.html").read_text(encoding="utf-8")
    viewer = (VIEWER / "hologram.js").read_text(encoding="utf-8")
    if assets is None:
        assets, notes = embed_assets(geometry, asset_root)
    else:   # a world: each placed construct's artwork, embedded from its own folder
        notes = []
    title = geometry["title"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    # one pass over the template: what is put in is never searched again (a title that says "__VIEWER__" stays text)
    import re
    fill = {"__TITLE__": title, "__GEOMETRY__": _script_json(geometry), "__ASSETS__": _script_json(assets),
            "__SOLID__": _script_json(solid), "__VIEWER__": viewer.replace("</script", "<\\/script")}
    html = re.sub("__(?:TITLE|GEOMETRY|ASSETS|SOLID|VIEWER)__", lambda m: fill[m.group(0)], template)
    html = html.replace("</title>\n", "</title>\n" + preview_tags(geometry), 1)
    if film:  # a script of its own, right after the viewer's, so it runs before the viewer starts
        code = (VIEWER / "film.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
        mark = "\n</script>\n<script>\n  // the improvement rounds"
        assert html.count(mark) == 1
        html = html.replace(mark, "\n</script>\n<script>\n" + code + "\n</script>\n<script>\n  // the improvement rounds")
    if extra:   # a page of its own made from the viewer (a kit's step-by-step build): its script, after the viewer's
        mark = "\n</script>\n<script>\n  // the improvement rounds"
        assert html.count(mark) == 1
        html = html.replace(mark, "\n</script>\n<script>\n" + extra.replace("</script", "<\\/script")
                            + "\n</script>\n<script>\n  // the improvement rounds")
    w = geometry.get("world") or {}
    if geometry.get("history") or w.get("history") or w.get("measure") or any(
            p.get("world_state") is not None for p in geometry.get("parts", [])):
        # Descendant selections need the same visibility pass even when the containing world has no history.
        code = (VIEWER / "history.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
        mark = "\n</script>\n<script>\n  // the improvement rounds"
        assert html.count(mark) == 1
        html = html.replace(mark, "\n</script>\n<script>\n" + code + "\n</script>\n<script>\n  // the improvement rounds")
    if geometry.get("reading") or geometry.get("presentation", {}).get("labels"):
        # how to read it, the run's replay and labels as their parts are drawn (viewer/reading.js): only for a scene
        # that asks; every other page is the stock viewer, unchanged
        code = (VIEWER / "reading.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
        mark = "\n</script>\n<script>\n  // the improvement rounds"
        assert html.count(mark) == 1
        html = html.replace(mark, "\n</script>\n<script>\n" + code + "\n</script>\n<script>\n  // the improvement rounds")
    return html, notes


# ---------------------------------------------------------------------------- browser

def find_browser():
    env = os.environ.get("HOLOGRAM_CHROME")
    if env and Path(env).exists():
        return env
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    for cache in (Path.home() / "Library/Caches/ms-playwright", Path.home() / ".cache/ms-playwright"):
        for exe in sorted(cache.glob("chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium"), reverse=True) + \
                   sorted(cache.glob("chromium-*/chrome-linux*/chrome"), reverse=True):
            return str(exe)
    return None


class _WebSocket:
    """Just enough RFC 6455 for one local DevTools connection (text frames, masking,
    fragmentation, ping/pong)."""

    def __init__(self, url, timeout=60):
        u = urllib.parse.urlparse(url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (u.path, u.hostname, u.port, key))
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise CaptureError("DevTools closed the connection during the handshake")
            head += chunk
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise CaptureError("DevTools refused the WebSocket: %r" % head[:120])
        self.buf = head.split(b"\r\n\r\n", 1)[1]

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self.buf)))
            if not chunk:
                raise CaptureError("DevTools connection closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, text):
        data = text.encode()
        head = bytearray([0x81])
        n = len(data)
        if n < 126:
            head.append(0x80 | n)
        elif n < 65536:
            head.append(0x80 | 126)
            head += struct.pack(">H", n)
        else:
            head.append(0x80 | 127)
            head += struct.pack(">Q", n)
        mask = os.urandom(4)
        head += mask
        self.sock.sendall(bytes(head) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        parts = []
        while True:
            b0, b1 = self._read(2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b1 & 0x80 else None
            payload = self._read(n)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if op == 0x9:  # ping
                self.sock.sendall(bytes([0x8A, 0x80 | len(payload)]) + b"\0\0\0\0" + payload)
                continue
            if op == 0x8:
                raise CaptureError("DevTools closed the connection")
            parts.append(payload)
            if b0 & 0x80:
                return b"".join(parts).decode()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


PROFILE_PREFIX = "hologram-chrome-"
STALE_PROFILE_S = 24 * 3600   # a profile older than this was left by a run that was killed: removed at the next start
_LIVE_PROFILES = set()


def _remove_profile(path, tries=20):
    """Remove a browser profile; Chrome's helpers may still be writing into it for a moment after it quits."""
    for _ in range(tries):
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.exists(path):
            return True
        time.sleep(0.15)
    return False


def sweep_profiles(now=None, older=STALE_PROFILE_S):
    """Remove the profiles killed runs left in the temp folder (not this process's live ones). The removed paths."""
    now = time.time() if now is None else now
    gone = []
    for d in Path(tempfile.gettempdir()).glob(PROFILE_PREFIX + "*"):
        try:
            if d.is_dir() and str(d) not in _LIVE_PROFILES and now - d.stat().st_mtime > older:
                shutil.rmtree(d, ignore_errors=True)
                gone.append(str(d))
        except OSError:
            pass
    return gone


@atexit.register
def _remove_live_profiles():   # a run that ends without close() (an exception up the stack, sys.exit)
    for path in list(_LIVE_PROFILES):
        _remove_profile(path, tries=3)


class Browser:
    """A throwaway headless Chromium with one page."""

    def __init__(self, width=1280, height=800, scale=1.0, browser=None, gpu=True):
        exe = browser or find_browser()
        if not exe:
            raise CaptureError("No Chromium-family browser found. Install Chrome/Chromium/Edge or set HOLOGRAM_CHROME. "
                               "The HTML preview itself works in any WebGL2 browser without this.")
        sweep_profiles()
        self.profile = tempfile.mkdtemp(prefix=PROFILE_PREFIX)
        _LIVE_PROFILES.add(self.profile)
        args = [exe, "--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + self.profile,
                "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
                "--disable-component-update", "--disable-sync", "--mute-audio", "--hide-scrollbars",
                "--allow-file-access-from-files", "--enable-webgl", "--ignore-gpu-blocklist",
                # never the system's keychain or password store: no prompt can appear over a headless capture
                "--use-mock-keychain", "--password-store=basic",
                "--window-size=%d,%d" % (width, height), "about:blank"]
        if not gpu:  # software WebGL: slower, but works without a GPU (CI, servers)
            args[-2:-2] = ["--enable-unsafe-swiftshader", "--use-angle=swiftshader"]
        from . import procenv
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=procenv.minimal())
        try:
            self._connect(width, height, scale, gpu)
        except BaseException:   # whatever stops it (a timeout, an interruption), the browser goes with it
            self.close()
            raise

    def _connect(self, width, height, scale, gpu):
        port_file = Path(self.profile) / "DevToolsActivePort"
        deadline = time.time() + 60   # a busy machine (a render beside it) can take half a minute to start one
        def port_text():   # the browser may still be writing it: on Windows, a read then is refused, not empty
            try:
                return port_file.read_text().strip()
            except OSError:
                return ""
        while not port_text():
            if self.proc.poll() is not None:
                code = self.proc.returncode
                raise CaptureError("the browser quit as it started (exit code %d)" % code)
            if time.time() > deadline:
                raise CaptureError("the browser did not start its DevTools endpoint in 60 s")
            time.sleep(0.05)
        port = int(port_text().split()[0])
        page = None
        while page is None:   # a busy machine (a render beside it) can take a while to answer: wait, within the deadline
            try:
                targets = json.loads(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % port, timeout=10).read())
                page = next((t for t in targets if t.get("type") == "page"), None)
            except (OSError, ValueError):
                pass
            if page is None:
                if time.time() > deadline + 60 or self.proc.poll() is not None:
                    raise CaptureError("the browser started but did not answer on its DevTools endpoint")
                time.sleep(0.5)
        # software WebGL draws a large construct's contact sheet in minutes, not seconds: wait for it
        self.patience = 60 if gpu else 900
        self.ws = _WebSocket(page["webSocketDebuggerUrl"], timeout=self.patience)
        self.next_id = 0
        self.call("Page.enable")
        self.call("Runtime.enable")
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=scale, mobile=False)
        self.size = (width, height)

    def call(self, method, _within=None, _what=None, **params):
        """One DevTools command and its answer. `_within` (seconds): wait that long for the answer instead of the
        browser's patience, and fail with a CaptureError naming `_what` (a sheet's file name) and the command. A page
        Chrome cannot draw (a GPU-off contact sheet 12,000 px tall, Golden Lane 2026-12) never answers its frame or
        its screenshot: without a bound, each call waited out the 900 s socket patience at 0% CPU."""
        self.next_id += 1
        mid = self.next_id
        old = None
        if _within:
            old = self.ws.sock.gettimeout()
            self.ws.sock.settimeout(_within)
        try:
            self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
            while True:
                msg = json.loads(self.ws.recv())
                if msg.get("id") == mid:
                    if "error" in msg:
                        raise CaptureError("%s: %s" % (method, msg["error"].get("message")))
                    return msg.get("result", {})
        except socket.timeout:
            if not _within:
                raise
            raise CaptureError("%s: the browser did not answer %s within %g s (a page it cannot draw, often one too "
                               "large)" % (_what or "the capture", method, _within)) from None
        finally:
            if _within:
                try:
                    self.ws.sock.settimeout(old)
                except OSError:
                    pass

    def evaluate(self, expression, timeout=None, _within=None, _what=None):
        timeout = timeout or _within or getattr(self, "patience", 60)
        res = self.call("Runtime.evaluate", _within=_within, _what=_what, expression=expression, awaitPromise=True,
                        returnByValue=True, timeout=int(timeout * 1000))
        if res.get("exceptionDetails"):
            detail = res["exceptionDetails"]
            text = detail.get("exception", {}).get("description") or detail.get("text")
            raise CaptureError("page script failed: %s" % text)
        return res.get("result", {}).get("value")

    def open(self, url, timeout=None, what=None):
        """Load a page and wait for it to say it is ready. `timeout` bounds each browser call (see call)."""
        self.call("Page.navigate", _within=timeout, _what=what, url=url)
        deadline = time.time() + 60
        while time.time() < deadline:
            state = self.evaluate("document.readyState + '|' + (document.body ? (document.body.getAttribute('data-error') || document.body.getAttribute('data-ready') || '') : '')",
                                  _within=timeout, _what=what)
            if state and state.startswith("complete"):
                flag = state.split("|", 1)[1]
                if flag == "1":
                    return
                if flag:
                    raise CaptureError("the viewer failed: " + flag)
            time.sleep(0.05)
        raise CaptureError("the viewer did not become ready")

    def shot(self, path, timeout=None, what=None):
        """Two frames, then the screenshot. `timeout` bounds each of the two calls (see call)."""
        self.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(1))))",
                      _within=timeout, _what=what)
        data = self.call("Page.captureScreenshot", _within=timeout, _what=what, format="png",
                         captureBeyondViewport=False)["data"]
        Path(path).write_bytes(base64.b64decode(data))

    def close(self):
        # asked to quit, Chrome removes the copy of itself it makes on macOS to check its signature
        # (…/X/com.google.Chrome.code_sign_clone); terminated, it leaves one behind, a full app each time
        try:
            self.call("Browser.close", _within=10)   # a hung page never holds the close for the 900 s patience
            self.proc.wait(timeout=10)
        except Exception:
            pass
        try:
            self.ws.close()
        except Exception:
            pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=10)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        kill_helpers(self.profile)
        _remove_profile(self.profile)
        _LIVE_PROFILES.discard(self.profile)


def kill_helpers(profile):
    """End every process still running on this browser's profile. A Chrome killed while its GPU hangs (a timed-out
    capture) leaves its helpers behind, the GPU process holding its memory, adopted by launchd; each names the profile
    on its command line. The pids killed (none where `ps` is missing)."""
    from . import procenv
    try:
        out = subprocess.run(["ps", "-ww", "-Ao", "pid=,command="], capture_output=True, text=True, timeout=10,
                             env=procenv.minimal()).stdout
    except Exception:   # closing never fails over this (no `ps`, a stubbed process module)
        return []
    flag, gone = "--user-data-dir=" + profile, []
    for line in out.splitlines():
        pid, _, command = line.strip().partition(" ")
        if not pid.isdigit() or int(pid) == os.getpid() or flag not in command.split():
            continue
        pid = int(pid)
        try:
            os.kill(pid, signal.SIGKILL)
            gone.append(pid)
        except OSError:
            pass
    return gone


def open_browser(html_probe, width, height, scale, browser=None):
    """A browser whose WebGL2 works: the GPU first, then software rendering."""
    last = None
    for gpu in (True, False):
        b = Browser(width, height, scale, browser, gpu=gpu)
        try:
            b.open(html_probe)
            return b
        except (CaptureError, OSError) as err:   # OSError: a socket timeout, as when no GPU ever draws the page
            last = err if isinstance(err, CaptureError) else CaptureError("the browser did not answer: %s" % err)
            b.close()
        except BaseException:   # anything else: the browser is not left behind
            b.close()
            raise
    raise last


def _url(html_path, **params):
    q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    return Path(html_path).resolve().as_uri() + ("?" + q if q else "")


# ---------------------------------------------------------------------------- review

SHEETS = ("assembly", "views", "life", "motion", "provenance")


def review(html_path, out_dir, width=1440, height=900, scale=1.0, sheets=SHEETS, browser=None, rounds=True):
    """Capture the review set: contact sheets (assembly, views, life, motion, provenance),
    a still of the reduced-motion state, a still of each of the scene's own views, the solid
    view (its hero, and front, side, back and top on one sheet) and a labelled hero once
    assembled and opened. Returns the written paths."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    b = open_browser(_url(html_path, ui=0, capture=1, t="0"), width, height, scale, browser)
    try:
        timeline = b.evaluate("JSON.stringify(HOLO.timeline())")
        tl = json.loads(timeline)
        end = max(tl["assembly"]["end"], tl.get("settled", 0.0))
        views = json.loads(b.evaluate("JSON.stringify((HOLOGRAM_GEOMETRY.presentation.views || []).map((v) => v.id))"))
        for kind in sheets:
            b.open(_url(html_path, sheet=kind, ui=0, capture=1))
            p = out / ("sheet-%s.png" % kind)
            b.shot(p)
            written.append(str(p))
        b.open(_url(html_path, motion="reduced", ui=0, capture=1, labels=1))
        p = out / "still-reduced-motion.png"
        b.shot(p)
        written.append(str(p))
        for vid in views:
            # each of the scene's own views, still, so its framing can be judged
            # the "open" view is what opening reveals: shown opened, whatever the still pose
            b.open(_url(html_path, view=vid, motion="reduced", ui=0, capture=1, open=1 if vid == "open" else None))
            p = out / ("view-%s.png" % vid)
            b.shot(p)
            written.append(str(p))
        if b.evaluate("window.HOLOGRAM_SOLID ? 1 : 0"):
            # the surfaces as a solid, as a print or a modelling program shows them: what the light forgives
            # (panels that do not meet, glass outside its frame, a crumpled corner) shows here
            b.open(_url(html_path, view="hero", motion="reduced", camera="still", ui=0, capture=1, solid=1))
            p = out / "solid.png"
            b.shot(p)
            written.append(str(p))
            # and from every side (front, side, back, top) on one sheet: an open gable, a roof under a second skin,
            # a front drawn see-through show from the side the hero never looks from
            b.open(_url(html_path, sheet="solid", ui=0, capture=1))
            p = out / "sheet-solid.png"
            b.shot(p)
            written.append(str(p))
        if rounds and b.evaluate("JSON.stringify(((HOLOGRAM_GEOMETRY.provenance || {}).authoring || {}).rounds || [])") != "[]":
            # the improvement rounds' timeline, over the still (`construct rounds` recorded them): the author's own
            # review only, never a critic's packet (it lists every round, its result and the last critic's requests)
            b.open(_url(html_path, motion="reduced", ui=0, capture=1, rounds=1))
            p = out / "rounds.png"
            b.shot(p)
            written.append(str(p))
        # the hero is the whole object in its fitted hero framing, assembled and opened: the
        # camera held still, so a tour or drift never decides what the hero shows
        b.open(_url(html_path, t="%.3f" % (end + 2.0), view="hero", camera="still", ui=0, capture=1, labels=1))
        p = out / "hero.png"
        b.shot(p)
        written.append(str(p))
        tl["hero_camera"] = json.loads(b.evaluate("JSON.stringify(HOLO.camera())"))
        tl["hero_fitted"] = json.loads(b.evaluate("JSON.stringify(HOLO.fitted('hero'))"))
        (out / "timeline.json").write_text(json.dumps(tl) + "\n", encoding="utf-8")
    finally:
        b.close()
    return written


CLOSEUP_COLOUR = "#ff2bd6"   # the flagged part, in the solid view's close-up: a colour no finish map uses


def closeups(html_path, out_dir, rows, width=1280, height=800, scale=1.0, browser=None):
    """A close-up of each flagged part in the solid view, the part itself coloured CLOSEUP_COLOUR and framed from the
    hero's side (finding 51: a critic sees what the audit measured). `rows`: [{"part", "code"}]. Written as
    closeup-<n>-<part>.png; returns [{"part", "code", "render"}] for those drawn."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    done = []
    if not rows:
        return done
    b = open_browser(_url(html_path, ui=0, capture=1, motion="reduced", solid=1), width, height, scale, browser)
    try:
        for i, row in enumerate(rows, 1):
            b.open(_url(html_path, ui=0, capture=1, motion="reduced", solid=1, camera="still"))
            ok = b.evaluate("""(() => {
              const H = window.HOLO, h = H.hologram, g = window.HOLOGRAM_GEOMETRY, id = %s;
              const p = g.parts.find((x) => x.id === id);
              if (!p || !p.instances.length) return false;
              const lo = [0, 1, 2].map((k) => Math.min(...p.instances.map((b) => b.min[k])));
              const hi = [0, 1, 2].map((k) => Math.max(...p.instances.map((b) => b.max[k])));
              const c = [0, 1, 2].map((k) => (lo[k] + hi[k]) / 2);
              const r = 0.5 * Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]);
              const f = H.fitted("hero"), fov = h.cameraFor("hero").fov;
              h.userCamera = { target: c, yaw: f.yaw, pitch: f.pitch, dist: Math.max(r * 3.2, 0.3), fov: fov };
              H.finish.preview([id], %s);   // an id is matched whole (part ids hold no * or ?)
              H.renderAt(H.timeline().settled + 1, { solid: true });
              return true; })()""" % (json.dumps(row["part"]), json.dumps(CLOSEUP_COLOUR)))
            if not ok:
                continue
            name = "closeup-%d-%s.png" % (i, re.sub(r"[^A-Za-z0-9_.-]+", "-", row["part"])[:48])
            b.shot(out / name)
            done.append({"part": row["part"], "code": row["code"], "render": name})
    finally:
        b.close()
    return done


AROUND_PITCHES = (6, 35)   # the all-around sheet: a ring at eye level and a raised ring, every 45 degrees of yaw


def _views(html_path, out_dir, rows, width, height, scale, browser):
    """Solid-view stills from free cameras, the page opened once a period: rows of {"name", "label", "target" (None:
    the hero's), "yaw", "pitch", "dist" (None: the hero's), "period", "parts" (coloured CLOSEUP_COLOUR)}. Written
    as <name>.png; returns [(label, path)]."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    done = []
    if not rows:
        return done
    b = open_browser(_url(html_path, ui=0, capture=1, motion="reduced", solid=1, period=rows[0].get("period")),
                     width, height, scale, browser)
    try:
        opened = None
        for row in sorted(rows, key=lambda r: str(r.get("period") or "")):
            if opened != (row.get("period"),):
                b.open(_url(html_path, ui=0, capture=1, motion="reduced", solid=1, camera="still", period=row.get("period")))
                opened = (row.get("period"),)
            ok = b.evaluate("""(() => {
              const H = window.HOLO, h = H.hologram, f = H.fitted("hero"), fov = h.cameraFor("hero").fov, ids = %s;
              const t = %s, d = %s;
              h.userCamera = { target: t || f.target, yaw: %f, pitch: %f, dist: d || f.dist, fov: fov };
              H.finish.preview(ids.length ? ids : null, %s);
              H.renderAt(H.timeline().settled + 1, { solid: true });
              return true; })()""" % (json.dumps(row.get("parts") or []), json.dumps(row.get("target")),
                                      json.dumps(row.get("dist")), row["yaw"], row["pitch"], json.dumps(CLOSEUP_COLOUR)))
            if not ok:
                continue
            p = out / ("%s.png" % re.sub(r"[^A-Za-z0-9_.-]+", "-", row["name"])[:60])
            b.shot(p)
            done.append((row.get("label") or row["name"], str(p)))
    finally:
        b.close()
    order = {r["name"]: n for n, r in enumerate(rows)}
    done.sort(key=lambda x: order.get(Path(x[1]).stem, 0))
    return done


def around(html_path, out_dir, width=480, height=300, scale=1.0, browser=None, period=None, pitches=AROUND_PITCHES):
    """The solid view from all around, at the hero's framing: 8 yaws (0 the front, 90 the right side) at each pitch,
    so a corner is seen as squarely as a front (a slit at a corner shows edge-on in the front, side and back views).
    Written as around-<pitch>-<yaw>.png; returns [(label, path)]."""
    rows = [{"name": "around-%02d-%03d" % (pitch, yaw), "label": "yaw %d, pitch %d" % (yaw, pitch), "yaw": yaw,
             "pitch": pitch, "period": period} for pitch in pitches for yaw in range(0, 360, 45)]
    return _views(html_path, out_dir, rows, width, height, scale, browser)


def leak_views(html_path, out_dir, rows, width=640, height=400, scale=1.0, browser=None):
    """A close-up in the solid view of each place shell closure looked at (shell.py): rows of {"name", "label",
    "target", "yaw", "pitch", "dist", "period", "parts"}, the parts beside the gap coloured CLOSEUP_COLOUR.
    Returns [(label, path)]."""
    return _views(html_path, out_dir, rows, width, height, scale, browser)


def stills(html_path, out_dir, views, width=1280, height=800, scale=1.0, browser=None):
    """A still (reduced motion, no labels) from each named view: front, side, back, top,
    three-quarter, hero or one of the scene's own views. Written as still-<view>.png."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    if not views:
        return written
    b = open_browser(_url(html_path, ui=0, capture=1, motion="reduced"), width, height, scale, browser)
    try:
        for v in views:
            b.open(_url(html_path, view=v, motion="reduced", camera="still", ui=0, capture=1, open=1 if v == "open" else None))
            p = out / ("still-%s.png" % v)
            b.shot(p)
            written.append(str(p))
    finally:
        b.close()
    return written


def frames(html_path, out_dir, seconds, fps=24, start=0.0, width=1280, height=720, scale=1.0, view=None, browser=None,
           extra=None):
    """Frames of the animation from `start`, `seconds` long. `extra` adds URL parameters, for film mode:
    {"assembly": seconds, "audio": "features.json"} (the features file beside the page), "camera": "steady",
    "reactivity": 0..2 (a page built with film mode)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    b = open_browser(_url(html_path, t="%.3f" % start, ui=0, capture=1, view=view, **(extra or {})), width, height, scale,
                     browser)
    paths = []
    try:
        if extra and extra.get("audio"):  # film mode: wait until the features are loaded, and refuse to go without them
            b.evaluate("window.HOLO_AUDIO_READY && window.HOLO_AUDIO_READY.then(() => true)")
            if not b.evaluate("!!(window.HOLO && HOLO.hologram && HOLO.hologram.audio)"):
                raise CaptureError("the audio features did not load (%s): see the page's console" % extra["audio"])
        n = int(round(seconds * fps))
        for i in range(n):
            t = start + i / fps
            b.evaluate("HOLO.renderAt(%.4f)" % t)
            p = out / ("frame-%05d.png" % i)
            b.shot(p)
            paths.append(str(p))
    finally:
        b.close()
    return paths


def encode_video(frame_dir, out_path, fps=24, sound=None, sound_start=0.0):
    """MP4 (H.264) or GIF from captured frames with ffmpeg, when it is installed. With `sound` (any audio file
    ffmpeg reads), an MP4 carries that audio from `sound_start` seconds, cut or padded to the video's length."""
    from . import film_audio
    try:
        ffmpeg = film_audio.find_ffmpeg()
    except FileNotFoundError:
        ffmpeg = None
    if not ffmpeg:
        raise CaptureError("ffmpeg is not installed: the frames are in %s" % frame_dir)
    pattern = str(Path(frame_dir) / "frame-%05d.png")
    out_path = str(out_path)
    if out_path.endswith(".gif"):
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", pattern, "-vf",
               "fps=%d,scale=720:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4" % min(fps, 15),
               out_path]
    else:
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-i", pattern]
        if sound:
            # the audio is padded with silence if it is shorter, then cut at the last frame: the video keeps every frame
            cmd += ["-ss", "%.3f" % sound_start, "-i", str(sound), "-map", "0:v", "-map", "1:a", "-af", "apad", "-c:a", "aac",
                    "-b:a", "192k", "-shortest"]
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", out_path]
    from . import procenv
    subprocess.run(cmd, check=True, env=procenv.minimal())
    return out_path
