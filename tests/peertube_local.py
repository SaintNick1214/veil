"""One local private upload to a new, isolated PeerTube. No existing service is used."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import threading
import time

import httpx
from byte_browser import fixture
from destinations.adapters import PeerTube
from destinations.grid import Proof, checksum, recover, seal
from odrm.format import Invalid

PG = "postgres@sha256:69bacad2d537e24ac7f3e54cf875c3f0c2e8a985a40db3f63d27ab777748cd67"
REDIS = "redis@sha256:7c001f908c1ff6b7cb87fabf75dce17abea4de0f4a4a1e26d94a43a7c2a4ddb2"
PT = "chocobozzz/peertube@sha256:076f243b0b9af758fa0020affd3ebb94f9c0cda026724985b4b15469a763c7c5"
DK = ["docker", "--host=unix:///var/run/docker.sock"]


def docker(*args, **kwargs):
    return subprocess.check_output(DK + list(args), text=True, **kwargs).strip()


@contextmanager
def instance():
    group = "odrm-pt-" + secrets.token_hex(5)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    endpoint = "http://127.0.0.1:" + str(port)
    admin = secrets.token_urlsafe(32) + "A!"
    db = secrets.token_hex(24)
    containers = []
    docker("network", "create", "--driver", "bridge", group)

    def start(name, image, settings=None, options=(), cmd=(), foreground=False):
        opts = [
            "run",
            "--rm",
            "--log-driver=none",
            "--network",
            group,
            "--network-alias",
            name,
            "--name",
            group + "-" + name,
        ]
        env = os.environ.copy()
        for k, v in (settings or {}).items():
            opts.extend(["--env", k])
            env[k] = v
        if foreground:
            proc = subprocess.Popen(
                [*DK, *opts, *options, image, *cmd],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                env=env,
            )
            containers.append(group + "-" + name)
            return proc
        cid = docker(*opts, "--detach", *options, image, *cmd, env=env)
        containers.append(cid)
        return cid

    process = None
    try:
        pg = start(
            "postgres",
            PG,
            {"POSTGRES_DB": "peertube", "POSTGRES_PASSWORD": db},
            ["--tmpfs", "/var/lib/postgresql/data:rw,mode=0700"],
        )
        start("redis", REDIS, options=["--tmpfs", "/data:rw,mode=1777"])
        for _ in range(45):
            if (
                subprocess.call(
                    [
                        *DK,
                        "exec",
                        pg,
                        "pg_isready",
                        "-h",
                        "127.0.0.1",
                        "-U",
                        "postgres",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                == 0
            ):
                break
            time.sleep(1)
        else:
            raise AssertionError("PostgreSQL startup")
        print("Database ready", flush=True)
        config = {
            "transcoding": {
                "enabled": True,
                "threads": 2,
                "always_transcode_original_resolution": True,
                "web_videos": {"enabled": True},
                "hls": {"enabled": False},
                "resolutions": {"720p": True, "360p": False},
            },
            "signup": {"enabled": False},
            "log": {"level": "info"},
            "import": {
                "videos": {"http": {"enabled": False}, "torrent": {"enabled": False}}
            },
        }
        settings = {
            "PEERTUBE_WEBSERVER_HOSTNAME": "127.0.0.1",
            "PEERTUBE_WEBSERVER_PORT": str(port),
            "PEERTUBE_WEBSERVER_HTTPS": "false",
            "PEERTUBE_DB_NAME": "peertube",
            "PEERTUBE_DB_HOSTNAME": "postgres",
            "PEERTUBE_DB_USERNAME": "postgres",
            "PEERTUBE_DB_PASSWORD": db,
            "PEERTUBE_DB_SSL": "false",
            "PEERTUBE_REDIS_HOSTNAME": "redis",
            "PEERTUBE_SECRET": secrets.token_hex(32),
            "PT_INITIAL_ROOT_PASSWORD": admin,
            "PEERTUBE_ADMIN_EMAIL": "test@example.invalid",
            "NODE_CONFIG": json.dumps(config),
        }
        options = [
            "--tmpfs",
            "/data:rw,mode=1777",
            "--tmpfs",
            "/config:rw,mode=1777",
            "--publish",
            f"127.0.0.1:{port}:9000",
        ]
        process = start("web", PT, settings, options, foreground=True)
        seen = set()

        def observe():
            # Retain diagnostic categories only. No credentials or request URLs.
            for line in process.stdout:
                for word in (
                    "error",
                    "invalid",
                    "hostname",
                    "network",
                    "postgres",
                    "redis",
                    "cannot",
                    "authentication",
                    "config",
                    "database",
                    "FATAL",
                    "permission",
                    "user",
                    "secret",
                    "webserver",
                    "ECONNREFUSED",
                    "init",
                    "listen",
                    "ENOTFOUND",
                    "transcod",
                    "ENOENT",
                    "ffmpeg",
                    "port",
                    "plugin",
                    "warning",
                    "EACCES",
                ):
                    if word in line:
                        seen.add(word)

        threading.Thread(target=observe, daemon=True).start()
        with httpx.Client(
            base_url=endpoint + "/api/v1/", trust_env=False, timeout=2
        ) as h:
            statuses = set()
            for index in range(55):
                if index == 22:
                    check = subprocess.run(
                        [
                            *DK,
                            "exec",
                            group + "-web",
                            "node",
                            "-e",
                            'fetch("http://127.0.0.1:9000/api/v1/oauth-clients/local").then(r=>console.log(r.status)).catch(()=>console.log("offline"))',
                        ],
                        text=True,
                        capture_output=True,
                        timeout=8,
                    )
                    print(
                        "Inside readiness",
                        check.stdout.strip()[:7],
                        "outside",
                        sorted(statuses),
                        "mapping",
                        docker("port", group + "-web", "9000/tcp")
                        .strip()
                        .startswith("127.0.0.1:"),
                        flush=True,
                    )
                    if check.stdout.strip() == "200" and "200" not in statuses:
                        raise AssertionError("Docker did not expose the loopback port")
                if process.poll() is not None:
                    break
                try:
                    r = h.get("oauth-clients/local")
                    statuses.add(str(r.status_code))
                    if r.status_code == 200:
                        break
                except httpx.HTTPError as exc:
                    statuses.add(type(exc).__name__)
                time.sleep(0.6)
            else:
                raise AssertionError(
                    "PeerTube startup timeout, events " + str(sorted(seen))
                )
            if process.poll() is not None:
                raise AssertionError("PeerTube exited, events " + str(sorted(seen)))
            print("Isolated PeerTube ready", flush=True)
            client = r.json()
            response = h.post(
                "users/token",
                data={
                    "username": "root",
                    "password": admin,
                    "client_id": client["client_id"],
                    "client_secret": client["client_secret"],
                    "grant_type": "password",
                    "response_type": "code",
                },
            )
            assert response.status_code == 200, "PeerTube test login " + str(
                response.status_code
            )
            token = response.json()["access_token"]
            user = h.get(
                "users/me", headers={"Authorization": "Bearer " + token}
            ).json()
            channel = user["videoChannels"][0]["id"]
            yield {"endpoint": endpoint, "token": token, "channel": channel}
    finally:
        for cid in reversed(containers):
            subprocess.run(
                [*DK, "stop", "-t", "3", cid],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if process:
            process.wait(timeout=12)
        docker("network", "rm", group)


def exercise(cfg, tmp):
    fixture(tmp, seconds=24)
    carrier = seal(tmp / "input.mp4", tmp / "carrier.mp4", tmp / "owner.odrg")
    proof = Proof.read(tmp / "owner.odrg")
    refs = []
    api = PeerTube(cfg)
    try:
        print(
            "Prepared",
            carrier.size,
            "bytes",
            carrier.seconds,
            "carrier seconds",
            flush=True,
        )
        api.publish(carrier, refs.append)
        assert len(refs) == 1
        print("Private reservation confirmed", flush=True)
        for _ in range(300):
            info = api.info(refs[0])
            if info["state"]["id"] == 1:
                break
            time.sleep(1)
        print(
            "State",
            info["state"]["id"],
            "renditions",
            [x["resolution"]["id"] for x in info.get("files", [])],
            flush=True,
        )

        def video_digest(file):
            return subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-i",
                    str(file),
                    "-map",
                    "0:v:0",
                    "-c:v",
                    "copy",
                    "-bsf:v",
                    "h264_mp4toannexb",
                    "-f",
                    "hash",
                    "-hash",
                    "sha256",
                    "-",
                ]
            )

        original = video_digest(carrier.path)
        for height in (1080, 720):
            api.height = height
            target = tmp / f"{height}.mp4"
            delivered = api.fetch(refs[0], carrier.seconds, target)
            with httpx.Client(trust_env=False, follow_redirects=False) as client:
                bare = delivered.url.split("?")[0]
                with client.stream("GET", bare, headers={"Range": "bytes=0-1"}) as anon:
                    print("Anonymous request", anon.status_code, flush=True)
                    assert anon.status_code in (401, 403, 404)
                with client.stream(
                    "GET",
                    delivered.url,
                    headers={"Range": "bytes=0-1", "Origin": "http://127.0.0.1:30951"},
                ) as r:
                    print(
                        "File token status",
                        r.status_code,
                        "CORS",
                        r.headers.get("access-control-allow-origin")
                        in ("*", "http://127.0.0.1:30951"),
                        "TTL",
                        int(delivered.expires - time.time()),
                        flush=True,
                    )
            changed = video_digest(target) != original
            print(
                height,
                delivered.size,
                "bytes, changed video stream",
                changed,
                flush=True,
            )
            if height == 720:
                assert changed
            restored = tmp / f"restored-{height}"
            try:
                result = recover(target, proof, restored)
            except Invalid as exc:
                if height != 720 or not str(exc).startswith("Recovered only "):
                    raise
                assert not restored.exists()
                print(
                    "720p unsupported on this instance.",
                    str(exc),
                    "No output published.",
                    flush=True,
                )
                continue
            assert checksum(tmp / "input.mp4") == checksum(restored)
            print("Verified", result, flush=True)
    finally:
        api.close()


if __name__ == "__main__":
    try:
        with instance() as config, tempfile.TemporaryDirectory() as folder:
            exercise(config, Path(folder))
    except Exception as exc:
        # Never print request data, access URLs or environment values.
        import traceback

        print(
            type(exc).__name__,
            [
                (Path(t.filename).name, t.lineno)
                for t in traceback.extract_tb(exc.__traceback__)[-4:]
            ],
        )
        if isinstance(exc, (Invalid, AssertionError)):
            print(str(exc)[:260])
        raise SystemExit(1)
