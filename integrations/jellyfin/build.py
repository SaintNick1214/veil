# SPDX-License-Identifier: GPL-3.0-only
"""Build the standalone Jellyfin plugin and its matching source package."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

HERE = Path(__file__).resolve().parent
DLL = "Jellyfin.Plugin.OdrmWatch.dll"
SOURCE = ("Watch.cs", "OdrmWatch.csproj", "build.py", "Dockerfile", "README.md", "LICENSE")
PINNED_API = {
    "MediaBrowser.Common.dll": "e5cafd011f41fb9846de16b3c76574dcf234a09a2e8a51fc5841223a4f33ad8b",
    "MediaBrowser.Controller.dll": "8fea446f256c8cdbdea7a4db955b7ce9f510407681ffe8924b44239db00bbd44",
    "MediaBrowser.Model.dll": "02ac8c6a4eab0a4cb5d619cb549799aec4a7c23c465d44ad58046882b5935a69",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new output directory")
    parser.add_argument("--api", type=Path, help="official Jellyfin 10.11.5 Linux x64 assemblies")
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists():
        parser.error("Choose a new output directory.")
    version = ET.parse(HERE / "OdrmWatch.csproj").findtext(".//Version")
    if not version or not all(part.isdecimal() for part in version.split(".")):
        raise SystemExit("Invalid plugin version.")
    source = {name: (HERE / name).read_bytes() for name in SOURCE}
    if sha(source["LICENSE"]) != "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986":
        raise SystemExit("Restore the complete GNU GPL v3 text before building.")
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
    with tempfile.TemporaryDirectory(prefix="veil-jellyfin-") as folder:
        root = Path(folder)
        for name, data in source.items():
            (root / name).write_bytes(data)
        cmd = ["dotnet", "build", "OdrmWatch.csproj", "-c", "Release", "-o", "out",
               "--disable-build-servers"]
        if args.api:
            api = root / "api"
            api.mkdir()
            for name, digest in PINNED_API.items():
                data = (args.api / name).read_bytes()
                if sha(data) != digest:
                    raise SystemExit("Unexpected 10.11.5 API assembly: " + name)
                (api / name).write_bytes(data)
            (root / "NuGet.Config").write_text(
                "<configuration><packageSources><clear /></packageSources></configuration>"
            )
            cmd.append("-p:ApiDirectory=" + str(api))
        subprocess.run(cmd, cwd=root, env=env, check=True)
        dll = (root / "out" / DLL).read_bytes()
        if b"GPL-3.0-only" not in dll or b"VEIL Watch" not in dll:
            raise SystemExit("Missing embedded plugin license metadata.")
    folder = f"OdrmWatch_{version}.0/"
    artifacts = {folder + DLL: dll, folder + "LICENSE": source["LICENSE"],
                 "README.md": source["README.md"], "LICENSE": source["LICENSE"],
                 **{"source/" + name: data for name, data in source.items()}}
    artifacts["SHA256SUMS.txt"] = "".join(
        f"{sha(data)}  {name}\n" for name, data in sorted(artifacts.items())
    ).encode()
    out.mkdir(parents=True)
    (out / DLL).write_bytes(dll)
    archive = out / f"VEIL-Jellyfin-{version}.zip"
    with zipfile.ZipFile(archive, "x") as bundle:
        for path, data in sorted(artifacts.items()):
            info = zipfile.ZipInfo(path, date_time=(2026, 12, 16, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, data, zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(archive) as z:
        if z.testzip() or {name: z.read(name) for name in z.namelist()} != artifacts:
            raise SystemExit("Incorrect plugin package.")
    print(archive.name, sha(archive.read_bytes()))


if __name__ == "__main__":
    main()
