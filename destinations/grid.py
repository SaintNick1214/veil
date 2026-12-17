"""ODC3/ODC4 Original mode for the existing desktop Grid carrier.

The delivery adapter receives an encrypted Carrier only. This module keeps
the verification record with the owner and authenticates recovered bytes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import struct
import subprocess
import tempfile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import numpy as np

import transport as t
from odrm.format import Invalid, b64, output, regular, save_private


@dataclass(frozen=True)
class Carrier:
    path: Path
    seconds: int
    digest: str

    @property
    def size(self):
        return regular(self.path).st_size


def checksum(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def geometry(size):
    n = (size + 96891) // 96892
    if not 1 <= n <= t.LIMIT:
        raise Invalid("Outside the single-upload Grid duration range.")
    width = ((size + n - 1) // n + 20 + 23) // 24
    return n, width, width * 24 - 20


def meta_for(ident, size, i):
    n, width, _ = geometry(size)
    # The browser's ODC4 layout splits the last word into count and index.
    return struct.pack(
        ">4s16sBBHII",
        b"ODC4" if n > 255 else b"ODC3",
        ident,
        0,
        n & 255,
        width,
        size,
        (n << 16 | i) if n > 255 else i,
    )


@dataclass(frozen=True)
class Proof:
    size: int
    digest: str
    uploaded: str
    ident: bytes
    key: bytes = field(repr=False)

    def save(self, path):
        doc = dict(
            v=1,
            size=self.size,
            digest=self.digest,
            uploaded=self.uploaded,
            id=self.ident.hex(),
            secret=self.key.hex(),
        )
        save_private(path, json.dumps(doc).encode())

    @classmethod
    def read(cls, path):
        if regular(path).st_size > 2048:
            raise Invalid("Expected a small owner verification file.")
        try:
            doc = json.loads(path.read_bytes())
            proof = cls(
                doc["size"],
                doc["digest"],
                doc["uploaded"],
                bytes.fromhex(doc["id"]),
                bytes.fromhex(doc["secret"]),
            )
            if (
                doc["v"] != 1
                or len(proof.ident) != 16
                or len(proof.key) != 32
                or type(proof.size) is not int
                or any(
                    len(bytes.fromhex(s)) != 32 for s in (proof.digest, proof.uploaded)
                )
            ):
                raise ValueError
            geometry(proof.size)
        except (ValueError, KeyError, TypeError):
            raise Invalid("Invalid Grid verification file.") from None
        return proof

    def carrier(self, path):
        regular(path)
        if not secrets.compare_digest(self.uploaded, checksum(path)):
            raise Invalid("This carrier does not match the local owner record.")
        return Carrier(path, geometry(self.size)[0], self.uploaded)

    def watch(self, url, expires, height):
        """A v1 included-key grant for verified Cloudflare HLS or Mux MP4. Never log this."""
        _, width, _ = geometry(self.size)
        header = dict(
            v=1,
            a=width,
            b=0,
            height=height,
            expires=expires,
            mime="video/mp4",
            clear=False,
            url=url,
            link=hashlib.sha256(url.encode()).hexdigest(),
            meta=meta_for(self.ident, self.size, 0).hex(),
            hash=self.digest,
        )
        return "#watch=" + b64(
            self.key + json.dumps(header, separators=(",", ":")).encode()
        )


def seal(source: Path, dest: Path, keyfile: Path) -> Carrier:
    """Read a local file explicitly chosen by the owner. Only ciphertext reaches Grid."""
    before = regular(source)
    n, width, cap = geometry(before.st_size)
    secret = AESGCM.generate_key(bit_length=256)
    aes, ident, digest = AESGCM(secret), secrets.token_bytes(16), hashlib.sha256()
    if dest.resolve() == keyfile.resolve() or keyfile.exists():
        raise Invalid("Use a separate, new owner verification file.")
    with output(dest) as target, tempfile.TemporaryDirectory(dir=dest.parent) as work:
        root = Path(work)
        with source.open("rb") as src, (root / "sealed").open("wb") as sealed:
            for i in range(n):
                data = src.read(cap)
                digest.update(data)
                plain = struct.pack(">I", len(data)) + data.ljust(cap, b"\0")
                sealed.write(
                    aes.encrypt(
                        i.to_bytes(12, "big"), plain, meta_for(ident, before.st_size, i)
                    )
                )
            after = regular(source)
            if (
                src.tell() != before.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
            ):
                raise Invalid("Source changed during sealing.")
        blocks = np.memmap(root / "sealed", mode="r", dtype=np.uint8)
        try:
            t.make_carrier(
                root / "video.mp4",
                n,
                (width, 0),
                blocks,
                lambda _: None,
                encoder="grid",
            )
        finally:
            del blocks
        with (root / "video.mp4").open("rb") as src:
            shutil.copyfileobj(src, target)
        uploaded = checksum(root / "video.mp4")
        Proof(before.st_size, digest.hexdigest(), uploaded, ident, secret).save(keyfile)
    return Carrier(dest, n, uploaded)


def validate_video(file: Path) -> tuple[int, int]:
    # Force the local ISO BMFF parser. A playback URL or playlist must never
    # become ffmpeg's input. Reject transformed aspect ratios and audio tracks.
    regular(file)
    with file.open("rb") as f:
        if f.read(8)[4:] not in (b"ftyp", b"styp"):
            raise Invalid("Expected a standalone MP4 carrier rendition.")
    command = [
        "ffprobe",
        "-v",
        "error",
        "-protocol_whitelist",
        "file,pipe",
        "-f",
        "mov",
        "-show_entries",
        "stream=codec_name,codec_type,width,height",
        "-of",
        "json",
        str(file.resolve()),
    ]
    result = subprocess.run(command, capture_output=True, env=t.CLEAN_ENV, timeout=25)
    if result.returncode:
        raise Invalid("The provider did not return a playable MP4.")
    tracks = json.loads(result.stdout)["streams"]
    if (
        len(tracks) != 1
        or tracks[0]["codec_type"] != "video"
        or tracks[0]["codec_name"] != "h264"
    ):
        raise Invalid("Expected one H.264 carrier with no extra tracks.")
    w, h = tracks[0]["width"], tracks[0]["height"]
    if not 200 <= h <= 1080 or not 320 <= w <= 1920 or abs(w / h - 16 / 9) > 0.06:
        raise Invalid("Unsupported carrier rendition dimensions.")
    return w, h


def recover(path: Path, proof: Proof, dest: Path):
    width, height = validate_video(path)
    n, columns, cap = geometry(proof.size)
    aes, digest = AESGCM(proof.key), hashlib.sha256()
    with output(dest) as target, tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        report, raw = t.extract(
            path, width, height, n, (columns, 0), lambda _: None, Path(temp) / "sealed"
        )
        main = report["layers"]["main"]
        if main["blocks"] != n or main["length"] != n * columns * 24:
            raise Invalid(f"Recovered only {main['blocks']} of {n} Grid seconds.")
        with raw.open("rb") as src:
            for i in range(n):
                block = aes.decrypt(
                    i.to_bytes(12, "big"),
                    src.read(columns * 24),
                    meta_for(proof.ident, proof.size, i),
                )
                count = int.from_bytes(block[:4], "big")
                if count > cap or count != min(cap, max(0, proof.size - i * cap)):
                    raise Invalid("Authenticated Grid record has invalid size.")
                digest.update(block[4 : 4 + count])
                target.write(block[4 : 4 + count])
        if target.tell() != proof.size or not secrets.compare_digest(
            proof.digest, digest.hexdigest()
        ):
            raise Invalid("Restored file failed SHA-256 verification.")
    return dict(
        width=width,
        height=height,
        frames=report["frames"],
        records=n,
        intactRows=main["intact"],
        verified=True,
        bytes=proof.size,
        delivered=path.stat().st_size,
    )
