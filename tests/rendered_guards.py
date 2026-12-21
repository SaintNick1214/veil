"""Security and packaging boundaries for the private optical playback lab."""

import argparse
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "integrations/browser-extension"
sys.path[:0] = [str(EXT), str(ROOT)]
from build import build  # noqa: E402

STORE = "http://127.0.0.1:31911"
ISSUER = "http://127.0.0.1:31912"
PAGES = [STORE, "http://127.0.0.1:31913", "http://127.0.0.1:31914"]


class Guards(unittest.TestCase):
    def test_clock_matching_bounds(self):
        from odrm.files import Invalid
        from owner_media import presentation

        self.assertEqual(presentation(120, 10, 240000), (7200, 1))
        self.assertEqual(presentation(60, 10, 34000), (2040, 0))
        for ms in (None, 0, -1, True, 2**53, 1):
            with self.subTest(ms=ms), self.assertRaises(Invalid):
                presentation(120, 10, ms)
        # A short original may need more than 30 frames/s. No frame
        # may be dropped to meet the host clock.
        self.assertEqual(presentation(42, 2, 35001), (1092, 0))
        self.assertEqual(presentation(60, 10, 68000), (2040, 0))
        self.assertEqual(presentation(3, 10, 14400), (432, 4))

    def test_timed_export_preserves_grid_packets(self):
        import transport
        from owner_media import (
            ENVELOPE,
            MAGIC,
            GROUP,
            LARGE_GROUP,
            WIDTH,
            LARGE_WIDTH,
            REPAIR,
            LARGE_REPAIR,
            carrier,
        )

        if not transport.grid_available() or not shutil.which("ffprobe"):
            self.skipTest("Build Grid and install FFmpeg to test presentation timing.")
        for size, ms, dual in ((420000, 4217, False), (21652, 14400, True)):
            with self.subTest(duration=ms), tempfile.TemporaryDirectory() as temp:
                folder = Path(temp)
                src = folder / "payload"
                result = folder / "clock.mp4"
                body = secrets.token_bytes(size)
                src.write_bytes(body)
                carrier(src, result, large_cells=dual, playback_ms=ms)
                info = json.loads(
                    subprocess.check_output(
                        [
                            "ffprobe",
                            "-v",
                            "error",
                            "-show_entries",
                            "format=duration:stream=codec_type",
                            "-of",
                            "json",
                            result,
                        ]
                    )
                )
                self.assertEqual(info["streams"], [{"codec_type": "video"}])
                self.assertAlmostEqual(
                    float(info["format"]["duration"]), ms / 1000, delta=0.012
                )
                group = LARGE_GROUP if dual else GROUP
                groups = (size + ENVELOPE.size + group - 1) // group
                report, data = transport.extract(
                    result,
                    1920,
                    1080,
                    groups,
                    (WIDTH, LARGE_WIDTH if dual else 0),
                    lambda _: None,
                    repair=LARGE_REPAIR if dual else REPAIR,
                )
                for label in ("main", "base") if dual else ("main",):
                    layer = report["layers"][label]
                    self.assertEqual(layer["blocks"], groups)
                    start = layer["offset"]
                    payload = data[start : start + layer["length"]]
                    self.assertEqual(ENVELOPE.unpack_from(payload), (MAGIC, size))
                    self.assertEqual(
                        payload[ENVELOPE.size : ENVELOPE.size + size], body
                    )
                    self.assertFalse(any(payload[ENVELOPE.size + size :]))

    def test_narrow_build(self):
        pairs = [(o, o) for o in PAGES]
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "lab"
            build(
                directory, STORE, [ISSUER], pairs, issuer_pairings=True, rendered=True
            )
            for browser, ext in (("chrome", "zip"), ("firefox", "xpi")):
                with zipfile.ZipFile(next(directory.glob("*." + ext))) as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertEqual(
                        set(archive.namelist()),
                        {
                            p.relative_to(directory / browser).as_posix()
                            for p in (directory / browser).rglob("*")
                            if p.is_file()
                        },
                    )
                    for name in archive.namelist():
                        self.assertEqual(
                            archive.read(name),
                            (directory / browser / name).read_bytes(),
                        )
                    manifest = json.loads(archive.read("manifest.json"))
                    self.assertEqual(manifest["manifest_version"], 3)
                    self.assertEqual(
                        set(manifest["permissions"]),
                        {"activeTab", "scripting", "storage"},
                    )
                    self.assertEqual(
                        manifest["host_permissions"], ["http://127.0.0.1/*"]
                    )
                    self.assertEqual(manifest["optional_host_permissions"], [])
                    self.assertEqual(
                        manifest["web_accessible_resources"],
                        [
                            {
                                "matches": ["http://127.0.0.1/*"],
                                "resources": ["surface.html"],
                            }
                        ],
                    )
                    csp = manifest["content_security_policy"]["extension_pages"]
                    self.assertIn(f"connect-src {ISSUER};", csp)
                    self.assertEqual(csp.split("frame-ancestors ", 1)[1].split(), PAGES)
                    source = archive.read("media-origin.js").decode()
                    config = json.loads(
                        source.split("=", 1)[1].strip().removesuffix(";")
                    )
                    self.assertTrue(config["rendered"])
                    self.assertEqual(config["jellyfin"], {})
                    self.assertEqual(
                        config["surfaces"], {site: [site] for site in PAGES}
                    )
                    for script in ("grid-frames.js", "grid-rows.js", "grid-reader.js"):
                        js = archive.read(script).decode()
                        for capability in (
                            "getDisplayMedia",
                            "captureStream(",
                            "captureVisibleTab",
                            "webRequest.",
                            "fetch(",
                            "XMLHttpRequest",
                            "window.postMessage",
                            "eval(",
                        ):
                            self.assertNotIn(capability, js)
                    if browser == "firefox":
                        self.assertEqual(
                            manifest["browser_specific_settings"]["gecko"]["id"],
                            "private-player@veil.invalid",
                        )

    def test_progressive_switch_adds_no_permissions(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            opts = {"issuer_pairings": True}
            pairs = [(o, o) for o in PAGES]
            with self.assertRaises(ValueError):
                build(
                    base / "unapproved",
                    STORE,
                    [ISSUER],
                    pairs,
                    progressive=True,
                    **opts,
                )
            self.assertFalse((base / "unapproved").exists())
            for mode in [False, True]:
                build(
                    base / str(mode),
                    STORE,
                    [ISSUER],
                    pairs,
                    rendered=True,
                    progressive=mode,
                    **opts,
                )
            for browser in ["chrome", "firefox"]:
                plain = base / "False" / browser
                records = base / "True" / browser
                before = json.loads((plain / "manifest.json").read_text())
                after = json.loads((records / "manifest.json").read_text())
                self.assertEqual(after["version"], "0.3.6")
                for field in ("name", "version"):
                    before.pop(field)
                    after.pop(field)
                self.assertEqual(before, after)
                self.assertFalse((plain / "grid-records.js").exists())
                self.assertNotIn("grid-records.js", (plain / "player.html").read_text())
                self.assertIn("grid-records.js", (records / "player.html").read_text())
                code = (records / "grid-records.js").read_text()
                for term in (
                    "getDisplayMedia",
                    "captureStream(",
                    "captureVisibleTab",
                    "webRequest.",
                    "fetch(",
                    "XMLHttpRequest",
                    "window.postMessage",
                    "eval(",
                ):
                    self.assertNotIn(term, code)

    def test_refuse_unapproved_inputs(self):
        invalid = [
            (STORE, [ISSUER], []),
            (STORE, [STORE], [(STORE, STORE)]),
            (STORE, [], [(STORE, STORE)]),
            (STORE, [ISSUER], [(STORE, PAGES[-1])]),
            (STORE, [ISSUER], [(STORE, STORE), (ISSUER, ISSUER)]),
            (STORE, [ISSUER], [(p, p) for p in PAGES + ["http://127.0.0.1:31915"]]),
            (STORE, ["https://issuer.example"], [(STORE, STORE)]),
        ]
        for site in [
            "https://www.youtube.com",
            "https://youtu.be",
            "https://app.plex.tv",
            "https://demo.example",
            "http://127.0.0.2:31913",
            "http://127.0.0.1:31913/path",
            "http://user@127.0.0.1:31913",
            "http://127.0.0.1:31913?value",
        ]:
            invalid.append((STORE, [ISSUER], [(STORE, STORE), (site, site)]))
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "no"
            for store, issuers, sites in invalid:
                with (
                    self.subTest(sites=sites),
                    self.assertRaises((ValueError, argparse.ArgumentTypeError)),
                ):
                    build(
                        output,
                        store,
                        issuers,
                        sites,
                        issuer_pairings=True,
                        rendered=True,
                    )
                self.assertFalse(output.exists())

    def test_explicit_switch(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "normal"
            build(out, STORE, [ISSUER], [(STORE, STORE)], issuer_pairings=True)
            for browser in ("chrome", "firefox"):
                self.assertFalse(list((out / browser).glob("grid-*.js")))
                self.assertNotIn(
                    "grid-reader.js", (out / browser / "player.html").read_text()
                )
                self.assertNotIn(
                    '"rendered": true', (out / browser / "origins.js").read_text()
                )


if __name__ == "__main__":
    unittest.main()
