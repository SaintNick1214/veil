"""Offline native registration smoke tests, then simulate successful event fields."""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from byte_browser import fixture
from byte_checks import ROOT

SERVICES = {
    "sonarr": "lscr.io/linuxserver/sonarr@sha256:b1741c12b620ed9345bafd5b0266c28ac8c44b46a3ee8548ab0f15c501d54156",
    "radarr": "lscr.io/linuxserver/radarr@sha256:07d984c203ea7f124d7382cf8155b3a84737f2d7877447259c9d20b69702d994",
    "nzbget": "ghcr.io/nzbgetcom/nzbget@sha256:e6a2ddc2b87f34617d399b0282859e0ade0712317b0b08033e5105e1d8e8dac7",
    "sabnzbd": "lscr.io/linuxserver/sabnzbd@sha256:cdbf9cd78f076f619610afe6b426c8a56951d5f7d1a91a74aad9c4330ec9ac77",
}


def docker(*args, code=0):
    result = subprocess.run(
        ["docker", *map(str, args)],
        check=False,
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != code:
        raise RuntimeError(
            f"Docker {args[0]} exited {result.returncode} instead of {code}"
        )
    return result.stdout


def exercise(root):
    home = root / "state"
    for directory in ("owner", "inbox", "objects"):
        (home / directory).mkdir(mode=0o700, parents=True)
    media = root / "library"
    fixture(media / "series", seconds=2)
    (media / "movies").mkdir()
    os.link(media / "series/input.mp4", media / "movies/title.mp4")
    (media / "job").mkdir()
    (media / "job/copy.mp4").write_bytes((media / "movies/title.mp4").read_bytes())
    defaults = json.loads((ROOT / "integrations/hooks/library.json").read_bytes())
    for name in ("nzbget", "sabnzbd"):
        defaults["sources"][name] = {
            "root": "/media",
            "categories": ["local"],
            "standalone": True,
        }
    config = root / "queue.json"
    config.write_text(json.dumps(defaults))
    config.chmod(0o644)
    bundle = root / "client"
    subprocess.run([sys.executable, "-B", ROOT / "deploy/hooks.py", bundle], check=True)
    with zipfile.ZipFile(bundle / "submit.pyz") as archive:
        assert set(archive.namelist()) == {
            "odrm/__init__.py",
            "odrm/files.py",
            "odrm/imports.py",
            "__main__.py",
        }
    images = {}
    suffix = secrets.token_hex(5)
    settings = [
        "--network",
        "none",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "-v",
        f"{config}:/etc/odrm.json:ro",
        "-e",
        "ODRM_QUEUE_CONFIG=/etc/odrm.json",
    ]
    runtime = [
        "run",
        "--rm",
        *settings,
        "--user",
        "1000:1000",
        "--tmpfs",
        "/config:rw,mode=1777",
        "--tmpfs",
        "/srv/odrm/inbox:rw,mode=1777",
        "-e",
        "HOME=/config",
        "-e",
        "ODRM_DISPOSABLE_TEST=1",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "DOTNET_CLI_TELEMETRY_OPTOUT=1",
        "-v",
        f"{ROOT / 'tests/hook_runtime.py'}:/qa.py:ro",
        "--entrypoint",
        "python3",
    ]
    user = f"{os.getuid()}:{os.getgid()}"
    process = [
        "run",
        "--rm",
        *settings,
        "--read-only",
        "--user",
        user,
        "-v",
        f"{media}:/media:ro",
        "-v",
        f"{home / 'inbox'}:/srv/odrm/inbox",
    ]
    events = {
        "sonarr": [
            "sonarr_eventtype=Download",
            "sonarr_series_tags=odrm",
            "sonarr_episodefile_path=/media/series/input.mp4",
        ],
        "radarr": [
            "Radarr_EventType=Download",
            "Radarr_Movie_Tags=odrm",
            "Radarr_IsUpgrade=True",
            "Radarr_MovieFile_Path=/media/movies/title.mp4",
        ],
        "nzbget": [
            "NZBPP_TOTALSTATUS=SUCCESS",
            "NZBPP_CATEGORY=local",
            "NZBPP_DIRECTORY=/media/job",
        ],
        "sabnzbd": [
            "SAB_PP_STATUS=0",
            "SAB_CAT=local",
            "SAB_COMPLETE_DIR=/media/job",
            'SAB_FILES=["copy.mp4"]',
        ],
    }
    try:
        for service, base in SERVICES.items():
            tag = f"odrm-check-{suffix}-{service}"
            print("Building and checking", service, flush=True)
            docker(
                "build",
                "--build-arg",
                "BASE=" + base,
                "--file",
                "deploy/hooks.Dockerfile",
                "-t",
                tag,
                bundle,
            )
            images[service] = tag
            print(
                docker(*runtime, tag, "-I", "-B", "/qa.py", service).strip(), flush=True
            )
            script = "nzbget/odrm.sh" if service == "nzbget" else service + ".sh"
            fields = [arg for value in events[service] for arg in ("-e", value)]
            docker(
                *process,
                *fields,
                "--entrypoint",
                "/opt/odrm-hooks/" + script,
                tag,
                code=93 if service == "nzbget" else 0,
            )
        assert len(list((home / "inbox").glob("*.odrmjob"))) == 4
        assert not any((home / "owner").iterdir())
        worker = "odrm-check-" + suffix + "-worker"
        docker("build", "--target", "encoder", "-t", worker, ".")
        images["worker"] = worker
        result = json.loads(
            docker(
                *process,
                "-v",
                f"{home / 'owner'}:/srv/odrm/owner",
                "-v",
                f"{home / 'objects'}:/srv/odrm/objects",
                worker,
                "queue",
                "work",
            )
        )
        assert (result["completed"], result["created"], result["reused"]) == (
            4,
            1,
            3,
        ), result
        print(
            "Four simulated successful events from separate app images produced one verified ciphertext."
        )
    finally:
        for tag in images.values():
            docker("image", "rm", tag)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory).resolve())
