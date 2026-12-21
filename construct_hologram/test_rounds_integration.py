"""File-host integration: generator-safe timelines, blind packets and legacy extension CLI."""

import copy
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import critic, params, render, rounds, scene, studio, tiers, world
from .test_scene import _check_in, _round_answer, researched as base

REPO = Path(__file__).resolve().parent.parent
SCRATCH = REPO / ".local" / "tmp"


class RoundsIntegration(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix="rounds-integration-", dir=SCRATCH)
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "scene.json"
        self.doc = base(subject={"category": "object", "accuracy": "approximate", "synthetic": True})
        self.write(self.path, self.doc)
        self.run_dir = self.folder / "run"
        rounds.start(self.path, folder=self.run_dir)
        _check_in(self.run_dir, self.doc)
        rounds.record(self.run_dir, _round_answer(self.run_dir, 1), self.path, compact=False)
        self.expected = rounds.timeline(rounds.state(self.run_dir))
        self.recorded = json.loads(self.path.read_text())
        self.write(self.path, self.doc)  # a generator replaces the entire scene, including authoring

    def write(self, path, doc):
        path.write_text(json.dumps(doc), encoding="utf-8")

    def cli(self, *args, code=0):
        env = dict(os.environ, TMPDIR=str(SCRATCH), HOLOGRAM_SKIP_CAPTURE="1")
        result = subprocess.run([sys.executable, "-m", "construct_hologram", *map(str, args)],
                                cwd=REPO, env=env, text=True, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def root_metadata(self, path):
        data = path.read_bytes()
        self.assertEqual(data[:4], b"glTF")
        size, kind = struct.unpack_from("<I4s", data, 12)
        self.assertEqual(kind, b"JSON")
        doc = json.loads(data[20:20 + size])
        return next(n["extras"]["construct"] for n in doc["nodes"]
                    if n.get("extras", {}).get("construct", {}).get("scene_sha256"))

    def sidecar(self, path, marker):
        rows = copy.deepcopy(self.expected)
        rows[0]["summary"] = marker
        self.write(rounds.history_path(path), {"format": "construct-round-history", "version": 1,
                                               "tier": "masterpiece", "rounds": rows})
        return rows

    def packet(self, path, out):
        seen = {}

        def review(html, renders, *args, **kwargs):
            self.assertIs(kwargs["rounds"], False)
            seen["page"] = Path(html).read_text()
            seen["geometry"] = json.loads((Path(html).parent / "geometry.json").read_text())
            return []

        with mock.patch.object(render, "review", side_effect=review), \
                mock.patch.object(render, "stills", return_value=[]):
            pk = critic.packet(str(path), str(out), summary=False)
        return pk, seen

    def assert_packet_blind(self, out, *markers):
        for path in out.rglob("*"):
            if path.is_file() and path.suffix in (".json", ".md", ".html", ".txt"):
                text = path.read_text()
                for marker in markers:
                    self.assertNotIn(marker, text, str(path))
        geo = json.loads((out / "build" / "geometry.json").read_text())
        self.assertFalse(set(geo.get("provenance", {}).get("authoring", {})) & set(critic.HISTORY_KEYS))
        for placement in geo.get("world", {}).get("placements", []):
            self.assertNotIn("critic", placement)

    def test_regenerated_scene_actual_cli_build_and_glb_keep_rounds(self):
        before = self.path.read_bytes()
        history_before = rounds.history_path(self.path).read_bytes()
        out, glb = self.folder / "build", self.folder / "scene.glb"
        # its masterpiece run (kept with --dir, found through the sidecar's `run`) is still going: written, NOT FINISHED
        self.cli("build", self.path, "--out", out, code=rounds.GATE_EXIT)
        geo = json.loads((out / "geometry.json").read_text())
        self.assertEqual(geo["provenance"]["authoring"]["rounds"], self.expected)
        self.assertIn(self.expected[0]["summary"], (out / "construct.html").read_text())
        self.cli("export", self.path, "--out", glb)
        self.assertEqual(self.root_metadata(glb)["rounds"], self.expected)
        self.assertEqual(tiers.critic_hash(studio.load(self.path)), tiers.critic_hash(self.doc))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(rounds.history_path(self.path).read_bytes(), history_before)

    def test_parameter_documents_overlay_after_expansion_in_all_loaders(self):
        doc = params.template("book")
        path = self.folder / "book.params.json"
        self.write(path, doc)
        rows = self.sidecar(path, "SECRET-PARAMETER-TIMELINE")
        for loader in (studio.load, world.load, world._read_scene):
            loaded = loader(path)
            self.assertEqual(loaded["format"], "construct-scene")
            self.assertEqual(loaded["authoring"]["rounds"], rows)
            self.assertEqual(tiers.critic_hash(loaded), tiers.critic_hash(doc))
        out, glb = self.folder / "book-build", self.folder / "book.glb"
        self.cli("build", path, "--out", out)
        self.cli("export", path, "--out", glb)
        self.assertEqual(self.root_metadata(glb)["rounds"], rows)
        pk, seen = self.packet(path, self.folder / "book-packet")
        self.assertEqual(pk["scene_sha256"], tiers.critic_hash(doc))
        self.assertNotIn("SECRET-PARAMETER-TIMELINE", seen["page"])
        self.assert_packet_blind(self.folder / "book-packet", "SECRET-PARAMETER-TIMELINE")

    def test_packet_overlays_before_blinding_and_timeline_never_changes_hash(self):
        self.sidecar(self.path, "SECRET-EXTERNAL-ROUND")
        source = copy.deepcopy(self.recorded)
        source["authoring"]["next"] = ["SECRET-AUTHOR-NEXT"]
        self.write(self.path, source)
        before = self.path.read_bytes()
        original_blind = critic.blind_scene
        observed = []

        def blind(doc):
            observed.extend((doc.get("authoring") or {}).get("rounds", []))
            return original_blind(doc)

        with mock.patch.object(critic, "blind_scene", side_effect=blind):
            pk, seen = self.packet(self.path, self.folder / "packet")
        self.assertTrue(any(row["summary"] == "SECRET-EXTERNAL-ROUND" for row in observed))
        self.assertEqual(pk["scene_sha256"], tiers.critic_hash(self.doc))
        self.assert_packet_blind(self.folder / "packet", "SECRET-EXTERNAL-ROUND", "SECRET-AUTHOR-NEXT")
        self.sidecar(self.path, "SECRET-CHANGED-ROUND")
        pk2, seen2 = self.packet(self.path, self.folder / "packet2")
        self.assertEqual(pk2, pk)
        self.assertEqual(seen2["geometry"], seen["geometry"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assert_packet_blind(self.folder / "packet2", "SECRET-CHANGED-ROUND", "SECRET-AUTHOR-NEXT")

    def test_world_root_nested_and_child_histories_are_loaded_but_packets_are_blind(self):
        source = copy.deepcopy(self.recorded)
        source["authoring"]["next"] = ["SECRET-CHILD-NEXT"]
        self.write(self.path, source)
        self.sidecar(self.path, "SECRET-CHILD-ROUND")
        nested = {"format": "construct-world", "version": 1, "id": "nested", "title": "Nested",
                  "placements": [{"id": "child", "construct": "scene.json"}],
                  "authoring": {"tier": "masterpiece", "research": "unavailable", "next": ["SECRET-NESTED-NEXT"]}}
        nested_path = self.folder / "nested.json"
        self.write(nested_path, nested)
        self.sidecar(nested_path, "SECRET-NESTED-ROUND")
        root = {"format": "construct-world", "version": 1, "id": "root", "title": "Root",
                "placements": [{"id": "direct", "construct": "scene.json"},
                               {"id": "group", "construct": "nested.json", "at": [3, 0, 0]}],
                "authoring": {"tier": "masterpiece", "research": "unavailable", "next": ["SECRET-ROOT-NEXT"]}}
        root_path = self.folder / "world.json"
        self.write(root_path, root)
        rows = self.sidecar(root_path, "SECRET-ROOT-ROUND")
        self.assertEqual(world.load(root_path)["authoring"]["rounds"], rows)
        self.assertEqual(world._read_scene(nested_path)["authoring"]["rounds"][0]["summary"], "SECRET-NESTED-ROUND")
        self.assertEqual(world._read_scene(self.path)["authoring"]["rounds"][0]["summary"], "SECRET-CHILD-ROUND")
        normal = world.compile_world(world.load(root_path), str(self.folder))
        self.assertIn("critic", normal["world"]["placements"][0])
        out, glb = self.folder / "world-build", self.folder / "world.glb"
        self.cli("build", root_path, "--out", out)
        self.cli("export", root_path, "--out", glb)
        self.assertEqual(self.root_metadata(glb)["rounds"], rows)
        self.assertIn("SECRET-ROOT-ROUND", (out / "construct.html").read_text())
        sources = {p: p.read_bytes() for p in (self.path, nested_path, root_path)}
        pk, seen = self.packet(root_path, self.folder / "world-packet")
        self.assertEqual(pk["scene_sha256"], tiers.critic_hash(root))
        self.assert_packet_blind(self.folder / "world-packet", "SECRET-ROOT-ROUND", "SECRET-ROOT-NEXT",
                                 "SECRET-NESTED-ROUND", "SECRET-NESTED-NEXT", "SECRET-CHILD-ROUND", "SECRET-CHILD-NEXT")
        # Sidecar edits cannot alter even the compiled hashes embedded in a blind render.
        for path in (self.path, nested_path, root_path):
            self.sidecar(path, "SECRET-SECOND-TIMELINE")
        pk2, seen2 = self.packet(root_path, self.folder / "world-packet2")
        self.assertEqual(pk2, pk)
        self.assertEqual(seen2["geometry"], seen["geometry"])
        for path, content in sources.items():
            self.assertEqual(path.read_bytes(), content)

    def test_legacy_state_fallback_build_and_export(self):
        rounds.history_path(self.path).unlink()
        # Legacy fallback is adjacent and must name the exact file, not an unrelated scene.
        st = rounds.state(self.run_dir)
        st["scene"] = self.path.name
        self.write(self.folder / rounds.STATE, st)
        # Its run is still running, so the masterpiece gate says NOT FINISHED (exit 3) after writing the build.
        self.cli("build", self.path, "--out", self.folder / "legacy", code=rounds.GATE_EXIT)
        glb = self.folder / "legacy.glb"
        self.cli("export", self.path, "--out", glb)
        self.assertEqual(self.root_metadata(glb)["rounds"], self.expected)
        self.assertFalse(rounds.history_path(self.path).exists())

    def test_invalid_sidecar_is_normal_cli_diagnostic_for_scene_and_world(self):
        root_path = self.folder / "world.json"
        self.write(root_path, {"format": "construct-world", "version": 1, "id": "world", "title": "World",
                               "placements": [{"id": "child", "construct": "scene.json"}]})
        rounds.history_path(self.path).write_text("{broken")
        for path in (self.path, root_path):
            for command in ("build", "export"):
                with self.subTest(path=path.name, command=command):
                    out = self.folder / ("bad.glb" if command == "export" else "bad-build")
                    result = self.cli(command, path, "--out", out, code=1)
                    self.assertIn("round history", result.stderr)
        with self.assertRaisesRegex(critic.CriticError, "round history"):
            self.packet(self.path, self.folder / "bad-packet")
        rounds.history_path(self.path).unlink()
        rounds.history_path(root_path).mkdir()  # unreadable sidecar, not malformed JSON
        result = self.cli("build", root_path, "--out", self.folder / "unreadable", code=1)
        self.assertIn("round history", result.stderr)
        report = world.check(root_path)
        self.assertFalse(report["ok"])
        self.assertIn("round history", report["diagnostics"][0]["message"])

    def test_extend_cli_prints_legacy_floor_reason_and_keeps_limits(self):
        st = rounds.state(self.run_dir)
        st.update(status="stopped", stop="2 rounds in a row did not beat round 1", no_gain=2,
                  round=4, active_seconds=600, critic_seconds=1200)
        rounds._save(self.run_dir, rounds.STATE, st)
        result = self.cli("rounds", "extend", "30", "--dir", self.run_dir)
        self.assertIn("Resumed legacy no-gain stop below the masterpiece floor", result.stdout)
        self.assertIn("proportions", result.stdout)
        self.assertIn("round cap and time ceiling still apply", result.stdout)
        resumed = rounds.state(self.run_dir)
        self.assertEqual(resumed["status"], "running")
        self.assertEqual(resumed["max_rounds"], st["max_rounds"])
        self.assertEqual(resumed["limit_seconds"], st["limit_seconds"] + 1800)


if __name__ == "__main__":
    unittest.main()
