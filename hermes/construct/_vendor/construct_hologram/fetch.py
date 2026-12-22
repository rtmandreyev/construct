"""Evidence acquired by a tool: `construct fetch <url> ... --into <project folder>`.

What a construct stands on is saved by this tool, never typed by the agent. An image goes to `dossier/photos/`,
kept only when its bytes are a real JPEG, PNG, GIF or WebP; a page (HTML, plain text, the text of a PDF where the
standard library can read it) goes to `dossier/pages/<name>.txt` as a text snapshot headed by its URL, the time it
was fetched and the sha256 of the raw response. The tool writes each entry itself, in `dossier/photos/credits.json`
or `dossier/pages/index.json`: the file, the page, when it was fetched, the hashes, the size (and an image's pixel
size). The agent adds only what it saw to an entry that exists (the faces, what it shows, the viewpoint, and the
author, date and licence the page states); `check` notices an entry the tool did not write (evidence.py).

A file the user attached is saved the same way from its path. Nothing is ever replaced, and licences do not filter
what is saved: they matter only for what is published (docs/HISTORICAL.md). Without network (a sandboxed host) the
tool says so and how the host fetches instead. The User-Agent is generic: nothing about the user is sent.
"""

import datetime
import errno
import hashlib
import html.parser
import http.client
import ipaddress
import json
import re
import os
import socket
import ssl
import struct
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

VERSION = 1
MAX_BYTES = 20 * 1024 * 1024        # an image or a page larger than this is refused
MAX_TEXT = 2 * 1024 * 1024          # a snapshot keeps at most this much text
USER_AGENT = "construct-fetch/1 (evidence snapshot; Python urllib)"
IMAGE_EXT = {"jpeg": ".jpg", "png": ".png", "gif": ".gif", "webp": ".webp"}


class FetchError(Exception):
    pass


class NoNetwork(FetchError):
    pass


class NotPublic(FetchError):
    """A web address that leads to this machine or a private network (or a redirect that does): never fetched."""


def no_network_message(urls, into, reason):
    return ("fetch: no network on this host (%s). This host cannot fetch: the host that has the network must run "
            "`construct fetch %s --into %s` (for a sandboxed model, the host's bridge runs it outside the sandbox, as "
            "the Gemini bridge does), and the work continues here with what it saved. Never save the file or write "
            "its credits entry by hand." % (reason, " ".join(urls) or "<url>", into))


# ---------------------------------------------------------------------------- what the bytes are

def image_kind(data):
    """'jpeg', 'png', 'gif' or 'webp' when the bytes are that image, else None."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def image_size(data):
    """(width, height) in pixels from an image's header, or None."""
    kind = image_kind(data)
    try:
        if kind == "png" and data[12:16] == b"IHDR":
            return struct.unpack(">II", data[16:24])
        if kind == "gif":
            return struct.unpack("<HH", data[6:10])
        if kind == "webp":
            chunk = data[12:16]
            if chunk == b"VP8X":
                return (1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little"))
            if chunk == b"VP8L":
                b = int.from_bytes(data[21:25], "little")
                return (1 + (b & 0x3FFF), 1 + ((b >> 14) & 0x3FFF))
            if chunk == b"VP8 ":
                w, h = struct.unpack("<HH", data[26:30])
                return (w & 0x3FFF, h & 0x3FFF)
        if kind == "jpeg":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
                    i += 1 if marker == 0xFF else 2
                    continue
                length = struct.unpack(">H", data[i + 2:i + 4])[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return (w, h)
                i += 2 + length
    except (struct.error, IndexError):
        return None
    return None


# ---------------------------------------------------------------------------- page text

BLOCK = {"p", "div", "br", "li", "ul", "ol", "tr", "table", "section", "article", "header", "footer", "h1", "h2", "h3",
         "h4", "h5", "h6", "blockquote", "pre", "dd", "dt", "dl", "figcaption", "figure", "caption", "main", "aside",
         "nav", "form", "hr", "tbody", "thead", "tfoot", "address", "details", "summary"}
SKIP = {"script", "style", "noscript", "template", "svg", "iframe", "object", "canvas"}


class _Text(html.parser.HTMLParser):
    """Readable text of an HTML page: blocks on their own lines, a table row's cells on one line with " | " between
    them, nothing from scripts, styles or the head (but its title)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.title, self.in_title, self.cells, self.pre = [], 0, "", False, 0, 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        if tag == "title":
            self.in_title = True
        if tag == "pre":
            self.pre += 1
        if tag in ("td", "th"):
            if self.cells:
                self.out.append(" | ")
            self.cells += 1
        elif tag in BLOCK:
            self.out.append("\n")
            if tag == "tr":
                self.cells = 0
        if tag == "img":
            alt = dict(attrs).get("alt")
            if alt and not self.skip:
                self.out.append(" %s " % alt)

    def handle_endtag(self, tag):
        if tag in SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self.in_title = False
        if tag == "pre" and self.pre:
            self.pre -= 1
        if tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.out.append(data if self.pre else re.sub(r"\s+", " ", data))


def tidy(text):
    """Whitespace collapsed inside lines, blank lines at most one in a row."""
    lines = [re.sub(r"[ \t\r\f\v ]+", " ", ln).strip() for ln in text.split("\n")]
    out, blank = [], False
    for ln in lines:
        if not ln:
            if out and not blank:
                out.append("")
            blank = True
            continue
        out.append(ln)
        blank = False
    return "\n".join(out).strip()


def html_text(raw, charset=None):
    """(title, text) of an HTML page."""
    if not charset:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", raw[:4096], re.I)
        charset = m.group(1).decode("ascii", "replace") if m else "utf-8"
    try:
        doc = raw.decode(charset, "replace")
    except LookupError:
        doc = raw.decode("utf-8", "replace")
    p = _Text()
    p.feed(doc)
    p.close()
    return tidy(p.title), tidy("".join(p.out))


def _pdf_string(s):
    """A PDF literal string's bytes: escapes undone."""
    out, i = bytearray(), 0
    while i < len(s):
        c = s[i]
        if c == 0x5C and i + 1 < len(s):   # backslash
            n = s[i + 1]
            simple = {0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12, 0x28: 0x28, 0x29: 0x29, 0x5C: 0x5C}
            if n in simple:
                out.append(simple[n])
                i += 2
            elif 0x30 <= n <= 0x37:
                m = re.match(rb"[0-7]{1,3}", s[i + 1:i + 4])
                out.append(int(m.group(0), 8) & 0xFF)
                i += 1 + len(m.group(0))
            elif n in (10, 13):
                i += 2
            else:
                out.append(n)
                i += 2
        else:
            out.append(c)
            i += 1
    return bytes(out)


def pdf_text(raw):
    """The text the standard library can read in a PDF: strings shown by the text operators of its plain or
    Flate-compressed content streams. A PDF whose fonts re-encode their text (or that is a scan) gives little or
    nothing: the snapshot says so."""
    chunks = []
    for m in re.finditer(rb"stream\r?\n", raw):
        start = m.end()
        end = raw.find(b"endstream", start)
        if end < 0:
            break
        body = raw[start:end]
        head = raw[max(0, m.start() - 400):m.start()]
        if b"/FlateDecode" in head:
            try:
                body = zlib.decompressobj().decompress(body)
            except zlib.error:
                continue
        elif b"/Filter" in head:
            continue   # another filter: an image or a font, never text the standard library reads
        if b"BT" not in body:
            continue
        for bt in re.finditer(rb"BT(.*?)ET", body, re.S):
            line = []
            for op in re.finditer(rb"\[((?:[^\]\\]|\\.)*)\]\s*TJ|\(((?:[^()\\]|\\.|\((?:[^()\\]|\\.)*\))*)\)\s*(?:Tj|'|\")|"
                                  rb"(T\*|Td|TD|Tm)", bt.group(1), re.S):
                if op.group(1) is not None:
                    parts = re.findall(rb"\(((?:[^()\\]|\\.)*)\)|(-?\d+(?:\.\d+)?)", op.group(1))
                    for s, num in parts:
                        if s:
                            line.append(_pdf_string(s).decode("latin-1"))
                        elif num and float(num) < -200:
                            line.append(" ")
                elif op.group(2) is not None:
                    line.append(_pdf_string(op.group(2)).decode("latin-1"))
                else:
                    line.append("\n")
            chunks.append("".join(line))
    text = tidy("\n".join(chunks))
    readable = sum(1 for ch in text if ch.isalnum() or ch == " ")
    return text if text and readable >= 0.6 * len(text) else ""


# ---------------------------------------------------------------------------- saving

def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def _slug(text, limit=80):
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-._")
    return (s[:limit].rstrip("-._") or "item")


def name_for(url, kind):
    """A file name from the URL: its last path segment for an image (with the image's own extension), the host and
    path for a page."""
    u = urllib.parse.urlparse(url)
    path = urllib.parse.unquote(u.path)
    if kind in IMAGE_EXT:
        stem = _slug(Path(path).stem or u.netloc)
        return stem + IMAGE_EXT[kind]
    base = _slug("%s %s" % (u.netloc, path.strip("/").replace("/", " ")) if u.netloc else Path(path).stem)
    return base + ".txt"


def _load_list(path):
    if not path.is_file():
        return []
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise FetchError("%s is not JSON: fix it before fetching more (nothing was saved)" % path)
    if not isinstance(doc, list):
        raise FetchError("%s is not a list of entries (nothing was saved)" % path)
    return doc


def _save_list(path, entries):
    path.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _free(folder, name, explicit, digest):
    """The name to save under: `name` when free; the same name when that file already holds these very bytes (None:
    nothing to write); else, for a derived name, the first `stem-2.ext`, `stem-3.ext` that is free. An explicit name
    is never replaced."""
    p = folder / name
    if not p.exists():
        return name, True
    if p.is_file() and sha256(p.read_bytes()) == digest:
        return name, False
    if explicit:
        raise FetchError("%s already exists and holds something else: a saved file is never replaced; give another "
                         "--name" % p)
    stem, ext = Path(name).stem, Path(name).suffix
    for k in range(2, 1000):
        cand = "%s-%d%s" % (stem, k, ext)
        q = folder / cand
        if not q.exists():
            return cand, True
        if q.is_file() and sha256(q.read_bytes()) == digest:
            return cand, False
    raise FetchError("no free name for %s in %s" % (name, folder))


def _entry(entries, name):
    for e in entries:
        if isinstance(e, dict) and str(e.get("file", "")).split("/")[-1] == name:
            return e
    e = {"file": name}
    entries.append(e)
    return e


def save_image(root, data, url, page, name=None, attached=False):
    kind = image_kind(data)
    folder = root / "dossier" / "photos"
    folder.mkdir(parents=True, exist_ok=True)
    digest = sha256(data)
    want = name or name_for(url, kind)
    if name and Path(name).suffix.lower() not in (IMAGE_EXT[kind], ".jpeg" if kind == "jpeg" else IMAGE_EXT[kind]):
        want = Path(name).stem + IMAGE_EXT[kind]
    credits_path = folder / "credits.json"
    entries = _load_list(credits_path)
    fname, write = _free(folder, _slug(want, 120), bool(name), digest)
    if write:
        (folder / fname).write_bytes(data)
    e = _entry(entries, fname)
    size = image_size(data)
    tool = {"file": fname, "page": page or url, "fetched_at": now(), "sha256": digest, "bytes": len(data),
            "fetched_by": "construct fetch %d" % VERSION}
    if url != tool["page"] and not attached:
        tool["url"] = url
    if attached:
        tool["attached"] = True
    if size:
        tool["width"], tool["height"] = size
    if not write and e.get("sha256") == digest:   # already saved and recorded: the entry stays as it is
        return {"saved": "dossier/photos/" + fname, "kind": "image", "new": False, "entry": e}
    keep = {k: v for k, v in e.items() if k not in TOOL_FIELDS}
    e.clear()
    e.update(tool)
    e.update({k: v for k, v in keep.items() if k != "file"})
    _save_list(credits_path, entries)
    return {"saved": "dossier/photos/" + fname, "kind": "image", "new": write, "entry": e}


# the fields fetch writes; an agent adds the others (faces, shows, viewpoint, author, date, licence, credit)
TOOL_FIELDS = ("file", "page", "url", "fetched_at", "sha256", "snapshot_sha256", "bytes", "width", "height",
               "content_type", "title", "fetched_by", "attached", "text")


def save_page(root, raw, url, content_type, name=None):
    ct = (content_type or "").lower()
    charset = None
    m = re.search(r"charset=([\w-]+)", ct)
    if m:
        charset = m.group(1)
    title = ""
    if raw[:5] == b"%PDF-" or "pdf" in ct:
        text, what = pdf_text(raw), "pdf"
        if not text:
            text = ("(no text: this PDF's text is not readable with the standard library (re-encoded fonts, or a "
                    "scan). Fetch an HTML or text version of the same document, or read it with the host's own "
                    "reader and grade what it says as inferred until a readable copy is saved.)")
    elif "html" in ct or "xml" in ct and re.search(rb"<html|<body|<p[\s>]", raw[:4096], re.I) or \
            re.search(rb"<!doctype html|<html", raw[:2048], re.I):
        title, text = html_text(raw, charset)
        what = "html"
    else:
        try:
            text = raw.decode(charset or "utf-8")
        except (UnicodeDecodeError, LookupError):
            raise FetchError("%s: not an image, a page or a PDF (%s): nothing saved" % (url, ct or "unknown type"))
        text, what = tidy(text), "text"
    text = text[:MAX_TEXT]
    raw_hash, when = sha256(raw), now()
    folder = root / "dossier" / "pages"
    folder.mkdir(parents=True, exist_ok=True)
    head = "url: %s\nfetched_at: %s\nsha256: %s\ncontent_type: %s%s" % (
        url, when, raw_hash, ct or what, ("\ntitle: %s" % title) if title else "")
    body = (head + "\n\n" + text + "\n").encode("utf-8")
    want = name or name_for(url, "page")
    if not want.endswith(".txt"):
        want = Path(want).stem + ".txt"
    index_path = folder / "index.json"
    entries = _load_list(index_path)
    same = next((e for e in entries if isinstance(e, dict) and e.get("page") == url and e.get("sha256") == raw_hash
                 and (folder / str(e.get("file"))).is_file()), None)
    if same:   # the same response saved before: the snapshot stays as it is
        return {"saved": "dossier/pages/" + same["file"], "kind": what, "new": False, "entry": same, "chars": len(text)}
    fname, write = _free(folder, _slug(want, 120), bool(name), sha256(body))
    if write:
        (folder / fname).write_bytes(body)
    e = _entry(entries, fname)
    keep = {k: v for k, v in e.items() if k not in TOOL_FIELDS}
    e.clear()
    e.update({"file": fname, "page": url, "fetched_at": when, "sha256": raw_hash,
              "snapshot_sha256": sha256((folder / fname).read_bytes()), "bytes": len(raw), "content_type": ct or what,
              "fetched_by": "construct fetch %d" % VERSION})
    if title:
        e["title"] = title[:300]
    e.update(keep)
    _save_list(index_path, entries)
    return {"saved": "dossier/pages/" + fname, "kind": what, "new": write, "entry": e, "chars": len(text)}


# ---------------------------------------------------------------------------- the network

# where the operating system keeps its certificates, for a Python that ships none of its own (python.org's on macOS
# before its "Install Certificates" step): verification is never turned off
SYSTEM_CAFILES = ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt")


def tls_context():
    ctx = ssl.create_default_context()
    paths = ssl.get_default_verify_paths()
    if not (paths.cafile or paths.capath and os.path.isdir(paths.capath) and os.listdir(paths.capath)):
        for f in SYSTEM_CAFILES:
            if os.path.isfile(f):
                ctx.load_verify_locations(cafile=f)
                break
    return ctx


def _offline(exc):
    """The network is not there at all (a sandbox, no route, no name service), as opposed to one site refusing."""
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, ssl.SSLError):   # a site's certificate, not the network
        return False
    if isinstance(reason, socket.gaierror):
        return True
    if isinstance(reason, PermissionError):
        return True
    if isinstance(reason, OSError) and reason.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EPERM,
                                                       errno.EACCES, errno.ENETDOWN):
        return True
    return False


# Only public destinations are fetched: a web address (or any redirect it takes) that leads to this machine, a private
# or link-local network, a multicast or reserved address is refused. Every address a name resolves to is checked, and
# the connection is made to an address that was checked (so a name cannot resolve one way for the check and another
# for the connection). Through a proxy the user configured (HTTPS_PROXY and the like) the proxy makes the connection:
# a literal address or a name that resolves here is checked the same way first.

def public_address(ip):
    """True when an IP address (a string or an ipaddress object) is a public internet address."""
    try:
        a = ipaddress.ip_address(ip.split("%", 1)[0] if isinstance(ip, str) else ip)
    except ValueError:
        return False
    if isinstance(a, ipaddress.IPv6Address):
        inner = a.ipv4_mapped or a.sixtofour or (a.teredo[1] if a.teredo else None)
        if inner is not None and not public_address(inner):
            return False
        if a in ipaddress.ip_network("64:ff9b::/96") and not public_address(ipaddress.IPv4Address(int(a) & 0xFFFFFFFF)):
            return False
    return a.is_global and not (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved
                                or a.is_unspecified)


def _resolve(host, port):
    """Every (family, address) a host name gives, refused unless all are public."""
    if not host:
        raise NotPublic("no host in the address")
    infos = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    found = [(fam, sa) for fam, _, _, _, sa in infos]
    bad = sorted({sa[0] for _, sa in found if not public_address(sa[0])})
    if not found or bad:
        raise NotPublic("%s leads to %s, not a public address: only public web addresses are fetched"
                        % (host, ", ".join(bad) or "nothing"))
    return infos


def check_public(url):
    """Refuse (NotPublic) an http(s) address whose host is not public; a name that does not resolve here is left to
    the connection (or the user's proxy) to refuse."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() not in ("http", "https"):
        raise NotPublic("%s: only http and https addresses are fetched" % url)
    host = parts.hostname
    if not host:
        raise NotPublic("%s: no host in the address" % url)
    try:
        ipaddress.ip_address(host.split("%", 1)[0])
        literal = True
    except ValueError:
        literal = False
    if literal:
        if not public_address(host):
            raise NotPublic("%s leads to %s, not a public address: only public web addresses are fetched" % (url, host))
        return
    if host.rstrip(".").lower() == "localhost" or host.rstrip(".").lower().endswith(".localhost"):
        raise NotPublic("%s leads to this machine: only public web addresses are fetched" % url)
    try:
        _resolve(host, parts.port or (443 if parts.scheme.lower() == "https" else 80))
    except socket.gaierror:
        pass


def _public_connection(address, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None, *rest, **kw):
    """socket.create_connection, made only to an address that was checked to be public."""
    host, port = address
    err = None
    for fam, kind, proto, _, sa in _resolve(host, port):
        sock = None
        try:
            sock = socket.socket(fam, kind, proto)
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sa)
            return sock
        except OSError as exc:
            err = exc
            if sock is not None:
                sock.close()
    raise err or OSError("no address to connect to for %s" % host)


def _pinned(cls, proxied):
    class Connection(cls):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            if not proxied:   # through the user's proxy, the proxy connects (its own address is the user's choice)
                self._create_connection = _public_connection
    return Connection


class _PublicHTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        proxied = req.has_proxy() or bool(getattr(req, "_tunnel_host", None))
        if proxied:
            check_public(req.full_url)
        return self.do_open(_pinned(http.client.HTTPConnection, proxied), req)


class _PublicHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        proxied = req.has_proxy() or bool(getattr(req, "_tunnel_host", None))
        if proxied:
            check_public(req.full_url)
        return self.do_open(_pinned(http.client.HTTPSConnection, proxied), req, context=self._context)


class _PublicRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public(urllib.parse.urljoin(req.full_url, newurl))   # every hop, before it is followed
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def public_opener():
    """The opener `download` uses: the user's proxy settings, verified TLS, and public destinations only."""
    built = urllib.request.build_opener(_PublicHTTP(), _PublicHTTPS(context=tls_context()), _PublicRedirects())
    return lambda r, timeout: built.open(r, timeout=timeout)


def download(url, timeout=30, opener=None):
    """(bytes, content type) of a URL, at most MAX_BYTES. Raises NoNetwork without a network, NotPublic for an
    address (or a redirect) that is not public, FetchError otherwise. `opener` stands in for the web in tests."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        if opener is None:
            check_public(url)
        call = opener or public_opener()
        with call(req, timeout=timeout) as resp:
            data = resp.read(MAX_BYTES + 1)
            ctype = resp.headers.get("Content-Type", "") if getattr(resp, "headers", None) else ""
    except urllib.error.HTTPError as exc:
        raise FetchError("%s: the site answered %d %s: nothing saved" % (url, exc.code, exc.reason))
    except (urllib.error.URLError, OSError) as exc:
        if _offline(exc):
            raise NoNetwork(str(getattr(exc, "reason", exc)))
        raise FetchError("%s: %s: nothing saved" % (url, getattr(exc, "reason", exc)))
    if len(data) > MAX_BYTES:
        raise FetchError("%s: larger than %d MB: nothing saved" % (url, MAX_BYTES // (1024 * 1024)))
    return data, ctype


def _local(arg):
    """The path of a local file given as a path or a file:// URL, else None."""
    if arg[:7].lower() == "file://":
        return Path(urllib.request.url2pathname(urllib.parse.urlparse(arg).path))
    if "://" not in arg:
        return Path(arg)
    return None


def fetch(urls, into, name=None, page=None, timeout=30, opener=None):
    """Fetch each URL (or attached file) into the project `into`; a list of results, one per argument, each
    {"url", "saved", "kind", "new", ...} or {"url", "error"}. Raises NoNetwork when the host has no network."""
    root = Path(into)
    if not root.is_dir():
        raise FetchError("--into %s: no such project folder" % into)
    if name and len(urls) != 1:
        raise FetchError("--name names one file: give one URL with it")
    out = []
    for url in urls:
        try:
            local = _local(url)
            if local is not None:
                if not local.is_file():
                    raise FetchError("%s: no such file (a web address starts with https://)" % url)
                if local.stat().st_size > MAX_BYTES:
                    raise FetchError("%s: larger than %d MB: nothing saved" % (url, MAX_BYTES // (1024 * 1024)))
                data, ctype, where = local.read_bytes(), "", "user photo: %s" % local.name
            else:
                if urllib.parse.urlparse(url).scheme not in ("http", "https"):
                    raise FetchError("%s: only http and https addresses (or a file's path) are fetched" % url)
                data, ctype = download(url, timeout, opener)
                where = url
            kind = image_kind(data)
            if kind:
                r = save_image(root, data, where, page, name or (local.name if local is not None else None),
                               attached=local is not None)
            elif ctype.lower().startswith("image/") or (local is not None and local.suffix.lower() in
                                                          (".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".tif", ".tiff", ".heic")):
                raise FetchError("%s: not a JPEG, PNG, GIF or WebP image (%s): nothing saved%s" % (
                    url, ctype or local.suffix, "; for an SVG drawing fetch a PNG rendering of it" if "svg" in (ctype + str(local or "")).lower() else ""))
            else:
                r = save_page(root, data, where, ctype, name)
            out.append(dict(r, url=url))
        except NoNetwork:
            raise
        except FetchError as exc:
            out.append({"url": url, "error": str(exc)})
    return out


REFUSED = "fetch-refused.json"   # in dossier/: the tool's own record that this host could not fetch (1.4.6)


def refused(into, urls, reason):
    """Record, in the project's dossier, that this host refused a fetch: the only proof `"research": "unavailable"`
    is honest (`check` asks for it). Written by the tool, never by the agent."""
    try:
        folder = Path(into) / "dossier"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / REFUSED
        entries = _load_list(path)
        entries.append({"at": now(), "urls": list(urls)[:12], "reason": str(reason)[:300]})
        _save_list(path, entries)
    except OSError:
        pass


def main(args, out):
    try:
        results = fetch(args.urls, args.into, name=args.name, page=args.page)
    except NoNetwork as exc:
        refused(args.into, args.urls, exc)
        out.write(no_network_message(args.urls, args.into, exc) + "\n")
        return 2
    except FetchError as exc:
        out.write("fetch: %s\n" % exc)
        return 1
    if getattr(args, "json", False):
        out.write(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    else:
        for r in results:
            if "error" in r:
                out.write("not saved: %s\n" % r["error"])
                continue
            e = r["entry"]
            what = ("an image, %dx%d px" % (e["width"], e["height"]) if "width" in e else "an image") if r["kind"] == "image" \
                else "%s as text, %d characters" % ({"html": "an HTML page", "pdf": "a PDF", "text": "a text page"}[r["kind"]], r.get("chars", 0))
            out.write("%s %s: %s (%d bytes, sha256 %s)\n" % ("saved" if r["new"] else "already saved", r["saved"], what,
                                                              e.get("bytes", 0), e["sha256"][:12]))
        if any("error" not in r and r["kind"] == "image" for r in results):
            out.write("next: add what you see to each entry in dossier/photos/credits.json (\"faces\", \"shows\", "
                      "\"viewpoint\", and the author, date and licence the page states); never write an entry yourself\n")
    return 0 if all("error" not in r for r in results) else 1
