"""Owner-only API, synthetic service checks and compatibility. No real accounts."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for key in ("CF_ACCOUNT_ID", "cf_key", "OWNER_ORIGIN"):
    os.environ.pop(key, None)
os.environ["PORT"] = "18479"
import admin_checks as checks
import owner_admin as admin
import server
import stream
from odrm import imports, profiles, s3
from odrm.files import Invalid
from odrm.queue import SCHEMA

ORIGIN = "http://127.0.0.1:18479"
HEAD = {"Origin": ORIGIN, "X-ODRM": server.csrf}
API = "/api/admin"
AUTH = secrets.token_hex(16)
CREDS = {"account": secrets.token_hex(16), "token": AUTH}
LOCAL = ("127.0.0.1", 40000)


def client(app=server.app, local=LOCAL):
    return TestClient(app, base_url=ORIGIN, client=local)


class Owner(unittest.TestCase):
    def setUp(self):
        stream.configure(None)
        server.jobs.clear()
        c = server.admin_console
        c.profiles = {"local": checks.LOCAL.copy()}
        c.checks.clear()
        self.c = client()
        self.addCleanup(self.c.close)
        self.addCleanup(stream.configure, None)
        self.addCleanup(server.jobs.clear)
        self.start = self.post("status")
        self.rev = self.start["revision"]

    def post(self, action, status=200, **kwargs):
        payload = {"action": action, "revision": getattr(self, "rev", None), **kwargs}
        result = self.c.post(API, headers=HEAD, json=payload)
        self.assertEqual(result.status_code, status)
        for secret in (*CREDS.values(), "private-title", "private-grant"):
            self.assertNotIn(secret, result.text)
        return result.json()

    def test_loopback_surface(self):
        self.assertTrue(self.c.get("/api/config").json()["admin"])
        for name in ("/admin", *(f"/admin/{x}" for x in admin.ASSETS)):
            reply = self.c.get(name)
            self.assertEqual(reply.status_code, 200)
            self.assertIn(
                "frame-ancestors 'self'", reply.headers["content-security-policy"]
            )
            self.assertNotIn("unsafe", reply.headers["content-security-policy"])
            self.assertEqual(reply.headers["cache-control"], "no-store")
        for name in (
            "/admin?bad=1",
            "/admin/unlisted",
            "/admin/keys.js",
            "/admin.js",
            "/admin/index.html",
            "/admin?asset=admin.js",
        ):
            self.assertEqual(self.c.get(name).status_code, 404)
        for header in (
            {"Forwarded": "for=unknown"},
            {"X-Forwarded-Host": "example.org"},
            {"X-Forwarded-For": "127.0.0.1"},
            {"X-Forwarded-Proto": "https"},
            {"X-Real-IP": "127.0.0.1"},
            {"Host": "external.example"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            self.assertEqual(self.c.get("/admin", headers=header).status_code, 404)
            self.assertEqual(
                self.c.post(
                    API, json={"action": "status"}, headers={**HEAD, **header}
                ).status_code,
                403,
            )
        for header in (
            {"Origin": ORIGIN},
            {"X-ODRM": server.csrf},
            {**HEAD, "Origin": "http://localhost:18479"},
        ):
            self.assertEqual(
                self.c.post(API, json={"action": "status"}, headers=header).status_code,
                403,
            )
        with client(local=("192.0.2.1", 3999)) as remote:
            self.assertFalse(remote.get("/api/config").json()["admin"])
            self.assertEqual(remote.get("/admin").status_code, 404)
            self.assertEqual(remote.post(API, json={}, headers=HEAD).status_code, 403)
        blocked = FastAPI()
        admin.install(
            blocked,
            base=server.BASE,
            port=server.PORT,
            hosted="https://host.example",
            controller=server.admin_console,
            error=server.error,
        )
        with client(blocked) as remote:
            self.assertEqual(remote.get("/admin").status_code, 404)
            self.assertEqual(remote.post(API, json={}, headers=HEAD).status_code, 403)
        for content, expected in ((b"[]", 400), (b"{", 400), (b" " * 131073, 413)):
            self.assertEqual(
                self.c.post(
                    API,
                    content=content,
                    headers={**HEAD, "Content-Type": "application/json"},
                ).status_code,
                expected,
            )

    def test_stream_scope_and_revision(self):
        with (
            patch.object(stream, "httpx") as net,
            patch.object(checks, "bucket_check") as unrelated,
        ):
            net.request.return_value = httpx.Response(
                200, json={"success": True, "result": {"arbitrary": AUTH}}
            )
            self.assertEqual(
                self.post("test", kind="stream", fields=CREDS)["status"], "verified"
            )
            self.assertEqual(self.post("status"), self.start)
            self.assertFalse(stream.enabled())
            view = self.post("save", kind="stream", fields=CREDS)
            self.assertEqual(view["profiles"]["stream"]["fields"], {})
            self.assertEqual(
                self.c.get("/api/config").json()["hint"], CREDS["account"][-4:]
            )
            self.assertTrue(stream.enabled())
            self.post("clear", 409, kind="stream")
            self.rev = view["revision"]
            net.request.return_value = httpx.Response(
                403, json={"errors": [{"message": AUTH}]}
            )
            self.post("save", 422, kind="stream", fields={**CREDS, "token": AUTH[::-1]})
            self.assertEqual(self.post("status"), view)
            self.assertTrue(secrets.compare_digest(stream._token(), AUTH))
            self.assertEqual(
                self.post("recheck", kind="stream")["profiles"]["stream"]["status"],
                "error",
            )
            self.assertEqual(net.request.call_count, 4)
            for call in net.request.call_args_list:
                self.assertEqual(
                    call.args,
                    (
                        "GET",
                        "https://api.cloudflare.com/client/v4/accounts/"
                        + CREDS["account"]
                        + "/stream/storage-usage",
                    ),
                )
                self.assertFalse(call.kwargs["follow_redirects"])
            self.post("jobs")
            self.post("clear", kind="stream")
            self.assertFalse(stream.enabled())
            unrelated.assert_not_called()

    def test_stream_preserves_active_work_and_concurrent_settings(self):
        job = SimpleNamespace(
            ident=secrets.token_hex(20),
            attempted=True,
            state={
                "phase": "working",
                "progress": 33,
                "name": "private-title",
                "error": "private-grant",
            },
        )
        server.jobs["work"] = job
        self.assertEqual(self.post("jobs")["comparisons"][0]["issue"], "check")
        with patch.object(stream, "verify_connection") as verify:
            self.post("save", 409, kind="stream", fields=CREDS)
            self.post("clear", 409, kind="stream")
            verify.assert_not_called()
            server.jobs.clear()
            verify.side_effect = lambda *_: stream.configure(None)
            self.post("save", 409, kind="stream", fields=CREDS)
            self.assertFalse(stream.enabled())

    def test_rejected_candidates_and_sanitized_errors(self):
        with patch.object(admin, "verify") as verify:
            for kind, values in (
                ("stream", {"account": "bad", "token": AUTH}),
                ("stream", {**CREDS, "extra": AUTH}),
                (
                    "peertube",
                    {"endpoint": "http://example.org", "channel": "1", "token": AUTH},
                ),
                (
                    "sonarr",
                    {
                        "root": "/media",
                        "labels": "x",
                        "endpoint": "https://a.example?key=bad",
                        "token": AUTH,
                    },
                ),
                (
                    "local",
                    {**checks.LOCAL, "watch": "https://name:password@example.org"},
                ),
                ("local", {**checks.LOCAL, "ttl": "0"}),
                ("radarr", {"root": "/media", "labels": "x", "token": AUTH}),
                ("nzbget", {"root": "/media", "labels": "x", "standalone": False}),
                (
                    "s3",
                    {
                        "endpoint": "https://account.r2.cloudflarestorage.com",
                        "region": "auto",
                        "access_id": AUTH,
                        "access_secret": AUTH,
                        "bucket": "demo",
                        "watch": ORIGIN,
                    },
                ),
            ):
                self.post("save", 422, kind=kind, fields=values)
            verify.assert_not_called()
            verify.side_effect = RuntimeError("private-grant" + AUTH)
            self.post("test", 502, kind="stream", fields=CREDS)
        self.assertEqual(self.start, self.post("status"))

    def test_scoped_queue_export(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            q = {k: str(base / k) for k in ("root", "store", "inbox", "owner")}
            q.update(attempts="3", delay="10")
            self.rev = self.post("save", kind="queue", fields=q)["revision"]
            self.assertEqual(self.post("jobs")["queue"]["state"], "waiting")
            for kind in imports.SERVICES:
                fields = {"root": str(base / kind), "labels": "odrm, films, odrm"}
                if kind in imports.DOWNLOADERS:
                    fields["standalone"] = True
                self.assertEqual(
                    self.post("test", kind=kind, fields=fields)["status"], "rule"
                )
                saved = self.post("save", kind=kind, fields=fields)
                self.rev = saved["revision"]
            self.post(
                "test", 422, kind="sonarr", fields={"root": q["store"], "labels": "x"}
            )
            self.post(
                "save",
                422,
                kind="sabnzbd",
                fields={
                    "root": str(base / "sonarr"),
                    "labels": "x",
                    "standalone": True,
                },
            )
            doc = self.post("export")
            self.assertEqual(doc["sources"]["sonarr"]["tags"], ["odrm", "films"])
            self.assertEqual(doc["sources"]["sabnzbd"]["categories"], ["odrm", "films"])
            self.assertEqual(set(doc["sources"]), {"manual", *imports.SERVICES})
            self.assertEqual(imports.config_value(doc)["owner"], base / "owner")
            self.assertEqual(list(base.iterdir()), [])

    @unittest.skipUnless(os.name == "posix", "POSIX worker only")
    def test_queue_is_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            q = {k: str(base / k) for k in ("root", "store", "inbox", "owner")}
            q.update(attempts="2", delay="30")
            for field in ("root", "store", "inbox", "owner"):
                Path(q[field]).mkdir(mode=0o700)
            db = base / "owner" / "queue.sqlite3"
            with closing(sqlite3.connect(db)) as con:
                con.executescript(SCHEMA)
                con.execute(
                    "INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",
                    (
                        secrets.token_hex(32),
                        "manual",
                        b"private-title",
                        "retry",
                        2,
                        100,
                        "private-grant",
                    ),
                )
                con.commit()
            (base / "inbox" / (secrets.token_hex(32) + ".odrmjob")).touch()

            def snapshot():
                return (
                    db.stat().st_mtime_ns,
                    hashlib.sha256(db.read_bytes()).digest(),
                    sorted(base.rglob("*")),
                )

            before = snapshot()
            self.post("save", kind="queue", fields=q)
            report = self.post("jobs")["queue"]
            self.assertEqual(report["state"], "available")
            self.assertEqual(report["totals"], {"retry": 1})
            self.assertEqual(report["inbox"], 1)
            self.assertEqual(report["items"][0]["issue"], "worker")
            self.assertEqual(snapshot(), before)
            Path(str(db) + "-journal").touch()
            self.assertEqual(self.post("jobs")["queue"]["state"], "busy")
            (base / "owner").chmod(0o755)
            self.assertEqual(self.post("jobs")["queue"]["state"], "unsafe")


class Services(unittest.TestCase):
    def test_read_only_routes(self):
        secret = AUTH
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        profiles_to_test = {
            "mux": {
                "token_id": secret,
                "token_secret": secret,
                "signing_id": secret,
                "signing_pem": base64.b64encode(pem).decode(),
            },
            "peertube": {
                "endpoint": "https://peer.example",
                "channel": "7",
                "token": secret,
            },
            "jellyfin": dict(
                **checks.LOCAL, endpoint="https://library.example", maps="/private/maps"
            ),
        }
        for k in imports.SERVICES:
            values = {
                "root": "/library",
                "labels": "odrm",
                "endpoint": f"https://{k}.example",
            }
            if k == "nzbget":
                values.update(username=secret, password=secret)
            else:
                values["token"] = secret
            if k in imports.DOWNLOADERS:
                values["standalone"] = True
            profiles_to_test[k] = values
        calls = []
        responses = {
            "mux": [
                (
                    "/system/v1/whoami",
                    {"data": {"permissions": ["video:read", "video:write"]}},
                )
            ],
            "peertube": [
                (
                    "/api/v1/users/me",
                    {"account": {"id": 8}, "videoChannels": [{"id": 7}]},
                ),
            ],
            "jellyfin": [
                (
                    "/System/Info/Public",
                    {"ProductName": "Jellyfin Server", "Version": "1"},
                )
            ],
            "sonarr": [
                ("/api/v3/system/status", {"appName": "Sonarr", "version": "4"})
            ],
            "radarr": [
                ("/api/v3/system/status", {"appName": "Radarr", "version": "6"})
            ],
            "nzbget": [("/jsonrpc", {"result": "26"})],
            "sabnzbd": [("/api", {"scripts": ["sabnzbd.sh"]})],
        }
        client_type = httpx.Client

        def make_client(*args, **kwargs):
            return client_type(*args, **kwargs, transport=httpx.MockTransport(handle))

        def handle(req):
            self.assertFalse(req.url.query)
            self.assertNotIn(secret, str(req.url))
            self.assertNotIn(b"BEGIN PRIVATE", req.content)
            self.assertEqual(
                req.url.host,
                "api.mux.com" if kind == "mux" else httpx.URL(fields["endpoint"]).host,
            )
            path, reply = responses[kind][len(calls)]
            self.assertEqual(req.url.path, path)
            calls.append(path)
            if kind in ("nzbget", "sabnzbd"):
                self.assertEqual(req.method, "POST")
                if kind == "nzbget":
                    self.assertEqual(json.loads(req.content)["method"], "version")
                else:
                    self.assertEqual(parse_qs(req.content)[b"mode"], [b"get_scripts"])
            else:
                self.assertEqual(req.method, "GET")
            return httpx.Response(200, json=reply)

        with patch.object(httpx, "Client", make_client):
            for kind, fields in profiles_to_test.items():
                calls.clear()
                value = checks.clean(kind, fields)
                status, note = checks.verify(kind, value, {})
                self.assertEqual(status, "verified")
                self.assertNotIn(AUTH, note)
                self.assertEqual(len(calls), len(responses[kind]))
            for kind in ("mux", "peertube", "jellyfin", "sabnzbd"):
                calls.clear()
                fields = profiles_to_test[kind]
                responses[kind][-1] = (responses[kind][-1][0], {"private-grant": AUTH})
                with self.assertRaises(checks.CheckError) as err:
                    checks.verify(kind, checks.clean(kind, fields), {})
                self.assertNotIn(AUTH, str(err.exception))

    def test_s3_no_object_access(self):
        from botocore.exceptions import ClientError

        cfg = {
            "endpoint": "https://store.example",
            "bucket": "owner-bucket",
            "region": "us-east-1",
            "access_id": AUTH,
            "access_secret": AUTH,
            "watch": ORIGIN,
        }
        sdk = Mock(
            spec=["get_bucket_acl", "get_bucket_policy", "get_bucket_cors", "close"]
        )
        sdk.get_bucket_policy.side_effect = ClientError(
            {"Error": {"Code": "NoSuchBucketPolicy"}}, "GetBucketPolicy"
        )
        sdk.get_bucket_acl.return_value = {
            "Owner": {"ID": "1"},
            "Grants": [{"Grantee": {"Type": "CanonicalUser", "ID": "1"}}],
        }
        cors = {
            "AllowedOrigins": [ORIGIN],
            "AllowedMethods": ["GET"],
            "AllowedHeaders": ["Range"],
            "ExposeHeaders": ["Content-Range"],
        }
        sdk.get_bucket_cors.return_value = {"CORSRules": [cors]}
        with patch.object(
            s3, "client", return_value=(sdk, cfg["bucket"], cfg["endpoint"])
        ):
            self.assertEqual(checks.verify("s3", cfg, {})[0], "verified")
            self.assertEqual(
                [call[0] for call in sdk.method_calls],
                ["get_bucket_policy", "get_bucket_acl", "get_bucket_cors", "close"],
            )
            for field in cors:
                sdk.get_bucket_cors.return_value = {"CORSRules": [{**cors, field: []}]}
                with self.assertRaises(checks.CheckError):
                    checks.verify("s3", cfg, {})
            sdk.get_bucket_policy.side_effect = None
            with self.assertRaises(checks.CheckError):
                checks.verify("s3", cfg, {})

    def test_profile_parser_denies_plaintext_and_type_confusion(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "sample"
            file.write_text(json.dumps({"access_secret": AUTH}))
            file.chmod(0o600)
            self.assertIn("access_secret", s3.settings(file))
            if os.name == "posix":
                file.chmod(0o644)
                with self.assertRaises(Invalid):
                    s3.settings(file)
            fake = {
                "kind": "s3",
                "format": profiles.FORMAT,
                "sealed": "aa" * 80,
                "salt": "cc" * 16,
                "iv": "bb" * 12,
            }
            with self.assertRaises(Invalid):
                profiles.decode(fake, AUTH)
            file.write_text(json.dumps(fake))
            with (
                patch.object(profiles.getpass, "getpass", side_effect=EOFError),
                self.assertRaises(Invalid),
            ):
                s3.settings(file)
            for value in (
                {**fake, "kind": "sonarr"},
                {**fake, "extra": "bad"},
                {"format": profiles.STREAM},
                [],
                None,
            ):
                with self.assertRaises(Invalid):
                    profiles.decode(value, AUTH)

    def test_public_player_excludes_admin(self):
        with tempfile.TemporaryDirectory() as tmp:
            for opt in ([], ["--mux"]):
                out = Path(tmp) / ("mux" if opt else "default")
                subprocess.run(
                    [sys.executable, ROOT / "viewer/build.py", out, *opt],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                for path in out.rglob("*"):
                    self.assertNotIn("admin", path.name)
                    self.assertNotIn(path.name, ("keys.js", "settings.js", "app.js"))
                    if path.suffix in (".html", ".js", ".mjs"):
                        content = path.read_text()
                        for marker in (
                            "/api/admin",
                            "/admin/",
                            "odrm-admin-1",
                            "adminPanel",
                            "odrm-stream-connection-1",
                        ):
                            self.assertNotIn(marker, content)


if __name__ == "__main__":
    unittest.main()
