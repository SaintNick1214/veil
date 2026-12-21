"""Offline release validation for the standard publisher-independent packages."""

import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "integrations/browser-extension/build.py"


def verify():
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "first", Path(tmp) / "repeat"
        for out in (a, b):
            subprocess.run([sys.executable, BUILD, out, "--standard"], check=True)
        for name, ext in [("chrome", "zip"), ("firefox", "xpi")]:
            path = next(a.glob("*." + ext))
            assert path.read_bytes() == (b / path.name).read_bytes()
            with zipfile.ZipFile(path) as z:
                assert z.testzip() is None
                assert set(z.namelist()) == {
                    p.relative_to(a / name).as_posix()
                    for p in (a / name).rglob("*")
                    if p.is_file()
                }
                for item in z.namelist():
                    assert not item.startswith(("/", "_")) and ".." not in item.split(
                        "/"
                    )
                    assert z.read(item) == (a / name / item).read_bytes()
                settings = z.read("origins.js")
                assert settings.count(b"Object.freeze([])") == 2
                assert b"://" not in settings
                config = json.loads(
                    z.read("media-origin.js").split(b"=", 1)[1].strip().rstrip(b";")
                )
                assert config == {
                    "store": None,
                    "surfaces": {},
                    "jellyfin": {},
                    "pairings": True,
                    "standard": True,
                    "rendered": True,
                    "progressive": True,
                }
                manifest = json.loads(z.read("manifest.json"))
                assert manifest["version"] == "0.5.6"
                assert {
                    f"grid-{name}.js"
                    for name in ("rows", "frames", "records", "reader", "repair")
                } <= set(z.namelist())
                websites = ["http://*/*", "https://*/*"]
                assert manifest["host_permissions"] == websites
                assert "optional_host_permissions" not in manifest
                assert set(manifest["permissions"]) == {"scripting", "storage"}
                scripts = [
                    "media-origin.js",
                    "detect.js",
                    "grid-rows.js",
                    "grid-repair.js",
                    "grid-frames.js",
                    "placement.js",
                    "observe.js",
                ]
                assert manifest["content_scripts"] == [
                    {
                        "matches": websites,
                        "js": scripts,
                        "run_at": "document_start",
                        "all_frames": False,
                    }
                ]
                assert set(scripts) <= set(z.namelist())
                assert manifest["web_accessible_resources"] == [
                    {"resources": ["surface.html"], "matches": websites}
                ]
                csp = manifest["content_security_policy"]["extension_pages"]
                assert "script-src 'self';" in csp and "unsafe-" not in csp
                assert (
                    "connect-src https: http://127.0.0.1:* http://localhost:*;" in csp
                )
                assert "frame-ancestors http: https:" in csp
                assert "access.js" in z.namelist()
            print(
                name,
                "PASS reproducible archive, all HTTP(S) sites and no embedded deployment",
            )
        subprocess.run(
            ["node", ROOT / "tests/plex_adapter.mjs", a / "chrome", a / "firefox"],
            check=True,
        )
        subprocess.run(
            ["node", ROOT / "tests/rendered_repeats.mjs", a / "chrome", a / "firefox"],
            check=True,
            cwd=ROOT,
            env={**os.environ, "PYTHON": sys.executable},
        )
        invalid = subprocess.run(
            [
                sys.executable,
                BUILD,
                Path(tmp) / "invalid",
                "--standard",
                "--issuer",
                "https://owner.example",
            ],
            stderr=subprocess.PIPE,
            check=False,
        )
        assert invalid.returncode and not (Path(tmp) / "invalid").exists()


if __name__ == "__main__":
    verify()
