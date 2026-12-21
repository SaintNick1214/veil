"""Offline tests of the CLI, binary contract, range store and negative cases."""
import contextlib
import hashlib
import http.client
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from odrm.format import HEADER, b64, key_text
from odrm.http import Server, signed_url


def cli(*args, error=False):
    result = subprocess.run([sys.executable, "-B", "-m", "odrm", *map(str, args)],
                            cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert ("ODRK2." not in result.stdout + result.stderr
            and "sig=" not in result.stdout + result.stderr
            and "#odrm" not in result.stdout + result.stderr)
    if error:
        assert result.returncode == 1 and "Traceback" not in result.stderr
        return result.stderr
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@contextlib.contextmanager
def running(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(3)


class ByteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.p = p = Path(folder.name)
        self.src, self.key, self.store = p/"private title.mkv", p/"owner"/"key", p/"storage"
        self.src.write_bytes(b"private-record" + secrets.token_bytes(65536*3))
        self.vtt, self.mp4 = p/"subtitle.vtt", p/"preview.mp4"
        self.vtt.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nPrivate words\n")
        self.mp4.write_bytes(b"\0\0\0\x1cftyp" + secrets.token_bytes(2100))
        self.stats = cli("encode", self.src, "--key-out", self.key, "--store", self.store,
                         "--chunk-kib", "64", "--captions", self.vtt, "--playback", self.mp4)
        self.obj = self.store / (self.stats["id"] + ".odrb")

    def test_restore(self):
        self.assertEqual(self.stats["records"], 6)
        self.assertEqual(self.stats["bytes"], self.obj.stat().st_size)
        self.assertEqual(self.key.stat().st_mode & 0o077, 0)
        self.assertEqual(list(self.store.iterdir()), [self.obj])
        for needle in (b"Private words", b"private title", b"private-record", b"video/mp4",
                       self.key.read_bytes().strip(), hashlib.sha256(self.src.read_bytes()).hexdigest().encode()):
            self.assertNotIn(needle, self.obj.read_bytes())
        for kind, src in [("original", self.src), ("vtt", self.vtt), ("play", self.mp4)]:
            dest = self.p/kind
            result = cli("restore", self.obj, "--key", self.key, "--out", dest, "--track", kind)
            self.assertTrue(result["verified"])
            self.assertEqual(dest.read_bytes(), src.read_bytes())
        cli("restore", self.obj, "--key", self.key, "--out", self.src, error=True)
        cli("encode", self.src, "--key-out", self.key, "--store", self.store, error=True)
        cli("encode", self.src, "--key-out", self.store/"bad", "--store", self.store, error=True)
        self.assertEqual(list(self.store.iterdir()), [self.obj])
        self.assertFalse(list(self.p.rglob(".odrm-*")))

    def test_wrong_key_and_corruption(self):
        bad, key, dest = self.p/"bad", self.p/"wrong", self.p/"restored"
        key.write_text(key_text(self.stats["id"], secrets.token_bytes(32)))
        cli("restore", self.obj, "--key", key, "--out", dest, error=True)
        source = self.obj.read_bytes()
        mutations = [source[:-1], source + b"!", source[:HEADER],
                     source[:HEADER] + source[HEADER+65552:HEADER+131104]
                     + source[HEADER:HEADER+65552] + source[HEADER+131104:]]
        for point in (0, 9, 33, HEADER-1, HEADER+104, HEADER+65556, HEADER+3*65552+1):
            mutations.append(source[:point]+bytes([source[point]^1])+source[point+1:])
        for changed in mutations:
            bad.write_bytes(changed)
            cli("restore", bad, "--key", self.key, "--out", dest, error=True)
            self.assertFalse(dest.exists())
        self.assertFalse(list(self.p.rglob(".odrm-*")))

    def test_http(self):
        secret, watch = secrets.token_bytes(32), "http://127.0.0.1:32235"
        server = Server(("127.0.0.1", 0), self.store, secret, watch)
        with running(server) as base:
            ident = self.stats["id"]
            url = signed_url(base, secret, ident, 10)
            def get(target=url, method="GET", **headers):
                con = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                con.request(method, target.removeprefix(base), headers=headers)
                r = con.getresponse()
                data = r.read()
                con.close()
                return r.status, r.headers, data
            raw = self.obj.read_bytes()
            for r, answer in [("bytes=0-1",raw[:2]),("bytes=5-700",raw[5:701]),
                              ("bytes=256-",raw[256:]),("bytes=-200",raw[-200:])]:
                status, headers, data = get(Range=r, Origin=watch)
                self.assertEqual((status, data), (206, answer))
                self.assertEqual(headers["Server-Timing"], f'veil;desc="odrb2.{ident}"')
                self.assertIsNone(headers.get("Timing-Allow-Origin"))
                self.assertEqual(headers["Access-Control-Allow-Origin"], watch)
                self.assertIn("Content-Range", headers["Access-Control-Expose-Headers"])
                self.assertIn("no-store", headers["Cache-Control"])
            self.assertEqual(get(method="HEAD")[1]["Content-Length"], str(len(raw)))
            self.assertEqual(get()[2], raw)
            self.assertEqual(get(method="OPTIONS", Origin=watch,
                                 **{"Access-Control-Request-Method":"GET",
                                    "Access-Control-Request-Headers":"range"})[0], 204)
            for r in ("bytes=0-1,10-20","bytes=1-0","bytes=-0","bytes=999999-","garbage"):
                self.assertEqual(get(Range=r)[0], 416)
            self.assertEqual(get(Origin="https://other.example")[0], 403)
            for target in (url.split("?")[0],url+"x",url.replace(ident, "0"*32),
                           signed_url(base, secret, ident, 2, now=time.time()-10)):
                denied, hdrs, _ = get(target)
                self.assertEqual(denied, 403)
                self.assertIsNone(hdrs.get("Server-Timing"))
            self.assertEqual(get("/../owner/key")[0],404)
            for invalid in [raw[:20], b"FAKE" + raw[4:], raw[:8] + bytes(16) + raw[24:]]:
                self.obj.write_bytes(invalid)
                self.assertIsNone(get()[1].get("Server-Timing"))
            self.obj.unlink()
            self.obj.symlink_to(self.key)
            self.assertEqual(get()[0], 404)

    def test_share(self):
        sign = self.p / "signing"
        cli("init-signer", "--out", sign)
        for bundled in (False, True):
            out = self.p / ("bundled" if bundled else "separate")
            cli("share", "--key", self.key, "--out", out, "--watch", "https://watch.example",
                "--storage", "https://media.example", "--signing-key", sign,
                *(["--include-key"] if bundled else []))
            from base64 import urlsafe_b64decode
            u = urlsplit(out.read_text().strip())
            self.assertEqual((u.path, u.query), ("/",""))
            grant = json.loads(urlsafe_b64decode(u.fragment.removeprefix("odrm=")+"==="))
            self.assertEqual("key" in grant, bundled)
            self.assertNotIn("ODRK2", grant["url"])
            self.assertNotIn(b64(sign.read_bytes()), out.read_text())
            self.assertEqual(out.stat().st_mode & 0o077, 0)
        for invalid in ("http://example.com", "https://u:p@host", "https://host/?key=value"):
            cli("share", "--key", self.key, "--signing-key", sign, "--watch", invalid,
                "--out", self.p/"unsafe", error=True)
            self.assertFalse((self.p/"unsafe").exists())


if __name__ == "__main__":
    unittest.main()
