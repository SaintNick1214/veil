"""Exercise a standalone Watch companion alongside a fresh, isolated media server.

No external service, user directory or account settings are accepted. The server
sees only a generated MP4. Browser playback follows a separate HTML handoff.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import os
import re
import secrets
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from byte_browser import fixture
from byte_checks import ROOT, cli, running
from hook_apps import docker
from jellyfin_local import verify_browser
from jellyfin_web import PYTHON

from odrm.http import Server

IMAGES = {
    "plex": "plexinc/pms-docker@sha256:78be67b5a53da4ca21c9c78614486b9e54a39715f2c4eb558b451c7ff49e02ff",
    "silo": "ghcr.io/silo-server/silo-server@sha256:f61c7dfaab2a43cd39a1eecaa5f50bfb1310a44395c22744ed885d7054981723",
}


@contextmanager
def instance(service, media):
    options = [
        "run",
        "-d",
        "--network",
        "none",
        "--log-driver=none",
        "--security-opt",
        "no-new-privileges",
        "--tmpfs",
        "/config:rw,exec,mode=0755",
        "--mount",
        f"type=bind,src={media},dst=/media,readonly",
    ]
    env = {
        k: os.environ[k]
        for k in ("HOME", "PATH", "DOCKER_HOST", "DOCKER_CONFIG", "XDG_RUNTIME_DIR")
        if k in os.environ
    }
    if service == "plex":
        options.extend(
            [
                "--tmpfs",
                "/transcode:rw,mode=1777",
                "-e",
                "PLEX_UID=1000",
                "-e",
                "PLEX_GID=1000",
            ]
        )
    else:
        env["SECRET_KEY"] = base64.b64encode(secrets.token_bytes(48)).decode()
        options.extend(
            [
                "--tmpfs",
                "/tmp/silo-transcode:rw,mode=1777",
                "--tmpfs",
                "/tmp/silo-download-artifacts:rw,mode=1777",
                "-e",
                "SECRET_KEY",
                "-e",
                "PUID=1000",
                "-e",
                "PGID=1000",
                "-e",
                "PORT=8080",
                "-e",
                "ENABLE_REDIS=true",
                "-e",
                "ENABLE_MEILISEARCH=false",
            ]
        )
    proc = subprocess.run(
        ["docker", *options, IMAGES[service]],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if proc.returncode:
        raise RuntimeError(
            "Could not start the disposable server. Check the pinned image and engine."
        )
    env.pop("SECRET_KEY", None)
    tag = proc.stdout.strip()
    assert re.fullmatch(r"[0-9a-f]{64}", tag)
    try:
        assert (
            docker("inspect", "--format", "{{.HostConfig.NetworkMode}}", tag).strip()
            == "none"
        )
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--network",
                "container:" + tag,
                "--security-opt",
                "no-new-privileges",
                "--log-driver=none",
                "--user",
                "1000:1000",
                "-e",
                "ODRM_DISPOSABLE_TEST=1",
                "-i",
                PYTHON,
                "python",
                "-I",
                "-B",
                "-",
                service,
            ],
            input=(ROOT / "tests/companion_probe.py").read_text(),
            text=True,
            capture_output=True,
            env=env,
            check=False,
            timeout=260,
        )
        for line in result.stdout.splitlines():
            if line.startswith(("Plex ", "Silo ")):
                print(line, flush=True)
        if result.returncode:
            detail = result.stderr.strip()
            if re.fullmatch(
                r"(Test API returned [0-9]+ at [a-z/]+|Probe failed \([a-zA-Z]+ at line [0-9]+\)\.)",
                detail,
            ):
                print(detail)
            raise RuntimeError(f"Isolated {service} server probe failed.")
        assert (
            docker("inspect", "--format", "{{.State.Running}}", tag).strip() == "true"
        )
        yield tag
    finally:
        docker("stop", "-t", "8", tag)
        docker("rm", "-v", tag)


def exercise(root, service):
    fixture(root / "fixture", seconds=6)
    library = root / "library"
    library.mkdir()
    (root / "maps").mkdir()
    source = library / "Example (2025).mp4"
    (root / "fixture/input.mp4").rename(source)
    # Permit only this disposable synthetic fixture to cross UID boundaries.
    library.chmod(0o755)
    source.chmod(0o444)
    original = hashlib.sha256(source.read_bytes()).digest()
    key = root / "owner/item.odrk"
    signer = root / "owner/http.key"
    store = root / "objects"
    companion = root / "hand-off.html"
    with instance(service, library) as tag:
        assert (
            docker(
                "exec",
                "-u",
                "1000:1000",
                tag,
                "/bin/sh",
                "-c",
                'test -r "$1"',
                "sh",
                "/media/" + source.name,
            )
            == ""
        )
        cli(
            "encode",
            source,
            "--key-out",
            key,
            "--store",
            store,
            "--captions",
            root / "fixture/cc.vtt",
        )
        cli("init-signer", "--out", signer)
        player = Server(
            ("127.0.0.1", 0),
            store,
            signer.read_bytes(),
            "http://127.0.0.1",
            root / "watch",
        )
        watch = "http://127.0.0.1:" + str(player.server_port)
        player.watch = watch  # Match the actual origin for same-origin module and font requests.
        origin = Server(("127.0.0.1", 0), store, signer.read_bytes(), watch)
        storage = "http://127.0.0.1:" + str(origin.server_port)
        subprocess.run(
            [
                sys.executable,
                "-B",
                ROOT / "viewer/build.py",
                root / "watch",
                "--storage-origin",
                storage,
            ],
            check=True,
        )
        info = cli(
            "library",
            source,
            "--store",
            store,
            "--key",
            key,
            "--signing-key",
            signer,
            "--watch",
            watch,
            "--storage",
            storage,
            "--ttl",
            "300",
            "--companion",
            companion,
        )
        assert info["companion"] and info["access"] == "separate-key"
        page = companion.read_text()
        assert all(s not in page for s in ("ODRK2.", source.name, "<script", str(root)))
        (url,) = re.findall(r'<a href="([^"]+)"', page)
        with running(player), running(origin):
            verify_browser(
                root, html.unescape(url), watch, storage, http_companion=True
            )
        out = root / "owner/restored.mp4"
        (obj,) = store.glob("*.odrb")
        cli("restore", obj, "--key", key, "--out", out)
        assert hashlib.sha256(out.read_bytes()).digest() == original
        assert hashlib.sha256(source.read_bytes()).digest() == original
        assert list(library.iterdir()) == [source]
        assert (
            docker("inspect", "--format", "{{.State.Running}}", tag).strip() == "true"
        )
        print(
            "Companion worked separately. Exactly restored the movie. Original unchanged."
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", choices=IMAGES)
    opt = parser.parse_args()
    if not __debug__ or os.name != "posix" or os.getuid() == 0:
        parser.error("Run as an unprivileged POSIX user with assertions enabled.")
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp).resolve(), opt.service)
