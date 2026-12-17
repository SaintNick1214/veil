"""Read-only checks against isolated services. No real account or live library."""

from __future__ import annotations

import base64
import json
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx
from byte_checks import ROOT
from hook_apps import SERVICES, docker
from hook_runtime import PORTS
from jellyfin_local import IMAGE as JELLYFIN
from jellyfin_local import Api
from peertube_local import instance

import admin_checks as checks

# Forward only the selected read call via a pipe to an app's private loopback.
# No port needs publishing for these four networkless containers. Only synthetic
# credentials travel over stdin. Child output is captured, never logged.
PROBE = r"""
import base64,http.client,json,os,socket,sys,subprocess,time
from pathlib import Path
sys.path.insert(0,"/qa")
from hook_runtime import launch,PORTS
if not Path("/.dockerenv").is_file() or os.getenv("ODRM_DISPOSABLE_TEST")!="1" or list(Path("/config").iterdir()):
    raise SystemExit("Disposable container required")
kind=sys.argv[1]
secret,method,path,headers,content=json.load(sys.stdin)
with subprocess.Popen(launch(kind,secret),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as app:
    try:
        for _ in range(120):
            if app.poll() is not None:raise RuntimeError("app exited")
            conn=http.client.HTTPConnection("127.0.0.1",PORTS[kind],timeout=5)
            try:
                conn.request(method,path,base64.b64decode(content),headers)
                result=conn.getresponse()
                data=result.read(1024*1024)
                if result.status!=503:
                    print(json.dumps([result.status,result.getheader('Content-Encoding','identity'),base64.b64encode(data).decode()]))
                    break
            except (OSError,http.client.HTTPException):pass
            finally:conn.close()
            time.sleep(.25)
        else:raise TimeoutError()
    finally:
        if app.poll() is None:app.terminate()
        try:app.wait(4)
        except subprocess.TimeoutExpired:app.kill()
"""


@contextmanager
def private_transport(callback):
    original = httpx.Client

    def client(*args, **kwargs):
        assert not kwargs["trust_env"] and not kwargs["follow_redirects"]
        return original(*args, transport=httpx.MockTransport(callback), **kwargs)

    with patch.object(httpx, "Client", client):
        yield


def importer(service, tag):
    secret = secrets.token_hex(16)
    values = {
        "root": "/media",
        "labels": "odrm",
        "endpoint": "http://127.0.0.1:" + str(PORTS[service]),
    }
    if service == "nzbget":
        values.update(username="qa", password=secret)
    else:
        values["token"] = secret
    if service in ("sabnzbd", "nzbget"):
        values["standalone"] = True
    calls = []

    def pipe(req):
        calls.append(req.method)
        assert len(calls) == 1 and not req.url.query
        if service == "sabnzbd":
            assert (
                req.method == "POST"
                and req.url.path == "/api"
                and b"mode=get_scripts" in req.content
            )
        elif service == "nzbget":
            assert (
                req.method == "POST"
                and req.url.path == "/jsonrpc"
                and json.loads(req.content)["method"] == "version"
            )
        else:
            assert req.method == "GET" and req.url.path == "/api/v3/system/status"
        message = [
            secret,
            req.method,
            req.url.path,
            dict(req.headers),
            base64.b64encode(req.content).decode(),
        ]
        result = subprocess.run(
            [
                "docker",
                "run",
                "-i",
                "--rm",
                "--network",
                "none",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--user",
                "1000:1000",
                "--log-driver=none",
                "--tmpfs",
                "/config:rw,exec,mode=1777",
                "-e",
                "HOME=/config",
                "-e",
                "ODRM_DISPOSABLE_TEST=1",
                "-e",
                "DOTNET_CLI_TELEMETRY_OPTOUT=1",
                "-v",
                f"{ROOT / 'tests/hook_runtime.py'}:/qa/hook_runtime.py:ro",
                "--entrypoint",
                "python3",
                tag,
                "-I",
                "-B",
                "-c",
                PROBE,
                service,
            ],
            input=json.dumps(message),
            text=True,
            capture_output=True,
            check=False,
            timeout=80,
        )
        if result.returncode:
            raise RuntimeError("Private service probe failed")
        status, encoding, body = json.loads(result.stdout)
        print(service, "HTTP", status, flush=True)
        return httpx.Response(
            status,
            headers={"Content-Encoding": encoding},
            content=base64.b64decode(body),
        )

    with private_transport(pipe):
        checked = checks.verify(service, checks.clean(service, values), {})
        assert checked[0] == "verified" and len(calls) == 1
    print(service, "event and server check passed", flush=True)


def library():
    name = "odrm-admin-jellyfin-" + secrets.token_hex(6)
    docker(
        "run",
        "--name",
        name,
        "-d",
        "--rm",
        "--network",
        "none",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--log-driver=none",
        "--user",
        "1000:1000",
        "--tmpfs",
        "/config:rw,mode=1777",
        "--tmpfs",
        "/cache:rw,mode=1777",
        JELLYFIN,
    )
    try:

        def request(req):
            assert (
                req.method == "GET"
                and req.url.path == "/System/Info/Public"
                and not req.url.query
            )
            api = Api(name)
            for _ in range(90):
                info = api.call(req.url.path, starting=True)
                if info:
                    return httpx.Response(200, json=info)
                time.sleep(0.3)
            raise TimeoutError("Jellyfin startup")

        with private_transport(request):
            cfg = {
                **checks.LOCAL,
                "endpoint": "http://127.0.0.1:8096",
                "maps": "/private/maps",
            }
            assert (
                checks.verify("jellyfin", checks.clean("jellyfin", cfg), {})[0]
                == "verified"
            )
        print("Jellyfin public system identity passed", flush=True)
    finally:
        docker("stop", "-t", "3", name)


def main():
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        scripts = Path(tmp) / "hooks"
        subprocess.run(
            [sys.executable, "-B", ROOT / "deploy/hooks.py", scripts], check=True
        )
        for service, base in SERVICES.items():
            tag = "odrm-admin-" + service + "-" + secrets.token_hex(6)
            docker(
                "build",
                "--build-arg",
                "BASE=" + base,
                "-f",
                "deploy/hooks.Dockerfile",
                "-t",
                tag,
                scripts,
            )
            try:
                importer(service, tag)
            except (checks.CheckError, RuntimeError, AssertionError, ValueError) as exc:
                failures.append(service)
                print(
                    service,
                    str(exc)
                    if isinstance(exc, checks.CheckError)
                    else type(exc).__name__,
                    flush=True,
                )
            finally:
                docker("image", "rm", tag)
    library()
    with instance() as cfg:
        cfg["channel"] = str(cfg["channel"])
        assert (
            checks.verify("peertube", checks.clean("peertube", cfg), {})[0]
            == "verified"
        )
        print("Private PeerTube account and channel owner matched", flush=True)
    if failures:
        raise SystemExit("Service check failed for " + ", ".join(failures))


if __name__ == "__main__":
    main()
