"""Package both optional local Grid commands as source only."""
import argparse
from codecs import BOM_UTF8
import hashlib
from pathlib import Path
import zipfile

from build import LICENSE_TEMPLATE_SHA256, ROOT, VERSION


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(folder):
    """Keep the source schedule independent of the extension and desktop."""
    sources = {name: (ROOT / name).read_bytes() for name in
               ("panel_grid.py", "transcode_grid.py", "fec.py", "docs/Panel-Grid.md", "docs/Transcode-Grid.md")}
    schedule = (
        f"VEIL Panel Grid and Transcode Grid {VERSION} | VEIL Personal Use License 1.0\n"
        "Licensor - Saint Nick LLC. Created by Nicholas Geil.\n"
        "Source repository - https://github.com/SaintNick1214/veil\n\n"
        "Only the original portions of the following files are covered, to the\n"
        "extent the Licensor controls the rights. Paths and contents are unchanged.\n"
        "Separately installed runtime dependencies retain their own terms.\n\n"
        "Original sources (SHA-256 and repository path)\n\n"
        + "".join(f"{sha(data)}  {path}\n" for path, data in sorted(sources.items()))
    ).encode("utf-8")
    template = (ROOT / "LICENSE").read_bytes().replace(b"\r\n", b"\n")
    if sha(template) != LICENSE_TEMPLATE_SHA256:
        raise ValueError("Review the license template before packaging.")
    prefix, _, rest = template.partition(b"This license is effective upon publication")
    _, marker, terms = rest.partition(b"Only the designated original portions")
    if not marker:
        raise ValueError("Missing license release paragraph.")
    reference = (
        f"This license is effective upon publication of VEIL Panel Grid and Transcode Grid {VERSION}\n"
        f"by the Licensor under tag browser-extension-v{VERSION}. The release is identified\n"
        "by the source file paths and SHA-256 digests in the attached schedule,\n"
        "also included as VEIL-scope.txt in the companion source package.\n"
        f"Schedule SHA-256: {sha(schedule)}\n"
    ).encode("utf-8")
    files = {
        **sources,
        "VEIL-scope.txt": schedule,
        "VEIL-license.txt": BOM_UTF8 + prefix + reference + marker + terms
                            + b"\n## Release schedule\n\n" + schedule,
        "THIRD_PARTY.md": (ROOT / "THIRD_PARTY.md").read_bytes(),
    }
    files["INPUTS-SHA256SUMS.txt"] = "".join(
        f"{sha(data)}  {path}\n" for path, data in sorted(files.items())
    ).encode("utf-8")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"VEIL-{VERSION}-panel-grid-source.zip"
    with zipfile.ZipFile(target, "x") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path)
    artifact = package(parser.parse_args().folder)
    print(sha(artifact.read_bytes()) + "  " + artifact.name)
