"""Dispatch native events from four real service images and verify the encrypted results.

Run only with a local Docker engine. All inputs, test configuration, state, keys
and application libraries are generated in fresh temporary directories.
"""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from byte_browser import fixture
from byte_checks import ROOT
from hook_apps import SERVICES, docker

SAFE = [
    "--cap-drop",
    "ALL",
    "--security-opt",
    "no-new-privileges",
    "--user",
    f"{os.getuid()}:{os.getgid()}",
]
TEMP = ["--tmpfs", "/config:rw,exec,mode=1777", "-e", "HOME=/config"]


@contextlib.contextmanager
def local_fixture(tag, root):
    # NZBGet's functional-test tool turns our generated MP4 into a local
    # fixture. Both clients use this same network-disabled namespace.
    start = """set -eu
mkdir -p /config/samples/sample
cp /fixture/input.mp4 /config/samples/sample/clip.mp4
/app/nzbget/nzbget --nserv -d /config/samples -v 0 -z 300000 -q
/app/nzbget/nzbget --nserv -d /config/samples -v 0 -i 1
"""
    ident = docker(
        "run",
        "-d",
        *SAFE,
        *TEMP,
        "--log-driver=none",
        "--network",
        "none",
        "-v",
        f"{root / 'fixture'}:/fixture:ro",
        "--entrypoint",
        "/bin/sh",
        tag,
        "-c",
        start,
    ).strip()
    try:
        assert (
            docker("inspect", "--format", "{{.HostConfig.NetworkMode}}", ident).strip()
            == "none"
        )
        for _ in range(80):
            try:
                plan = docker("exec", ident, "cat", "/config/samples/sample.nzb")
            except RuntimeError:
                time.sleep(0.12)
                continue
            if "</nzb>" in plan:
                break
            time.sleep(0.12)
        else:
            raise TimeoutError("fixture")
        index = root / "sample.nzb"
        index.write_text(plan)
        yield ["--network", "container:" + ident, "-v", f"{index}:/sample.nzb:ro"]
    finally:
        docker("stop", "-t", "2", ident)
        docker("rm", "-v", ident)


@contextlib.contextmanager
def build(root):
    folder = root / "hooks"
    subprocess.run([sys.executable, "-B", ROOT / "deploy/hooks.py", folder], check=True)
    images = {}
    prefix = "odrm-dispatch-" + secrets.token_hex(6) + "-"
    try:
        for service, image in SERVICES.items():
            tag = prefix + service
            docker(
                "build",
                "--build-arg",
                "BASE=" + image,
                "-f",
                "deploy/hooks.Dockerfile",
                "-t",
                tag,
                folder,
            )
            images[service] = tag
        docker("build", "--target", "encoder", "-t", prefix + "worker", ".")
        images["worker"] = prefix + "worker"
        yield images
    finally:
        for tag in images.values():
            docker("image", "rm", tag)


def verify_job(root, media, tag, service, original, known):
    def run(*args):
        return json.loads(
            docker(
                "run",
                "--rm",
                *SAFE,
                "--network",
                "none",
                "--read-only",
                "-v",
                f"{root / 'queue.json'}:/etc/odrm.json:ro",
                "-e",
                "ODRM_QUEUE_CONFIG=/etc/odrm.json",
                "-v",
                f"{media}:/media:ro",
                "-v",
                f"{root / 'inbox'}:/srv/odrm/inbox",
                "-v",
                f"{root / 'owner'}:/srv/odrm/owner",
                "-v",
                f"{root / 'objects'}:/srv/odrm/objects",
                tag,
                *args,
            )
        )

    (pending,) = (root / "inbox").glob("*.odrmjob")
    result = run("queue", "work")
    assert (
        result["completed"] == 1
        and result["reused"] == int(original in known)
        and result["created"] == int(original not in known)
    ), result
    state = run("queue", "status")
    job = state["jobs"][-1]
    assert (
        job["job"] == pending.stem
        and job["source"] == service
        and job["state"] == "completed"
        and not state["inbox"]
    )
    (output,) = job["outputs"]
    existing = known.setdefault(original, output)
    assert existing == output
    restored = f"{service}-{original}"
    run(
        "restore",
        "/srv/odrm/objects/" + output["id"] + ".odrb",
        "--key",
        "/srv/odrm/owner/" + output["keyFile"],
        "--out",
        "/srv/odrm/owner/" + restored,
    )
    expected = (root / "fixture" / original).read_bytes()
    assert (root / "owner" / restored).read_bytes() == expected
    print(service, original, len(expected), "B restored", flush=True)


def dispatch(root, images, service, network, known):
    print("Testing", service, flush=True)
    media = root / service
    gate = root / (service + "-check")
    media.mkdir()
    gate.mkdir()
    cmd = [
        "docker",
        "run",
        "--rm",
        *SAFE,
        *TEMP,
        *network,
        "--log-driver=none",
        "-v",
        f"{root / 'fixture'}:/fixture:ro",
        "-v",
        f"{root / 'queue.json'}:/etc/odrm.json:ro",
        "-v",
        f"{root / 'inbox'}:/srv/odrm/inbox",
        "-v",
        f"{media}:/media",
        "-v",
        f"{gate}:/gate",
        "-e",
        "ODRM_DISPOSABLE_TEST=1",
        "-e",
        "DOTNET_CLI_TELEMETRY_OPTOUT=1",
        "-v",
        f"{ROOT / 'tests/hook_runtime.py'}:/hook_runtime.py:ro",
        "-v",
        f"{ROOT / 'tests/dispatch_runtime.py'}:/test.py:ro",
        "--entrypoint",
        "python3",
        images[service],
        "-I",
        "-B",
        "/test.py",
        service,
    ]
    originals = ["input.mp4"]
    if service in ("sonarr", "radarr"):
        originals.append("upgrade.mp4")
    # The application and real hook finish first. The disposable test driver
    # then holds the next upgrade while a fresh, networkless worker runs.
    with subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.DEVNULL) as proc:
        try:
            for i, original in enumerate(originals):
                for _ in range(600):
                    if (gate / f"posted-{i}").exists():
                        break
                    if proc.poll() is not None:
                        raise RuntimeError(f"{service} ended early ({proc.returncode})")
                    time.sleep(0.15)
                else:
                    raise TimeoutError(service)
                verify_job(root, media, images["worker"], service, original, known)
                (gate / f"checked-{i}").touch()
            assert proc.wait(timeout=40) == 0
        finally:
            (gate / "abort").touch()


def exercise(root):
    for name in ("inbox", "objects", "owner"):
        (root / name).mkdir(mode=0o700)
    fixture(root / "fixture", seconds=2)
    fixture(root / "second", seconds=3)
    shutil.copyfile(root / "second/input.mp4", root / "fixture/upgrade.mp4")
    opts = json.loads((ROOT / "integrations/hooks/library.json").read_text())
    for name in ("sabnzbd", "nzbget"):
        opts["sources"][name] = {
            "root": "/media",
            "categories": ["local"],
            "standalone": True,
        }
    (root / "queue.json").write_text(json.dumps(opts))
    known = {}
    with build(root) as images:
        for service in ("sonarr", "radarr"):
            dispatch(root, images, service, ["--network", "none"], known)
        with local_fixture(images["nzbget"], root) as network:
            for service in ("nzbget", "sabnzbd"):
                dispatch(root, images, service, network, known)
    assert len(known) == len(list((root / "objects").glob("*.odrb"))) == 2
    assert not list((root / "inbox").iterdir())
    print(
        "Six native messages, two ciphertexts, four verified reuses and six exact restores."
    )


if __name__ == "__main__":
    if not __debug__ or os.getuid() == 0:
        sys.exit("Run unprivileged with assertions enabled.")
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp).resolve())
