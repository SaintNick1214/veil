"""Offline release validation for the standard publisher-independent packages."""

from codecs import BOM_UTF8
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


def verify_notices(z, version):
    license_text = z.read("VEIL-license.txt")
    scope = z.read("VEIL-scope.txt")
    template = (ROOT / "LICENSE").read_text(encoding="utf-8").encode("utf-8")
    body, separator, appendix = license_text.partition(b"\n## Release schedule\n\n")
    assert separator and appendix == scope
    assert body.startswith(BOM_UTF8 + template.split(b"This license is effective", 1)[0])
    assert body.endswith(template[template.index(b"Only the designated original portions"):])
    release = f"VEIL Browser Extension {version}".encode()
    assert release in body and scope.startswith(release + b" |")
    assert b"browser-extension-v" + version.encode() in body
    assert b"VEIL-scope.txt" in body and hashlib.sha256(scope).hexdigest().encode() in body
    assert all(ref not in license_text for ref in (b"6.2.0", b"COVERED.txt", b"/releases/tag/"))

    # Derive the source set independently from the actual archive members.
    # No repository-wide glob and no implicit claim on packaged dependencies.
    vendor = {
        "LICENSE-OpenH264.txt", "local-tables.mjs",
        "manrope.woff2", "manrope-license.txt", "sha2.js", "md.js", "u64.js",
        "utils.js", "sha256-license.txt", "mp4box.all.mjs", "styp-BbiO7KT1.mjs",
        "rolldown-runtime-CNh9ExCG.mjs", "mp4-license.txt",
    }
    generated = {
        "manifest.json", "origins.js", "media-origin.js", "grid-rows.js", "local-fec.mjs",
        f"background-{version}.mjs",
    }
    notices = {"VEIL-license.txt", "VEIL-scope.txt", "notices.txt"}
    members = set(z.namelist())
    assert vendor | generated | notices <= members
    assert z.read("notices.txt") == BOM_UTF8 + (ROOT / "THIRD_PARTY.md").read_bytes()
    cisco = (ROOT / "grid/LICENSE-OpenH264.txt").read_bytes()
    assert z.read("LICENSE-OpenH264.txt") == cisco
    assert cisco.rstrip() in z.read("local-tables.mjs")
    assert b"OpenH264" in z.read("notices.txt")
    for name, package in (
        ("manrope-license.txt", "@fontsource-variable/manrope"),
        ("sha256-license.txt", "@noble/hashes"),
        ("mp4-license.txt", "mp4box"),
    ):
        assert z.read(name) == (ROOT / "node_modules" / package / "LICENSE").read_bytes()
    text = scope.decode("utf-8")
    assert all(name in text for name in vendor | generated)
    copied = {
        "veil.svg": "brand/veil-on-dark.svg",
        "privacy.txt": "integrations/browser-extension/PRIVACY.md",
        "device.js": "viewer/device.js",
        "bytes.js": "viewer/bytes.js",
    }
    sources = {"integrations/browser-extension/build.py", "static/receive.js",
               "integrations/browser-extension/veil-import.html"}
    for name in members - vendor - generated - notices:
        path = copied.get(name, "integrations/browser-extension/" + name)
        sources.add(path)
        data = (ROOT / path).read_bytes()
        if name == "privacy.txt":
            data = BOM_UTF8 + data
        if name == "popup.html":
            assert b'href="privacy.txt"' in data
            data = data.replace(b"{{VERSION}}", version.encode())
            assert b'href="VEIL-license.txt"' in data and b'href="notices.txt"' in data
        assert z.read(name) == data, name

    def row(path):
        return f"{hashlib.sha256((ROOT / path).read_bytes()).hexdigest()}  {path}"

    schedule = text.split("Original sources (SHA-256 and repository path)\n\n", 1)[1]
    assert schedule.split("\n\n", 1)[0].splitlines() == [row(p) for p in sorted(sources)]
    assert text.endswith(row("package-lock.json") + "\n")
    return license_text, scope


def verify():
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "first", Path(tmp) / "repeat"
        # The default and the documented review command must be identical.
        subprocess.run([sys.executable, BUILD, a], check=True)
        subprocess.run([sys.executable, BUILD, b, "--standard"], check=True)
        checksums = []
        legal = []
        for name, ext in [("chrome", "zip"), ("firefox", "xpi")]:
            path = a / f"VEIL-0.6.0-{name}-review.{ext}"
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
                    "localAdmin": True,
                }
                manifest = json.loads(z.read("manifest.json"))
                assert manifest["version"] == "0.6.0"
                legal.append(verify_notices(z, manifest["version"]))
                assert not {"options_ui", "options_page"}.intersection(manifest)
                assert not {"player.html", "welcome.js"}.intersection(z.namelist())
                assert manifest["action"]["default_popup"] == "popup.html"
                popup = z.read("popup.html").decode()
                assert "0.6.0</footer>" in popup
                assert "Grant link or viewing key" in popup
                assert 'id="allow-websites"' in popup
                assert popup.index("access.js") < popup.index("device.js")
                assert popup.index("popup.js") < popup.index("local-popup.js")
                assert 'href="local.css"' in popup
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
                    assert b"openOptionsPage" not in script
                assert b"tabs.create" not in z.read("popup.js") + z.read("vault-ui.js")
                # The background reserves a blank tab and binds its ID before private review.
                assert module.count(b"tabs.create(") == 1
                assert b"tabs.create({url:'about:blank', active:false" in module
                assert b"runtime.getURL('local-import.html')" in module
                assert b"runtime.getURL('local.html')" in z.read("local-popup.js")
                assert "veil-import.html" not in z.namelist()
                subprocess.run(["node", "--check", a / name / background_file], check=True)
                if name == "firefox":
                    gecko = manifest["browser_specific_settings"]["gecko"]
                    assert gecko["id"] == "private-player@veil.invalid"
                    assert gecko["strict_min_version"] == "142.0"
                    assert set(gecko["data_collection_permissions"]["required"]) == {
                        "authenticationInfo", "websiteContent", "browsingActivity", "personallyIdentifyingInfo",
                    }
                assert {
                    f"grid-{name}.js"
                    for name in ("rows", "frames", "records", "reader", "repair", "panels")
                } <= set(z.namelist())
                websites = ["http://*/*", "https://*/*"]
                assert manifest["host_permissions"] == websites
                assert "optional_host_permissions" not in manifest
                assert set(manifest["permissions"]) == {"scripting", "storage", "contextMenus"}
                scripts = [
                    "media-origin.js",
                    "detect.js",
                    "grid-rows.js",
                    "grid-repair.js",
                    "grid-panels.js",
                    "grid-optical.js",
                    "grid-transcode.js",
                    "grid-frames.js",
                    "placement.js",
                    "observe.js",
                    "local-links.js",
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
        c = Path(tmp) / "review"
        subprocess.run([sys.executable, BUILD, c, "--standard", "--reviewer-source"], check=True)
        for entry in checksums:
            name = entry.split("  ")[1]
            assert (c / name).read_bytes() == (a / name).read_bytes()
        reviewer = c / "VEIL-0.6.0-reviewer-source.zip"
        assert (c / "SHA256SUMS.txt").read_text().splitlines() == [
            *checksums, hashlib.sha256(reviewer.read_bytes()).hexdigest() + "  " + reviewer.name,
        ]
        with zipfile.ZipFile(reviewer) as z:
            assert z.testzip() is None
            assert z.read("VEIL-license.txt") == legal[0][0]
            assert z.read("EXPECTED-SHA256SUMS.txt") == (a / "SHA256SUMS.txt").read_bytes()
            headers = {"README.md", "VEIL-license.txt", "EXPECTED-CONTENTS.txt",
                       "EXPECTED-SHA256SUMS.txt", "INPUTS-SHA256SUMS.txt"}
            selected = legal[0][1].decode().split("Original sources (SHA-256 and repository path)\n\n")[1]
            sources = {line[66:] for line in selected.split("\n\n", 1)[0].splitlines()}
            sources.update({"LICENSE", "THIRD_PARTY.md", "grid/LICENSE-OpenH264.txt",
                            "grid/tables.hpp", "package.json", "package-lock.json"})
            assert set(z.namelist()) == headers | sources
            for name in sources:
                assert z.read(name) == (ROOT / name).read_bytes()
            for name, read in (("INPUTS-SHA256SUMS.txt", z.read),
                               ("EXPECTED-CONTENTS.txt", lambda path: (a / path).read_bytes())):
                for line in z.read(name).decode().splitlines():
                    digest, path = line.split("  ")
                    assert hashlib.sha256(read(path)).hexdigest() == digest
        assert legal[0] == legal[1], "The Chrome and Firefox terms or schedules differ"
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
