"""Build an offline inbox-only hook bundle. Requires POSIX sh and Python >=3.10."""

import argparse
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = """
import argparse
import json
import os
from pathlib import Path
from odrm.imports import SERVICES, config, submit

parser=argparse.ArgumentParser(prog="odrm-submit")
parser.add_argument("queue",choices=["queue"])
parser.add_argument("--config",type=Path,default=os.getenv("ODRM_QUEUE_CONFIG"))
parser.add_argument("hook",choices=["hook"])
parser.add_argument("source",choices=SERVICES)
parser.add_argument("--dry-run",action="store_true")
args=parser.parse_args()
try:
    print(json.dumps(submit(config(args.config),args),separators=(",",":")))
except (OSError,ValueError,OverflowError,RuntimeError):
    raise SystemExit("Cannot submit event. Check scope, paths, permissions and service configuration.")
"""


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(out / "submit.pyz", "x") as archive:
        for name in ("odrm/__init__.py", "odrm/files.py", "odrm/imports.py"):
            archive.write(ROOT / name, name)
        archive.writestr("__main__.py", ENTRYPOINT)
    wrapper = out / "odrm-submit"
    wrapper.write_text(
        '#!/bin/sh\nset -eu\nexec python3 -I -B "$(dirname "$0")/submit.pyz" "$@"\n'
    )
    wrapper.chmod(0o755)
    for name in (
        "sonarr.sh",
        "radarr.sh",
        "sabnzbd.sh",
        "nzbget/odrm.sh",
        "nzbget/manifest.json",
    ):
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "integrations/hooks" / name, dest)
        dest.chmod(0o755 if name.endswith(".sh") else 0o644)


if __name__ == "__main__":
    build()
