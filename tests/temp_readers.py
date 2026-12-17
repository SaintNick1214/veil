"""Offline lifecycle checks for temporary movie and preview files."""

import asyncio
import gc
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

for setting in ("cf_key", "CF_ACCOUNT_ID", "OWNER_ORIGIN"):
    os.environ.pop(setting, None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi import Request
import server
import media

# More than the first FileResponse block, so a paused reader still owns a file.
BODY = b"synthetic " * 65536


def scope(method="GET", headers=()):
    return dict(
        type="http",
        method=method,
        headers=list(headers),
        extensions={},
        client=("127.0.0.1", 17271),
        path="/fixture",
    )


async def read(response, *, method="GET", headers=(), pause=None, pathsend=False):
    data = bytearray()
    result = []

    async def send(message):
        if message["type"] == "http.response.start":
            result.append(message["status"])
        else:
            assert message["type"] == "http.response.body"
            if pause and not data:
                arrived, proceed = pause
                arrived.set()
                await proceed.wait()
            data.extend(message["body"])

    request_scope = scope(method, headers)
    if pathsend:
        request_scope["extensions"]["http.response.pathsend"] = {}
    # Starlette monitors receive() for disconnects under ASGI HTTP < 2.4.
    # The request has already been consumed. A live peer waits for the reply.
    async def receive():
        await asyncio.Event().wait()

    await asyncio.wait_for(response(request_scope, receive, send), timeout=10)
    return result[0], bytes(data)


class FileLifetime(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.job = server.Job(1, (4038, 0), "grid")
        self.addCleanup(self.job.tmp.cleanup)
        self.job.result = self.job.path / "verified.bin"
        self.job.result.write_bytes(BODY)
        (self.job.path / "rendition.mp4").write_bytes(BODY[::-1])
        self.job.update(phase="ready", received=len(BODY))
        server.jobs[self.job.ident] = self.job
        self.addCleanup(server.jobs.pop, self.job.ident, None)
        self.request = Request(scope("POST", [(b"x-test", self.job.ident.encode())]))

    async def test_forget_closes_lookup_and_drains_both_readers(self):
        film = await server.execute("film", self.request)
        data = await server.execute("data", self.request)
        started, go = asyncio.Event(), asyncio.Event()
        task = asyncio.create_task(read(film, pause=(started, go)))
        await asyncio.wait_for(started.wait(), 3)
        try:
            self.assertEqual(await server.execute("forget", self.request), {"ok": True})
            self.assertEqual(
                (await server.execute("data", self.request)).status_code, 404
            )
            self.assertTrue(self.job.path.exists())
            self.assertEqual(await read(data), (200, BODY))
            self.assertTrue(self.job.path.exists())
        finally:
            go.set()
        self.assertEqual(await task, (200, BODY[::-1]))
        self.assertFalse(self.job.path.exists())

    async def test_cancel_during_expiry(self):
        reply = await server.execute("film", self.request)
        started, go = asyncio.Event(), asyncio.Event()
        task = asyncio.create_task(read(reply, pause=(started, go)))
        await asyncio.wait_for(started.wait(), 3)
        self.job.touched = time.time() - server.expires - 1
        server.cleanup()
        self.assertNotIn(self.job.ident, server.jobs)
        self.assertTrue(self.job.path.exists())
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        media.retry_retired()
        self.assertFalse(self.job.path.exists())

    async def test_release_before_response_started(self):
        reply = await server.execute("data", self.request)
        await server.execute("forget", self.request)
        self.assertTrue(self.job.path.exists())
        del reply
        gc.collect()
        self.assertFalse(self.job.path.exists())

    async def test_explicit_preview_close_and_ttl(self):
        for expired in (False, True):
            tmp = tempfile.TemporaryDirectory(prefix="test-preview-")
            self.addCleanup(tmp.cleanup)
            folder = Path(tmp.name)
            (folder / "play.mp4").write_bytes(BODY)
            (folder / "0.vtt").write_bytes(b"WEBVTT\n")
            key = secrets.token_hex(24)
            media.previews[key] = (media.TemporaryMedia(tmp), time.monotonic())
            self.addCleanup(media.forget_preview, key)
            req = Request(
                scope(headers=[(b"origin", f"http://127.0.0.1:{server.PORT}".encode())])
            )
            film = await server.local_playback(key, "play.mp4", req)
            track = await server.local_playback(key, "0.vtt", req)
            if expired:
                with patch.object(media, "PREVIEW_TTL", -1):
                    media.expire_previews()
            else:
                self.assertEqual(await server.close_playback(key, req), {"ok": True})
            self.assertEqual(
                (await server.local_playback(key, "0.vtt", req)).status_code, 404
            )
            self.assertEqual(await read(track, pathsend=True), (200, b"WEBVTT\n"))
            self.assertTrue(folder.exists())
            self.assertEqual(
                await read(film, headers=[(b"range", b"bytes=1024-2047")]),
                (206, BODY[1024:2048]),
            )
            self.assertFalse(folder.exists())

    async def test_head_and_invalid_range(self):
        reply = await server.execute("data", self.request)
        self.assertEqual(await read(reply, method="HEAD"), (200, b""))
        reply = await server.execute("data", self.request)
        await server.execute("forget", self.request)
        self.assertEqual(
            (await read(reply, headers=[(b"range", b"bytes=9999999-")]))[0], 416
        )
        self.assertFalse(self.job.path.exists())

    async def test_external_lock_retry_only_owned_directories(self):
        other = tempfile.TemporaryDirectory(prefix="odrm-unrelated-test-")
        self.addCleanup(other.cleanup)
        with patch.object(
            tempfile.TemporaryDirectory, "cleanup", side_effect=PermissionError
        ):
            await server.execute("forget", self.request)
            media.retry_retired()
            self.assertTrue(self.job.path.exists())
        media.retry_retired()
        self.assertFalse(self.job.path.exists())
        self.assertTrue(Path(other.name).is_dir())
        media.retry_retired()


if __name__ == "__main__":
    unittest.main()
