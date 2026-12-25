#!/usr/bin/env python3
"""Unit tests for blood_pip.py."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

import blood_pip


class WireDependencyTests(unittest.TestCase):
    def _write_manifest(self, tmp: Path, content: str) -> Path:
        manifest = tmp / "package.blood"
        manifest.write_text(content, encoding="utf-8")
        return manifest

    def test_insert_when_no_deps_field(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            m = self._write_manifest(
                Path(d),
                'Package {\n    name: "app"\n    version: "0.1.0"\n}\n',
            )
            res = blood_pip.wire_dependency(m, {"name": "alpha"}, "vendor/alpha")
            self.assertEqual(res, "wired into package.blood")
            txt = m.read_text(encoding="utf-8")
            self.assertIn('Dep { name: "alpha", source: .Path { path: "vendor/alpha" } }', txt)

    def test_insert_into_empty_deps_array(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            m = self._write_manifest(
                Path(d),
                'Package {\n    name: "app"\n    deps: []\n}\n',
            )
            res = blood_pip.wire_dependency(m, {"name": "alpha"}, "vendor/alpha")
            self.assertEqual(res, "wired into package.blood")
            txt = m.read_text(encoding="utf-8")
            self.assertIn('deps: [\n        Dep { name: "alpha"', txt)

    def test_multi_package_commas_and_no_trailing_comma_input(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            m = self._write_manifest(
                Path(d),
                'Package {\n    name: "app"\n    deps: [ Dep { name: "alpha", source: .Path { path: "vendor/alpha" } } ]\n}\n',
            )
            res = blood_pip.wire_dependency(m, {"name": "beta"}, "vendor/beta")
            self.assertEqual(res, "wired into package.blood")
            res2 = blood_pip.wire_dependency(m, {"name": "gamma"}, "vendor/gamma")
            self.assertEqual(res2, "wired into package.blood")
            txt = m.read_text(encoding="utf-8")
            self.assertIn('vendor/alpha" } },\n        Dep { name: "beta"', txt)
            self.assertIn('vendor/beta" } },\n        Dep { name: "gamma"', txt)
            # Re-wiring existing entry is idempotent
            self.assertEqual(
                blood_pip.wire_dependency(m, {"name": "beta"}, "vendor/beta"),
                "already wired",
            )

    def test_comment_does_not_trigger_false_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            m = self._write_manifest(
                Path(d),
                'Package {\n    name: "app"\n    // Dep { name: "alpha" } commented out\n}\n',
            )
            res = blood_pip.wire_dependency(m, {"name": "alpha"}, "vendor/alpha")
            self.assertEqual(res, "wired into package.blood")
            self.assertEqual(
                blood_pip.wire_dependency(m, {"name": "alpha"}, "vendor/alpha"),
                "already wired",
            )

    def test_unwire_preserves_remaining_and_clears_to_empty(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            m = self._write_manifest(
                Path(d),
                'Package {\n    name: "app"\n}\n',
            )
            blood_pip.wire_dependency(m, {"name": "alpha"}, "vendor/alpha")
            blood_pip.wire_dependency(m, {"name": "beta"}, "vendor/beta")
            blood_pip.wire_dependency(m, {"name": "gamma"}, "vendor/gamma")

            self.assertEqual(blood_pip.unwire_dependency(m, "beta"), "removed from package.blood")
            txt = m.read_text(encoding="utf-8")
            self.assertIn('"alpha"', txt)
            self.assertNotIn('"beta"', txt)
            self.assertIn('"gamma"', txt)

            blood_pip.unwire_dependency(m, "alpha")
            blood_pip.unwire_dependency(m, "gamma")
            self.assertIn("deps: []", m.read_text(encoding="utf-8"))
            self.assertEqual(blood_pip.unwire_dependency(m, "gamma"), "not in package.blood")

    def test_negative_malformed_manifest_and_missing_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            bad = self._write_manifest(tmp, 'Package {\n    name: "broken"\n    deps: [\n')
            with self.assertRaises(ValueError):
                blood_pip.wire_dependency(bad, {"name": "alpha"}, "vendor/alpha")

            valid = self._write_manifest(tmp, 'Package {\n    name: "app"\n}\n')
            self.assertEqual(
                blood_pip.main(["uninstall", "never_installed", "--target", str(tmp)]),
                1,
            )


class LifecycleTests(unittest.TestCase):
    def _setup_env(self, root: Path) -> tuple[Path, Path]:
        pkg_dir = root / "demo-pkg"
        pkg_dir.mkdir()
        (pkg_dir / "package.blood").write_text(
            'Package {\n    name: "demo_pkg"\n    version: "0.1.0"\n}\n',
            encoding="utf-8",
        )
        (pkg_dir / "lib.blood").write_text("namespace demo_pkg\n", encoding="utf-8")
        # Binary/media assets must be preserved on install.
        (pkg_dir / "sprite.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
        (pkg_dir / "mesh.obj").write_text("v 0 0 0\n", encoding="utf-8")
        (pkg_dir / "tex.ppm").write_bytes(b"P6\n1 1\n255\n\x01\x02\x03")

        index_path = root / "index.json"
        index_path.write_text(
            json.dumps({
                "index_version": 2,
                "packages": [{
                    "name": "demo_pkg",
                    "folder": "demo-pkg",
                    "version": "0.1.0",
                    "description": "demo",
                    "path": "demo-pkg",
                }],
            }),
            encoding="utf-8",
        )

        app_dir = root / "app"
        app_dir.mkdir()
        (app_dir / "package.blood").write_text(
            'Package {\n    name: "app"\n    version: "0.1.0"\n}\n',
            encoding="utf-8",
        )
        return index_path, app_dir

    def test_install_preserves_assets_lockfile_verify_update_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            index_path, app_dir = self._setup_env(root)
            old_env = os.environ.get("BLOOD_PIP_INDEX")
            os.environ["BLOOD_PIP_INDEX"] = str(index_path)
            try:
                # 1. Install
                self.assertEqual(
                    blood_pip.main(["install", "demo_pkg", "--target", str(app_dir)]),
                    0,
                )
                vendor_dir = app_dir / "vendor" / "demo-pkg"
                self.assertTrue((vendor_dir / "sprite.png").exists())
                self.assertTrue((vendor_dir / "mesh.obj").exists())
                self.assertTrue((vendor_dir / "tex.ppm").exists())
                self.assertTrue((app_dir / "workspace.blood").exists())
                self.assertTrue((app_dir / blood_pip.LOCKFILE_NAME).exists())

                # 2. Verify passes initially
                self.assertEqual(blood_pip.main(["verify", "--target", str(app_dir)]), 0)

                # 3. Tamper detection works
                (vendor_dir / "lib.blood").write_text("namespace demo_pkg // tampered\n", encoding="utf-8")
                self.assertEqual(blood_pip.main(["verify", "--target", str(app_dir)]), 1)

                # 4. Update restores clean copy & passes verify
                self.assertEqual(blood_pip.main(["update", "demo_pkg", "--target", str(app_dir)]), 0)
                self.assertEqual(blood_pip.main(["verify", "--target", str(app_dir)]), 0)

                # 5. Update when source changes updates digest
                (root / "demo-pkg" / "lib.blood").write_text("namespace demo_pkg // v2\n", encoding="utf-8")
                self.assertEqual(blood_pip.main(["update", "--target", str(app_dir)]), 0)
                self.assertIn("v2", (vendor_dir / "lib.blood").read_text(encoding="utf-8"))

                # 6. Install with bad --sha256 fails closed
                self.assertEqual(
                    blood_pip.main([
                        "install", "demo_pkg", "--target", str(app_dir), "--sha256", "0" * 64
                    ]),
                    1,
                )

                # 7. Uninstall removes folder, dep, and lockfile entry
                self.assertEqual(
                    blood_pip.main(["uninstall", "demo_pkg", "--target", str(app_dir)]),
                    0,
                )
                self.assertFalse(vendor_dir.exists())
                self.assertIn("deps: []", (app_dir / "package.blood").read_text(encoding="utf-8"))
                lock = json.loads((app_dir / blood_pip.LOCKFILE_NAME).read_text(encoding="utf-8"))
                self.assertEqual(lock["packages"], {})
            finally:
                if old_env is None:
                    os.environ.pop("BLOOD_PIP_INDEX", None)
                else:
                    os.environ["BLOOD_PIP_INDEX"] = old_env

    def test_blood_version_resolution_and_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for ver in ("0.0.21", "0.0.22"):
                vdir = root / f"pkg-{ver}"
                vdir.mkdir()
                (vdir / "package.blood").write_text(
                    'Package {\n    name: "mv_pkg"\n    version: "0.1.0"\n}\n',
                    encoding="utf-8",
                )
                (vdir / "lib.blood").write_text(
                    f"namespace mv_pkg // {ver}\n",
                    encoding="utf-8",
                )
            index_path = root / "index.json"
            index_path.write_text(
                json.dumps({
                    "index_version": 3,
                    "packages": [{
                        "name": "mv_pkg",
                        "folder": "mv-pkg",
                        "version": "0.1.0",
                        "description": "multi-version demo",
                        "path": "pkg-0.0.22",
                        "blood_versions": {
                            "0.0.21": {"tag": "v0.1.0-blood0.0.21", "path": "pkg-0.0.21"},
                            "0.0.22": {"tag": "v0.1.0-blood0.0.22", "path": "pkg-0.0.22"},
                        },
                    }],
                }),
                encoding="utf-8",
            )
            app_dir = root / "app"
            app_dir.mkdir()
            (app_dir / "package.blood").write_text(
                'Package {\n    name: "app"\n    version: "0.1.0"\n}\n',
                encoding="utf-8",
            )
            old_env = os.environ.get("BLOOD_PIP_INDEX")
            os.environ["BLOOD_PIP_INDEX"] = str(index_path)
            try:
                # Explicit 0.0.21 picks pkg-0.0.21 and records tag in lockfile
                self.assertEqual(
                    blood_pip.main(["install", "mv_pkg", "--target", str(app_dir), "--blood-version", "0.0.21"]),
                    0,
                )
                self.assertIn("0.0.21", (app_dir / "vendor" / "mv-pkg" / "lib.blood").read_text(encoding="utf-8"))
                lock = json.loads((app_dir / blood_pip.LOCKFILE_NAME).read_text(encoding="utf-8"))
                self.assertEqual(lock["packages"]["mv_pkg"]["blood_version"], "0.0.21")
                self.assertEqual(lock["packages"]["mv_pkg"]["tag"], "v0.1.0-blood0.0.21")

                # Explicit unsupported version fails closed
                self.assertEqual(
                    blood_pip.main(["install", "mv_pkg", "--target", str(app_dir), "--blood-version", "0.9.99"]),
                    1,
                )

                # Explicit upgrade to 0.0.22 swaps source cleanly
                self.assertEqual(
                    blood_pip.main(["update", "mv_pkg", "--target", str(app_dir), "--blood-version", "0.0.22"]),
                    0,
                )
                self.assertIn("0.0.22", (app_dir / "vendor" / "mv-pkg" / "lib.blood").read_text(encoding="utf-8"))
                lock2 = json.loads((app_dir / blood_pip.LOCKFILE_NAME).read_text(encoding="utf-8"))
                self.assertEqual(lock2["packages"]["mv_pkg"]["blood_version"], "0.0.22")
                self.assertEqual(lock2["packages"]["mv_pkg"]["tag"], "v0.1.0-blood0.0.22")
            finally:
                if old_env is None:
                    os.environ.pop("BLOOD_PIP_INDEX", None)
                else:
                    os.environ["BLOOD_PIP_INDEX"] = old_env


if __name__ == "__main__":
    unittest.main()
