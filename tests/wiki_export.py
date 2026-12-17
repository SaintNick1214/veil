"""Offline checks for the guide index, navigation, images and native Wiki export."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPORTER = ROOT / "deploy" / "wiki.py"


def run_export(script, dest, *options):
    return subprocess.run(
        [sys.executable, "-B", script, dest, *options],
        capture_output=True,
        check=False,
        text=True,
        timeout=15,
    )


class WikiExport(unittest.TestCase):
    def test_real_guides(self):
        src = ROOT / "docs" / "wiki"
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "wiki"
            result = run_export(EXPORTER, dest)
            self.assertEqual(result.returncode, 0, result.stderr)
            expected = {x.name for x in src.glob("*.md")} - {"README.md"}
            self.assertEqual(
                {x.name for x in dest.glob("*.md")}, expected | {"Home.md"}
            )
            self.assertIn("_Sidebar.md", expected)
            self.assertIn("_Footer.md", expected)
            for page in dest.glob("*.md"):
                text = page.read_text(encoding="utf-8")
                self.assertNotRegex(text, r"\]\((?!#|https?://)")
            images = {p.name: p.read_bytes() for p in (src / "images").glob("*.png")}
            self.assertTrue(images)
            self.assertEqual(
                images, {p.name: p.read_bytes() for p in (dest / "images").glob("*")}
            )
            # A repeated invocation must not replace edited pages.
            index = dest / "Home.md"
            index.write_text("keep this", encoding="utf-8")
            self.assertNotEqual(run_export(EXPORTER, dest).returncode, 0)
            self.assertEqual(index.read_text(encoding="utf-8"), "keep this")

    def test_release_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "wiki"
            for value in ("main", "v6.1", "../v6.1.0", "v6.1.0?next=other", ""):
                with self.subTest(value=value):
                    result = run_export(EXPORTER, dest, "--release", value)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(dest.exists())
            result = run_export(EXPORTER, dest, "--release", "v6.1.0")
            self.assertEqual(result.returncode, 0, result.stderr)
            prefix = "https://github.com/SaintNick1214/veil/blob/v6.1.0/"
            footer = (dest / "_Footer.md").read_text(encoding="utf-8")
            for filename in ("LICENSE", "COMMERCIAL.md", "THIRD_PARTY.md"):
                self.assertIn(prefix + filename + ")", footer)
            for page in dest.glob("*.md"):
                text = page.read_text(encoding="utf-8")
                self.assertNotIn("/veil/blob/main/", text)
                self.assertNotIn("/veil/blob/v6.1.0/docs/wiki/", text)

    def test_guide_sections(self):
        # The guides use simple ATX section titles. Check local references
        # before they are rewritten as absolute Wiki and repository links.
        for page in (ROOT / "docs/wiki").glob("*.md"):
            text = page.read_text(encoding="utf-8")
            for path, section in re.findall(r"\]\(([^):\s#]*\.md)#([^)]+)\)", text):
                target = (page.parent / path).resolve()
                self.assertTrue(target.is_relative_to(ROOT))
                headings = re.findall(
                    r"^#{1,6} +(.+)$", target.read_text(encoding="utf-8"), re.M
                )
                anchors = {
                    re.sub(r"[^\w -]", "", title.lower()).strip().replace(" ", "-")
                    for title in headings
                }
                with self.subTest(page=page.name, target=path, section=section):
                    self.assertIn(section, anchors)

    def test_isolated_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            script = base / "deploy/wiki.py"
            script.parent.mkdir()
            shutil.copyfile(EXPORTER, script)
            source = base / "docs/wiki"
            source.mkdir(parents=True)
            for name, body in {
                "README.md": "[Intro](Intro.md#start)",
                "_Sidebar.md": "[Home](README.md) [Intro](Intro.md)",
                "_Footer.md": "[Home](README.md)",
                "Intro.md": "## Start\n[More](../examples.md#first) [Build](../../README.md#build)",
                "../../README.md": "## Build",
                "../examples.md": "## First",
            }.items():
                (source / name).write_text(body, encoding="utf-8")
            dest = base / "wiki"
            result = run_export(script, dest)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(
                "/wiki/Intro#start)", (dest / "Home.md").read_text(encoding="utf-8")
            )
            self.assertIn(
                "/blob/main/docs/examples.md#first)",
                (dest / "Intro.md").read_text(encoding="utf-8"),
            )
            self.assertIn(
                "https://github.com/SaintNick1214/veil/blob/main/README.md#build)",
                (dest / "Intro.md").read_text(encoding="utf-8"),
            )
            self.assertNotEqual(run_export(script, source / "output").returncode, 0)
            for name, text in [
                ("_Sidebar.md", "[Home](README.md)"),
                ("README.md", "Missing the introduction"),
                ("Intro.md", "[Missing](Absent.md)"),
                ("Intro.md", "![Missing](images/sample.png)"),
                ("Intro.md", "[Outside](../../examples.md)"),
                ("Intro.md", "[Outside](../../docs/../README.md)"),
                ("Intro.md", "[Outside](../../../README.md)"),
                ("Intro.md", "[Missing](../../tests/deleted.py)"),
                ("Intro.md", "[Secret](../../.env)"),
            ]:
                with self.subTest(name=name, body=text):
                    page = source / name
                    before = page.read_bytes()
                    page.write_text(text, encoding="utf-8")
                    attempt = base / "invalid"
                    self.assertNotEqual(run_export(script, attempt).returncode, 0)
                    self.assertFalse(attempt.exists())
                    page.write_bytes(before)


if __name__ == "__main__":
    unittest.main()
