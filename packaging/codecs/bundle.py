"""Stage two independent FFmpeg commands with the exact sources of this build."""

import argparse
import hashlib
import json
import re
import shutil
import stat
import tarfile
import zipfile
from pathlib import Path

from inputs import HERE, NATIVE, WASM, digest, selection, verify

RECIPES = (
    "README.md",
    "inputs.py",
    "sources.json",
    "runtime-sources.json",
    "bundle.py",
    "browser.sh",
    "native.sh",
    "mingw.ini",
    "ffmpeg-command.js",
    "worker-LICENSE.txt",
    "codec-notices.txt",
)
WEB = ("ffmpeg-cli.js", "ffmpeg-cli.wasm")
PUBLIC = (
    *WEB,
    "ffmpeg-command.js",
    "worker-LICENSE.txt",
    "codec-notices.txt",
    "ffmpeg-license.txt",
    "codecs-source.zip",
    "codec-build.json",
)
CONFIG = ("config.h", "config_components.h")
TARGETS = ("browser", "windows", "macos", "linux")
BUILD = {"native": "8.1.4", "browser": "5.1.11"}


def data(path):
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise SystemExit("Missing or unsafe input: " + path.name)
    return path.read_bytes()


def fingerprint(value):
    return hashlib.sha256(value).hexdigest()


def report(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()


def exe(target):
    return "ffmpeg.exe" if target == "windows" else "ffmpeg"


def native_files(target):
    return [] if target == "browser" else ["tools/" + exe(target)]


def hashes(folder, target):
    paths = ["codec/" + f for f in PUBLIC if f != "codec-build.json"] + native_files(
        target
    )
    return {f: fingerprint(data(folder / f)) for f in paths}


def upstream(src, target):
    """Read licenses from the actual pinned inputs, without extracting arbitrary paths."""
    items = {}
    for name, label, names in (
        (
            WASM[0],
            "ffmpeg-browser",
            [
                "COPYING.GPLv2",
                "COPYING.GPLv3",
                "COPYING.LGPLv2.1",
                "COPYING.LGPLv3",
                "LICENSE.md",
            ],
        ),
        (
            NATIVE[0],
            "ffmpeg-native",
            [
                "COPYING.GPLv2",
                "COPYING.GPLv3",
                "COPYING.LGPLv2.1",
                "COPYING.LGPLv3",
                "LICENSE.md",
            ],
        ),
        (NATIVE[1], "x264", ["COPYING"]),
        (NATIVE[2], "dav1d", ["COPYING"]),
        (NATIVE[3], "zlib", ["LICENSE"]),
    ):
        with tarfile.open(src / name) as f:
            for item in names:
                matches = [
                    v
                    for v in f
                    if v.name.rstrip("/").count("/") == 1
                    and v.name.endswith("/" + item)
                    and v.isfile()
                ]
                if len(matches) != 1:
                    raise SystemExit("Missing license " + item + " in " + name)
                items["licenses/" + label + "/" + item] = f.extractfile(
                    matches[0]
                ).read()
    for name in selection(target):
        if name.endswith(".debian.tar.xz"):
            with tarfile.open(src / name) as f:
                items["licenses/" + name.split("_")[0] + "/copyright"] = f.extractfile(
                    "debian/copyright"
                ).read()
    return items


def check_config(kind, fields):
    blob = b"\n".join(fields.values()).decode()
    common = {
        "LIBX264",
        "LIBX264_ENCODER",
        "GPL",
        "FFMPEG",
        "AAC_ENCODER",
        "MP4_MUXER",
        "FILE_PROTOCOL",
        "PIPE_PROTOCOL",
        "H264_DECODER",
        "AAC_DECODER",
        "SCALE_FILTER",
    }
    only = (
        {
            "MOVTEXT_ENCODER",
            "SRT_ENCODER",
            "WEBVTT_ENCODER",
            "LIBDAV1D",
            "ZLIB",
            "SETTS_BSF",
            "PNG_ENCODER",
            "LAVFI_INDEV",
            "RAWVIDEO_ENCODER",
        }
        if kind == "native"
        else {
            "NOISE_BSF",
            "PCM_F32LE_ENCODER",
            "PCM_F32LE_MUXER",
            "PAD_FILTER",
            "FPS_FILTER",
        }
    )
    for name in sorted(common | only):
        if not re.search(r"^#define CONFIG_" + name + r" 1$", blob, re.MULTILINE):
            raise SystemExit(kind + " command is missing " + name)
    for name in ("NETWORK", "NONFREE", "VERSION3", "LIBX265", "LIBOPENH264"):
        if not re.search(r"^#define CONFIG_" + name + r" 0$", blob, re.MULTILINE):
            raise SystemExit("Unexpected configure setting: " + name)
    if '#define FFMPEG_LICENSE "GPL version 2 or later"' not in blob:
        raise SystemExit("Unexpected FFmpeg license")
    return re.search(r'^#define FFMPEG_CONFIGURATION "(.*)"$', blob, re.MULTILINE)[1]


def commands(target, browser, native):
    result = {"codec/" + f: browser / f for f in WEB}
    if target != "browser":
        result["tools/" + exe(target)] = native / exe(target)
        magic = {"linux": b"\x7fELF", "windows": b"MZ", "macos": b"\xcf\xfa\xed\xfe"}
        if not data(native / exe(target)).startswith(magic[target]):
            raise SystemExit("Unexpected native command type")
    if not data(browser / WEB[1]).startswith(b"\0asm") or b"FFmpegCLI" not in data(
        browser / WEB[0]
    ):
        raise SystemExit("Unexpected browser command")
    return result


def package(args):
    src, target, dest = args.inputs, args.target, args.out
    verify(src, target=target)
    outputs = commands(target, args.browser, args.native)
    content = {f: data(HERE / f) for f in RECIPES}
    content.update(upstream(src, target))
    configs = {}
    for kind, folder in (("browser", args.browser), ("native", args.native)):
        if folder is None:
            continue
        group = {"config/" + kind + "/" + f: data(folder / f) for f in CONFIG}
        configs[kind] = {"ffmpeg": BUILD[kind], "configure": check_config(kind, group)}
        content.update(group)
    source = {name: v[0] for name, v in selection(target).items()}
    meta = {
        "schema": 1,
        "platform": target,
        "commands": configs,
        "inputs": source,
        "outputs": {f: digest(path) for f, path in outputs.items()},
        "recipes": {f: fingerprint(content[f]) for f in RECIPES},
    }
    content["BUILD.json"] = report(meta)
    inventory = {f: fingerprint(body) for f, body in content.items()}
    inventory.update({"archives/" + f: h for f, h in source.items()})
    content["SHA256SUMS"] = "".join(
        f"{v}  {k}\n" for k, v in sorted(inventory.items())
    ).encode()
    dest.mkdir(exist_ok=False, parents=True)
    codec = dest / "codec"
    codec.mkdir()
    for f, path in outputs.items():
        installed = dest / f
        installed.parent.mkdir(exist_ok=True)
        shutil.copyfile(path, installed)
        installed.chmod(0o755 if f.startswith("tools/") else 0o644)
    for f in ("ffmpeg-command.js", "worker-LICENSE.txt", "codec-notices.txt"):
        (codec / f).write_bytes(content[f])
    (codec / "ffmpeg-license.txt").write_bytes(
        content["licenses/ffmpeg-browser/COPYING.GPLv2"]
    )
    with zipfile.ZipFile(codec / "codecs-source.zip", "x") as z:
        for name in sorted([*content, *("archives/" + k for k in source)]):
            entry = zipfile.ZipInfo("source/" + name, date_time=(2026, 12, 16, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (
                stat.S_IFREG | (0o755 if name.endswith(".sh") else 0o644)
            ) << 16
            if name in content:
                z.writestr(entry, content[name], compress_type=zipfile.ZIP_DEFLATED)
            else:
                z.writestr(entry, data(src / name.split("/")[1]))
    (codec / "codec-build.json").write_bytes(
        report({**meta, "files": hashes(dest, target)})
    )
    check(dest, target)


def check(folder, target):
    """Refuse incomplete releases, drift in recipes or a mismatched source archive."""
    metadata = json.loads(data(folder / "codec/codec-build.json"))
    files = metadata.pop("files")
    if (
        metadata["platform"] != target
        or metadata["schema"] != 1
        or hashes(folder, target) != files
    ):
        raise SystemExit("Codec profile or file hash mismatch")
    required = {name: v[0] for name, v in selection(target).items()}
    if metadata["inputs"] != required or metadata["recipes"] != {
        f: digest(HERE / f) for f in RECIPES
    }:
        raise SystemExit("Unexpected source or stale codec recipes")
    if metadata["outputs"] != {
        p: files[p] for p in ["codec/" + f for f in WEB] + native_files(target)
    }:
        raise SystemExit("Codec output mismatch")
    with zipfile.ZipFile(folder / "codec/codecs-source.zip") as z:
        members = z.namelist()
        if len(set(members)) != len(members) or any(
            ".." in p.split("/") or not p.startswith("source/") or "\\" in p
            for p in members
        ):
            raise SystemExit("Invalid source member")

        def read(name):
            return z.read("source/" + name)

        if read("BUILD.json") != report(metadata):
            raise SystemExit("Output record and source differ")
        inventory = {
            k[7:]: fingerprint(z.read(k)) for k in members if k != "source/SHA256SUMS"
        }
        if (
            read("SHA256SUMS")
            != "".join(f"{v}  {k}\n" for k, v in sorted(inventory.items())).encode()
        ):
            raise SystemExit("Source inventory is invalid")
        if any(inventory.get("archives/" + f) != v for f, v in required.items()):
            raise SystemExit("Wrong upstream payload")
        if any(inventory.get(f) != digest(HERE / f) for f in RECIPES):
            raise SystemExit("Source does not match the recipes")
        for f in ("ffmpeg-command.js", "codec-notices.txt", "worker-LICENSE.txt"):
            if files["codec/" + f] != inventory[f]:
                raise SystemExit("Source does not match " + f)
        if (
            inventory["licenses/ffmpeg-browser/COPYING.GPLv2"]
            != files["codec/ffmpeg-license.txt"]
        ):
            raise SystemExit("Missing GPL text")
        for kind in ("browser",) if target == "browser" else ("browser", "native"):
            conf = check_config(
                kind, {f: read("config/" + kind + "/" + f) for f in CONFIG}
            )
            if metadata["commands"][kind] != {"ffmpeg": BUILD[kind], "configure": conf}:
                raise SystemExit("Configure record mismatch")
    print("Verified codec bundle", target, files["codec/codecs-source.zip"], flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", choices=TARGETS)
    p.add_argument("out", type=Path, help="fresh folder, or existing bundle to check")
    p.add_argument("--inputs", type=Path)
    p.add_argument("--browser", type=Path, help="browser build's bin directory")
    p.add_argument("--native", type=Path, help="native build's bin directory")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    if a.check:
        return check(a.out, a.target)
    if (
        a.inputs is None
        or a.browser is None
        or (a.target != "browser") != bool(a.native)
    ):
        p.error("Provide --inputs, --browser and (except on browser) --native")
    package(a)


if __name__ == "__main__":
    main()
