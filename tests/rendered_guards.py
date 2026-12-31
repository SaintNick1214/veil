"""Timing, packet recovery and browser boundaries for the standard player."""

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

    def test_frame_modules_stay_local(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "standard"
            build(out)
            for archive in [*out.glob("*.xpi"), *out.glob("*.zip")]:
                with self.subTest(archive=archive.name), zipfile.ZipFile(archive) as package:
                    for module in ("frames", "rows", "reader", "records", "repair", "panels"):
                        code = package.read(f"grid-{module}.js").decode()
                        for capability in (
                            "getDisplayMedia", "captureStream(", "captureVisibleTab",
                            "webRequest.", "fetch(", "XMLHttpRequest", "window.postMessage", "eval(",
                        ):
                            self.assertNotIn(capability, code)


if __name__ == "__main__":
    unittest.main()
