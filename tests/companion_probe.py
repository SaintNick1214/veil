"""Check only the disposable server in the test's network-disabled namespace."""

import http.client
import json
import os
import secrets
import sys
import time
import traceback
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

PMS = 32400
SILO = 8080


def request(port, path, body=None, access=None):
    # No proxy, redirects, URL credentials, real account credentials or request logs.
    assert port in (PMS, SILO) and path.startswith("/")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Accept": "application/json" if port == SILO else "*/*"}
    if access:
        headers["Authorization"] = "Bearer " + access
    data = None
    if body is not None:
        data = json.dumps(body)
        headers["Content-Type"] = "application/json"
    try:
        conn.request("POST" if data else "GET", path, data, headers)
        response = conn.getresponse()
        return response.status, response.read(1024 * 1024)
    finally:
        conn.close()


def ready(port, path):
    for _ in range(125):
        try:
            code, data = request(port, path)
            if code == 200:
                return data
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(1)
    raise RuntimeError("Isolated server failed to start.")


def check_plex():
    data = ready(PMS, "/identity")
    server = ET.fromstring(data)
    assert server.tag == "MediaContainer" and server.get("claimed") == "0"
    assert server.get("version", "").startswith("1.43.6.11212")
    status, web = request(PMS, "/web/index.html")
    assert status == 200 and b"plex" in web.lower() and b"<html" in web.lower()
    print("Plex identity and local Web shell confirmed. Server remains unclaimed.")


def check_silo():
    status = json.loads(ready(SILO, "/api/v2/system/setup"))
    assert status["needs_setup"] is True and status["wizard_completed"] is False

    def api(path, body=None, token=None, ok=200):
        code, data = request(SILO, "/api/v2/" + path, body, token)
        if code != ok:
            raise RuntimeError(f"Test API returned {code} at {path.split('?')[0]}")
        return json.loads(data)

    # Only a fresh, offline instance. No live account, SMTP or metadata credentials.
    session = api(
        "auth/setup",
        {
            "username": "localtest",
            "email": "localtest@example.invalid",
            "password": "Aa3!" + secrets.token_urlsafe(32),
            "create_default_profile": True,
        },
        ok=201,
    )
    token = session["access_token"]
    print("Silo isolated setup complete.", flush=True)
    library = api(
        "libraries",
        {
            "name": "Synthetic",
            "type": "movies",
            "paths": ["/media"],
            "realtime_monitoring": False,
            "chapter_thumbnails_enabled": False,
            "trickplay_enabled": False,
            "trickplay_generate": False,
        },
        token,
        201,
    )
    assert library["paths"] == ["/media"]
    ident = library["id"]
    print("Silo created the movie library.", flush=True)
    scan = api("scan", {"library_id": ident}, token, 202)
    assert scan["status"] == "accepted" and scan["library_id"] == ident
    uri = "admin/metadata/items?" + urllib.parse.urlencode({"library_id": ident})
    for _ in range(60):
        rows = api(uri, token=token)["items"]
        if rows:
            break
        time.sleep(1)
    assert len(rows) == 1
    row = rows[0]
    assert ident in row["library_ids"] and row["type"] == "movie"
    assert "example" in row["title"].lower()
    print("Silo indexed the single synthetic movie.")


if __name__ == "__main__":
    if (
        not __debug__
        or not Path("/.dockerenv").is_file()
        or os.getenv("ODRM_DISPOSABLE_TEST") != "1"
        or set(os.listdir("/sys/class/net")) != {"lo"}
    ):
        sys.exit("Requires the disposable offline test container.")
    try:
        {"plex": check_plex, "silo": check_silo}[sys.argv[1]]()
    except RuntimeError as exc:
        sys.exit(str(exc))
    except Exception as exc:  # noqa: BLE001 - never print credentials or HTTP bodies
        sys.exit(
            f"Probe failed ({type(exc).__name__} at line {traceback.extract_tb(exc.__traceback__)[-1].lineno})."
        )
