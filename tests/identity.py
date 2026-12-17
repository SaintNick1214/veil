"""Check the release metadata, displayed identity and retained public interfaces.

Run with Python 3.12 from a source checkout after installing the JavaScript
dependencies. Browser and two-version recovery checks live in upgrade.py.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SVG = "{http://www.w3.org/2000/svg}"


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


class Identity(unittest.TestCase):
    def test_version_and_alias(self):
        package = json.loads(text("package.json"))
        lock = json.loads(text("package-lock.json"))
        self.assertTrue(package["private"])
        self.assertEqual(package["name"], "odrm-comparator")
        version = package["version"]
        for item in lock, lock["packages"][""]:
            self.assertEqual(item["name"], package["name"])
            self.assertEqual(item["version"], version)
        project = tomllib.loads(text("pyproject.toml"))["project"]
        self.assertEqual(project["name"], "odrm-local")
        self.assertEqual(project["version"], version.replace("-rc.", "rc"))
        for script in ("odrm", "veil-media"):
            self.assertEqual(project["scripts"][script], "odrm.__main__:main")
        for args in (["-m", "odrm"], ["portable.py"]):
            output = subprocess.check_output(
                [sys.executable, "-B", *args, "--version"], cwd=ROOT, text=True
            )
            self.assertEqual(output.strip(), "VEIL " + version)
        for page in (
            "static/index.html",
            "packaging/START.txt",
            "packaging/PORTABLE.md",
        ):
            self.assertIn(version, text(page))

    def test_editable_art(self):
        self.assertEqual(text("brand/veil-on-dark.svg"), text("static/veil.svg"))
        self.assertEqual(text("brand/app-icon.svg"), text("static/mark.svg"))
        for svg in (ROOT / "brand").glob("*.svg"):
            root = ElementTree.parse(svg).getroot()
            self.assertEqual(root.tag, SVG + "svg")
            self.assertIn("viewBox", root.attrib)
            self.assertIsNotNone(root.find(".//" + SVG + "path"))
            for node in root.iter():
                self.assertNotIn(
                    node.tag,
                    [SVG + kind for kind in ("image", "script", "foreignObject")],
                )
                for name, val in node.attrib.items():
                    self.assertFalse(name.lower().startswith("on"))
                    if name.endswith("href"):
                        self.assertTrue(val.startswith("#"))
        self.assertEqual(
            ElementTree.parse(ROOT / "brand/app-icon.svg").getroot().get("viewBox"),
            "0 0 16 16",
        )

    def test_recipient_build(self):
        with tempfile.TemporaryDirectory() as folder:
            watch = Path(folder) / "watch"
            subprocess.run(
                [sys.executable, "-B", "viewer/build.py", watch],
                check=True,
                cwd=ROOT,
                capture_output=True,
            )
            html = (watch / "index.html").read_text(encoding="utf-8")
            self.assertIn("VEIL", html)
            self.assertIn("script-src 'self'", html)
            self.assertNotIn("admin", html.lower())
            self.assertNotIn("openSettings", html)
            for file in ("mark.svg", "veil.svg"):
                self.assertIn('"/' + file + '"', html)
                self.assertEqual(
                    (watch / file).read_bytes(), (ROOT / "static" / file).read_bytes()
                )
            for blocked in (
                "admin",
                "keys.js",
                "app.js",
                "settings.js",
                "vault.js",
                "share.js",
                "mux-source.js",
            ):
                self.assertFalse((watch / blocked).exists())

    def test_existing_identifiers(self):
        for token in (
            "O-DRM/4/",
            "O-DRM/key/1",
            "odrm-stream-connection-1",
            "odrm-admin-1",
        ):
            self.assertIn(token, text("static/keys.js"))
        self.assertIn("odrm-keys", text("static/vault.js"))
        self.assertIn("#watch=", text("static/viewer-core.js"))
        self.assertIn("#odrm=", text("viewer/bytes.js"))
        self.assertIn("ODRK2", text("viewer/bytes.js"))
        plugin = text("integrations/jellyfin/Watch.cs")
        self.assertIn("5934825c-d83b-446a-b5bd-cf1902a7dbe1", plugin)
        self.assertIn("VEIL Watch", plugin)
        hook = json.loads(text("integrations/hooks/nzbget/manifest.json"))
        self.assertEqual((hook["name"], hook["main"]), ("OdrmQueue", "odrm.sh"))
        if os.name == "posix":
            for f in ("Start O-DRM.command", "Start VEIL.command"):
                self.assertTrue(
                    os.access(ROOT / f, os.X_OK), f + " needs execute permission"
                )


if __name__ == "__main__":
    unittest.main()
