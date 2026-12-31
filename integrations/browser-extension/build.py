"""Build the deployment-independent VEIL extension for desktop Chrome and Firefox."""
import argparse
import base64
from codecs import BOM_UTF8
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = "0.6.0"

# Pin the reviewed terms. Desktop and Watch continue to ship the root files.
LICENSE_TEMPLATE_SHA256 = "0b95b67e1e097b7079ddb9d4c1340c514a28117b2a039b39c7d5fd1c3f3d2e39"


def extension_notices(originals, background, worker):
    """Bind this extension to its actual build inputs, including in a source ZIP."""
    template = (ROOT / "LICENSE").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(template).hexdigest() != LICENSE_TEMPLATE_SHA256:
        raise ValueError("The license template changed. Review the extension terms before packaging.")

    # The only release-specific paragraph precedes section 1. Preserve the
    # attribution, original-portions limitation and all numbered sections.
    prefix, _, rest = template.partition(b"This license is effective upon publication")
    _, marker, terms = rest.partition(b"Only the designated original portions")
    if not marker:
        raise ValueError("Missing license release paragraph.")

    # Include only designated originals used here, never the repository-wide
    # desktop schedule. Identify the exact sources without requiring Git or a
    # network lookup. The input hashes also distinguish same-version rebuilds.
    rows = "\n".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}"
        for name, data in sorted(originals.items())
    )
    lock = hashlib.sha256((ROOT / "package-lock.json").read_bytes()).hexdigest()
    release = f"VEIL Browser Extension {VERSION}"
    schedule = f"""\
{release} | VEIL Personal Use License 1.0
Chrome and Firefox | VEIL-scope.txt
Licensor - Saint Nick LLC. Created by Nicholas Geil.
Source repository - https://github.com/SaintNick1214/veil

Only the original portions of the scheduled sources used in the forms below
are covered, to the extent the Licensor controls the necessary rights.
Hashes identify complete input files even where only an excerpt is used.

Original sources (SHA-256 and repository path)

{rows}

Corresponding distributed forms

Files under integrations/browser-extension/ keep their relative paths,
except for build.py, PRIVACY.md and the separate handoff page below.
PRIVACY.md becomes privacy.txt with a UTF-8 byte order mark.
The build substitutes the version in popup.html.
brand/veil-on-dark.svg becomes veil.svg. The two viewer/ scripts become
bytes.js and device.js at the package root.

For integrations/browser-extension/build.py, only its original templates
for the following outputs are designated. The background module also
includes the listed scripts, each of which ships separately.

- manifest.json (Chrome or Firefox), origins.js and media-origin.js
- grid-rows.js (wrapper and the section of static/receive.js beginning
  at "// Mirrors fec.py:" and ending before "// Correct up to four flipped bits")
- local-fec.mjs (CRC and erasure helpers from that same section)
- local-tables.mjs (wrapper only, excluding all independent tables)
- veil-import.html (hash substitution in the optional standalone document
  supplied beside the packages, never loaded by the extension)
- {worker} (wrapper and these inputs in order)
  {", ".join(background)}

Independent components and exclusions

Upstream licenses govern independent material, including portions of mixed
files. The following components and their notices are outside this schedule.

- Manrope (manrope.woff2) - manrope-license.txt
- @noble/hashes (sha2.js, md.js, u64.js and utils.js) - sha256-license.txt
  The build renames _md.js and _u64.js and updates their import paths.
- MP4Box.js (mp4box.all.mjs, styp-BbiO7KT1.mjs and
  rolldown-runtime-CNh9ExCG.mjs) - mp4-license.txt
- Cisco OpenH264 2.6.0 tables (grid/tables.hpp to local-tables.mjs)
  under the BSD terms in LICENSE-OpenH264.txt.

See notices.txt for the original project notices. References there to
other distributions do not add those works to this schedule. Separate
licenses for the Jellyfin plugin, both FFmpeg commands, codec scripts,
codec worker and file adapter are unaffected. No unlisted source is covered.

Build reference only (SHA-256)
{lock}  package-lock.json
""".encode("utf-8")
    reference = f"""\
This license is effective upon publication of {release}
by the Licensor under tag browser-extension-v{VERSION}. The release is identified
by the source file paths and SHA-256 digests in the attached schedule,
also included as VEIL-scope.txt in both the Chrome and Firefox packages.
Schedule SHA-256: {hashlib.sha256(schedule).hexdigest()}
""".encode("utf-8")
    # Settings opens plain text without an HTTP charset. A UTF-8 signature
    # prevents Firefox from interpreting the license as Windows-1252.
    license_text = BOM_UTF8 + prefix + reference + marker + terms
    return license_text + b"\n## Release schedule\n\n" + schedule, schedule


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


def grid_tables(header, notice):
    """Read only the numeric CABAC tables used by the native Grid writer."""
    if "*/" in notice:
        raise ValueError("Invalid OpenH264 notice.")
    output = ["/*", notice.rstrip(), "*/", "// Cisco OpenH264 2.6.0 tables via grid/tables.hpp."]
    for name, columns in (("rangeLPS", 4), ("transitions", 2), ("cabacInit0", 3), ("cabacInitI", 3)):
        body = header.split(" " + name + "[", 1)[1].split("= {", 1)[1].split("};", 1)[0]
        rows = [list(map(int, row.split(","))) for row in re.findall(r"\{([\d,\s-]+)\}", body)]
        if not rows or any(len(row) != columns for row in rows):
            raise ValueError("Unexpected Grid table shape.")
        output.append(f"export const {name} = {json.dumps(rows)};")
    return ("\n".join(output) + "\n").encode()


def build(target, *, reviewer_source=False):
    # Owners and sites are approved at runtime. Never bake in a deployment.
    config = {
        "store": None, "surfaces": {}, "jellyfin": {}, "pairings": True,
        "rendered": True, "progressive": True, "standard": True, "localAdmin": True,
    }
    icons = {str(n): f"icons/{n}.png" for n in (16, 32, 48, 128)}
    websites = ["http://*/*", "https://*/*"]
    manifest = {
        "manifest_version": 3,
        "name": "VEIL · Private player",
        "description": "Encrypt local videos, save viewing access in a private vault and play authorized VEIL videos in place on supported websites.",
        "version": VERSION,
        "permissions": ["scripting", "storage", "contextMenus"],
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
                   "grid-panels.js", "grid-optical.js", "grid-transcode.js",
                   "grid-frames.js", "placement.js", "observe.js", "local-links.js"],
            "run_at": "document_start", "all_frames": False,
        }],
        "web_accessible_resources": [{"resources": ["surface.html"], "matches": websites}],
    }
    originals = {n: HERE / n for n in (
        "surface.html", "surface.css", "surface.js", "bridge.js", "placement.js",
        "popup.html", "badges.js", "detect.js", "popup.js", "sites.js", "observe.js",
        "session.js", "player.js", "vault.js", "ui.css", "access.js", "stream.mjs",
        "vault-ui.js", "idle.js", "vault-art.svg",
        "grid-frames.js", "grid-repair.js", "grid-panels.js", "grid-optical.js", "grid-transcode.js",
        "grid-reader.js", "grid-records.js",
        "local.html", "local.css", "local.mjs", "local-worker.mjs",
        "local-crypto.mjs", "local-grid.mjs", "local-h264.mjs", "local-mp4.mjs", "local-timing.mjs",
        "local-popup.js", "local-session.js", "local-links.js", "local-inbox.js",
        "local-import.html", "local-import.js",
    )}
    for n in ("bytes.js", "device.js"):
        originals[n] = ROOT / "viewer" / n
    originals.update({path: HERE / path for path in icons.values()})
    originals["veil.svg"] = ROOT / "brand/veil-on-dark.svg"
    originals["privacy.txt"] = HERE / "PRIVACY.md"

    font = ROOT / "node_modules/@fontsource-variable/manrope"
    files = {
        **originals,
        "LICENSE-OpenH264.txt": ROOT / "grid/LICENSE-OpenH264.txt",
        "manrope.woff2": font / "files/manrope-latin-wght-normal.woff2",
        "manrope-license.txt": font / "LICENSE",
    }
    hashes = ROOT / "node_modules/@noble/hashes"
    for name in ("sha2.js", "_md.js", "_u64.js", "utils.js"):
        files[name] = hashes / name
    # Same pinned parser and notices as the VEIL web viewer, no remote code.
    mp4 = ROOT / "node_modules/mp4box"
    for name in ("mp4box.all.mjs", "styp-BbiO7KT1.mjs", "rolldown-runtime-CNh9ExCG.mjs"):
        files[name] = mp4 / "dist" / name
    files.update({
        "notices.txt": ROOT / "THIRD_PARTY.md", "sha256-license.txt": hashes / "LICENSE",
        "mp4-license.txt": mp4 / "LICENSE",
    })
    receiver_path = ROOT / "static/receive.js"
    builder = HERE / "build.py"
    tables = ROOT / "grid/tables.hpp"
    handoff = HERE / "veil-import.html"
    inputs = [*files.values(), receiver_path, builder, tables, handoff, ROOT / "LICENSE",
              ROOT / "package.json", ROOT / "package-lock.json"]
    if any(p.is_symlink() or not p.is_file() for p in inputs):
        raise ValueError("Missing source assets. Run npm ci --ignore-scripts.")
    assets = {name: path.read_bytes() for name, path in files.items()}
    # Hash the inputs before substitutions and before concatenating the worker.
    sources = {path.relative_to(ROOT).as_posix(): assets[name] for name, path in originals.items()}
    sources["integrations/browser-extension/build.py"] = builder.read_bytes()
    sources["static/receive.js"] = receiver_path.read_bytes()
    sources[handoff.relative_to(ROOT).as_posix()] = handoff.read_bytes()
    for name in ("notices.txt", "privacy.txt"):
        assets[name] = BOM_UTF8 + assets[name]
    # The store uploader reserves filenames beginning with an underscore.
    for module, dep in [("sha2.js", "_md.js"), ("md.js", "_u64.js")]:
        assets[dep[1:]] = assets.pop(dep)
        assets[module] = assets[module].replace(("./"+dep).encode(), ("./"+dep[1:]).encode())
    assets["popup.html"] = assets["popup.html"].replace(b"{{VERSION}}", VERSION.encode())
    assets["local-tables.mjs"] = grid_tables(
        tables.read_text(encoding="utf-8"), assets["LICENSE-OpenH264.txt"].decode("utf-8")
    )

    # Reuse the exact existing table, packet CRC and erasure code. Exclude
    # provider code, network clients and the worker entry point entirely.
    receiver = sources["static/receive.js"].decode("utf-8").replace("\r\n", "\n")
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
        "local-session.js", "local-inbox.js",
    )
    module = b"\n;\n".join(assets[name] for name in background)
    # Unpacked Chrome can retain an older worker at the same URL even
    # after the manifest version changes. Keep it in sync with the popup.
    background_file = f"background-{VERSION}.mjs"
    assets[background_file] = b"import * as veilHashes from './sha2.js';\n" + module

    assets["VEIL-license.txt"], assets["VEIL-scope.txt"] = extension_notices(
        sources, background, background_file
    )
    target.mkdir(parents=True, exist_ok=False)
    # Standalone first-party handoff. No hosting or activation by this build.
    filename = "veil-import.html"
    landing = sources[handoff.relative_to(ROOT).as_posix()]
    for tag in (b"script", b"style"):
        raw = landing.split(b"<" + tag + b">", 1)[1].split(b"</" + tag + b">", 1)[0]
        digest = base64.b64encode(hashlib.sha256(raw).digest())
        landing = landing.replace(b"{{" + tag.upper() + b"}}", digest)
    (target / filename).write_bytes(landing)
    checksums = []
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
        package = target / f"VEIL-{VERSION}-{browser}-review.{suffix}"
        with zipfile.ZipFile(package, "x") as archive:
            for name, data in sorted(contents.items()):
                (folder / name).write_bytes(data)
                archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
        checksums.append(hashlib.sha256(package.read_bytes()).hexdigest() + "  " + package.name)
    if reviewer_source:
        source = reviewer_archive(target, inputs, checksums, assets["VEIL-license.txt"])
        checksums.append(hashlib.sha256(source.read_bytes()).hexdigest() + "  " + source.name)
    (target / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")


def reviewer_archive(target, inputs, packages, license_text):
    """Include the exact tracked inputs and independently checkable outputs, never a profile."""
    source = target / f"VEIL-{VERSION}-reviewer-source.zip"
    files = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in inputs
             if "node_modules" not in p.relative_to(ROOT).parts}
    files["VEIL-license.txt"] = license_text
    files["README.md"] = f"""# Rebuild VEIL Browser Extension {VERSION}

Extract this source archive into an empty directory on macOS or Linux. Work
from this folder. Use Python 3.12, Node.js 24 or 26, npm and shasum. The
only network step installs locked npm packages. No account, media, local
keys, Git checkout or running service is needed. Use a fresh output path.

    shasum -a 256 -c INPUTS-SHA256SUMS.txt
    npm ci --ignore-scripts --no-audit --no-fund
    python3 integrations/browser-extension/build.py build/standard --standard
    (cd build/standard && shasum -a 256 -c ../../EXPECTED-CONTENTS.txt && shasum -a 256 -c ../../EXPECTED-SHA256SUMS.txt)

The expected checks cover each unpacked browser file, the standalone
handoff document, and both unsigned archives. The build uses sorted entries
and fixed timestamps. Compare the unpacked bytes if zlib differs.

The builder substitutes the version, creates the manifests and origin
configuration, concatenates the background modules, extracts CRC and
erasure functions from static/receive.js, and emits the numeric tables from
grid/tables.hpp with their BSD notice. It selects the pinned npm files
documented in THIRD_PARTY.md. It also locks the script and stylesheet
hashes of the optional veil-import.html page, outside both extensions.

VEIL-license.txt contains the extension release schedule. LICENSE is the
unmodified project template. The builder changes the release identification
and appends the schedule while retaining the attribution and all numbered
sections. The upstream components retain their independent licenses.
""".encode()
    files["INPUTS-SHA256SUMS.txt"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())
    ).encode()
    built = [target / "veil-import.html"]
    for browser in ("chrome", "firefox"):
        built.extend(p for p in (target / browser).rglob("*") if p.is_file())
    files["EXPECTED-CONTENTS.txt"] = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(target).as_posix()}\n"
        for p in sorted(built)
    ).encode()
    files["EXPECTED-SHA256SUMS.txt"] = ("\n".join(packages) + "\n").encode()
    with zipfile.ZipFile(source, "x") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("output", type=Path)
    parser.add_argument("--standard", action="store_true", help="Build the standard extension (default).")
    parser.add_argument("--reviewer-source", action="store_true", help="Also build the matching source ZIP.")
    args = parser.parse_args()
    build(args.output, reviewer_source=args.reviewer_source)
