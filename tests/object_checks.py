"""Offline R2 policy, multipart transaction and signed range checks."""

from __future__ import annotations

import hashlib
import secrets
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from botocore.exceptions import ClientError
from byte_checks import ROOT  # noqa: F401

from odrm import s3
from odrm.__main__ import parser
from odrm.format import Invalid, encode

BINDINGS = {
    "CF_ACCOUNT_ID": "a" * 32,
    "R2_BUCKET": "private-test",
    "R2_ACCESS_KEY_ID": secrets.token_hex(16),
    "R2_SECRET_ACCESS_KEY": secrets.token_hex(32),
}


class Objects(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)
        self.movie = self.path / "fixture.bin"
        self.movie.write_bytes(b"test-input-" * 25000)
        self.key = self.path / "owner.odrk"
        self.stats = encode(self.movie, self.path / "objects", self.key)
        self.obj = self.path / "objects" / (self.stats["id"] + ".odrb")
        self.output = self.path / "share.link"
        self.args = [
            "s3",
            str(self.obj),
            "--key",
            str(self.key),
            "--out",
            str(self.output),
            "--watch",
            "https://watch.invalid",
            "--upload",
        ]

    def test_only_explicit_s3_pair(self):
        with patch.dict(
            os.environ,
            dict(BINDINGS, UNRELATED_API_VARIABLE="unrelated", R2_SESSION_TOKEN="temporary"),
            clear=True,
        ):
            c = s3.r2_settings()
            self.assertEqual(
                c["endpoint"], "https://" + "a" * 32 + ".r2.cloudflarestorage.com"
            )
            self.assertEqual(c["session_token"], "temporary")
            self.assertNotIn("unrelated", c.values())
            self.assertNotIn("R2_SECRET_ACCESS_KEY", os.environ)
            self.assertEqual(os.environ["UNRELATED_API_VARIABLE"], "unrelated")
        for k, v in (
            ("CF_ACCOUNT_ID", "x" * 32),
            ("CF_ACCOUNT_ID", "a" * 32 + "/"),
            ("R2_BUCKET", "foreign/host"),
            ("R2_SECRET_ACCESS_KEY", ""),
            ("R2_ACCESS_KEY_ID", ""),
        ):
            with (
                patch.dict(os.environ, dict(BINDINGS, **{k: v}), clear=True),
                self.assertRaises(Invalid),
            ):
                s3.r2_settings()

    def test_no_generic_bypass(self):
        for flags in (["--r2-env"], ["--settings", "unopened", "--confirm-private-r2"]):
            args = parser().parse_args(self.args + flags)
            with patch.object(s3, "client") as connect, self.assertRaises(Invalid):
                s3.publish(args)
            connect.assert_not_called()
        sdk = Mock()
        sdk.get_bucket_policy.return_value = {"Policy": "custom"}
        with self.assertRaises(Invalid):
            s3.private_bucket(sdk, "private-test")

    def test_private_r2_path_and_hash(self):
        args = parser().parse_args(
            self.args + ["--r2-env", "--confirm-private-r2", "--network-env"]
        )
        base = "https://" + "a" * 32 + ".r2.cloudflarestorage.com"
        path = base + "/private-test/" + self.obj.name
        sdk = Mock()
        sdk.generate_presigned_url.return_value = path + "?read=fixture"
        with (
            patch.dict(os.environ, BINDINGS, clear=True),
            patch.object(
                s3, "client", return_value=(sdk, "private-test", base)
            ) as connection,
            patch.object(s3, "verify") as verify,
        ):
            result = s3.publish(args)
        self.assertTrue(result["verified"])
        self.assertEqual(result["access"], "separate-key")
        self.assertEqual(connection.call_args.args[0]["endpoint"], base)
        sdk.get_bucket_acl.assert_not_called()
        sdk.get_bucket_policy.assert_not_called()
        self.assertEqual(sdk.put_object.call_args.kwargs["IfNoneMatch"], "*")
        self.assertEqual(sdk.put_object.call_args.kwargs["Key"], self.obj.name)
        verify.assert_called_once_with(
            path + "?read=fixture",
            "https://watch.invalid",
            self.obj.stat().st_size,
            hashlib.sha256(self.obj.read_bytes()).digest(),
            network_env=True,
            r2=True,
        )
        self.assertEqual(self.output.stat().st_mode & 0o077, 0)
        returned = json.dumps(result) + self.output.read_text()
        self.assertNotIn(BINDINGS["R2_SECRET_ACCESS_KEY"], returned)
        self.assertNotIn(BINDINGS["R2_ACCESS_KEY_ID"], returned)
        sdk.close.assert_called_once()

    def test_tampered_source_never_uploaded(self):
        args = parser().parse_args(self.args + ["--r2-env", "--confirm-private-r2"])
        self.obj.write_bytes(self.obj.read_bytes()[:-1])
        with (
            patch.dict(os.environ, BINDINGS, clear=True),
            patch.object(s3, "client") as connection,
            self.assertRaises(Invalid),
        ):
            s3.publish(args)
        connection.assert_not_called()

    def test_multipart_cleanup(self):
        for phase, status, abort in (
            ("part", 0, True),
            ("complete", 409, True),
            ("complete", 412, True),
            ("complete", 500, False),
            ("complete", 0, False),
            ("success", 200, False),
        ):
            sdk = Mock()
            sdk.create_multipart_upload.return_value = {"UploadId": "fresh"}
            sdk.upload_part.return_value = {"ETag": "part"}
            target = {"Bucket": "private-test", "Key": "object"}
            error = (
                ClientError(
                    {
                        "Error": {"Code": "Rejected"},
                        "ResponseMetadata": {"HTTPStatusCode": status},
                    },
                    "CompleteMultipartUpload",
                )
                if status
                else TimeoutError()
            )
            if phase == "part":
                sdk.upload_part.side_effect = error
            if phase == "complete":
                sdk.complete_multipart_upload.side_effect = error
            with patch.object(s3, "SINGLE_PUT_LIMIT", 1):
                if phase == "success":
                    s3.put_once(sdk, target, self.obj, self.obj.stat().st_size)
                else:
                    with self.assertRaises(type(error)):
                        s3.put_once(sdk, target, self.obj, self.obj.stat().st_size)
            if abort:
                sdk.abort_multipart_upload.assert_called_once_with(
                    **target, UploadId="fresh"
                )
            else:
                sdk.abort_multipart_upload.assert_not_called()
            sdk.delete_object.assert_not_called()

    def test_anonymous_r2_denial_only_on_pinned_origin(self):
        base = "https://" + "a" * 32 + ".r2.cloudflarestorage.com"
        url = base + "/private-test/" + self.obj.name
        xml = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b"<Error><Code>InvalidArgument</Code>"
            b"<Message>Authorization</Message></Error>"
        )

        def denied(path=url, body=xml, mime="application/xml", r2=True, status=400):
            response = httpx.Response(
                status,
                request=httpx.Request("GET", path),
                content=body,
                headers={"Content-Type": mime},
            )
            return s3.anonymous_denied(response, r2=r2)

        self.assertTrue(denied())
        self.assertTrue(denied(status=403))
        self.assertTrue(denied(status=401, r2=False))
        for entry in [
            {"r2": False},
            {"status": 200},
            {"status": 206},
            {"status": 404},
            {"status": 503},
            {"path": url.replace("https:", "http:")},
            {"path": url.replace(".com/", ".com.other.invalid/")},
            {"path": url + "?read=unexpected"},
            {"path": url.replace(self.obj.name, "different")},
            {"body": xml.replace(b"Authorization", b"Range")},
            {"body": xml.replace(b"InvalidArgument", b"InvalidRequest")},
            {"body": b""},
            {"body": xml + b" " * 513},
            {"body": xml + b"trailing"},
            {"mime": "text/html"},
            {"body": b"Bad request"},
        ]:
            with self.subTest(entry=entry):
                self.assertFalse(denied(**entry))

    def test_grants_and_cors(self):
        data = self.obj.read_bytes()
        digest = hashlib.sha256(data).digest()
        origin = "https://watch.invalid"
        url = "https://store.invalid/movie?read=fixture"
        for case in (
            "ok",
            "public",
            "wrong-origin",
            "r2-wildcard",
            "r2-expose-all",
            "hidden-range",
            "wrong-range",
            "tamper",
            "redirect",
        ):
            seen = []

            def serve(req, *, seen=seen, case=case):
                seen.append(req.url)
                self.assertNotIn("authorization", req.headers)
                if not req.url.query:
                    return httpx.Response(200 if case == "public" else 403)
                if "range" in req.headers:
                    return httpx.Response(
                        206,
                        headers={
                            "Access-Control-Allow-Origin": (
                                "https://other.invalid"
                                if case == "wrong-origin"
                                else "*" if case == "r2-wildcard" else origin
                            ),
                            "Access-Control-Expose-Headers": (
                                "none"
                                if case == "hidden-range"
                                else "*" if case == "r2-expose-all" else "Content-Range"
                            ),
                            "Content-Range": f"bytes 0-{2 if case=='wrong-range' else 1}/{len(data)}",
                        },
                        content=data[:2],
                    )
                if case == "redirect":
                    return httpx.Response(
                        307, headers={"Location": "https://other.invalid"}
                    )
                return httpx.Response(
                    200,
                    headers={"Content-Length": str(len(data))},
                    stream=httpx.ByteStream(
                        data[:-1] + bytes([data[-1] ^ 1]) if case == "tamper" else data
                    ),
                )

            client = httpx.Client(transport=httpx.MockTransport(serve))
            with patch.object(httpx, "Client", return_value=client):
                if case == "ok":
                    s3.verify(url, origin, len(data), digest)
                else:
                    with self.assertRaises(Invalid):
                        s3.verify(
                            url, origin, len(data), digest, r2=case.startswith("r2-")
                        )
            self.assertTrue(seen and all(req.host == "store.invalid" for req in seen))


if __name__ == "__main__":
    unittest.main()
