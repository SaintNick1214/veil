"""Offline release validation for the standard publisher-independent packages."""

import hashlib
import json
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
        # The default and the published 0.5.2 command must be identical.
        subprocess.run([sys.executable, BUILD, a], check=True)
        subprocess.run([sys.executable, BUILD, b, "--standard"], check=True)
        checksums = []
        for name, ext in [("chrome", "zip"), ("firefox", "xpi")]:
            path = a / f"VEIL-0.5.2-{name}-review.{ext}"
            assert list(a.glob("*." + ext)) == [path]
            assert path.read_bytes() == (b / path.name).read_bytes()
            checksums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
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
                assert manifest["version"] == "0.5.2"
                player = z.read("player.html").decode()
                assert "0.5.2</footer>" in player
                assert "Grant link or viewing key" in player
                assert player.index("access.js") < player.index("device.js")
                assert player.index("grid-records.js") < player.index("grid-reader.js")
                if name == "firefox":
                    gecko = manifest["browser_specific_settings"]["gecko"]
                    assert gecko["id"] == "private-player@veil.invalid"
                    assert gecko["strict_min_version"] == "142.0"
                assert {
                    f"grid-{name}.js"
                    for name in ("rows", "frames", "records", "reader", "repair")
                } <= set(z.namelist())
                assert not manifest.get("host_permissions")
                assert not manifest.get("content_scripts")
                assert set(manifest["permissions"]) == {
                    "activeTab",
                    "scripting",
                    "storage",
                }
                assert manifest["optional_host_permissions"] == [
                    "https://*/*", "http://127.0.0.1/*", "http://localhost/*"
                ]
                assert manifest["web_accessible_resources"] == [
                    {"resources": ["surface.html"], "matches": ["https://*/*"]}
                ]
                csp = manifest["content_security_policy"]["extension_pages"]
                assert "script-src 'self';" in csp and "unsafe-" not in csp
                assert "connect-src https: http://127.0.0.1:* http://localhost:*;" in csp
                assert "http:" not in csp.replace("http://127.0.0.1:* http://localhost:*", "")
                assert "access.js" in z.namelist()
            print(
                name, "PASS reproducible archive with no deployment or granted origins"
            )
        for directory in (a, b):
            assert (directory / "SHA256SUMS.txt").read_text().splitlines() == checksums
        subprocess.run(
            ["node", ROOT / "tests/plex_adapter.mjs", a / "chrome", a / "firefox"],
            check=True,
        )
        # Do not silently accept an old deployment command and ship a
        # package with very different permissions from what its owner expects.
        for options in (
            ["--storage-origin", "https://store.example"],
            ["--standard", "--issuer", "https://owner.example"],
            ["--surface", "https://video.example", "https://video.example"],
            ["--issuer-pairings"], ["--jellyfin-map", "mapping.json"],
            ["--rendered-test"], ["--progressive-test"],
        ):
            target = Path(tmp) / "invalid"
            invalid = subprocess.run(
                [sys.executable, BUILD, target, *options],
                stderr=subprocess.PIPE, check=False,
            )
            assert invalid.returncode == 2 and not target.exists()


if __name__ == "__main__":
    verify()
