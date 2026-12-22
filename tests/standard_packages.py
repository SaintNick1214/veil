"""Offline release validation for the standard publisher-independent packages."""

import hashlib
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
        # The default and the documented review command must be identical.
        subprocess.run([sys.executable, BUILD, a], check=True)
        subprocess.run([sys.executable, BUILD, b, "--standard"], check=True)
        checksums = []
        for name, ext in [("chrome", "zip"), ("firefox", "xpi")]:
            path = a / f"VEIL-0.5.6.2-{name}-review.{ext}"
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
                assert manifest["version"] == "0.5.6.2"
                assert not {"options_ui", "options_page"}.intersection(manifest)
                assert not {"player.html", "welcome.js"}.intersection(z.namelist())
                assert manifest["action"]["default_popup"] == "popup.html"
                popup = z.read("popup.html").decode()
                assert "0.5.6.2</footer>" in popup
                assert "Grant link or viewing key" in popup
                assert 'id="allow-websites"' in popup
                assert popup.index("access.js") < popup.index("device.js")
                assert {"manrope.woff2", "manrope-license.txt", "veil.svg"} <= set(z.namelist())
                background_file = f"background-{manifest['version']}.mjs"
                background = {"type": "module"}
                if name == "chrome":
                    background["service_worker"] = background_file
                else:
                    background["scripts"] = [background_file]
                assert manifest["background"] == background
                module = z.read(background_file)
                assert module.index(z.read("grid-records.js")) < module.index(z.read("grid-reader.js"))
                for script in [module, z.read("popup.js"), z.read("vault-ui.js")]:
                    assert b"openOptionsPage" not in script and b"tabs.create" not in script
                subprocess.run(["node", "--check", a / name / background_file], check=True)
                if name == "firefox":
                    gecko = manifest["browser_specific_settings"]["gecko"]
                    assert gecko["id"] == "private-player@veil.invalid"
                    assert gecko["strict_min_version"] == "142.0"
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
        for directory in (a, b):
            assert (directory / "SHA256SUMS.txt").read_text().splitlines() == checksums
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
