"""A lens per view (1.4): a view's `fov` (its vertical field of view), a view given as a camera (`eye` and a point
`target`), and every way of making one. A view without `fov` keeps the 34-degree lens it always had."""

import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path

from construct_hologram import board, mcp_server, render, scene, studio, world
from construct_hologram.__main__ import main as cli_main
from construct_hologram.test_scene import schema_errors

HERE = Path(__file__).resolve().parent
V2 = HERE / "examples" / "v2"


def cd(views):
    s = json.loads((V2 / "cd.json").read_text())
    s["presentation"]["views"] = views
    s["authoring"] = {"tier": "standard", "research": "off"}   # an edited example is new work (1.4.6)
    return s


def eye_of(v):
    """Where the viewer puts the eye of a compiled saved camera (hologram.js matrices)."""
    y, p, d = math.radians(v["yaw"]), math.radians(v["pitch"]), v["distance_m"]
    return [v["target"][0] + d * math.sin(y) * math.cos(p), v["target"][1] + d * math.sin(p),
            v["target"][2] + d * math.cos(y) * math.cos(p)]


def project(eye, target, fov, aspect, p, w, h):
    """A point on screen, in CSS pixels, for a camera at `eye` looking at `target` with +Y up (the camera given)."""
    sub = lambda a, b: [a[k] - b[k] for k in range(3)]
    dot = lambda a, b: sum(a[k] * b[k] for k in range(3))
    cross = lambda a, b: [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    norm = lambda a: [x / math.sqrt(dot(a, a)) for x in a]
    fwd = norm(sub(target, eye))
    right = norm(cross(fwd, [0, 1, 0]))
    up = cross(right, fwd)
    d = sub(p, eye)
    t = math.tan(math.radians(fov) / 2)
    x, y = dot(d, right) / dot(d, fwd) / (t * aspect), dot(d, up) / dot(d, fwd) / t
    return [(x * 0.5 + 0.5) * w, (0.5 - y * 0.5) * h]


class Lens(unittest.TestCase):
    """The rule, its bounds and where they come from."""

    def test_the_bounds_are_the_renderers(self):
        self.assertEqual((scene.VIEW_FOV, scene.VIEW_FOV_RANGE, scene.EYE_MAX_PITCH), (34, (0, 180), 88))
        js = (HERE / "viewer" / "hologram.js").read_text(encoding="utf-8")
        self.assertIn("fov = v.fov || 34", js)                       # the house lens, unless a view has its own
        self.assertIn("1 / Math.tan(fovDeg * Math.PI / 360)", js)    # the projection: open at 0 and at 180
        self.assertIn("Math.abs(cam.pitch) > 88 ? [0, 0, -1]", js)   # past 88 degrees the picture turns north-up
        self.assertEqual(board.VIEW_FOV, scene.VIEW_FOV)
        fov = json.loads((HERE / "geometry.schema.json").read_text())["properties"]["presentation"]["properties"][
            "views"]["items"]["properties"]["fov"]
        self.assertEqual((fov["exclusiveMinimum"], fov["exclusiveMaximum"]), scene.VIEW_FOV_RANGE)

    def test_a_view_without_a_lens_compiles_as_before(self):
        for path in sorted(V2.glob("*.json")) + sorted((HERE.parent / "examples").glob("*/scene.json")):
            doc = studio.load(str(path))
            src = (doc.get("presentation") or {}).get("views", [])
            g = scene.compile_scene(doc)
            self.assertEqual(g["presentation"]["views"][:len(src)], src, path)
            self.assertFalse(any("fov" in v for v in g["presentation"]["views"]), path)

    def test_a_view_carries_its_lens(self):
        s = cd([{"id": "wide", "yaw": 20, "pitch": 10, "fov": 78}, {"id": "long", "yaw": 20, "pitch": 10, "fov": 12.5}])
        self.assertEqual(scene.validate(s), [])
        views = scene.compile_scene(s)["presentation"]["views"]
        self.assertEqual([v["fov"] for v in views], [78, 12.5])
        root = json.loads((HERE / "geometry.schema.json").read_text())
        self.assertEqual(schema_errors(json.loads(json.dumps(scene.compile_scene(s))), root, root), [])

    def test_a_lens_outside_the_projection_is_refused(self):
        for bad in (0, -5, 180, 200, True, "wide", None, float("nan"), float("inf")):
            errs = scene.validate(cd([{"id": "v", "yaw": 0, "pitch": 0, "fov": bad}]))
            self.assertTrue(any(".fov" in e and "more than 0 and less than 180" in e for e in errs), (bad, errs))
            errs = world.validate({"format": "construct-world", "version": 1, "id": "w", "title": "W",
                                   "placements": [{"id": "a", "construct": str(V2 / "cd.json")}],
                                   "presentation": {"views": [{"id": "v", "target": "a", "fov": bad}]}})
            self.assertTrue(any(".fov" in e and "more than 0 and less than 180" in e for e in errs), (bad, errs))
        for good in (0.5, 34, 179.5):
            self.assertEqual(scene.validate(cd([{"id": "v", "yaw": 0, "pitch": 0, "fov": good}])), [])


class Camera(unittest.TestCase):
    """A camera given as eye, target and lens, as a view."""

    def test_eye_target_and_lens_round_trip(self):
        eye, target = [0.3, 0.12, 0.41], [0.0, 0.02, -0.01]
        s = cd([{"id": "cam", "label": "Cam", "eye": eye, "target": target, "fov": 50}])
        self.assertEqual(scene.validate(s), [])
        v = scene.compile_scene(s)["presentation"]["views"][0]
        self.assertEqual(set(v), {"id", "label", "target", "yaw", "pitch", "distance_m", "fov"})   # no eye in geometry
        self.assertEqual((v["target"], v["fov"]), (target, 50))
        for a, b in zip(eye_of(v), eye):
            self.assertAlmostEqual(a, b, places=12)
        # the camera A of a review set: eye, target and 78 degrees, in a world
        doc = {"format": "construct-world", "version": 1, "id": "w", "title": "W",
               "placements": [{"id": "a", "construct": str(V2 / "cd.json")}],
               "presentation": {"views": [{"id": "a-parvis", "eye": [0, 1.7, 64], "target": [0, 19, 31], "fov": 78}]}}
        self.assertEqual(world.validate(doc), [])
        with tempfile.TemporaryDirectory() as d:
            w = Path(d, "world.json")
            w.write_text(json.dumps(doc))
            g = json.loads(json.dumps(world.compile_world(world.load(w), Path(d))))
        v = next(x for x in g["presentation"]["views"] if x["id"] == "a-parvis")
        self.assertEqual((v["target"], v["fov"], "eye" in v), ([0, 19, 31], 78, False))
        for a, b in zip(eye_of(v), [0, 1.7, 64]):
            self.assertAlmostEqual(a, b, places=9)
        self.assertAlmostEqual(v["yaw"], 0.0)
        self.assertAlmostEqual(v["pitch"], -math.degrees(math.atan2(17.3, 33)))

    def test_a_camera_is_checked(self):
        cases = [({"id": "v", "eye": [0, 5, 0], "target": [0, 0, 0]}, "90.0 degrees above"),
                 ({"id": "v", "eye": [0, -5, 0.1], "target": [0, 0, 0]}, "degrees below"),
                 ({"id": "v", "eye": [1, 1, 1], "target": [1, 1, 1]}, "0.01 to"),
                 ({"id": "v", "eye": [1, 0, 0], "target": [0, 0, 0], "yaw": 10}, "leave out yaw"),
                 ({"id": "v", "eye": [1, 0, 0], "target": [0, 0, 0], "fit": "current-period"}, "leave out fit"),
                 ({"id": "v", "eye": [1, 0], "target": [0, 0, 0]}, "eye and target are points"),
                 ({"id": "v", "eye": [1, 0, 0], "target": "disc"}, "eye and target are points"),
                 ({"id": "v", "eye": [1, 0, 0]}, "missing key 'target'")]
        for v, says in cases:
            self.assertTrue(any(says in e for e in scene.validate(cd([v]))), (v, scene.validate(cd([v]))))
        # just under 88 degrees is still the camera given (at 88 + a rounding error the viewer turns it, as it says)
        self.assertEqual(scene.validate(cd([{"id": "v", "eye": [math.cos(math.radians(87.99)), math.sin(math.radians(87.99)),
                                                                0], "target": [0, 0, 0]}])), [])
        self.assertTrue(any("point target is a camera" in e
                            for e in scene.validate(cd([{"id": "v", "yaw": 0, "pitch": 0, "target": [0, 0, 0]}]))))
        doc = {"format": "construct-world", "version": 1, "id": "w", "title": "W",
               "placements": [{"id": "a", "construct": str(V2 / "cd.json")}],
               "presentation": {"views": [{"id": "v", "eye": [0, 9, 0], "target": [0, 0, 0], "fov": 54}]}}
        self.assertTrue(any("views[0].eye" in e and "88 degrees" in e for e in world.validate(doc)))


class Writers(unittest.TestCase):
    """Every way of making a view takes a lens and a camera: the command line, MCP (Hermes: test_hermes_plugin)."""

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_construct_world_view(self):
        with tempfile.TemporaryDirectory() as d:
            w = str(Path(d, "yard"))
            self.assertEqual(self.run_cli("world", "new", w, "--title", "Yard", "--construct", str(V2 / "cd.json"))[0], 0)
            code, out, err = self.run_cli("world", "view", w, "--label", "Parvis", "--eye=0,1.7,64", "--target",
                                          "0,19,31", "--fov", "78")
            self.assertEqual(code, 0, err)
            pid = json.loads(Path(w, "world.json").read_text())["placements"][0]["id"]
            code, out, err = self.run_cli("world", "view", w, "--id", "wide", "--target", pid, "--fov", "70")
            self.assertEqual(code, 0, err)
            doc = json.loads(Path(w, "world.json").read_text())
            self.assertEqual(doc["presentation"]["views"],
                             [{"id": "parvis", "label": "Parvis", "target": [0.0, 19.0, 31.0], "eye": [0.0, 1.7, 64.0],
                               "fov": 78.0}, {"id": "wide", "target": pid, "fov": 70.0}])
            for bad in (["--fov", "0"], ["--fov", "180"], ["--eye=0,90,31.5"]):
                code, out, err = self.run_cli("world", "view", w, "--id", "bad", "--target", "0,19,31", "--eye=0,1.7,64",
                                              *bad)
                self.assertEqual(code, 1, bad)
                self.assertRegex(err, r"views\[2\]\.(fov|eye)", bad)
            self.assertEqual(json.loads(Path(w, "world.json").read_text()), doc)   # nothing written
            code, out, err = self.run_cli("build", str(Path(w, "world.json")), "--out", str(Path(d, "out")))
            self.assertEqual(code, 0, err)
            self.assertTrue(Path(d, "out", "construct.html").is_file())
            g = world.compile_world(world.load(Path(w, "world.json")), Path(w))
            v = next(x for x in g["presentation"]["views"] if x["id"] == "parvis")
            self.assertEqual(v["fov"], 78.0)
            for a, b in zip(eye_of(v), [0, 1.7, 64]):
                self.assertAlmostEqual(a, b, places=9)

    def test_mcp_compiles_a_lens_and_a_camera(self):
        s = cd([{"id": "wide", "yaw": 20, "pitch": 10, "fov": 78},
                {"id": "cam", "eye": [0.3, 0.1, 0.4], "target": [0, 0.02, 0], "fov": 50}])
        r = mcp_server._call_tool("construct_compile", {"document": s, "inline": True})
        self.assertFalse(r.get("isError"), r)
        views = {v["id"]: v for v in r["structuredContent"]["presentation"]["views"]}
        self.assertEqual((views["wide"]["fov"], views["cam"]["fov"]), (78, 50))
        for a, b in zip(eye_of(views["cam"]), [0.3, 0.1, 0.4]):
            self.assertAlmostEqual(a, b, places=12)
        r = mcp_server._call_tool("construct_compile", {"document": cd([{"id": "wide", "yaw": 20, "pitch": 10, "fov": 180}])})
        self.assertTrue(r.get("isError"))
        self.assertIn("presentation.views[0].fov", json.dumps(r["structuredContent"]))

    def test_the_board_stands_with_the_views_lens(self):
        with tempfile.TemporaryDirectory() as d:
            loc = {"folder": Path(d), "main": None}
            s = cd([{"id": "west", "yaw": -90, "pitch": 5, "fov": 60},
                    {"id": "east-gate", "eye": [3, 1.7, 0.5], "target": [0, 0.5, 0], "fov": 50},
                    {"id": "north", "yaw": 180, "pitch": 5}])
            box = {"min": [-1, 0, -1], "max": [1, 1, 1]}
            cams = board.photo_cameras(loc, s, {None: box, "parts": {}}, [])
            west, east, north = (cams("x.jpg", "from the " + w, None) for w in ("west", "east", "north"))
        self.assertEqual((west["view"], west["fov"]), ("west", 60))
        self.assertEqual((east["view"], east["pos"], east["aim"], east["fov"]), ("east-gate", [3, 1.7, 0.5], [0, 0.5, 0], 50))
        self.assertEqual((north["view"], north["fov"]), ("north", board.VIEW_FOV))


@unittest.skipUnless(render.find_browser(), "no browser")
class Page(unittest.TestCase):
    """The page draws each view with its own lens, and a view without one exactly as with 34 degrees."""

    def test_a_view_draws_with_its_lens_and_a_camera_from_where_it_stands(self):
        eye, target = [0.32, 0.11, 0.41], [0.0, 0.02, -0.01]
        s = cd([{"id": "plain", "yaw": 20, "pitch": 10}, {"id": "plain-34", "yaw": 20, "pitch": 10, "fov": 34},
                {"id": "wide", "yaw": 20, "pitch": 10, "fov": 70},
                {"id": "cam", "eye": eye, "target": target, "fov": 50}])
        s["animation"]["camera"]["tour"] = [{"view": "wide", "at": 1, "fly": 2}]
        probe = [[0.05, 0.0, 0.05], [-0.06, 0.01, 0.02], [0.0, 0.03, -0.06]]
        with tempfile.TemporaryDirectory() as d:
            Path(d, "cd.json").write_text(json.dumps(s))
            studio.build(str(Path(d, "cd.json")), d)
            page = Path(d, "construct.html")
            shots = {}
            for vid in ("plain", "plain-34", "cam"):
                b = render.open_browser(render._url(page, view=vid, motion="reduced", camera="still", ui=0, capture=1),
                                        480, 300, 1.0)
                try:
                    got = b.evaluate("""(() => { const h = HOLO.hologram; HOLO.renderAt(HOLO.timeline().settled + 1);
                      const r = document.querySelector("canvas").getBoundingClientRect(), c = h.lastCamera;
                      const fly = (t) => { const was = [h.opt.reduced, h.opt.freezeCamera]; h.opt.reduced = false;
                        h.opt.freezeCamera = false; const f = h.cameraAt(t, h.cameraFor("hero")).fov;
                        [h.opt.reduced, h.opt.freezeCamera] = was; return f; };
                      return { fov: c.fov, dist: c.dist, w: r.width, h: r.height, at: %s.map((p) => HOLO.project(p)),
                               fovs: Object.fromEntries(["plain", "plain-34", "wide", "cam", "hero"].map((v) => [v, h.cameraFor(v).fov])),
                               dists: Object.fromEntries(["plain", "wide"].map((v) => [v, h.cameraFor(v).dist])),
                               tour: [fly(0.5), fly(2), fly(3.5)], cam: HOLO.camera().fov }; })()""" % json.dumps(probe))
                    shots[vid] = Path(d, vid + ".png")
                    b.shot(shots[vid])
                finally:
                    b.close()
                if vid == "cam":
                    for p, at in zip(probe, got["at"]):
                        want = project(eye, target, 50, got["w"] / got["h"], p, got["w"], got["h"])
                        self.assertAlmostEqual(at[0], want[0], places=2)
                        self.assertAlmostEqual(at[1], want[1], places=2)
                    self.assertEqual((got["fov"], got["cam"]), (50, 50))
            self.assertEqual(got["fovs"], {"plain": 34, "plain-34": 34, "wide": 70, "cam": 50, "hero": 34})
            self.assertLess(got["dists"]["wide"], got["dists"]["plain"])   # a wider lens stands closer to fit the same
            self.assertEqual(got["tour"][0], 34)                            # the tour: the hero's lens, then the view's
            self.assertTrue(34 < got["tour"][1] < 70, got["tour"])
            self.assertEqual(got["tour"][2], 70)
            self.assertEqual(shots["plain"].read_bytes(), shots["plain-34"].read_bytes())


if __name__ == "__main__":
    unittest.main()
