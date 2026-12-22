"""Build the deployment-independent VEIL extension for desktop Chrome and Firefox."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = "0.5.6.2"
LOCAL_PREVIEW = "0.5.7.0"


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


def grid_tables():
    """Read only the numeric CABAC tables used by the native Grid writer."""
    header = (ROOT / "grid/tables.hpp").read_text(encoding="utf-8")
    output = ["// From grid/tables.hpp. See LICENSE-OpenH264.txt for the BSD notice."]
    for name, columns in (("rangeLPS", 4), ("transitions", 2), ("cabacInit0", 3), ("cabacInitI", 3)):
        body = header.split(" " + name + "[", 1)[1].split("= {", 1)[1].split("};", 1)[0]
        rows = [list(map(int, row.split(","))) for row in re.findall(r"\{([\d,\s-]+)\}", body)]
        if not rows or any(len(row) != columns for row in rows):
            raise ValueError("Unexpected Grid table shape.")
        output.append(f"export const {name} = {json.dumps(rows)};")
    return ("\n".join(output) + "\n").encode()


def build(target, *, local_admin=False):
    version = LOCAL_PREVIEW if local_admin else VERSION
    # Owners and sites are approved at runtime. Never bake in a deployment.
    config = {
        "store": None, "surfaces": {}, "jellyfin": {}, "pairings": True,
        "rendered": True, "progressive": True, "standard": True,
    }
    if local_admin:
        config["localAdmin"] = True
    icons = {str(n): f"icons/{n}.png" for n in (16, 32, 48, 128)}
    websites = ["http://*/*", "https://*/*"]
    manifest = {
        "manifest_version": 3,
        "name": "VEIL · Private player",
        "description": "Detect VEIL videos on websites and restore authorized playback in the original video position.",
        "version": version,
        "permissions": ["scripting", "storage"],
        "host_permissions": websites,
        "icons": icons,
        "action": {"default_icon": icons, "default_title": "Open VEIL vault", "default_popup": "popup.html"},
        "content_security_policy": {"extension_pages": (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "connect-src https: http://127.0.0.1:* http://localhost:*; "
            "img-src 'self'; font-src 'self'; media-src 'self' blob:; worker-src 'self'; "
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
        "session.js", "player.js", "vault.js", "ui.css", "access.js", "stream.mjs",
        "vault-ui.js", "idle.js", "vault-art.svg",
        "grid-frames.js", "grid-repair.js", "grid-reader.js", "grid-records.js",
    )}
    if local_admin:
        manifest["name"] = "VEIL · Local encryption preview"
        manifest["permissions"].append("contextMenus")
        manifest["content_scripts"][0]["js"].append("local-links.js")
        files.update({name: HERE / name for name in (
            "local.html", "local.css", "local.mjs", "local-worker.mjs",
            "local-crypto.mjs", "local-grid.mjs", "local-h264.mjs", "local-mp4.mjs", "local-timing.mjs",
            "local-popup.js", "local-session.js", "local-links.js", "local-inbox.js",
            "local-import.html", "local-import.js",
        )})
        files["LICENSE-OpenH264.txt"] = ROOT / "grid/LICENSE-OpenH264.txt"
    for n in ("bytes.js", "device.js"):
        files[n] = ROOT / "viewer" / n
    files.update({path: HERE / path for path in icons.values()})
    font = ROOT / "node_modules/@fontsource-variable/manrope"
    files.update({
        "veil.svg": ROOT / "brand/veil-on-dark.svg",
        "manrope.woff2": font / "files/manrope-latin-wght-normal.woff2",
        "manrope-license.txt": font / "LICENSE",
    })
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
    if any(p.is_symlink() or not p.is_file() for p in files.values()):
        raise ValueError("Missing source assets. Run npm ci --ignore-scripts.")
    assets = {name: path.read_bytes() for name, path in files.items()}
    # The store uploader reserves filenames beginning with an underscore.
    for module, dep in [("sha2.js", "_md.js"), ("md.js", "_u64.js")]:
        assets[dep[1:]] = assets.pop(dep)
        assets[module] = assets[module].replace(("./"+dep).encode(), ("./"+dep[1:]).encode())
    assets["popup.html"] = assets["popup.html"].replace(b"{{VERSION}}", version.encode())
    if local_admin:
        assets["local-tables.mjs"] = grid_tables()
        assets["popup.html"] = assets["popup.html"].replace(
            b"</head>", b'<link rel="stylesheet" href="local.css">\n</head>'
        )
        assets["popup.html"] = assets["popup.html"].replace(
            b"</body>", b'<script src="local-popup.js"></script>\n</body>'
        )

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
    if local_admin:
        # Same finite-field arithmetic and CRC table as the desktop and
        # in-page readers. Only the private worker needs the writer helpers.
        assets["local-fec.mjs"] = (
            rows[:rows.index("function valid(")] +
            rows[rows.index("function add("):rows.index("function erasures(")] +
            "\nexport {add, coeff, crcTable};\n"
        ).encode()
    assets["origins.js"] = (
        "const ODRM_ISSUERS=Object.freeze([]);\n"
        "const ODRM_STORES=Object.freeze([]);\n"
        "const VEIL_SURFACE=" + json.dumps(config) + ";\n"
    ).encode()
    assets["media-origin.js"] = ("globalThis.veilMediaOrigin=" + json.dumps(config) + ";\n").encode()

    # A single module keeps the same lexical scope in the Chrome MV3
    # worker and Firefox event page. Service workers require static imports.
    background = (
        "origins.js", "sites.js", "badges.js", "detect.js", "vault.js",
        "access.js", "device.js", "bytes.js", "idle.js", "grid-records.js",
        "grid-reader.js", "bridge.js", "player.js", "session.js",
    )
    if local_admin:
        background += ("local-session.js", "local-inbox.js")
    module = b"\n;\n".join(assets[name] for name in background)
    # Unpacked Chrome can retain an older worker at the same URL even
    # after the manifest version changes. Keep it in sync with the popup.
    background_file = f"background-{version}.mjs"
    assets[background_file] = b"import * as veilHashes from './sha2.js';\n" + module

    target.mkdir(parents=True, exist_ok=False)
    checksums = []
    if local_admin:
        # Separate, optional static handoff for an owner-operated HTTPS site.
        # Keep the landing page and its hash-locked inline assets self-contained.
        filename = "veil-import.html"
        landing = (HERE / filename).read_bytes()
        for tag in (b"script", b"style"):
            raw = landing.split(b"<" + tag + b">", 1)[1].split(b"</" + tag + b">", 1)[0]
            digest = base64.b64encode(hashlib.sha256(raw).digest())
            landing = landing.replace(b"{{" + tag.upper() + b"}}", digest)
        (target / filename).write_bytes(landing)
        checksums.append(hashlib.sha256(landing).hexdigest() + "  " + filename)
    for browser, suffix in [("chrome", "zip"), ("firefox", "xpi")]:
        package_manifest = manifest.copy()
        contents = assets.copy()
        if browser == "chrome":
            package_manifest["background"] = {"service_worker": background_file, "type": "module"}
        else:
            package_manifest["background"] = {"scripts": [background_file], "type": "module"}
            package_manifest["browser_specific_settings"] = {"gecko": {
                "id": "private-player@veil.invalid", "strict_min_version": "142.0",
                "data_collection_permissions": {"required": [
                    "authenticationInfo", "websiteContent", "browsingActivity", "personallyIdentifyingInfo",
                ]},
            }}
        contents["manifest.json"] = (json.dumps(package_manifest, indent=2, ensure_ascii=False) + "\n").encode()
        folder = target / browser
        (folder / "icons").mkdir(parents=True)
        package = target / f"VEIL-{version}-{browser}-review.{suffix}"
        with zipfile.ZipFile(package, "x") as archive:
            for name, data in sorted(contents.items()):
                (folder / name).write_bytes(data)
                archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
        checksums.append(hashlib.sha256(package.read_bytes()).hexdigest() + "  " + package.name)
    (target / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--standard", action="store_true", help="Build the standard player (default).")
    mode.add_argument("--local-admin", action="store_true", help="Build the separate local encryption preview.")
    args = parser.parse_args()
    build(args.output, local_admin=args.local_admin)
