"""Evidence acquired by tools (fetch.py) and what `check` holds claims to (evidence.py): no network is used; the
web is a stand-in opener."""

import contextlib
import io
import json
import math
import os
import http.server
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock
from pathlib import Path

from . import audit as audit_mod, diagnose, fetch, png, render, scene as scene_mod, studio
from .__main__ import build_parser

PNG = png.encode(20, 10, lambda x, y: (255, 255, 255) if x < 5 else (10, 20, 30))
PAGE = (b"<!doctype html><html><head><title>Guitar body</title><style>p{}</style><script>var x=1</script></head>"
        b"<body><h1>Specifications</h1><p>The body is   40.6 cm\n wide at the lower bout.</p>"
        b"<table><tr><th>Scale length</th><td>25.5 in</td></tr><tr><td>Weight</td><td>3.6 kg</td></tr></table>"
        b"</body></html>")


class _Resp:
    def __init__(self, data, ctype):
        self.data, self.headers = data, {"Content-Type": ctype}

    def read(self, n=-1):
        return self.data if n < 0 else self.data[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def web(pages):
    """A stand-in for urlopen: {url: (bytes, content type)}; any other URL is a 404."""
    seen = []

    def opener(req, timeout=None):
        seen.append(req)
        if req.full_url not in pages:
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
        return _Resp(*pages[req.full_url])
    opener.seen = seen
    return opener


def offline(req, timeout=None):
    raise urllib.error.URLError(socket.gaierror(8, "nodename nor servname provided, or not known"))


class Fetch(unittest.TestCase):
    def test_an_image_is_saved_with_the_entry_the_tool_writes(self):
        with tempfile.TemporaryDirectory() as t:
            o = web({"https://example.org/img/Front_view.png": (PNG, "image/png"),
                     "https://example.org/fake.jpg": (b"<html>not found</html>", "image/jpeg")})
            r = fetch.fetch(["https://example.org/img/Front_view.png", "https://example.org/fake.jpg",
                             "https://example.org/missing.png"], t, page="https://example.org/File:Front", opener=o)
            self.assertEqual(r[0]["saved"], "dossier/photos/Front_view.png")
            self.assertIn("not a JPEG, PNG, GIF or WebP", r[1]["error"])   # the bytes decide, never the header
            self.assertIn("404", r[2]["error"])
            self.assertEqual(sorted(p.name for p in (Path(t) / "dossier" / "photos").iterdir()),
                             ["Front_view.png", "credits.json"])
            e = json.loads((Path(t) / "dossier" / "photos" / "credits.json").read_text())[0]
            self.assertEqual((e["file"], e["page"], e["url"], e["width"], e["height"], e["bytes"]),
                             ("Front_view.png", "https://example.org/File:Front", "https://example.org/img/Front_view.png",
                              20, 10, len(PNG)))
            self.assertEqual(e["sha256"], fetch.sha256(PNG))
            self.assertTrue(e["fetched_at"].endswith("Z"))
            # the User-Agent is generic: it names the tool, nothing about who runs it
            self.assertEqual(o.seen[0].get_header("User-agent"), fetch.USER_AGENT)
            # what the agent saw is added to the entry; fetching again keeps it and replaces nothing
            cj = Path(t) / "dossier" / "photos" / "credits.json"
            cj.write_text(json.dumps([dict(e, faces=["front"], viewpoint="front")]))
            again = fetch.fetch(["https://example.org/img/Front_view.png"], t, opener=o)
            self.assertFalse(again[0]["new"])
            self.assertEqual(json.loads(cj.read_text())[0]["faces"], ["front"])
            # a different picture under the same name goes beside it, never over it
            other = png.encode(8, 8, lambda x, y: (0, 0, 0))
            o2 = web({"https://example.org/b/Front_view.png": (other, "image/png")})
            self.assertEqual(fetch.fetch(["https://example.org/b/Front_view.png"], t, opener=o2)[0]["saved"],
                             "dossier/photos/Front_view-2.png")
            with self.assertRaises(fetch.FetchError):   # an explicit name is never replaced
                fetch.save_image(Path(t), other, "https://example.org/c.png", None, name="Front_view.png")

    def test_a_page_is_a_text_snapshot_headed_by_its_url_time_and_hash(self):
        with tempfile.TemporaryDirectory() as t:
            o = web({"https://maker.example/specs/guitar": (PAGE, "text/html; charset=utf-8")})
            r = fetch.fetch(["https://maker.example/specs/guitar"], t, opener=o)[0]
            self.assertEqual(r["saved"], "dossier/pages/maker.example-specs-guitar.txt")
            text = (Path(t) / r["saved"]).read_text()
            head, body = text.split("\n\n", 1)
            self.assertIn("url: https://maker.example/specs/guitar", head)
            self.assertIn("sha256: " + fetch.sha256(PAGE), head)
            self.assertIn("title: Guitar body", head)
            self.assertIn("The body is 40.6 cm wide at the lower bout.", body)
            self.assertIn("Scale length | 25.5 in", body)   # a table row stays one line
            self.assertNotIn("var x", body)
            self.assertNotIn("<", body)                     # text only, no raw HTML kept
            e = json.loads((Path(t) / "dossier" / "pages" / "index.json").read_text())[0]
            self.assertEqual(e["page"], "https://maker.example/specs/guitar")
            self.assertEqual(e["snapshot_sha256"], fetch.sha256((Path(t) / r["saved"]).read_bytes()))
            self.assertFalse(fetch.fetch(["https://maker.example/specs/guitar"], t, opener=o)[0]["new"])

    def test_a_pdf_gives_its_text_where_the_standard_library_can_read_it(self):
        import zlib
        content = zlib.compress(b"BT /F1 12 Tf 72 700 Td (Scale length: 648 mm) Tj T* [(Body ) -250 (width)] TJ ET")
        pdf = b"%PDF-1.4\n1 0 obj << /Length " + str(len(content)).encode() + b" /Filter /FlateDecode >>\nstream\n" + \
            content + b"\nendstream\nendobj\n%%EOF"
        self.assertIn("Scale length: 648 mm", fetch.pdf_text(pdf))
        self.assertIn("Body width", fetch.pdf_text(pdf))
        self.assertEqual(fetch.pdf_text(b"%PDF-1.4\n%%EOF"), "")
        with tempfile.TemporaryDirectory() as t:
            r = fetch.fetch(["https://x.example/manual.pdf"], t, opener=web({"https://x.example/manual.pdf": (pdf, "application/pdf")}))[0]
            self.assertIn("648 mm", (Path(t) / r["saved"]).read_text())

    def test_a_file_the_user_attached_is_saved_from_its_path(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "mine.png"
            src.write_bytes(PNG)
            proj = Path(t) / "proj"
            proj.mkdir()
            r = fetch.fetch([str(src)], proj)[0]
            e = r["entry"]
            self.assertTrue(e["attached"])
            self.assertEqual(e["page"], "user photo: mine.png")   # its name only: never the user's folders
            self.assertNotIn(t, json.dumps(e))

    def test_without_network_it_says_the_host_must_fetch_and_how(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(fetch.NoNetwork):
                fetch.fetch(["https://example.org/a.jpg"], t, opener=offline)
            msg = fetch.no_network_message(["https://example.org/a.jpg"], t, "no route")
            self.assertIn("construct fetch https://example.org/a.jpg --into", msg)
            self.assertIn("bridge", msg)
            self.assertIn("Never save the file or write its credits entry by hand", msg)
            self.assertEqual(list(Path(t).iterdir()), [])
            args = build_parser().parse_args(["fetch", "https://example.org/a.jpg", "--into", t])
            self.assertIn("fetch", studio.COMMANDS)
            self.assertEqual(args.urls, ["https://example.org/a.jpg"])


def lamp():
    return {"format": "construct-scene", "version": 2, "id": "lamp", "title": "Lamp", "units": "m", "seed": 1,
            "subject": {"category": "object", "accuracy": "approximate", "synthetic": False},
            "sources": [{"id": "maker", "kind": "document", "title": "Maker's page", "rights": "reference_only",
                         "ref": "https://maker.example/specs/lamp"}],
            "facts": [{"key": "height", "value": 0.5, "unit": "m", "certainty": "inferred"}],
            "parts": [{"id": "base", "role": "mass", "shape": {"type": "box", "size": [0.2, 0.05, 0.2], "anchor": "base"},
                       "certainty": "inferred", "stage": 0},
                      {"id": "stem", "role": "identity", "shape": {"type": "box", "size": [0.02, 0.45, 0.02], "anchor": "base"},
                       "at": [0, 0.05, 0], "certainty": "inferred", "stage": 1}],
            # the maker's page is its research, as every construct records (1.4.6)
            "authoring": {"tier": "standard", "research": "done", "sources": ["maker"]}}


def codes(scene, base, code):
    rep = audit_mod.audit(scene, scene_mod.compile_scene(scene), base=base)
    return [w["message"].split(":")[0] for w in rep["warnings"] if w["code"] == code]


class _Local:
    """A web server on this machine (127.0.0.1) that counts its requests; `redirect` answers every one with a 302."""

    def __init__(self, redirect=None):
        self.hits = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                outer.hits.append(self.path)
                if redirect:
                    self.send_response(302)
                    self.send_header("Location", redirect)
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.end_headers()
                    self.wfile.write(PNG)

            def log_message(self, *a):
                pass
        self.server = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class PublicOnly(unittest.TestCase):
    """Remote retrieval reaches public destinations only: this machine, private and link-local networks, multicast
    and reserved addresses are refused, for every address a name resolves to and for every redirect hop."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name)
        p = mock.patch.object(urllib.request, "getproxies", return_value={})   # the tests' own servers, never a proxy
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_which_addresses_are_public(self):
        for ip in ("8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"):
            self.assertTrue(fetch.public_address(ip), ip)
        for ip in ("127.0.0.1", "127.1.2.3", "10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1",
                   "0.0.0.0", "224.0.0.1", "239.255.255.250", "240.0.0.1", "255.255.255.255", "192.0.2.1", "::1", "::",
                   "fe80::1", "fc00::1", "fd12::1", "ff02::1", "ff0e::1", "::ffff:127.0.0.1", "::ffff:10.0.0.1",
                   "64:ff9b::a9fe:a9fe", "2002:7f00:1::1", "not an address"):
            self.assertFalse(fetch.public_address(ip), ip)

    def test_this_machine_and_private_networks_are_never_fetched(self):
        local = _Local()
        self.addCleanup(local.close)
        urls = ["http://127.0.0.1:%d/a.png" % local.port, "http://localhost:%d/a.png" % local.port,
                "http://[::1]:%d/a.png" % local.port,
                "http://169.254.169.254/latest/meta-data/", "http://10.0.0.1/a.png", "http://192.168.0.1/a.png",
                "http://224.0.0.1/a.png", "http://app.localhost:%d/a.png" % local.port]
        results = fetch.fetch(urls, self.proj)
        for r in results:
            self.assertIn("error", r, r["url"])
            self.assertTrue("not a public address" in r["error"] or "this machine" in r["error"], r)
        self.assertEqual(local.hits, [])
        self.assertFalse((self.proj / "dossier").exists())
        # 127.0.0.1 written in hex: a name to some resolvers (refused as this machine), no name at all to others
        # (Windows: nothing to connect to); either way nothing is reached
        with self.assertRaises((fetch.NotPublic, OSError)):
            fetch._public_connection(("0x7f000001", local.port), 5)
        self.assertEqual(local.hits, [])

    def test_every_address_a_name_resolves_to_is_checked(self):
        local = _Local()
        self.addCleanup(local.close)
        real = socket.getaddrinfo

        def resolve(host, port, *a, **k):
            if host == "mixed.example":   # one public address and one of this machine's: refused
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", port)),
                        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]
            if host == "inside.example":
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]
            return real(host, port, *a, **k)
        with mock.patch.object(socket, "getaddrinfo", resolve):
            for host in ("mixed.example", "inside.example"):
                r = fetch.fetch(["http://%s:%d/a.png" % (host, local.port)], self.proj)[0]
                self.assertIn("not a public address", r.get("error", ""), r)
                self.assertIn("127.0.0.1", r["error"])
                # the connection itself is made only to a checked address, even if the first check were passed by
                with self.assertRaises(fetch.NotPublic):
                    fetch._public_connection((host, local.port), 5)
        self.assertEqual(local.hits, [])

    def test_a_redirect_to_a_private_address_is_refused_before_it_is_followed(self):
        inner = _Local()   # what the redirect points at: it must never be asked
        self.addCleanup(inner.close)
        for target in ("http://127.0.0.1:%d/secret" % inner.port, "http://localhost:%d/secret" % inner.port,
                       "http://169.254.169.254/latest/meta-data/", "http://[fe80::1]/", "file:///etc/passwd",
                       "ftp://10.0.0.1/x"):
            outer = _Local(redirect=target)
            self.addCleanup(outer.close)
            # the first hop's server stands for a public site: its one address is let through
            allowed = fetch.public_address
            with mock.patch.object(fetch, "public_address", lambda ip: ip == "127.0.0.1" and
                                   not getattr(threading.current_thread(), "redirected", False) or allowed(ip)):
                real_redirect = fetch._PublicRedirects.redirect_request

                def hop(self_, *a, **k):
                    threading.current_thread().redirected = True
                    try:
                        return real_redirect(self_, *a, **k)
                    finally:
                        threading.current_thread().redirected = False
                with mock.patch.object(fetch._PublicRedirects, "redirect_request", hop):
                    r = fetch.fetch(["http://127.0.0.1:%d/start.png" % outer.port], self.proj)[0]
            self.assertTrue("not a public address" in r.get("error", "") or "this machine" in r.get("error", "")
                            or "only http and https" in r.get("error", "") or "not allowed" in r.get("error", ""), r)
            self.assertEqual(outer.hits, ["/start.png"], target)
        self.assertEqual(inner.hits, [])
        self.assertFalse((self.proj / "dossier").exists())

    def test_a_stand_in_web_and_attached_files_are_unchanged(self):
        o = web({"https://example.org/a.png": (PNG, "image/png")})
        self.assertNotIn("error", fetch.fetch(["https://example.org/a.png"], self.proj, opener=o)[0])


class Credits(unittest.TestCase):
    def test_check_notices_an_entry_the_tool_did_not_write_or_a_file_changed_since(self):
        s = lamp()
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            self.assertEqual(codes(s, base, "credit-unfetched"), [])   # no dossier: nothing to say
            o = web({"https://example.org/lamp.png": (PNG, "image/png"),
                     "https://maker.example/specs/lamp": (PAGE, "text/html")})
            fetch.fetch(["https://example.org/lamp.png", "https://maker.example/specs/lamp"], t, opener=o)
            self.assertEqual(codes(s, base, "credit-unfetched") + codes(s, base, "credit-altered"), [])
            cj = base / "dossier" / "photos" / "credits.json"
            entries = json.loads(cj.read_text())
            (base / "dossier" / "photos" / "typed.jpg").write_bytes(b"\xff\xd8\xff\xe0" + bytes(64))
            entries.append({"file": "typed.jpg", "page": "https://example.org/typed", "faces": ["front"]})
            cj.write_text(json.dumps(entries))
            self.assertEqual(codes(s, base, "credit-unfetched"), ["typed.jpg"])
            # a picture edited after it was fetched no longer matches its hash; so does an edited snapshot
            (base / "dossier" / "photos" / "lamp.png").write_bytes(PNG + b"\0")
            snap = base / "dossier" / "pages" / "maker.example-specs-lamp.txt"
            snap.write_text(snap.read_text() + "\nThe lamp is 50 cm tall.\n")
            self.assertEqual(codes(s, base, "credit-altered"), ["lamp.png", "maker.example-specs-lamp.txt"])
            self.assertEqual(codes(s, None, "credit-altered"), [])   # the scene alone cannot say
            # the hint says to fetch; a reason in defects.md never answers it
            (base / "scene.json").write_text(json.dumps(s))
            rep = diagnose.diagnose_text(json.dumps(s), base=base)
            hit = [d for d in rep["diagnostics"] if d["code"] == "credit-unfetched"]
            self.assertIn("construct fetch", hit[0]["hint"])
            summary = studio.check_summary(rep, reasons={"typed.jpg": "typed it", "typed.jpg (credit-unfetched)": "yes"})
            self.assertNotIn("credit-unfetched", summary["answered"])
            self.assertIn("credit-unfetched", audit_mod.NO_REASON_CODES)

    def test_the_command_writes_what_it_saved(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "p.png"
            src.write_bytes(PNG)
            proj = Path(t) / "proj"
            proj.mkdir()
            out = io.StringIO()
            args = build_parser().parse_args(["fetch", str(src), "--into", str(proj)])
            self.assertEqual(fetch.main(args, out), 0)
            self.assertIn("saved dossier/photos/p.png: an image, 20x10 px", out.getvalue())
            self.assertIn("never write an entry yourself", out.getvalue())


def guitar():
    s = lamp()
    s["sources"] = [{"id": "maker", "kind": "document", "title": "Maker's page", "rights": "reference_only",
                     "ref": "https://maker.example/specs/guitar"},
                    {"id": "request", "kind": "user_request", "title": "The request", "rights": "user_private"}]
    s["facts"] = [{"key": "scale", "value": 0.648, "unit": "m", "certainty": "verified", "source": "maker",
                   "quote": "Scale length 25.5 in"},
                  {"key": "body-width", "value": 406, "unit": "mm", "certainty": "verified", "source": "maker",
                   "quote": "The body is 40.6 cm wide at the lower bout."},
                  {"key": "weight", "value": 3.6, "unit": "kg", "certainty": "verified", "source": "maker"},
                  {"key": "frets", "value": 22, "certainty": "verified", "source": "request"},
                  {"key": "height", "value": 0.5, "unit": "m", "certainty": "inferred"}]
    return s


class QuotedFacts(unittest.TestCase):
    def test_a_verified_fact_carries_the_quote_its_saved_page_holds(self):
        s = guitar()
        # the scene alone: a quote's figure is checked; what was saved is not (as for the faces)
        self.assertEqual(codes(s, None, "fact-unquoted"), [])
        self.assertEqual(codes(s, None, "number-not-in-quote"), [])         # 25.5 in is 0.6477 m; 40.6 cm is 406 mm
        self.assertEqual(codes(s, None, "quote-missing"), [])
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            self.assertEqual(codes(s, base, "fact-unquoted"), ["fact weight"])   # the user's word needs no quote
            # no snapshot saved: the quote cannot be found
            self.assertEqual(codes(s, base, "quote-missing"), ["fact scale", "fact body-width"])
            fetch.fetch(["https://maker.example/specs/guitar"], t,
                        opener=web({"https://maker.example/specs/guitar": (PAGE, "text/html")}))
            self.assertEqual(codes(s, base, "quote-missing"), [])   # table cells and line breaks do not matter
            s["facts"][0]["quote"] = "Scale length: 24.75 in (629 mm)"
            self.assertEqual(codes(s, base, "quote-missing"), ["fact scale"])
            self.assertEqual(codes(s, base, "number-not-in-quote"), ["fact scale"])
            # as_written: the figure as the page writes it, which must be in the quote and agree with the value
            s["facts"][0].update(quote="Scale length 25.5 in", as_written="25.5 in")
            self.assertEqual(codes(s, base, "number-not-in-quote") + codes(s, base, "quote-missing"), [])
            s["facts"][0]["as_written"] = "26 in"
            self.assertEqual(codes(s, base, "number-not-in-quote"), ["fact scale"])
            # a quote typed into the snapshot is no quote: the snapshot no longer matches its hash
            snap = base / "dossier" / "pages" / "maker.example-specs-guitar.txt"
            snap.write_text(snap.read_text() + "\nWeight 3.6 kg\n")
            self.assertIn("maker.example-specs-guitar.txt", codes(s, base, "credit-altered"))
            # the hint says fetch or downgrade, never write a quote the page does not hold; no reason answers it
            rep = diagnose.diagnose_text(json.dumps(s), base=base)
            hit = [d for d in rep["diagnostics"] if d["code"] == "fact-unquoted"]
            self.assertEqual(hit[0]["path"], "$.facts[2]")
            self.assertIn("inferred", hit[0]["hint"])
            self.assertIn("never", hit[0]["hint"].lower())
            for code in ("fact-unquoted", "quote-missing", "number-not-in-quote"):
                self.assertIn(code, audit_mod.NO_REASON_CODES)
        # a recorded run (its facts are its data, locked) is not asked
        s["sources"][0]["kind"] = "dataset"   # figures computed from data a tool reads: no sentence states them
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(codes(s, Path(t), "fact-unquoted"), [])
        s["sources"][0]["kind"] = "document"
        s["subject"]["accuracy"] = "recorded"
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(codes(s, Path(t), "fact-unquoted"), [])

    def test_figures_are_read_in_any_length_unit(self):
        from . import evidence
        self.assertTrue(evidence.figure_in(0.648, "m", "a 25.5\" scale"))
        self.assertTrue(evidence.figure_in(648, "mm", "scale 64.8 cm"))
        self.assertTrue(evidence.figure_in(1200, "m", "1,200 metres long"))
        self.assertTrue(evidence.figure_in(40.6, "cm", "40,6 cm"))
        self.assertFalse(evidence.figure_in(0.66, "m", "a 25.5 in scale"))
        self.assertTrue(evidence.figure_in(3.6, "kg", "Weight | 3.6 kg"))

    def test_a_document_saved_in_the_dossier_holds_quotes_too(self):
        s = guitar()
        s["sources"][0]["ref"] = "dossier/documents/spec.txt"
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            (base / "dossier" / "documents").mkdir(parents=True)
            (base / "dossier" / "documents" / "spec.txt").write_text("Scale length 25.5 in. The body is 40.6 cm wide\nat the lower bout.")
            self.assertEqual(codes(s, base, "quote-missing"), [])

    def test_the_dossier_import_keeps_quotes_and_checks_them(self):
        from . import dossier
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "dossier"
            d.mkdir()
            (d / "sources.json").write_text(json.dumps([{"id": "maker", "kind": "measurement", "title": "Survey",
                                                          "url": "https://maker.example/specs/guitar"}]))
            (d / "facts.json").write_text(json.dumps([
                {"key": "body-width", "value": 0.406, "unit": "m", "certainty": "verified", "source": "maker",
                 "quote": "The body is 40.6 cm wide at the lower bout."},
                {"key": "scale", "value": 0.648, "unit": "m", "certainty": "verified", "source": "maker"}]))
            res = dossier.import_dossier(d, no_holdout="a test")
            self.assertEqual(res["facts"][0]["quote"], "The body is 40.6 cm wide at the lower bout.")
            warn = " ".join(res["report"]["quotes"])
            self.assertIn("fact-unquoted", warn)
            self.assertIn("scale", warn)
            self.assertIn("quote-missing", warn)   # nothing saved in dossier/pages yet
            fetch.fetch(["https://maker.example/specs/guitar"], Path(t),
                        opener=web({"https://maker.example/specs/guitar": (PAGE, "text/html")}))
            warn = " ".join(dossier.import_dossier(d, no_holdout="a test")["report"]["quotes"])
            self.assertNotIn("quote-missing", warn)


def body_png(w=300, h=360, background=lambda x, y: (255, 255, 255), colour=(40, 30, 20)):
    """A guitar-like body (two lobes, a waist) with a sound hole, on a background."""
    def px(x, y):
        inside = math.hypot(x - w / 2, y - 0.66 * h) < 0.3 * h or math.hypot(x - w / 2, y - 0.34 * h) < 0.22 * h
        hole = math.hypot(x - w / 2, y - 0.5 * h) < 0.05 * h
        return colour if inside and not hole else background(x, y)
    return png.encode(w, h, px)


class TracePhoto(unittest.TestCase):
    def test_a_photo_on_white_is_traced_by_its_pixels_and_says_so(self):
        from . import trace as trace_mod, tracephoto
        with tempfile.TemporaryDirectory() as t:
            photo = Path(t) / "body.png"
            photo.write_bytes(body_png())
            doc, said = tracephoto.trace(photo, mask_out=Path(t) / "mask.png")
            self.assertIn("told by threshold", said)
            self.assertEqual(trace_mod.validate_items(doc), [])   # the construct-trace format, with two more fields
            self.assertEqual(len(doc["outline"]), 120)
            self.assertEqual(doc["image"], {"width": 300, "height": 360})
            self.assertEqual(doc["photo"]["sha256"], fetch.sha256(photo.read_bytes()))
            self.assertEqual((doc["tracer"]["tool"], doc["tracer"]["threshold"], doc["tracer"]["decoder"]),
                             ("trace-photo", 235, "png"))
            xs, ys = [p[0] for p in doc["outline"]], [p[1] for p in doc["outline"]]
            self.assertAlmostEqual(max(ys) - min(ys), (0.96 - 0.12) * 360, delta=3)
            self.assertTrue((Path(t) / "mask.png").read_bytes().startswith(b"\x89PNG"))
            # deterministic: the same photo and parameters give the same outline
            self.assertEqual(tracephoto.retrace(doc, photo), doc["outline"])
            # fitted like a model's trace
            fitted = trace_mod.fit(doc, "height=0.5")
            self.assertAlmostEqual(fitted["size_m"][1], 0.5, places=3)

    def test_a_grey_gradient_needs_the_flood_and_a_cut_out_its_alpha(self):
        from . import tracephoto
        grey = lambda x, y: (150 + y // 4,) * 3
        with tempfile.TemporaryDirectory() as t:
            photo = Path(t) / "grey.png"
            photo.write_bytes(body_png(background=grey, colour=(200, 40, 30)))
            whole, _ = tracephoto.trace(photo)   # a threshold takes the light grey for the object
            xs = [p[0] for p in whole["outline"]]
            self.assertEqual(max(xs) - min(xs), 299)
            doc, said = tracephoto.trace(photo, flood=8, neutral=20)
            self.assertIn("told by flood", said)
            xs = [p[0] for p in doc["outline"]]
            self.assertAlmostEqual(max(xs) - min(xs), 0.6 * 360, delta=4)   # the body alone, not the grey
            self.assertEqual((doc["tracer"]["flood"], doc["tracer"]["neutral"]), (8, 20))
        # a cut-out: a palette PNG with transparency, decoded here
        w, h, rgba = 4, 2, bytes([0, 0, 0, 0] * 4 + [9, 9, 9, 255] * 4)
        m, how = tracephoto.mask(w, h, rgba)
        self.assertEqual((how, list(m)), ("alpha", [0, 0, 0, 0, 1, 1, 1, 1]))

    def test_the_command_writes_the_trace_beside_the_project(self):
        from . import tracephoto
        with tempfile.TemporaryDirectory() as t:
            photos = Path(t) / "dossier" / "photos"
            photos.mkdir(parents=True)
            (photos / "body.png").write_bytes(body_png())
            out = io.StringIO()
            args = build_parser().parse_args(["trace-photo", str(photos / "body.png"), "--out", str(Path(t) / "traces" / "body.json"),
                                              "--points", "80", "--view", "front"])
            self.assertEqual(tracephoto.main(args, out), 0, out.getvalue())
            doc = json.loads((Path(t) / "traces" / "body.json").read_text())
            self.assertEqual(doc["photo"]["file"], "dossier/photos/body.png")   # as the project names it
            self.assertEqual(len(doc["outline"]), 80)
            self.assertEqual(doc["reference"]["view"], "front")
            self.assertEqual(tracephoto.main(args, io.StringIO()), 1)   # never replaced without --force
            self.assertIn("trace-photo", studio.COMMANDS)

    def test_the_png_reader_takes_what_the_writer_and_other_tools_make(self):
        import zlib, struct
        from . import tracephoto
        data = png.encode(5, 3, lambda x, y: (x * 50, y * 100, 7))
        w, h, rgba = tracephoto.decode_png(data)
        self.assertEqual((w, h, rgba[4 * 7:4 * 7 + 4]), (5, 3, bytes((100, 100, 7, 255))))

        def chunk(k, d):
            return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d) & 0xFFFFFFFF)
        rows = b"".join(b"\x02" + bytes([0, 255, 0, 128]) for _ in range(2))   # grey+alpha, the "up" filter
        ga = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 4, 0, 0, 0)) + \
            chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
        w, h, rgba = tracephoto.decode_png(ga)
        self.assertEqual(rgba[:8], bytes([0, 0, 0, 255, 0, 0, 0, 128]))
        self.assertEqual(rgba[8:16], bytes([0, 0, 0, 254, 0, 0, 0, 0]))   # up-filtered: 255+255 and 128+128 wrap
        self.assertIsNone(tracephoto.decode_png(b"\xff\xd8\xff"))   # a JPEG goes to the browser


def traced_lamp():
    s = lamp()
    s["sources"].append({"id": "photo", "kind": "drawing", "title": "Maker's elevation", "rights": "reference_only",
                         "ref": "https://example.org/lamp.png"})
    s["facts"] = [{"key": "height", "value": 0.5, "unit": "m", "certainty": "user_supplied", "source": "maker"}]
    s["parts"][1].update(certainty={"size": "user_supplied", "shape": "traced"}, source="photo", basis=["height"])
    return s


class ShapeClaims(unittest.TestCase):
    def test_a_traced_shape_names_its_trace_and_the_trace_its_saved_photo(self):
        from . import tracephoto
        s = traced_lamp()
        self.assertEqual(diagnose.diagnose(s)["ok"], True)   # a warning, never an error
        # a box traced from a drawing's dimensions has no outline to trace: its shape is its dimensions
        self.assertEqual(codes(s, None, "traced-no-trace"), [])
        s["parts"][1]["shape"] = {"type": "extrude", "axis": "z", "height": 0.02,
                                  "profile": [[-0.01, 0], [0.01, 0], [0.012, 0.45], [-0.012, 0.45]]}
        self.assertEqual(codes(s, None, "traced-no-trace"), ["its outline is graded traced, but no trace file backs it"])
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            o = web({"https://example.org/lamp.png": (body_png(), "image/png")})
            fetch.fetch(["https://example.org/lamp.png"], t, opener=o)
            (base / "traces").mkdir()
            doc, _ = tracephoto.trace(base / "dossier" / "photos" / "lamp.png", photo_name="dossier/photos/lamp.png")
            (base / "traces" / "stem.json").write_text(json.dumps(doc))
            s["parts"][1]["basis"] = ["height", {"kind": "trace", "file": "traces/missing.json"}]
            self.assertEqual(len(codes(s, base, "traced-no-trace")), 1)   # a file that is not there is no trace
            s["parts"][1]["basis"][1]["file"] = "traces/stem.json"
            self.assertEqual(codes(s, base, "traced-no-trace") + codes(s, base, "trace-unbacked"), [])
            self.assertEqual(diagnose.diagnose(s)["errors"], 0)
            # the compiled part keeps its fact keys only: the page, exports and worlds read basis as before
            geo = scene_mod.compile_scene(s)
            self.assertEqual(next(p for p in geo["parts"] if p["id"] == "stem")["basis"], ["height"])
            # a trace whose photo was never saved, or another picture
            doc2 = dict(doc, photo={"file": "elsewhere.png", "sha256": "0" * 64})
            (base / "traces" / "other.json").write_text(json.dumps(doc2))
            s["parts"][0]["basis"] = [{"kind": "trace", "file": "traces/other.json"}]
            self.assertEqual(len(codes(s, base, "trace-unbacked")), 1)
            model = {k: v for k, v in doc.items() if k not in ("photo", "tracer")}   # a model's trace naming nothing
            (base / "traces" / "other.json").write_text(json.dumps(model))
            self.assertIn("records no photo", " ".join(
                w["message"] for w in audit_mod.audit(s, scene_mod.compile_scene(s), base=base)["warnings"]))
            (base / "traces" / "other.json").write_text(json.dumps(dict(model, photo={"file": "dossier/photos/lamp.png"})))
            self.assertEqual(codes(s, base, "trace-unbacked"), [])   # a model's trace names the saved photo it read
            # --verify-traces: a trace-photo trace read again; a hand-moved outline is caught
            self.assertEqual([w for w in audit_mod.audit(s, scene_mod.compile_scene(s), base=base, verify_traces=True)
                              ["warnings"] if w["code"] == "trace-edited"], [])
            edited = json.loads(json.dumps(doc))
            edited["outline"][10] = [edited["outline"][10][0] + 40, edited["outline"][10][1]]
            (base / "traces" / "stem.json").write_text(json.dumps(edited))
            hit = [w for w in audit_mod.audit(s, scene_mod.compile_scene(s), base=base, verify_traces=True)["warnings"]
                   if w["code"] == "trace-edited"]
            self.assertEqual([w["part"] for w in hit], ["stem"])
            self.assertEqual(codes(s, base, "trace-edited"), [])   # only when asked: it reads the photo again
            rep = diagnose.diagnose_text(json.dumps(s), base=base, verify_traces=True)
            self.assertIn("trace-photo", [d for d in rep["diagnostics"] if d["code"] == "trace-edited"][0]["hint"])
            args = build_parser().parse_args(["check", str(base / "scene.json"), "--verify-traces"])
            self.assertTrue(args.verify_traces)
            for code in ("traced-no-trace", "trace-unbacked", "trace-edited"):
                self.assertIn(code, audit_mod.NO_REASON_CODES)

    def test_only_a_shape_drawn_from_points_has_an_outline_to_trace(self):
        from . import evidence
        drawn = [{"type": "extrude", "profile": [[0, 0], [1, 0], [0, 1]], "height": 1},
                 {"type": "lathe", "profile": [[0.1, 0], [0.2, 1]]}, {"type": "tube", "path": [[0, 0, 0], [1, 0, 0]], "radius": 0.1},
                 {"type": "curve", "points": [[0, 0, 0], [1, 1, 0]]}, {"type": "paths", "paths": [[[0, 0, 0], [1, 0, 0]]]},
                 {"type": "loft", "sections": [[-1, 0.5, 0, 1], [1, 0.4, 0, 0.8]]},
                 {"type": "battlements", "height": 1, "path": [[0, 0], [1, 0], [1, 1]]},
                 {"type": "mesh", "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]], "triangles": [[0, 1, 2]]}]
        self.assertEqual(evidence.outline_points(drawn[-1]), 3)   # its vertices, never its indices
        sized = [{"type": "box", "size": [1, 2, 3]}, {"type": "cylinder", "radius": 1, "height": 2},
                 {"type": "torus", "major": 1, "minor": 0.1}, {"type": "tower", "radius": 1, "height": 9, "profile": "parabolic"},
                 {"type": "facade", "size": [4, 6], "rows": 2, "cols": 3}, {"type": "battlements", "height": 1, "radius": 4},
                 {"type": "terrain", "size": [10, 10], "heights": [[0, 1], [1, 2]]}]
        self.assertTrue(all(evidence.outline_points(sh) for sh in drawn))
        self.assertEqual([evidence.outline_points(sh) for sh in sized], [0] * len(sized))

    def test_a_basis_entry_is_checked_as_the_scene_is(self):
        s = traced_lamp()
        s["parts"][1]["basis"] = ["height", {"kind": "trace"}]
        self.assertFalse(diagnose.diagnose(s)["ok"])   # a malformed new entry is an error, like any malformed field
        s["parts"][1]["basis"] = ["height", {"kind": "trace", "file": "/etc/passwd"}]
        self.assertFalse(diagnose.diagnose(s)["ok"])   # inside the project only
        s["parts"][1]["basis"] = ["height", {"kind": "trace", "file": "traces/stem.json"}]
        self.assertTrue(diagnose.diagnose(s)["ok"])

    def test_the_fit_names_the_trace_it_came_from(self):
        from . import trace as trace_mod, tracephoto
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "b.png").write_bytes(body_png())
            doc, _ = tracephoto.trace(Path(t) / "b.png")
            out = trace_mod.fit(doc, "height=0.5", trace_file="traces/b.json")
            self.assertEqual(out["part"]["basis"], [{"kind": "trace", "file": "traces/b.json"}])
            self.assertNotIn("basis", trace_mod.fit(doc, "height=0.5")["part"])   # as before without a file


def tug():
    """A small original design built from real things: a requirement, a measured fact, a principle, a decision."""
    s = lamp()
    s["subject"].update(category="fictional", accuracy="original")
    s["sources"] = [{"id": "request", "kind": "user_request", "title": "The brief", "rights": "user_private"},
                    {"id": "radiators", "kind": "document", "title": "Radiator pointing", "rights": "public_domain",
                     "ref": "https://ntrs.example/radiators"}]
    s["authoring"] = {"tier": "standard", "research": "done", "sources": ["radiators"]}   # the real thing it rests on
    s["facts"] = [{"key": "decks", "value": 2, "certainty": "user_supplied", "source": "request", "requirement": True},
                  {"key": "panel-width", "value": 1.2, "unit": "m", "certainty": "user_supplied", "source": "request"}]
    s["parts"][0]["basis"] = [{"kind": "measured", "fact": "panel-width", "scale": 0.5, "note": "half a panel"},
                              {"kind": "decision", "note": "a square base reads as stable"}]
    s["parts"][1]["basis"] = [{"kind": "principle", "source": "radiators", "note": "panels edge-on to the engines",
                               "quote": "heat rejection is governed by which way the panels face"}]
    return s


class DesignedFrom(unittest.TestCase):
    def test_a_design_says_what_each_part_rests_on(self):
        s = tug()
        rep = diagnose.diagnose(s)
        self.assertTrue(rep["ok"], rep["repair_text"])
        # the requirement is built only once a part names it, now also through a measured entry
        self.assertEqual(codes(s, None, "requirement-unmet"), ["no part names the requirement decks in its basis"])
        s["parts"][0]["basis"].append({"kind": "measured", "fact": "decks"})
        self.assertEqual(codes(s, None, "requirement-unmet"), [])
        geo = scene_mod.compile_scene(s)
        base = next(p for p in geo["parts"] if p["id"] == "base")
        self.assertEqual(base["basis"], ["panel-width", "decks"])   # the compiled basis stays fact keys
        self.assertEqual([b["kind"] for b in base["rests_on"]], ["measured", "decision", "measured"])
        self.assertNotIn("rests_on", next(p for p in scene_mod.compile_scene(lamp())["parts"] if p["id"] == "base"))
        info = audit_mod.audit(s, geo)["info"]
        self.assertEqual(info["designed_from"], {"measured": 1, "principle": 1, "decision": 1})
        # the principle is held to its source's saved text, as a quoted fact is
        self.assertEqual(codes(s, None, "principle-unquoted"), [])
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(len(codes(s, Path(t), "principle-unquoted")), 1)   # nothing saved yet
            page = (b"<html><body><p>Heat rejection is governed by which way the panels face.</p></body></html>")
            fetch.fetch(["https://ntrs.example/radiators"], t, opener=web({"https://ntrs.example/radiators": (page, "text/html")}))
            self.assertEqual(codes(s, Path(t), "principle-unquoted"), [])
        del s["parts"][1]["basis"][0]["quote"]
        self.assertEqual(len(codes(s, None, "principle-unquoted")), 1)
        self.assertIn("principle-unquoted", audit_mod.NO_REASON_CODES)

    def test_each_kind_is_checked_as_the_scene_is(self):
        for bad in ({"kind": "measured", "fact": "no-such-fact"}, {"kind": "principle", "source": "nowhere", "note": "x"},
                    {"kind": "decision"}, {"kind": "measured", "fact": "panel-width", "scale": 0},
                    {"kind": "wish", "note": "x"}):
            s = tug()
            s["parts"][0]["basis"] = [bad]
            self.assertFalse(diagnose.diagnose(s)["ok"], bad)

    def test_the_shipped_designs_still_pass(self):
        root = Path(__file__).resolve().parent.parent / "examples"
        for name in ("kestrel", "kestrel-v2"):
            text = (root / name / "scene.json").read_text()
            rep = diagnose.diagnose_text(text, base=root / name)
            self.assertTrue(rep["ok"], name)
            self.assertEqual([d["code"] for d in rep["diagnostics"] if d["code"] in ("principle-unquoted", "requirement-unmet")], [])


@unittest.skipUnless(render.find_browser() and os.environ.get("HOLOGRAM_SKIP_CAPTURE") != "1", "needs a browser")
class DesignedFromOnThePage(unittest.TestCase):
    def test_the_legend_and_the_board_show_the_three_kinds(self):
        import time
        from .__main__ import main
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "scene.json").write_text(json.dumps(tug()))
            studio.build(str(d / "scene.json"), str(d / "out"))
            with contextlib.redirect_stdout(io.StringIO()):
                main(["board", str(d), "--out", str(d / "board.html")])
            b = render.Browser(1280, 800, 1.0)
            try:
                b.open((d / "out" / "construct.html").as_uri())
                b.evaluate("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'p'})); 1")
                time.sleep(0.5)
                legend = b.evaluate("[...document.querySelectorAll('.legend')].map(e => e.innerText).join(' ')")
                for words in ("DESIGNED FROM", "MEASURED FROM A SOURCE (1)", "ON A SOURCED PRINCIPLE (1)", "A DESIGN DECISION (1)"):
                    self.assertIn(words, legend)
                b.open((d / "board.html").as_uri())
                t0 = time.time()
                while time.time() - t0 < 60 and not b.evaluate("!!(window.BOARD_STATE && BOARD_STATE.ready)"):
                    time.sleep(0.2)
                self.assertTrue(b.evaluate("BOARD_API.part('base')"))
                text = b.evaluate("document.body.innerText")
                self.assertIn("Designed from", text)
                self.assertIn("Measured: Panel width, scaled ×0.5", text)
                self.assertIn("A design decision", text)
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
