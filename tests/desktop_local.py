"""Isolated loopback tests for the desktop lifecycle. No live credentials or ports."""

from __future__ import annotations

import os
import socket
import sys
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for name in ("cf_key", "CF_ACCOUNT_ID", "OWNER_ORIGIN"):
    os.environ.pop(name, None)
import desktop_playback as local
from odrm.files import Invalid
from odrm.http import signed_url
from viewer.build import bundle


@contextmanager
def collision():
    with closing(socket.socket()) as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        taken.settimeout(0.05)
        yield taken


def closed(port):
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) != 0


class Desktop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "playback data"
        self.ports = []
        self.bind = local.listen

    def binder(self, port):
        server = self.bind(port)
        self.ports.append(server.server_port)
        return server

    @contextmanager
    def run_pair(self, *, busy=0):
        with (
            patch.object(local, "listen", side_effect=lambda _: self.binder(busy)),
            local.services(ROOT, self.root) as (profile, label, note),
        ):
            self.assertIn("Range preflight passed", note)
            self.assertNotIn(str(self.root), label)
            yield profile
        self.assertTrue(all(closed(p) for p in self.ports))

    def test_ports_busy_no_probes_and_exact_policy(self):
        with collision() as taken, httpx.Client(trust_env=False) as client:
            port = taken.getsockname()[1]
            with self.run_pair(busy=port) as profile:
                watch, store = profile["watch"], profile["storage"]
                self.assertNotEqual(watch, store)
                self.assertTrue(
                    all(urlsplit(u).hostname == "127.0.0.1" for u in (watch, store))
                )
                self.assertNotIn(port, self.ports)
                self.assertEqual(client.get(watch + "/").status_code, 200)
                for name, content in bundle(ROOT, [store]).items():
                    page = client.get(watch + "/" + name)
                    self.assertEqual(page.status_code, 200)
                    self.assertTrue(page.content == content)
                    self.assertEqual(page.headers["Referrer-Policy"], "no-referrer")
                for service in (watch, store):
                    self.assertEqual(
                        client.get(
                            service + "/", headers={"Host": "wrong.example"}
                        ).status_code,
                        403,
                    )
                    for path in (
                        "/signing.key",
                        "/api/admin",
                        "/admin",
                        "/admin/admin.js",
                        "/server.py",
                        "/codecs-source.zip",
                        "/ffmpeg-cli.wasm",
                        "/ffmpeg-command.js",
                        "/codec-build.json",
                        "/../signing.key",
                        "/owner_admin.py",
                    ):
                        self.assertEqual(client.get(service + path).status_code, 404)
                self.assertEqual(client.get(store + "/").status_code, 404)
                self.assertIn(store, client.get(watch + "/").text)
                self.assertIn(
                    '["' + store + '"]', client.get(watch + "/stores.js").text
                )
                self.assertFalse(any((self.root / "objects").iterdir()))
                self.assertRaises(socket.timeout, taken.accept)
            self.assertEqual(taken.getsockname()[1], port)

    def test_persistent_signer_and_range_isolation(self):
        ident = "d" * 32
        with httpx.Client(trust_env=False) as c:
            with self.run_pair() as p:
                key = (self.root / "signing.key").read_bytes()
                obj = self.root / "objects" / (ident + ".odrb")
                obj.write_bytes(b"synthetic fixture")
                suffix = signed_url(p["storage"], key, ident, 60)[len(p["storage"]) :]
                self.assertEqual(c.get(p["watch"] + suffix).status_code, 404)
                self.assertEqual(
                    c.get((p["storage"] + suffix).split("?")[0]).status_code, 403
                )
            with self.run_pair() as p:
                self.assertTrue(key == (self.root / "signing.key").read_bytes())
                response = c.get(
                    p["storage"] + suffix,
                    headers={"Origin": p["watch"], "Range": "bytes=1-4"},
                )
                self.assertEqual(response.status_code, 206)
                self.assertEqual(
                    response.headers["Access-Control-Allow-Origin"], p["watch"]
                )
                self.assertEqual(response.content, b"ynth")
                self.assertEqual(
                    c.get(
                        p["storage"] + suffix,
                        headers={"Origin": "https://other.example"},
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    c.get(signed_url(p["storage"], key, ident, 1, now=1)).status_code,
                    403,
                )

    def test_existing_data_requires_original_key(self):
        folder = self.root / "objects"
        folder.mkdir(parents=True, mode=0o700)
        self.root.chmod(0o700)
        (folder / "preserve.odrb").write_bytes(b"test")
        with self.assertRaises(local.Unavailable) as exc, self.run_pair():
            self.fail("Missing key was silently replaced")
        self.assertNotIn(str(self.root), str(exc.exception))
        self.assertFalse((self.root / "signing.key").exists())
        self.assertEqual((folder / "preserve.odrb").read_bytes(), b"test")
        self.assertTrue(all(closed(p) for p in self.ports))

    def test_key_integrity_and_permissions(self):
        obj, key = local.private_store(self.root)
        file = self.root / "signing.key"
        self.assertEqual(len(key), 32)
        if os.name == "posix":
            for p in (self.root, obj, file):
                self.assertEqual(p.stat().st_mode & 0o077, 0)
                before = p.stat().st_mode
                p.chmod(before | 0o004)
                self.assertRaises(Invalid, local.private_store, self.root)
                self.assertTrue(p.stat().st_mode & 0o004)
                p.chmod(before)
        file.write_bytes(b"invalid")
        self.assertRaises(Invalid, local.private_store, self.root)
        self.assertEqual(file.read_bytes(), b"invalid")
        file.write_bytes(key)
        os.link(file, self.base / "alias")
        self.assertRaises(Invalid, local.private_store, self.root)

    @unittest.skipUnless(os.name == "posix", "Needs unprivileged symlinks")
    def test_symlinks_do_not_retarget_objects_or_key(self):
        other = self.base / "other"
        other.mkdir(mode=0o700)
        self.root.symlink_to(other, target_is_directory=True)
        self.assertRaises(Invalid, local.private_store, self.root)
        self.assertFalse(any(other.iterdir()))
        self.root.unlink()
        self.root.mkdir(mode=0o700)
        store = self.root / "objects"
        store.symlink_to(other, target_is_directory=True)
        self.assertRaises(Invalid, local.private_store, self.root)
        store.unlink()
        key = self.root / "signing.key"
        key.symlink_to(other / "hidden")
        self.assertRaises(Invalid, local.private_store, self.root)
        self.assertFalse(any(other.iterdir()))

    def test_partial_start_releases_sockets(self):
        for failure in ("assets", "health", "second"):
            with self.subTest(failure=failure):

                def listen(port, failure=failure):
                    if port == 8911 and failure == "second":
                        raise OSError("injected")
                    return self.binder(0)

                with (
                    patch.object(local, "listen", side_effect=listen),
                    patch.object(
                        local, "check_store", side_effect=local.CheckError("injected")
                    ),
                    self.assertRaises(local.Unavailable) as exc,
                    local.services(
                        self.base if failure == "assets" else ROOT, self.root
                    ),
                ):
                    self.fail("startup succeeded unexpectedly")
                self.assertNotIn("injected", str(exc.exception))
                self.assertTrue(all(closed(p) for p in self.ports))

    def test_local_path_templates_never_contain_owner_path(self):
        with patch.dict(
            os.environ, {"HOME": str(self.base), "XDG_DATA_HOME": str(self.base)}
        ):
            directory, template = local.location(None)
            self.assertNotIn(str(self.base), template)
            self.assertTrue(directory.is_absolute())
            self.assertFalse(directory.exists())
        self.assertRaises(ValueError, bundle, ROOT, ["http://public.example"])


if __name__ == "__main__":
    unittest.main()
