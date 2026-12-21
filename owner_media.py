"""Stream an Admin upload directly into ODRB and optionally export an MP4 carrier."""

from __future__ import annotations

import asyncio
import hashlib
import json
import mmap
import os
import re
import secrets
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import unquote

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import transport
from odrm.files import Invalid, output, regular, save_private
from odrm.format import (
    HEADER,
    MANIFEST,
    MAX_VTT,
    PREFIX,
    TAG,
    b64,
    block,
    key_text,
    layout,
)
from odrm.http import signed_url

LIMIT = 2 * 1024**3
CHUNK = 128 * 1024
# Length framing only. Authentication is entirely ODRB v2.
ENVELOPE = struct.Struct(">8sQ")
MAGIC = b"VEILGB01"
WIDTH = transport.CAP[0]
GROUP = transport.fec.K * WIDTH
REPAIR = 2
LARGE_WIDTH = transport.CAP[1]
LARGE_REPAIR = transport.fec.MAX_REPAIR
LARGE_GROUP = transport.fec.K * LARGE_WIDTH


def presentation(groups, repair, playback_ms):
    """Preserve a complete Grid pass and repeat a prefix for spare time."""
    if type(playback_ms) is not int or not 0 < playback_ms <= 180_000:
        raise Invalid("Clock matching supports finite videos up to three minutes.")
    required = groups * (transport.fec.K + repair)
    if required * 1000 > 32 * playback_ms:
        raise Invalid(
            "The encrypted video is too dense for its clock. Use a smaller source or disable clock matching."
        )
    frames = max(required, (playback_ms * 30 + 500) // 1000)
    return frames, (frames - 1) // required


def timed_carrier(source, dest, groups, repair, playback_ms):
    frames, repeats = presentation(groups, repair, playback_ms)
    # Work only with the locally generated, silent Grid MP4. FFmpeg sees
    # no original file or user-supplied URL. No decoding or frame dropping.
    extra = (repeats + 1) * source.stat().st_size + 32 * 1024**2
    if shutil.disk_usage(source.parent).free < extra:
        raise Invalid("Insufficient disk space for the timed presentation.")
    ticks = f"{90 * playback_ms}/{frames}"
    at = f"round(N*{ticks})"
    duration = f"round((N+1)*{ticks})-{at}"
    subprocess.run(
        transport.FF
        + [
            "-stream_loop",
            str(repeats),
            "-f",
            "mov",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-map_metadata",
            "-1",
            "-an",
            "-c:v",
            "copy",
            "-frames:v",
            str(frames),
            "-bsf:v",
            f"setts=pts={at}:dts={at}:duration={duration}:time_base=1/90000",
            "-video_track_timescale",
            "90000",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        env=transport.CLEAN_ENV,
        check=True,
        timeout=90,
        stderr=subprocess.DEVNULL,
    )


def carrier(source, dest, *, large_cells=False, playback_ms=None):
    """Frame an ODRB once per selected layer, using existing Grid and FEC."""
    size = source.stat().st_size
    group = LARGE_GROUP if large_cells else GROUP
    widths = (WIDTH, LARGE_WIDTH) if large_cells else (WIDTH, 0)
    repair = LARGE_REPAIR if large_cells else REPAIR
    groups = (ENVELOPE.size + size + group - 1) // group
    with tempfile.TemporaryDirectory(dir=dest.parent) as work:
        staged = Path(work) / "carrier.mp4"
        with tempfile.TemporaryFile(dir=work) as spool, source.open("rb") as src:
            # Put identical ciphertext in both layers. The fine layer
            # finishes early. A lower resolution can use the coarse layer.
            offset = 0
            for width in widths:
                if not width:
                    continue
                src.seek(0)
                spool.seek(offset)
                spool.write(ENVELOPE.pack(MAGIC, size))
                shutil.copyfileobj(src, spool)
                if spool.tell() != offset + ENVELOPE.size + size:
                    raise Invalid("Encrypted file changed.")
                offset += groups * transport.fec.K * width
            spool.truncate(offset)
            spool.flush()
            with mmap.mmap(spool.fileno(), 0, access=mmap.ACCESS_READ) as data:
                transport.make_carrier(
                    staged, groups, widths, data, lambda _: None, repair=repair
                )
        if playback_ms is not None:
            timed = Path(work) / "presentation.mp4"
            timed_carrier(staged, timed, groups, repair, playback_ms)
            staged = timed
        elif large_cells and groups < 12:
            # Re-run a complete cycle of Grid rows. No extra clear track,
            # second URL or change to the ODRB object. A short test pattern
            # can remain in sync with a host clock and survive a lost row.
            looped = Path(work) / "repeat.mp4"
            subprocess.run(
                transport.FF
                + [
                    "-stream_loop",
                    str((12 + groups - 1) // groups - 1),
                    "-i",
                    str(staged),
                    "-map",
                    "0:v:0",
                    "-an",
                    "-map_metadata",
                    "-1",
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(looped),
                ],
                env=transport.CLEAN_ENV,
                check=True,
                timeout=60,
                stderr=subprocess.DEVNULL,
            )
            staged = looped
        if os.name == "posix":
            staged.chmod(0o600)
        os.link(staged, dest)


def separate_link(profile, signer, ident, days):
    payload = {
        "v": 2,
        "id": ident,
        "url": signed_url(profile["storage"], signer, ident, days * 86400),
    }
    return (
        profile["watch"]
        + "/#odrm="
        + b64(json.dumps(payload, separators=(",", ":")).encode())
    )


async def encrypt(request, destination, ident, size, caption_size=0):
    """Stream MP4 and optional trailing WebVTT into normal ODRB v2 records."""
    if not 0 <= caption_size <= MAX_VTT or size - caption_size < 16:
        raise Invalid("Check the video and caption sizes.")
    video_size = size - caption_size
    captions = bytearray()
    key = AESGCM.generate_key(bit_length=256)
    cipher = AESGCM(key)
    prefix = PREFIX.pack(b"ODRB", 2, bytes.fromhex(ident))
    digest = hashlib.sha256()
    seq, total = 1, 0
    pending = bytearray()

    with output(destination) as dst:
        dst.seek(HEADER)

        def emit(data):
            nonlocal seq
            if seq == 1 and (len(data) < 16 or data[4:8] != b"ftyp"):
                raise Invalid("Choose a browser-playable MP4.")
            digest.update(data)
            dst.write(block(cipher, prefix, seq, data))
            seq += 1

        async for part in request.stream():
            total += len(part)
            if total > size:
                raise Invalid("Wrong upload size.")
            split = max(0, min(len(part), video_size - (total - len(part))))
            pending.extend(part[:split])
            captions.extend(part[split:])
            while len(pending) >= CHUNK:
                emit(bytes(pending[:CHUNK]))
                await asyncio.sleep(0)
                del pending[:CHUNK]
        if total != size:
            raise Invalid("Incomplete upload.")
        if pending:
            emit(bytes(pending))
        meta = {
            "chunk": CHUNK,
            "tracks": [
                {
                    "kind": "original",
                    "size": video_size,
                    "mime": "video/mp4",
                    "sha256": digest.hexdigest(),
                }
            ],
        }
        if caption_size:
            if len(captions) != caption_size or not captions.decode(
                "utf-8-sig"
            ).startswith("WEBVTT"):
                raise Invalid("Use UTF-8 WebVTT captions.")
            for start in range(0, caption_size, CHUNK):
                dst.write(
                    block(cipher, prefix, seq, bytes(captions[start : start + CHUNK]))
                )
                seq += 1
            meta["tracks"].append(
                {
                    "kind": "vtt",
                    "size": caption_size,
                    "mime": "text/vtt",
                    "sha256": hashlib.sha256(captions).hexdigest(),
                }
            )
        if layout(meta) != (dst.tell(), seq - 1):
            raise Invalid("Incomplete encrypted video.")
        manifest = json.dumps(meta, separators=(",", ":")).encode()
        if len(manifest) > MANIFEST:
            raise Invalid("Oversized manifest.")
        dst.seek(0)
        dst.write(prefix + block(cipher, prefix, 0, manifest.ljust(MANIFEST)))
    return key_text(ident, key)


class LocalMedia:
    def __init__(self, store, signer, profile):
        self.store = store
        self.signer = signer
        self.profile = profile.copy()
        self.busy = asyncio.Lock()
        self.exports = {}
        self.previews = {}

    def receipt(self, issuer, ident):
        if not isinstance(ident, str) or not re.fullmatch("[0-9a-f]{32}", ident):
            raise Invalid("Invalid object.")
        return self.store.parent / ("VEIL-" + ident + ".receipt"), json.dumps(
            {"v": 1, "issuer": issuer, "asset": ident}, sort_keys=True
        ).encode()

    def owns(self, issuer, ident):
        try:
            receipt, expected = self.receipt(issuer, ident)
            obj = self.store / (ident + ".odrb")
            if (
                regular(receipt).st_size != len(expected)
                or receipt.read_bytes() != expected
                or regular(obj).st_size <= HEADER
            ):
                return False
            with obj.open("rb") as src:
                return src.read(PREFIX.size) == PREFIX.pack(
                    b"ODRB", 2, bytes.fromhex(ident)
                )
        except (ValueError, OSError):
            return False

    def renewal(self, issuer, ident):
        if not self.owns(issuer, ident):
            raise Invalid("Missing local receipt or object.")
        return separate_link(self.profile, self.signer, ident, 30)

    def available(self, issuer):
        return {
            ident: self.profile.get("preview", self.profile["storage"])
            + "/view/"
            + route
            for route, (ident, _, _) in self.previews.copy().items()
            if self.exports[ident][0] == issuer
        }

    def serve(self, handler, *, identify=True):
        """Only explicit exports in this local session. No grants or read URLs in the HTML."""
        match = re.fullmatch(
            r"/(view|preview)/([0-9a-f]{32})(?:\?visit=[0-9a-f]{16})?", handler.path
        )
        if not match:
            return False
        kind, route = match.groups()
        preview = self.previews.get(route)
        if not preview:
            handler.empty(404)
            return True
        ident, path, published = preview
        try:
            now = path.lstat()
            if not os.path.samestat(published, now) or (
                now.st_size,
                now.st_mtime_ns,
            ) != (published.st_size, published.st_mtime_ns):
                raise ValueError
        except (OSError, ValueError):
            handler.empty(404)
            return True
        if kind == "preview":
            handler.file(path, "video/mp4", carrier_id=ident if identify else None)
            return True
        # A unique resource request on refresh avoids a stale Resource Timing
        # entry without changing the watch URL or putting the ID in the DOM.
        visit = secrets.token_hex(8)
        page = (
            '<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            "<title>Encrypted video</title><style>"
            "body{max-width:800px;margin:8vh auto;padding:0 4vw;color:#e8e8ed;background:#101114;font:16px system-ui}"
            "video{display:block;width:100%;height:auto;aspect-ratio:16/9;background:black}</style>"
            "<h1>Encrypted video</h1>"
            f'<video controls playsinline preload="auto" src="/preview/{route}?visit={visit}"></video>'
            "<p>Only enable automatic detection on a site you trust. Enter grant links in your extension.</p></html>"
        ).encode()
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(page)))
        handler.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; media-src 'self'; frame-src chrome-extension: moz-extension:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        handler.end_headers()
        if handler.command != "HEAD":
            handler.wfile.write(page)
        return True

    async def register(self, request, session, still_current, send):
        if self.busy.locked():
            raise Invalid("Another encryption is running.")
        issuer, token = session
        if issuer in {self.profile["watch"], self.profile["storage"]}:
            raise Invalid("Use a separate issuer.")
        headers = request.headers
        if headers.get("content-type") != "video/mp4" or "content-encoding" in headers:
            raise Invalid("Choose an MP4.")
        name = unquote(headers["x-veil-label"], errors="strict").strip()
        if not (name.isprintable() and 1 <= len(name) <= 80) or re.search(
            r"(?i)ODRK2\.|VEIL1 |://|#odrm=|[A-Za-z0-9_-]{43,}", name
        ):
            raise Invalid("Use a short label without credentials.")
        size = int(headers["content-length"])
        caption_size = int(headers.get("x-veil-caption-bytes", "0"))
        days = int(headers["x-veil-days"])
        export = headers["x-veil-carrier"]
        if not (
            0 <= caption_size <= MAX_VTT
            and 16 <= size - caption_size <= LIMIT
            and 1 <= days <= 365
            and export in ("0", "1", "2")
        ):
            raise Invalid("Invalid video size, duration or export.")
        large = export == "2"
        playback_ms = headers.get("x-veil-playback-ms")
        if playback_ms is not None:
            if (
                export == "0"
                or not transport.grid_available()
                or not re.fullmatch(r"[1-9][0-9]{0,5}", playback_ms)
            ):
                raise Invalid(
                    "Enable an encrypted Grid MP4 and choose an original with a supported playback time."
                )
            playback_ms = int(playback_ms)
            records = sum(
                (s + CHUNK - 1) // CHUNK for s in (size - caption_size, caption_size)
            )
            object_size = HEADER + size + records * TAG
            if object_size > 8 * 1024**2:
                raise Invalid("Direct playback supports encrypted objects up to 8 MiB.")
            width = LARGE_GROUP if large else GROUP
            groups = (object_size + ENVELOPE.size + width - 1) // width
            presentation(groups, LARGE_REPAIR if large else REPAIR, playback_ms)
        if large and (not transport.grid_available() or size > 1_500_000):
            raise Invalid(
                "The second layer requires Grid and up to 1.5 MB including captions."
            )
        async with self.busy:
            factor = 64 if large else 6 if export == "1" else 1
            if shutil.disk_usage(self.store).free < size * factor + 32 * 1024**2:
                raise Invalid("Insufficient disk space.")
            ident = secrets.token_hex(16)
            obj = self.store / (ident + ".odrb")
            mp4 = self.store.parent / ("VEIL-" + ident + ".mp4")
            key = await asyncio.wait_for(
                encrypt(request, obj, ident, size, caption_size), 1800
            )
            try:
                if export != "0":
                    await asyncio.to_thread(
                        carrier, obj, mp4, large_cells=large, playback_ms=playback_ms
                    )
                if not still_current():
                    raise Invalid("Service configuration changed.")
                save_private(*self.receipt(issuer, ident))
            except BaseException:
                obj.unlink(missing_ok=True)
                raise
            if export != "0":
                self.exports[ident] = (issuer, mp4)
                self.previews[secrets.token_hex(16)] = (ident, mp4, mp4.lstat())
            # A timeout can mean registration committed. Never retry automatically
            # or delete the only ciphertext after attempting the credentialed POST.
            await asyncio.wait_for(
                send(
                    issuer,
                    token,
                    "asset",
                    {
                        "name": name,
                        "key": key,
                        "link": separate_link(self.profile, self.signer, ident, days),
                    },
                ),
                15,
            )
            return {"id": ident, "carrier": export != "0"}
