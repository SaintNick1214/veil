"""Synthetic grant lifecycle, key custody, migration and HTTP boundary."""

import asyncio
import base64
import hashlib
import json
import os
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from grants.api import Service
from grants.policy import Refused, decode, execute, proof
from grants.store import MIGRATIONS, Store, transaction
from odrm.files import save_private
from odrm.format import b64, key_text

ISSUER = "https://issuer.example"
WATCH = "https://watch.example"


class Sharing(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.master = self.root / "master"
        save_private(self.master, secrets.token_bytes(32))
        self.store = Store(self.root / "data", ISSUER, self.master, initialize=True)
        self.asset = secrets.token_hex(16)
        self.secret = secrets.token_bytes(32)
        self.key = key_text(self.asset, self.secret)
        self.call("asset", name="Video", key=self.key)
        self.grant = self.call("grant", name="Personal", asset=self.asset)["id"]

    def call(self, operation, **fields):
        return execute(self.store, operation, {"issuer": ISSUER, **fields})

    def denied(self, op, code="denied", **fields):
        with self.assertRaises(Refused) as ctx:
            self.call(op, **fields)
        self.assertEqual(ctx.exception.code, code)

    def enrollment(self, grant=None, **options):
        invite = self.call("invite", id=grant or self.grant, **options)
        token = invite["invite"].split()[-1]
        signer = ed25519.Ed25519PrivateKey.generate()
        wrapper = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        signing = b64(signer.public_key().public_bytes_raw())
        wrapping = b64(
            wrapper.public_key().public_bytes(
                serialization.Encoding.DER,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        signature = b64(signer.sign(proof(ISSUER, "enroll", token, signing, wrapping)))
        return (
            invite,
            {
                "token": token,
                "signing": signing,
                "wrapping": wrapping,
                "signature": signature,
            },
            signer,
            wrapper,
        )

    def device(self, grant=None):
        _, body, signer, wrapper = self.enrollment(grant)
        device = self.call("enroll", **body)["id"]
        return device, signer, wrapper

    def challenge(self, device, signer, asset=None):
        fields = {"device": device, "asset": asset or self.asset}
        fields.update(self.call("challenge", **fields))
        context = proof(ISSUER, "issue", device, fields["asset"], fields["nonce"])
        fields["signature"] = b64(signer.sign(context))
        return fields, context

    def test_standard_invitation(self):
        self.denied("invite", "invalid", id=self.grant, standard=True)
        self.assertFalse(self.call("status")["invites"])

        def attach(origin):
            url = origin + "/" + self.asset + ".odrb?sig=private"
            link = (
                WATCH
                + "/#odrm="
                + b64(json.dumps({"v": 2, "url": url, "id": self.asset}).encode())
            )
            self.call("locator", id=self.asset, link=link)

        attach("https://media.example")
        self.call(
            "pair",
            asset=self.asset,
            origin="https://stock.example",
            item=secrets.token_hex(16),
            durationMs=35000,
        )
        result = self.call("invite", id=self.grant, standard=True)
        prefix, token = result["standard"].split("!")
        self.assertEqual(token, result["invite"].split()[-1])
        encoded = prefix.removeprefix("veil://grant/v2#")
        info = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        self.assertEqual(
            info,
            {
                "issuer": ISSUER,
                "store": "https://media.example",
                "origins": ["https://stock.example"],
            },
        )
        self.assertNotIn(token, json.dumps(self.call("status")))
        _, body, _, _ = self.enrollment()
        payload = dict(
            body, deployment=info, jellyfin="direct-v1", origins=info["origins"]
        )
        attach("https://second.example")
        self.denied("enroll", "conflict", **payload)
        attach(info["store"])
        self.assertEqual(self.call("enroll", **payload)["deployment"], info)
        self.denied("enroll", "invite", **payload)

    def test_unlinked_carrier(self):
        sites = ["https://video.example"]
        invite, body, signer, _ = self.enrollment(standard=True, frames=sites)
        data = invite["standard"].split("#")[1].split("!")[0]
        info = json.loads(base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)))
        self.assertEqual(
            info, dict(issuer=ISSUER, store=None, frames=sites, origins=[])
        )
        result = self.call(
            "enroll", **body, deployment=info, jellyfin="direct-v1", origins=[]
        )
        self.assertEqual(result["asset"], self.asset)
        self.assertFalse(result["jellyfin"])
        fields, _ = self.challenge(result["id"], signer)
        fields["signature"] = b64(
            signer.sign(
                proof(
                    ISSUER,
                    "issue",
                    result["id"],
                    self.asset,
                    fields["nonce"],
                    "frames-v1",
                )
            )
        )
        self.assertEqual(
            set(self.call("issue", transport="frames-v1", **fields)), {"wrapped"}
        )
        self.call("disable", id=self.asset)
        self.denied("invite", "invalid", id=self.grant, standard=True, frames=sites)

    def test_frame_invitation(self):
        store = "https://media.example"
        url = store + "/" + self.asset + ".odrb"
        link = (
            WATCH
            + "/#odrm="
            + b64(json.dumps({"v": 2, "url": url, "id": self.asset}).encode())
        )
        self.call("locator", id=self.asset, link=link)
        sites = ["https://app.plex.tv", "https://www.youtube.com"]
        for bad in (
            [],
            None,
            "invalid",
            sites[::-1],
            sites * 2,
            [ISSUER],
            ["http://127.0.0.1:8000"],
            [sites[0] + "/path"],
            ["https://app.plex.tv."],
            ["https://www.youtube.com/watch"],
            [f"https://site{i:03}.example" for i in range(330)],
        ):
            self.denied("invite", "invalid", id=self.grant, standard=True, frames=bad)
        self.denied("invite", "invalid", id=self.grant, frames=sites)
        collection = self.call("collection", name="Group")["id"]
        self.call("add", collection=collection, asset=self.asset)
        group = self.call("grant", name="Group", collection=collection)["id"]
        self.denied("invite", "invalid", id=group, standard=True, frames=sites)
        invite, body, signer, wrapper = self.enrollment(standard=True, frames=sites)
        data = invite["standard"].split("#")[1].split("!")[0]
        info = json.loads(base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)))
        self.assertEqual(
            info, dict(issuer=ISSUER, store=store, frames=sites, origins=[])
        )
        payload = dict(body, jellyfin="direct-v1", origins=[])
        self.denied("enroll", "conflict", **body)
        for bad in (sites[:1], sites + ["https://wrong.example"], None):
            self.denied(
                "enroll", "conflict", **payload, deployment=dict(info, frames=bad)
            )
        device = self.call("enroll", **payload, deployment=info)["id"]
        self.denied("enroll", "invite", **payload, deployment=info)
        fields, _ = self.challenge(device, signer)
        fields["transport"] = "frames-v1"
        self.denied("issue", "proof", **fields)
        context = proof(
            ISSUER, "issue", device, self.asset, fields["nonce"], "frames-v1"
        )
        fields["signature"] = b64(signer.sign(context))
        self.denied("issue", "invalid", jellyfin={}, **fields)
        result = self.call("issue", **fields)
        self.assertEqual(set(result), {"wrapped"})
        self.assertEqual(
            wrapper.decrypt(
                decode(result["wrapped"], 384),
                padding.OAEP(
                    mgf=padding.MGF1(hashes.SHA256()),
                    algorithm=hashes.SHA256(),
                    label=context,
                ),
            ),
            self.secret,
        )
        self.denied("issue", "proof", **fields)
        other, sk, _ = self.device()
        other_fields, _ = self.challenge(other, sk)
        self.denied("issue", transport="frames-v1", **other_fields)
        self.call("revoke", id=self.grant)
        self.denied("challenge", device=device, asset=self.asset)

    def test_variable_publication_counts(self):
        url = "https://media.example/" + self.asset + ".odrb"
        link = WATCH + "/#odrm=" + b64(json.dumps({"v":2,"url":url,"id":self.asset}).encode())
        self.call("locator", id=self.asset, link=link)
        origins = [f"https://lib{i:02}.example" for i in range(31)]
        for i, origin in enumerate(origins):
            self.call("pair", asset=self.asset, item=f"{i:032x}", origin=origin,
                      durationMs=86400001)
        frames = [f"https://play{i:02}.example" for i in range(32)]
        invite, body, _, _ = self.enrollment(standard=True, frames=frames)
        data = invite["standard"].split("#")[1].split("!")[0]
        info = json.loads(base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)))
        self.assertEqual(info["origins"], origins)
        self.assertEqual(info["frames"], frames)
        # Adding many items on an already approved origin changes the reply
        # size without changing the recipient's signed list of sites.
        extras = [
            self.call("pair", asset=self.asset, item=f"{i:032x}",
                      origin=origins[0], durationMs=1000)["id"]
            for i in range(100, 210)
        ]
        self.denied("invite", "size", id=self.grant, standard=True, frames=frames)
        self.denied("enroll", "size", **body, jellyfin="direct-v1", origins=origins,
                    deployment=info)
        for item in extras:
            self.call("unpair", id=item)
        # The oversized reply rolled back. This exact code must still work.
        saved = self.call("enroll", **body, jellyfin="direct-v1", origins=origins,
                          deployment=info)
        self.assertEqual(len(saved["jellyfin"]), len(origins))
        self.assertEqual(saved["deployment"]["frames"], frames)

    def test_direct_jellyfin_publications(self):
        # Public IDs are different on the two libraries, even for one asset.
        url = "https://media.example/" + self.asset + ".odrb"
        link = (
            WATCH
            + "/#odrm="
            + b64(json.dumps({"v": 2, "url": url, "id": self.asset}).encode())
        )
        self.call("locator", id=self.asset, link=link)
        a = {
            "asset": self.asset,
            "item": secrets.token_hex(16),
            "origin": "https://a.example",
            "durationMs": 35001,
        }
        b = {**a, "item": secrets.token_hex(16), "origin": "https://b.example:8443"}
        for invalid in [
            {"origin": "https://a.example/path"},
            {"origin": "https://a.example:443"},
            {"origin": "https://user@a.example"},
            {"origin": "https://youtube.com?site=1"},
            {"origin": "http://a.example"},
            {"origin": ISSUER},
            {"item": "bad"},
            {"durationMs": True},
            {"durationMs": 0},
            {"query": "token"},
        ]:
            self.denied("pair", "invalid", **{**a, **invalid})
        row = self.call("pair", **a)["id"]
        self.denied("pair", "conflict", **a)
        _, body, signer, _ = self.enrollment()
        digest = b64(hashlib.sha256(body["token"].encode()).digest())
        self.assertEqual(
            self.call("libraries", digest=digest), {"origins": [a["origin"]]}
        )
        self.call("pair", **b)
        self.denied(
            "enroll", "conflict", jellyfin="direct-v1", origins=[a["origin"]], **body
        )
        approved = self.call("libraries", digest=digest)["origins"]
        self.assertEqual(approved, [a["origin"], b["origin"]])
        result = self.call("enroll", jellyfin="direct-v1", origins=approved, **body)
        self.assertEqual(result["jellyfin"], [a, b])
        self.assertEqual(result["asset"], self.asset)
        self.denied("libraries", "invite", digest=digest)
        device = result["id"]

        def fields(entry):
            data, _ = self.challenge(device, signer)
            pair = {k: v for k, v in entry.items() if k != "asset"}
            context = proof(
                ISSUER,
                "issue",
                device,
                self.asset,
                data["nonce"],
                "jellyfin-direct-v1",
                pair["origin"],
                pair["item"],
                pair["durationMs"],
            )
            return {**data, "signature": b64(signer.sign(context)), "jellyfin": pair}

        for altered in (
            {"item": b["item"]},
            {"origin": b["origin"]},
            {"durationMs": 35002},
        ):
            self.denied("issue", **fields({**a, **altered}))
        substitution = fields(a)
        substitution["jellyfin"] = fields(b)["jellyfin"]
        self.denied("issue", "proof", **substitution)
        pending = fields(a)
        self.call("unpair", id=row)
        self.denied("issue", **pending)
        self.assertIn("wrapped", self.call("issue", **fields(b)))
        coll = self.call("collection", name="Private")["id"]
        self.call("add", collection=coll, asset=self.asset)
        for live in (False, True):
            g = self.call("grant", name="Collection", collection=coll, live=live)["id"]
            _, body, _, _ = self.enrollment(g)
            lookup = b64(hashlib.sha256(body["token"].encode()).digest())
            self.assertEqual(self.call("libraries", digest=lookup), {"origins": []})
            self.assertEqual(
                self.call("enroll", jellyfin="direct-v1", origins=[], **body)[
                    "jellyfin"
                ],
                [],
            )
        self.call("revoke", id=self.grant)
        self.denied("challenge", asset=self.asset, device=device)
        print(
            "PASS exact origin/item/duration, signed selection, no stale enrollment, grant revocation and collection privacy"
        )

    def test_single_use_and_redaction(self):
        invite, body, signer, wrapper = self.enrollment()
        self.denied(
            "enroll", "proof", **{**body, "signature": b64(secrets.token_bytes(64))}
        )

        def redeem(_):
            try:
                return self.call("enroll", **body)["id"]
            except Refused as exc:
                self.assertEqual(exc.code, "invite")

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(filter(None, pool.map(redeem, range(2))))
        self.assertEqual(len(results), 1)
        self.denied("enroll", "invite", **body)
        fields, context = self.challenge(results[0], signer)
        self.denied(
            "issue", "proof", **{**fields, "signature": b64(secrets.token_bytes(64))}
        )
        self.denied("issue", "issuer", **fields, issuer=WATCH)
        self.denied("issue", **{**fields, "asset": secrets.token_hex(16)})
        self.denied("issue", **{**fields, "device": secrets.token_hex(16)})
        response = self.call("issue", **fields)
        self.assertEqual(set(response), {"wrapped"})
        self.assertEqual(
            wrapper.decrypt(
                decode(response["wrapped"], 384),
                padding.OAEP(
                    mgf=padding.MGF1(hashes.SHA256()),
                    algorithm=hashes.SHA256(),
                    label=context,
                ),
            ),
            self.secret,
        )
        self.denied("issue", "proof", **fields)
        dump = self.store.path.read_bytes() + json.dumps(self.call("status")).encode()
        for secret in (
            self.key.encode(),
            self.secret,
            body["token"].encode(),
            body["signature"].encode(),
            fields["signature"].encode(),
            invite["invite"].encode(),
        ):
            self.assertNotIn(secret, dump)
        self.assertEqual(self.call("status")["audit"][0]["outcome"], "proof")

    def test_expiry_and_cancel(self):
        invite, data, _, _ = self.enrollment()
        with patch("grants.policy.time.time", return_value=invite["expires"]):
            self.denied("enroll", "invite", **data)
        self.call("cancel", id=invite["id"])
        self.denied("enroll", "invite", **data)
        deadline = int(time.time()) + 300
        grant = self.call(
            "grant", name="Temporary", asset=self.asset, expires=deadline
        )["id"]
        device, signer, _ = self.device(grant)
        fields, _ = self.challenge(device, signer)
        with patch("grants.policy.time.time", return_value=deadline - 1):
            self.denied("issue", "proof", **fields)
        with patch("grants.policy.time.time", return_value=deadline):
            self.denied("challenge", device=device, asset=self.asset)
            self.denied("issue", **fields)
            self.denied("invite", id=grant)

    def test_membership_and_revocation(self):
        second = secrets.token_hex(16)
        self.call("asset", name="Second", key=key_text(second, secrets.token_bytes(32)))
        group = self.call("collection", name="Season")["id"]
        self.denied("grant", "empty", name="Empty", collection=group)
        self.call("add", collection=group, asset=self.asset)
        snapshot = self.call("grant", name="Existing", collection=group)["id"]
        live = self.call("grant", name="Updates", collection=group, live=True)["id"]
        first, key, _ = self.device(snapshot)
        other, otherkey, _ = self.device(live)
        self.call("add", collection=group, asset=second)
        self.denied("challenge", device=first, asset=second)
        fields, _ = self.challenge(other, otherkey, second)
        # A signature for a different enrolled device or eligible object fails.
        self.denied("issue", "proof", **{**fields, "asset": self.asset})
        original, _ = self.challenge(other, otherkey)
        self.denied("issue", "proof", **{**original, "device": first})
        self.call("remove", collection=group, asset=second)
        self.denied("issue", **fields)
        self.call("remove", collection=group, asset=self.asset)
        self.denied("issue", **original)
        fixed, _ = self.challenge(first, key)
        self.call("disconnect", id=first)
        self.denied("issue", **fixed)
        new, signer, _ = self.device(snapshot)
        fresh, _ = self.challenge(new, signer)
        _, pending, _, _ = self.enrollment(snapshot)
        self.call("revoke", id=snapshot)
        self.denied("issue", **fresh)
        self.denied("enroll", "invite", **pending)
        new, signer, _ = self.device()
        fresh, _ = self.challenge(new, signer)
        self.call("disable", id=self.asset)
        self.denied("issue", **fresh)
        self.denied("challenge", asset=self.asset, device=new)

    def test_version_four_retains_existing_devices_and_pending_invitations(self):
        # Simulate the state of a running v4 issuer before replacing its image.
        installed, signer, _ = self.device()
        _, pending, new_signer, _ = self.enrollment()
        with transaction(self.store.path) as db:
            db.execute("ALTER TABLE invites DROP COLUMN frame_origins")
            db.execute("PRAGMA user_version=4")
        self.store = Store(self.root / "data", ISSUER, self.master)
        with transaction(self.store.path) as db:
            self.assertEqual(
                db.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS)
            )
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM invites WHERE frame_origins IS NULL"
                ).fetchone()[0],
                2,
            )
        new = self.call("enroll", **pending)["id"]
        self.denied("enroll", "invite", **pending)
        for device, signing in ((installed, signer), (new, new_signer)):
            self.call("issue", **self.challenge(device, signing)[0])
            self.denied(
                "issue", transport="frames-v1", **self.challenge(device, signing)[0]
            )
        self.store = Store(self.root / "data", ISSUER, self.master)
        self.call(
            "invite", id=self.grant, standard=True, frames=["https://private.example"]
        )
        self.call("revoke", id=self.grant)
        for device in (installed, new):
            self.denied("challenge", device=device, asset=self.asset)

    def test_upgrade_rotation_and_restore(self):
        device, signer, _ = self.device()
        with transaction(self.store.path) as db:
            db.execute("ALTER TABLE invites DROP COLUMN frame_origins")
            db.execute("DROP TABLE jellyfin_items")
            db.execute("ALTER TABLE assets DROP COLUMN locator")
            db.execute("ALTER TABLE devices DROP COLUMN last_issued")
            db.execute("ALTER TABLE audit DROP COLUMN device")
            db.execute("DROP INDEX device_challenges")
            db.execute("DROP INDEX grants_by_collection")
            db.execute("PRAGMA user_version=1")
        self.store = Store(self.root / "data", ISSUER, self.master)
        with transaction(self.store.path) as db:
            self.assertEqual(
                db.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS)
            )
        fields, _ = self.challenge(device, signer)
        backup = self.root / "backup"
        shutil.copytree(self.root / "data", backup)
        new = self.root / "rotated"
        self.store.maintain(new)
        self.denied("issue", "proof", **fields)
        with self.assertRaises(InvalidTag):
            Store(self.root / "data", ISSUER, self.master)
        self.store = Store(self.root / "data", ISSUER, new)
        self.store.maintain()
        self.call("issue", **self.challenge(device, signer)[0])
        self.store = Store(backup, ISSUER, self.master)
        self.store.maintain()
        with transaction(self.store.path) as db:
            db.execute("PRAGMA user_version=100")
        with self.assertRaises(ValueError):
            Store(backup, ISSUER, self.master)

    def test_resolution_and_restore_quarantine(self):
        device, signer, _ = self.device()
        url = (
            "https://store.example/"
            + self.asset
            + ".odrb?sig="
            + secrets.token_urlsafe(32)
        )

        def make(**extra):
            return (
                WATCH
                + "/#odrm="
                + b64(
                    json.dumps({"v": 2, "url": url, "id": self.asset, **extra}).encode()
                )
            )

        for link in [
            make(id=secrets.token_hex(16)),
            make(key=self.key),
            make(url=ISSUER + "/" + self.asset + ".odrb"),
        ]:
            self.denied("locator", "invalid", id=self.asset, link=link)
        self.call("locator", id=self.asset, link=make())
        _, body, _, _ = self.enrollment()
        enrolled = self.call("enroll", **body)
        self.assertEqual(set(enrolled), {"id", "asset", "grant"})
        self.assertEqual(enrolled["asset"], self.asset)
        group = self.call("collection", name="Private")["id"]
        self.call("add", collection=group, asset=self.asset)
        for live in (True, False):
            grant = self.call("grant", name="Group", collection=group, live=live)["id"]
            _, body, _, _ = self.enrollment(grant)
            self.assertEqual(set(self.call("enroll", **body)), {"id", "grant"})
        self.assertNotIn(make(), json.dumps(self.call("status")))
        self.assertNotIn(make().encode(), self.store.path.read_bytes())
        self.store.maintain(self.root / "newmaster")
        self.assertEqual(
            self.call("issue", **self.challenge(device, signer)[0])["link"], make()
        )
        self.call(
            "pair",
            origin="https://library.example",
            item=secrets.token_hex(16),
            asset=self.asset,
            durationMs=35001,
        )
        self.assertEqual(len(self.call("status")["jellyfin"]), 1)
        self.store.quarantine()
        self.assertEqual(self.call("status")["jellyfin"], [])
        self.denied("challenge", device=device, asset=self.asset)
        self.assertFalse(self.call("status")["assets"][0]["linked"])

    @unittest.skipUnless(
        shutil.which("nginx") and shutil.which("openssl"), "requires nginx and openssl"
    )
    def test_loopback_tls_proxy(self):
        with socket.socket() as upstream, socket.socket() as proxy:
            upstream.bind(("127.0.0.1", 0))
            proxy.bind(("127.0.0.1", 0))
            port, tls = upstream.getsockname()[1], proxy.getsockname()[1]
        issuer = f"https://127.0.0.1:{tls}"
        cert = self.root / "cert.pem"
        secret = self.root / "cert.key"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-keyout",
                secret,
                "-out",
                cert,
                "-days",
                "1",
                "-subj",
                "/CN=localhost",
                "-addext",
                "subjectAltName=IP:127.0.0.1",
            ],
            check=True,
            stderr=subprocess.DEVNULL,
        )
        conf = (ROOT / "deploy/grants-nginx.conf").read_text()
        conf = (
            conf.replace("listen 443 ssl;", f"listen 127.0.0.1:{tls} ssl;")
            .replace("Host grants.example.org;", f"Host 127.0.0.1:{tls};")
            .replace("grants.example.org", "127.0.0.1")
            .replace("/etc/tls/fullchain.pem", str(cert))
            .replace("/etc/tls/privkey.pem", str(secret))
            .replace("127.0.0.1:8912", f"127.0.0.1:{port}")
        )
        (self.root / "logs").mkdir()
        (self.root / "nginx.conf").write_text(
            "daemon off; master_process off; pid nginx.pid; events {} http {\n"
            "access_log off; client_body_temp_path body; proxy_temp_path proxy;\n"
            "fastcgi_temp_path fastcgi; uwsgi_temp_path uwsgi; scgi_temp_path scgi;\n"
            + conf
            + "}\n"
        )
        command = [
            os.environ.get("VEIL_TEST_ISSUER_PYTHON", sys.executable),
            "-m",
            "grants",
        ]
        common = [
            "--data",
            self.root / "state",
            "--master",
            self.root / "tls-master",
            "--issuer",
            issuer,
        ]
        token, verifier = self.root / "admin.key", self.root / "owner.verifier"
        subprocess.run([*command, "init", *common], cwd=ROOT, check=True)
        subprocess.run(
            [*command, "token", "--out", token, "--verifier", verifier],
            cwd=ROOT,
            check=True,
        )
        admin = token.read_text().strip()
        children = []
        try:
            for args in (
                [
                    *command,
                    "serve",
                    *common,
                    "--watch",
                    WATCH,
                    "--owner",
                    verifier,
                    "--port",
                    str(port),
                ],
                [
                    "nginx",
                    "-p",
                    str(self.root) + "/",
                    "-e",
                    "stderr",
                    "-c",
                    str(self.root / "nginx.conf"),
                ],
            ):
                children.append(
                    subprocess.Popen(args, cwd=ROOT, stderr=subprocess.PIPE)
                )
            with httpx.Client(
                base_url=issuer,
                trust_env=False,
                verify=ssl.create_default_context(cafile=str(cert)),
            ) as client:
                for _ in range(100):
                    self.assertTrue(
                        all(p.poll() is None for p in children),
                        "Proxy or issuer stopped",
                    )
                    try:
                        result = client.get("/v1/info")
                        if result.status_code == 200:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(0.05)
                else:
                    self.fail("Proxy readiness timeout")
                self.assertEqual(result.json(), {"issuer": issuer, "v": 1})
                self.assertIn("strict-transport-security", result.headers)
                self.assertEqual(client.get("/v1/info?query=1").status_code, 400)
                self.assertEqual(
                    client.get(
                        "/v1/info", headers={"Host": "other.example"}
                    ).status_code,
                    403,
                )
                url = "/v1/admin/status"
                self.assertEqual(
                    client.post(url, json={"issuer": issuer}).status_code, 401
                )
                response = client.post(
                    url,
                    json={"issuer": issuer},
                    headers={"Authorization": "Bearer " + admin},
                )
                self.assertEqual(response.status_code, 200)
                self.assertNotIn(admin, response.text)
                self.assertEqual(response.headers["cache-control"], "no-store")
                response = client.options(
                    "/v1/device/challenge",
                    headers={"Origin": WATCH, "Access-Control-Request-Method": "POST"},
                )
                self.assertEqual(response.headers["access-control-allow-origin"], WATCH)
                self.assertEqual(
                    client.post("/v1/device/enroll", content=b"x" * 17000).status_code,
                    413,
                )
        finally:
            for proc in reversed(children):
                if proc.poll() is None:
                    proc.terminate()
                log = proc.communicate(timeout=8)[1]
                self.assertNotIn(admin.encode(), log)
        self.assertFalse(any(p.stat().st_size for p in (self.root / "logs").iterdir()))

    def test_admin_streaming_and_receipts(self):
        from odrm.files import Invalid
        from odrm.format import restore
        from owner_media import LocalMedia

        store = self.root / "objects"
        store.mkdir()
        signer = secrets.token_bytes(32)
        profile = {"storage": "https://media.example", "watch": WATCH}
        media = LocalMedia(store, signer, profile)
        sample = b"\x00\x00\x00\x20ftypisom" + secrets.token_bytes(270000)

        class Upload:
            headers: ClassVar[dict] = {
                "content-type": "video/mp4",
                "content-length": str(len(sample)),
                "x-veil-carrier": "0",
                "x-veil-label": "Video",
                "x-veil-days": "2",
            }

            async def stream(self):
                for start in range(0, len(sample), 31003):
                    yield sample[start : start + 31003]

        captured = {}

        async def register(issuer, token, op, body):
            self.assertEqual(issuer, ISSUER)
            self.assertEqual(op, "asset")
            captured.update(body)
            return self.call(op, **body)

        def upload(current):
            return asyncio.run(
                media.register(Upload(), (ISSUER, None), lambda: current, register)
            )

        with self.assertRaises(Invalid):
            upload(False)
        self.assertEqual(list(store.iterdir()), [])
        self.assertFalse(captured)
        ident = upload(True)["id"]
        self.assertNotIn("key", self.call("status")["assets"][0])
        receipt = self.root / ("VEIL-" + ident + ".receipt")
        self.assertNotIn(captured["key"], receipt.read_text())
        self.assertNotIn(captured["link"], receipt.read_text())
        fresh = LocalMedia(store, signer, profile)
        self.assertFalse(fresh.available(ISSUER))
        self.assertTrue(fresh.renewal(ISSUER, ident).startswith(WATCH + "/#odrm="))
        with self.assertRaises(Invalid):
            fresh.renewal(WATCH, ident)
        key = self.root / "synthetic.odrk"
        save_private(key, captured["key"].encode())
        original = self.root / "recovered.mp4"
        restore(store / (ident + ".odrb"), key, original)
        self.assertEqual(sample, original.read_bytes())
        receipt.unlink()
        self.assertFalse(fresh.owns(ISSUER, ident))
        Upload.headers["content-length"] = str(len(sample) - 1)
        with self.assertRaises(Invalid):
            upload(True)
        self.assertEqual(len(list(store.iterdir())), 1)

    def test_streamed_captions(self):
        from owner_media import CHUNK, encrypt
        from odrm.files import Invalid
        from odrm.format import restore

        video = b"\x00\x00\x00\x20ftypisom" + secrets.token_bytes(CHUNK - 12)
        cue = b"WEBVTT\n\n00:00:00.100 --> 00:00:01.000\nVisible\n" + b" " * CHUNK

        class Upload:
            async def stream(self):
                body = video + cue
                for start in range(0, len(body), 31003):
                    yield body[start : start + 31003]

        dest = self.root / "video.odrb"
        size = len(video) + len(cue)
        for invalid in (-1, len(cue) - 1, size + 1):
            with self.assertRaises(Invalid):
                asyncio.run(encrypt(Upload(), dest, self.asset, size, invalid))
            self.assertFalse(dest.exists())
        key = self.root / "video.odrk"
        save_private(
            key,
            asyncio.run(encrypt(Upload(), dest, self.asset, size, len(cue))).encode(),
        )
        for kind, data in (("original", video), ("vtt", cue)):
            restored = self.root / kind
            restore(dest, key, restored, kind)
            self.assertEqual(restored.read_bytes(), data)

    def test_private_labels(self):
        code = self.call("invite", id=self.grant)["invite"]
        for value in (code, code.split()[-1], self.key, ISSUER):
            self.denied("collection", "invalid", name=value)
            self.assertNotIn(value, json.dumps(self.call("status")["collections"]))

    def test_http(self):
        async def check():
            owner, reader = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            service = Service(
                self.store,
                hashlib.sha256(owner.encode()).digest(),
                [WATCH],
                hashlib.sha256(reader.encode()).digest(),
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=service), base_url=ISSUER
            ) as client:

                async def post(route, auth=None, headers=None, **payload):
                    headers = headers or {}
                    if auth:
                        headers["Authorization"] = "Bearer " + auth
                    return await client.post(
                        "/v1/" + route,
                        headers=headers,
                        json={"issuer": ISSUER, **payload},
                    )

                self.assertEqual((await post("admin/status")).status_code, 401)
                self.assertFalse(
                    (await post("admin/status", reader)).json()["canManage"]
                )
                self.assertEqual((await post("admin/add", reader)).status_code, 403)
                self.assertEqual(
                    (await post("admin/status", owner, {"Origin": WATCH})).status_code,
                    403,
                )
                self.assertEqual(
                    (
                        await post("admin/status", owner, {"Host": "elsewhere.example"})
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    (await post("admin/status", owner, issuer=WATCH)).status_code, 403
                )
                self.assertEqual(
                    (await post("device/add", collection="bad")).status_code, 404
                )
                self.assertEqual(
                    (
                        await post("device/enroll", headers={"Origin": ISSUER})
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    (await post("device/enroll", oversize="a" * 17000)).status_code, 413
                )
                r = await post("admin/status", owner)
                self.assertTrue(r.json()["canManage"])
                self.assertEqual(r.headers["cache-control"], "no-store")
                self.assertNotIn("access-control-allow-origin", r.headers)
                self.assertNotIn(owner, r.text)
                self.assertNotIn(self.key, r.text)
                with patch("grants.api.time.monotonic", return_value=60):
                    for _ in range(301):
                        r = await post("admin/status")
                    self.assertEqual(r.status_code, 429)
                    for _ in range(181):
                        r = await post("device/challenge", headers={"Origin": WATCH})
                    self.assertEqual(r.status_code, 429)
                    self.assertEqual(r.headers["access-control-allow-origin"], WATCH)

        asyncio.run(check())


if __name__ == "__main__":
    unittest.main()
