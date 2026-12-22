"""Build the deployment-independent VEIL extension for desktop Chrome and Firefox."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = "0.5.6"


def store_origin(value):
    """Validate origins for the Direct Play publication helpers."""
    try:
        url = urlsplit(value)
        if not re.fullmatch(r"https?://[a-z0-9.-]+(?::[1-9]\d{0,4})?", value):
            raise ValueError
        if url.scheme == "http" and url.hostname != "127.0.0.1":
            raise ValueError
        if not url.hostname or url.port == (443 if url.scheme == "https" else 80):
            raise ValueError
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use a canonical HTTPS or http://127.0.0.1 origin.") from exc
    return value


def build(target):
    # Owners and sites are approved at runtime. Never bake in a deployment.
    config = {
        "store": None, "surfaces": {}, "jellyfin": {}, "pairings": True,
        "rendered": True, "progressive": True, "standard": True,
    }
    icons = {str(n): f"icons/{n}.png" for n in (16, 32, 48, 128)}
    websites = ["http://*/*", "https://*/*"]
    manifest = {
        "manifest_version": 3,
        "name": "VEIL · Private player",
        "description": "Detect VEIL videos on websites and restore authorized playback in the original video position.",
        "version": VERSION,
        "permissions": ["scripting", "storage"],
        "host_permissions": websites,
        "icons": icons,
        "action": {"default_icon": icons, "default_title": "Open VEIL player", "default_popup": "popup.html"},
        "options_ui": {"page": "player.html", "open_in_tab": True},
        "content_security_policy": {"extension_pages": (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "connect-src https: http://127.0.0.1:* http://localhost:*; "
            "img-src 'self'; media-src 'self' blob:; worker-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors http: https:"
        )},
        "content_scripts": [{
            "matches": websites,
            "js": ["media-origin.js", "detect.js", "grid-rows.js", "grid-repair.js",
                   "grid-frames.js", "placement.js", "observe.js"],
            "run_at": "document_start", "all_frames": False,
        }],
        "web_accessible_resources": [{"resources": ["surface.html"], "matches": websites}],
    }
    files = {n: HERE / n for n in (
        "surface.html", "surface.css", "surface.js", "bridge.js", "placement.js",
        "popup.html", "badges.js", "detect.js", "popup.js", "sites.js", "observe.js",
        "player.html", "player.js", "vault.js", "ui.css", "access.js", "stream.mjs",
        "grid-frames.js", "grid-repair.js", "grid-reader.js", "grid-records.js",
    )}
    for n in ("bytes.js", "playback-worker.js", "device.js"):
        files[n] = ROOT / "viewer" / n
    files.update({path: HERE / path for path in icons.values()})
    hashes = ROOT / "node_modules/@noble/hashes"
    for name in ("sha2.js", "_md.js", "_u64.js", "utils.js"):
        files[name] = hashes / name
    # Same pinned parser and notices as the VEIL web viewer, no remote code.
    mp4 = ROOT / "node_modules/mp4box"
    for name in ("mp4box.all.mjs", "styp-BbiO7KT1.mjs", "rolldown-runtime-CNh9ExCG.mjs"):
        files[name] = mp4 / "dist" / name
    files.update({
        "VEIL-license.txt": ROOT / "LICENSE", "VEIL-scope.txt": ROOT / "COVERED.txt",
        "notices.txt": ROOT / "THIRD_PARTY.md", "sha256-license.txt": hashes / "LICENSE",
        "mp4-license.txt": mp4 / "LICENSE",
    })
    welcome = HERE / "welcome.js"
    if any(p.is_symlink() or not p.is_file() for p in (*files.values(), welcome)):
        raise ValueError("Missing source assets. Run npm ci --ignore-scripts.")
    assets = {name: path.read_bytes() for name, path in files.items()}
    # The store uploader reserves filenames beginning with an underscore.
    for module, dep in [("sha2.js", "_md.js"), ("md.js", "_u64.js")]:
        assets[dep[1:]] = assets.pop(dep)
        assets[module] = assets[module].replace(("./"+dep).encode(), ("./"+dep[1:]).encode())
    assets["player.html"] = assets["player.html"].replace(b"{{VERSION}}", VERSION.encode())

    # Reuse the exact existing table, packet CRC and erasure code. Exclude
    # provider code, network clients and the worker entry point entirely.
    receiver = (ROOT / "static/receive.js").read_text()
    start = receiver.index("// Mirrors fec.py:")
    stop = receiver.index("// Correct up to four flipped bits", start)
    rows = receiver[start:stop]
    if any(s in rows for s in ("fetch(", "import(", "postMessage(")):
        raise ValueError("Unexpected code in the FEC helper.")
    assets["grid-rows.js"] = (
        "'use strict';\nglobalThis.veilGridRows=(()=>{\n"
        "function fail(){throw Error('Invalid Grid rows.')}\n"
        + rows + "\nreturn Object.freeze({valid,erasures});\n})();\n"
    ).encode()
    assets["origins.js"] = (
        "const ODRM_ISSUERS=Object.freeze([]);\n"
        "const ODRM_STORES=Object.freeze([]);\n"
        "const VEIL_SURFACE=" + json.dumps(config) + ";\n"
    ).encode()
    assets["media-origin.js"] = ("globalThis.veilMediaOrigin=" + json.dumps(config) + ";\n").encode()

    target.mkdir(parents=True, exist_ok=False)
    checksums = []
    for browser, suffix in [("chrome", "zip"), ("firefox", "xpi")]:
        package_manifest = manifest.copy()
        contents = assets.copy()
        if browser == "chrome":
            package_manifest["background"] = {"service_worker": "playback-worker.js"}
            contents["playback-worker.js"] += b"\nimportScripts('origins.js','sites.js','badges.js');\n"
        else:
            package_manifest["background"] = {"scripts": ["origins.js", "sites.js", "badges.js", "welcome.js"]}
            contents["welcome.js"] = welcome.read_bytes()
            package_manifest["browser_specific_settings"] = {"gecko": {
                "id": "private-player@veil.invalid", "strict_min_version": "142.0",
                "data_collection_permissions": {"required": [
                    "authenticationInfo", "websiteContent", "browsingActivity", "personallyIdentifyingInfo",
                ]},
            }}
        contents["manifest.json"] = (json.dumps(package_manifest, indent=2, ensure_ascii=False) + "\n").encode()
        folder = target / browser
        (folder / "icons").mkdir(parents=True)
        package = target / f"VEIL-{VERSION}-{browser}-review.{suffix}"
        with zipfile.ZipFile(package, "x") as archive:
            for name, data in sorted(contents.items()):
                (folder / name).write_bytes(data)
                archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
        checksums.append(hashlib.sha256(package.read_bytes()).hexdigest() + "  " + package.name)
    (target / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("output", type=Path)
    parser.add_argument("--standard", action="store_true", help="Accepted for compatibility. The standard player is the only build.")
    build(parser.parse_args().output)
