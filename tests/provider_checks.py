"""Mock contract checks, command entry points and original-byte verification."""

import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from byte_browser import fixture
from byte_checks import ROOT
from destinations.__main__ import credentials
from destinations.adapters import Cloudflare, Mux, PeerTube
from destinations.grid import Carrier, Proof, geometry, meta_for
from odrm.format import Invalid


class Contract(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.file = self.tmp / "carrier.mp4"
        self.file.write_bytes(secrets.token_bytes(90))
        self.carrier = Carrier(self.file, 1, "dummy")

    def test_stream_environment(self):
        args = argparse.Namespace(stream_env=True, mux_env=False, settings=None)
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(Invalid):
                credentials(args)
            os.environ.update(CF_ACCOUNT_ID="1" * 32, cf_key="mock-secret")
            self.assertEqual(
                credentials(args),
                dict(provider="cloudflare", account="1" * 32, token="mock-secret"),
            )
            self.assertNotIn("cf_key", os.environ)
            self.assertNotIn("CF_ACCOUNT_ID", os.environ)

    def test_grid_bounds(self):
        for count in (1, 255, 256, 36000):
            n, w, cap = geometry(96892 * count)
            self.assertEqual((n, w, cap), (count, 4038, 96892))
            meta = meta_for(bytes(16), cap * n, n - 1)
            self.assertEqual(meta[:4], b"ODC3" if n <= 255 else b"ODC4")
            self.assertEqual(
                int.from_bytes(meta[28:], "big"), n - 1 if n <= 255 else n << 16 | n - 1
            )
        with self.assertRaises(Invalid):
            geometry(96892 * 36000 + 1)

    def test_mux(self):
        pem = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cfg = dict(
            token_id="user",
            token_secret="local-test",
            signing_id="kidtest",
            signing_pem=pem.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ).decode(),
        )
        called = []
        policy = "signed"

        def respond(req):
            path = req.url.path
            called.append((req.method, path))
            if req.url.host != "api.mux.com":
                self.assertNotIn("authorization", req.headers)
                self.assertNotIn("cookie", req.headers)
                if req.url.host == "storage.googleapis.com":
                    self.assertEqual(req.content, self.file.read_bytes())
                    return httpx.Response(200)
                self.assertEqual(req.url.host, "stream.mux.com")
                self.assertEqual(path, "/play/highest.mp4")
                claims = jwt.decode(
                    req.url.params["token"],
                    pem.public_key(),
                    algorithms=["RS256"],
                    audience="v",
                )
                self.assertEqual((claims["sub"], claims["kid"]), ("play", "kidtest"))
                self.assertLessEqual(claims["exp"], time.time() + 3600)
                return httpx.Response(200, content=self.file.read_bytes())
            self.assertTrue(req.headers["authorization"].startswith("Basic "))
            if path == "/video/v1/uploads":
                settings = json.loads(req.content)["new_asset_settings"]
                self.assertEqual(settings["playback_policies"], ["signed"])
                self.assertEqual(
                    settings["static_renditions"], [{"resolution": "highest"}]
                )
                data = {
                    "id": "transfer",
                    "url": "https://storage.googleapis.com/tests/one",
                }
            elif path == "/video/v1/uploads/transfer":
                data = {"asset_id": "movie"}
            else:
                self.assertEqual(path, "/video/v1/assets/movie")
                data = {
                    "status": "ready",
                    "playback_ids": [{"id": "play", "policy": policy}],
                    "static_renditions": {
                        "files": [{"status": "ready", "name": "highest.mp4"}]
                    },
                }
            return httpx.Response(200, json={"data": data})

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            with self.assertRaises(Invalid):
                Mux(dict(cfg, signing_pem="invalid"), client)
            self.assertEqual(called, [])
            args = argparse.Namespace(mux_env=True, stream_env=False, settings=None)
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(Invalid):
                    credentials(args)
                os.environ.update(
                    MUX_TOKEN_ID=cfg["token_id"],
                    MUX_TOKEN_SECRET=cfg["token_secret"],
                    MUX_SIGNING_KEY_ID=cfg["signing_id"],
                    MUX_SIGNING_PRIVATE_KEY=base64.b64encode(
                        cfg["signing_pem"].encode()
                    ).decode(),
                )
                api = Mux(credentials(args), client)
                self.assertFalse(any(name.startswith("MUX_") for name in os.environ))
            self.assertEqual(
                Mux(cfg, client).pem.public_key().public_numbers(),
                api.pem.public_key().public_numbers(),
            )
            ids = []
            api.publish(self.carrier, ids.append)
            self.assertEqual(ids, ["transfer"])
            delivery = api.fetch("transfer", 1, self.tmp / "returned")
            self.assertEqual(delivery.size, 90)
            self.assertEqual(
                self.file.read_bytes(), (self.tmp / "returned").read_bytes()
            )
            self.assertNotIn("token=", repr(delivery))
            policy = "public"
            with self.assertRaises(Invalid):
                api.fetch("transfer", 1, self.tmp / "unsafe")
            self.assertEqual(sum(m == "PUT" for m, p in called), 1)
            self.assertFalse((self.tmp / "unsafe").exists())

    def test_redirects_and_privacy(self):
        calls = []

        def respond(req):
            calls.append(req.url.host)
            if req.method == "POST":
                self.assertEqual(json.loads(req.content)["privacy"], 3)
                return httpx.Response(
                    201, headers={"location": "https://unexpected.example/new"}
                )
            return httpx.Response(200, json={"uuid": "asset", "privacy": {"id": 1}})

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            api = PeerTube(
                dict(endpoint="https://peer.example", channel=1, token="ephemeral"),
                client,
            )
            with self.assertRaises(Invalid):
                api.publish(self.carrier, lambda x: None)
            with self.assertRaises(Invalid):
                api.fetch("asset", 1, self.tmp / "download")
            self.assertEqual(calls, ["peer.example", "peer.example"])

    def test_cloudflare(self):
        # Never make network requests, including when local bindings exist.
        adapter = Cloudflare({"account": "0" * 32, "token": "simulation"})
        uid = "a" * 32

        def put(job):
            self.assertEqual(job.carrier, self.file)
            job.uid = uid

        def download(job, path, *args, **kw):
            self.assertEqual(job.uid, uid)
            path.write_bytes(self.file.read_bytes())

        with (
            patch.object(adapter.stream, "publish", put),
            patch.object(adapter.stream, "download", download),
            patch.object(
                adapter.stream,
                "share_link",
                lambda u: {"expires": int(time.time() + 600), "url": "synthetic"},
            ),
        ):
            ids = []
            adapter.publish(self.carrier, ids.append)
            self.assertEqual(ids, [uid])
            self.assertEqual(adapter.fetch(uid, 1, self.tmp / "private").size, 90)

    def test_entrypoints(self):
        fixture(self.tmp, seconds=1)
        proof = self.tmp / "test.odrg"

        def run(*args, error=False):
            p = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "destinations",
                    *map(str, args),
                    "--proof",
                    str(proof),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(p.returncode, 1 if error else 0, p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            return p

        p = run("grid", self.tmp / "input.mp4", "--out", self.tmp / "test.mp4")
        self.assertNotIn(Proof.read(proof).key.hex(), p.stdout + p.stderr)
        run("check", self.tmp / "test.mp4", "--out", self.tmp / "restored.mp4")
        self.assertEqual(
            (self.tmp / "input.mp4").read_bytes(),
            (self.tmp / "restored.mp4").read_bytes(),
        )
        cfg = self.tmp / "settings.odrmcredentials"
        cfg.write_text(
            json.dumps(
                {
                    "provider": "peertube",
                    "endpoint": "http://127.0.0.1:1",
                    "channel": 1,
                    "token": "ephemeral",
                }
            )
        )
        cfg.chmod(0o600)
        receipt = self.tmp / "test.odrmreceipt"
        p = run(
            "publish",
            self.tmp / "test.mp4",
            "--settings",
            cfg,
            "--receipt",
            receipt,
            error=True,
        )
        self.assertIn("confirm", p.stderr)
        self.assertFalse(receipt.exists())
        p = run(
            "publish",
            self.file,
            "--settings",
            cfg,
            "--receipt",
            receipt,
            "--confirm-private-upload",
            error=True,
        )
        self.assertIn("does not match", p.stderr)
        self.assertFalse(receipt.exists())


if __name__ == "__main__":
    unittest.main()
