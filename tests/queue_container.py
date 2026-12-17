"""Two networkless containers. Submission has no access to keys or storage."""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import tempfile
from pathlib import Path

from byte_browser import fixture
from byte_checks import ROOT


def exercise(root):
    media = root / "media"
    home = root / "state"
    for d in ("inbox", "owner", "objects"):
        (home / d).mkdir(mode=0o700, parents=True)
    fixture(media / "series", seconds=3)
    (media / "movies").mkdir()
    episode = media / "series/input.mp4"
    movie = media / "movies/other.mp4"
    os.link(episode, movie)
    original = episode.read_bytes()
    env = dict(
        os.environ,
        ODRM_HOME=str(home),
        ODRM_MEDIA=str(media),
        ODRM_UID=str(os.getuid()),
        ODRM_GID=str(os.getgid()),
        ODRM_INPUT_MOUNT="/media",
        ODRM_QUEUE_FILE=str(ROOT / "integrations/hooks/library.json"),
    )
    name = "odrm-queue-qa-" + secrets.token_hex(5)

    def compose(*args, check=True):
        return subprocess.run(
            [
                "docker",
                "compose",
                "-p",
                name,
                "-f",
                str(ROOT / "compose.queue.yaml"),
                *args,
            ],
            env=env,
            cwd=ROOT,
            check=check,
            capture_output=True,
            text=True,
        ).stdout

    def run(*args):
        return json.loads(compose("run", "--rm", *args))

    try:
        compose("build")
        compose(
            "run",
            "--rm",
            "--entrypoint",
            "/bin/sh",
            "submit",
            "-ec",
            "test ! -e /srv/odrm/owner && test ! -e /srv/odrm/objects && test ! -w /media/series/input.mp4",
        )
        trigger = run(
            "-e",
            "sonarr_eventtype=Download",
            "-e",
            "sonarr_series_tags=odrm",
            "-e",
            "sonarr_episodefile_path=/media/series/input.mp4",
            "--entrypoint",
            "/hooks/sonarr.sh",
            "submit",
        )
        assert trigger["queued"] and not list((home / "owner").iterdir())
        assert run("submit", "queue", "enqueue", "/media/movies/other.mp4")["queued"]
        result = run("worker")
        assert (result["created"], result["reused"], result["completed"]) == (
            1,
            1,
            2,
        ), result
        jobs = run("worker", "queue", "status")["jobs"]
        assert len(jobs) == 2 and jobs[0]["outputs"] == jobs[1]["outputs"]
        output = jobs[0]["outputs"][0]
        run(
            "worker",
            "restore",
            "/srv/odrm/objects/" + output["id"] + ".odrb",
            "--key",
            "/srv/odrm/owner/" + output["keyFile"],
            "--out",
            "/srv/odrm/owner/restored.mp4",
        )
        assert (
            original
            == (home / "owner/restored.mp4").read_bytes()
            == movie.read_bytes()
            == episode.read_bytes()
        )
        assert movie.stat().st_ino == episode.stat().st_ino
        print(
            f"Container hooks, separate keyless inbox, worker restart and exact {len(original)}-byte restore passed."
        )
    finally:
        compose("down", "--volumes", "--rmi", "local", check=False)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        exercise(Path(t).resolve())
