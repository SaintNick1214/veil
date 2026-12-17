"""Runs only inside an ephemeral networkless test container with fresh /config."""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PORTS = {"sonarr": 8989, "radarr": 7878, "sabnzbd": 8080, "nzbget": 6789}
HOOKS = "/opt/odrm-hooks"


def call(service, path, headers, body=None):
    url = f"http://127.0.0.1:{PORTS[service]}{path}"
    data = json.dumps(body).encode() if body is not None else None
    request = Request(
        url, data=data, headers=headers | {"Content-Type": "application/json"}
    )
    with urlopen(request, timeout=12) as response:
        return json.loads(response.read() or b"null")


def launch(service, secret):
    if service in ("sonarr", "radarr"):
        Path("/config/config.xml").write_text(f"""<Config>
<BindAddress>127.0.0.1</BindAddress><Port>{PORTS[service]}</Port>
<ApiKey>{secret}</ApiKey><LaunchBrowser>False</LaunchBrowser>
<AnalyticsEnabled>False</AnalyticsEnabled><LogLevel>off</LogLevel>
</Config>""")
        return [f"/app/{service}/bin/{service.title()}", "-nobrowser", "-data=/config"]
    if service == "sabnzbd":
        Path("/config/sab.ini").write_text(f"""[misc]
api_key = {secret}
script_dir = {HOOKS}
download_dir = /config/incomplete
complete_dir = /config/complete
check_new_rel = 0
""")
        return [
            sys.executable,
            "/app/sabnzbd/SABnzbd.py",
            "-f",
            "/config/sab.ini",
            "-s",
            "127.0.0.1:8080",
            "-l",
            "-1",
            "-b",
            "0",
            "-p",
        ]
    shutil.copytree(HOOKS + "/nzbget", "/config/scripts/OdrmQueue")
    config = Path("/app/nzbget/share/nzbget/nzbget.conf").read_text()
    for key, value in {
        "MainDir": "/config/data",
        "ScriptDir": "/config/scripts",
        "ControlIP": "127.0.0.1",
        "ControlUsername": "qa",
        "ControlPassword": secret,
        "WriteLog": "none",
    }.items():
        config = re.sub(f"(?m)^{key}=.*$", key + "=" + value, config)
    Path("/config/nzbget.conf").write_text(config)
    return ["/app/nzbget/nzbget", "-s", "-c", "/config/nzbget.conf"]


def nzbget(secret, method):
    auth = base64.b64encode(("qa:" + secret).encode()).decode()
    return call(
        "nzbget",
        "/jsonrpc",
        {"Authorization": "Basic " + auth},
        {
            "method": method,
            "params": [True] if method == "loadextensions" else [],
            "id": 1,
        },
    )["result"]


def probe(service, secret):
    if service in ("sonarr", "radarr"):
        return call(service, "/api/v3/system/status", {"X-Api-Key": secret})["version"]
    if service == "nzbget":
        return nzbget(secret, "version")
    return call(service, "/api?mode=version&output=json&apikey=" + secret, {})[
        "version"
    ]


def verify(service, secret):
    if service in ("sonarr", "radarr"):
        headers = {"X-Api-Key": secret}
        schemas = call(service, "/api/v3/notification/schema", headers)
        script = next(x for x in schemas if x["implementation"] == "CustomScript")
        script.update(name="Local test", onDownload=True, onUpgrade=True)
        path = next(x for x in script["fields"] if x["name"] == "path")
        path["value"] = HOOKS + f"/{service}.sh"
        call(service, "/api/v3/notification/test", headers, script)
        return "native Custom Script test"
    if service == "nzbget":
        templates = nzbget(secret, "loadextensions")
        assert any(
            t.get("Name") == "OdrmQueue" and t.get("PostScript") for t in templates
        )
        return "native POST-PROCESSING extension discovery"
    scripts = call(service, "/api?mode=get_scripts&output=json&apikey=" + secret, {})
    assert "sabnzbd.sh" in str(scripts)
    return "native get_scripts discovery"


def run(service):
    if (
        os.getenv("ODRM_DISPOSABLE_TEST") != "1"
        or not Path("/.dockerenv").exists()
        or list(Path("/config").iterdir())
    ):
        raise SystemExit("Requires a fresh disposable container.")
    secret = secrets.token_hex(16)
    with subprocess.Popen(
        launch(service, secret), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT
    ) as app:
        try:
            for _ in range(90):
                if app.poll() is not None:
                    raise SystemExit(
                        f"{service} exited during startup with code {app.returncode}"
                    )
                try:
                    version = probe(service, secret)
                    break
                except (URLError, ConnectionError, TimeoutError):
                    time.sleep(0.3)
            else:
                raise SystemExit(f"{service} startup timed out")
            if not re.fullmatch(r"[a-zA-Z0-9_.+-]+", str(version)):
                raise SystemExit("Unexpected version")
            print(service, version, "started", flush=True)
            result = verify(service, secret)
            assert not list(Path("/srv/odrm/inbox").iterdir())
            print(service, result, "passed, no job created", flush=True)
        except HTTPError as e:
            raise SystemExit(f"{service} status {e.code}") from None
        finally:
            if app.poll() is None:
                app.terminate()
                try:
                    app.wait(4)
                except subprocess.TimeoutExpired:
                    app.kill()


if __name__ == "__main__":
    run(sys.argv[1])
