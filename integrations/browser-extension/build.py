"""Build the standard desktop extensions or an explicitly configured private fixture."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = "0.3.1"
STANDARD_VERSION = "0.5.6"


def store_origin(value):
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


def build(target, store=None, issuers=(), surfaces=(), jellyfin=(), issuer_pairings=False, *, standard=False, rendered=False, progressive=False):
    if standard:
        if rendered or progressive or store or issuers or surfaces or jellyfin or issuer_pairings:
            raise ValueError("Standard packages cannot contain deployment settings.")
        issuer_pairings = True
    elif not store:
        raise ValueError("Supply the storage origin.")
    if progressive and not rendered:
        raise ValueError("Progressive records require the local rendered test.")
    # Each pair pins an approved page origin and its public video origin.
    # A publisher never gains storage access or the right to choose an issuer.
    pairs = {}
    for page, publisher in surfaces:
        for origin in (page, publisher):
            store_origin(origin)
            if urlsplit(origin).hostname.endswith("."):
                raise ValueError("Use a canonical origin without a trailing dot.")
            if origin in issuers:
                raise ValueError("Keep the issuer isolated.")
        pairs.setdefault(page, []).append(publisher)
    if issuer_pairings and not standard and (len(issuers) != 1 or jellyfin or not pairs):
        raise ValueError("Pairing builds require one pinned issuer, a preview surface and no static map.")
    if rendered:
        # The test switch is strictly loopback-only. The standard package
        # uses the browser’s website permission for visible-frame detection.
        if not (issuer_pairings and store in pairs and 1 <= len(pairs) <= 3
                and all(origins == [page] for page,origins in pairs.items())
                and all(re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", item)
                        for item in (*pairs, *issuers))):
            raise ValueError("Use one to three self-hosted loopback test pages and a separate local issuer.")
    catalog = {}
    # Private owner-published bindings. Only public IDs, origin and duration.
    # No title, server password, query, media locator, token or key.
    for row in jellyfin:
        if not isinstance(row,dict) or set(row) != {"origin","item","asset","durationMs"}:
            raise ValueError("Invalid direct-play binding.")
        origin, item, asset, ms = (row[k] for k in ("origin","item","asset","durationMs"))
        if (origin not in pairs.get(origin,[]) or
            not all(isinstance(v,str) and re.fullmatch("[0-9a-f]{32}",v) for v in (item,asset)) or
            type(ms) is not int or not 0 < ms < 2**53 or item in catalog.setdefault(origin,{})):
            raise ValueError("Invalid or ambiguous owner mapping.")
        catalog[origin][item] = {"id":asset,"ms":ms}
    config = {"store": store, "surfaces": pairs, "jellyfin":catalog, "pairings":issuer_pairings}

    if rendered or standard:
        config["rendered"] = True
        if progressive or standard:
            config["progressive"] = True
    issuers = [store_origin(value) for value in issuers]
    if store in issuers:
        raise ValueError("Keep the grant service separate from media storage.")
    origins = [] if standard else [store, *issuers]
    if standard:
        config["standard"] = True
        # The standard player has no baked-in issuers or media providers.
    icons = {str(n): f"icons/{n}.png" for n in (16, 32, 48, 128)}
    manifest = {
        "manifest_version": 3,
        "name": "VEIL · Private player",
        "description": "Detect VEIL on enabled sites and restore authorized movies in a private player.",
        "version": STANDARD_VERSION if standard else "0.3.4" if pairs else VERSION,
        "permissions": ["activeTab", "scripting", "storage"],
        "host_permissions": sorted({f"{url.scheme}://{url.hostname}/*" for url in map(urlsplit, origins)}),
        "optional_host_permissions": ["https://*/*", "http://*/*"],
        "icons": icons,
        "action": {"default_icon": icons, "default_title": "Open VEIL player", "default_popup": "popup.html"},
        "options_ui": {"page": "player.html", "open_in_tab": True},
        "content_security_policy": {"extension_pages": (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            f"connect-src {'https:' if standard else ' '.join(origins)}; img-src 'self'; media-src 'self' blob:; worker-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        )},
    }
    if rendered:
        csp=manifest["content_security_policy"]
        csp["extension_pages"]=csp["extension_pages"].replace(
            "connect-src " + " ".join(origins) + ";", "connect-src "+issuers[0]+";")
        manifest.update(name="VEIL · Local frame test", version="0.3.5",
                        description="Restore an owned synthetic Grid video from the visible local player with a saved grant.")
    files = {n: HERE / n for n in (
        "surface.html", "surface.css", "surface.js", "bridge.js", "placement.js",
        "popup.html", "badges.js", "detect.js", "popup.js", "sites.js", "observe.js",
        "player.html", "player.js", "vault.js", "ui.css"
    )}
    if standard:
        files["access.js"] = HERE / "access.js"
    if rendered or standard:
        files["grid-frames.js"] = HERE / "grid-frames.js"
        files["grid-repair.js"] = HERE / "grid-repair.js"
        files["grid-reader.js"] = HERE / "grid-reader.js"
        if progressive:
            manifest.update(name="VEIL · Local record test", version="0.3.6")
        if progressive or standard:
            files["grid-records.js"] = HERE / "grid-records.js"
    for n in ("bytes.js", "playback-worker.js", "device.js"):
        files[n] = ROOT / "viewer" / n
    files.update({path: HERE / path for path in icons.values()})
    hashes = ROOT / "node_modules/@noble/hashes"
    for name in ("sha2.js", "_md.js", "_u64.js", "utils.js"):
        files[name] = hashes / name
    files.update({
        "VEIL-license.txt": ROOT / "LICENSE", "VEIL-scope.txt": ROOT / "COVERED.txt",
        "notices.txt": ROOT / "THIRD_PARTY.md", "sha256-license.txt": hashes / "LICENSE",
    })
    if standard or pairs:
        # Same pinned parser and notice as the VEIL web viewer, no remote code.
        mp4 = ROOT / "node_modules/mp4box"
        for name in ("mp4box.all.mjs","styp-BbiO7KT1.mjs","rolldown-runtime-CNh9ExCG.mjs"):
            files[name] = mp4 / "dist" / name
        files["mp4-license.txt"] = mp4 / "LICENSE"
        files["stream.mjs"] = HERE / "stream.mjs"
        matches = sorted({urlsplit(s).scheme + "://" + urlsplit(s).hostname + "/*" for s in pairs})
        ancestors = sorted(pairs)
        if issuer_pairings and not rendered:
            # MV3 cannot expand the public frame allow-list at runtime. Only
            # this blank frame can be embedded. Host access remains opt-in.
            matches = ["https://*/*", "http://127.0.0.1/*"]
            ancestors = ["https:", "http://127.0.0.1:*"]
        if standard:
            # All websites, without file access. Only the presentation frame
            # is web-accessible. Issuer and storage requests retain their CSP.
            matches, ancestors = ["http://*/*", "https://*/*"], ["http:", "https:"]
            manifest["description"] = "Detect VEIL videos on websites and restore authorized playback in the original video position."
            manifest["permissions"] = ["scripting", "storage"]
            manifest["host_permissions"] = matches
            del manifest["optional_host_permissions"]
            manifest["content_scripts"] = [{
                "matches": matches,
                "js": ["media-origin.js", "detect.js", "grid-rows.js", "grid-repair.js",
                       "grid-frames.js", "placement.js", "observe.js"],
                "run_at": "document_start", "all_frames": False,
            }]
        else:
            manifest["optional_host_permissions"] = sorted(set(matches) - set(manifest["host_permissions"]))
        manifest["web_accessible_resources"] = [{"resources":["surface.html"],"matches":matches}]
        csp = manifest["content_security_policy"]
        csp["extension_pages"] = csp["extension_pages"].replace("frame-ancestors 'none'",
                                                                "frame-ancestors " + " ".join(ancestors))
    if any(p.is_symlink() or not p.is_file() for p in files.values()):
        raise ValueError("Missing source assets. Run npm ci --ignore-scripts.")
    assets = {name: path.read_bytes() for name, path in files.items()}
    if pairs:
        assets["player.html"] = assets["player.html"].replace(b"0.3.1 preview",b"0.3.4 preview")
    if standard:
        # The store uploader reserves filenames beginning with an underscore.
        for module, dep in [("sha2.js", "_md.js"), ("md.js", "_u64.js")]:
            assets[dep[1:]] = assets.pop(dep)
            assets[module] = assets[module].replace(("./"+dep).encode(), ("./"+dep[1:]).encode())
        assets["player.html"] = (assets["player.html"]
            .replace(b"0.3.1 preview", STANDARD_VERSION.encode())
            .replace(b'<script src="device.js">', b'<script src="access.js"></script><script src="device.js">')
            .replace(b'maxlength="11000"', b'maxlength="65536"')
            .replace(b'Grant link or one-time invite<input', b'Grant link or viewing key<input')
            .replace(b'Paste one grant link below.', b'Paste a grant link, invitation or viewing key.'))
        policy = manifest["content_security_policy"]
        policy["extension_pages"] = policy["extension_pages"].replace(
            "connect-src https:;", "connect-src https: http://127.0.0.1:* http://localhost:*;")
    if rendered or standard:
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
        assets["player.html"] = (assets["player.html"]
            .replace(b"0.3.4 preview", b"0.3.5 local frame test")
            .replace(b'<script src="bridge.js">', b'<script src="grid-reader.js"></script><script src="bridge.js">'))
    if progressive or standard:
        assets["player.html"] = (assets["player.html"]
            .replace(b"0.3.5 local frame test",b"0.3.6 local record test")
            .replace(b'<script src="grid-reader.js">', b'<script src="grid-records.js"></script><script src="grid-reader.js">'))
    assets["origins.js"] = (
        "const ODRM_ISSUERS=Object.freeze(" + json.dumps(issuers) + ");\n"
        "const ODRM_STORES=Object.freeze(" + json.dumps([] if standard else [store]) + ");\n"
    ).encode()
    assets["origins.js"] += ("const VEIL_SURFACE=" + json.dumps(config) + ";\n").encode()
    assets["media-origin.js"] = ("globalThis.veilMediaOrigin=" + json.dumps(config) + ";\n").encode()
    target.mkdir(parents=True, exist_ok=False)
    checksums = []
    for browser, suffix in [("chrome", "zip"), ("firefox", "xpi")]:
        if browser == "chrome":
            manifest["background"] = {"service_worker": "playback-worker.js"}
            assets["playback-worker.js"] += b"\nimportScripts('origins.js','sites.js','badges.js');\n"
        else:
            assets["playback-worker.js"] = files["playback-worker.js"].read_bytes()
            manifest["background"] = {"scripts": ["origins.js", "sites.js", "badges.js", "welcome.js"]}
            assets["welcome.js"] = (HERE / "welcome.js").read_bytes()
            manifest["browser_specific_settings"] = {"gecko": {
                "id": "private-player@veil.invalid", "strict_min_version": "142.0" if standard else "140.0",
                "data_collection_permissions": {"required": ["authenticationInfo"] if issuers else ["none"]},
            }}
            if standard or pairs:
                # Grant-enabled in-place builds use page-derived IDs for online access.
                gecko = manifest["browser_specific_settings"]["gecko"]
                required = ["authenticationInfo", "websiteContent", "browsingActivity"]
                if standard or issuers:
                    required.append("personallyIdentifyingInfo")
                gecko["data_collection_permissions"] = {"required": required}
        assets["manifest.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
        folder = target / browser
        (folder / "icons").mkdir(parents=True)
        flavor = "review" if standard else "dev"
        package = target / f"VEIL-{manifest['version']}-{browser}-{flavor}.{suffix}"
        with zipfile.ZipFile(package, "x") as archive:
            for name, data in sorted(assets.items()):
                (folder / name).write_bytes(data)
                archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
        checksums.append(hashlib.sha256(package.read_bytes()).hexdigest() + "  " + package.name)
    (target / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--standard", action="store_true", help="Portable HTTPS enrollment, no embedded owner configuration")
    parser.add_argument("--storage-origin", type=store_origin)
    parser.add_argument("--issuer", type=store_origin, action="append", default=[])
    parser.add_argument("--surface",nargs=2,action="append",default=[],metavar=("PAGE_ORIGIN","MEDIA_ORIGIN"))
    parser.add_argument("--jellyfin-map",type=Path,help="Private owner publication JSON for approved direct-play origins")
    parser.add_argument("--issuer-pairings",action="store_true",help="Accept direct Jellyfin publications from the sole configured issuer")
    parser.add_argument("--rendered-test",action="store_true",
                        help="Private synthetic loopback only. Read visible Grid frames, never a store URL.")
    parser.add_argument("--progressive-test",action="store_true",
                        help="Test authenticated incremental playback on the private local frame fixture.")
    args = parser.parse_args()
    build(args.output, args.storage_origin or (None if args.standard else "http://127.0.0.1:8787"), args.issuer, args.surface, json.loads(args.jellyfin_map.read_text()) if args.jellyfin_map else (), args.issuer_pairings, standard=args.standard, rendered=args.rendered_test, progressive=args.progressive_test)
