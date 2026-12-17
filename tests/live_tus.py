"""Opt-in live test of one signed-only Stream upload with one lost ACK.

Run only on a new, synthetic Grid fixture. A transport grant lives in the
same process throughout. No resume URL, material or raw response is logged.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
from unittest.mock import patch

from byte_browser import fixture
import stream
from destinations.adapters import Cloudflare
from destinations.grid import Proof, checksum, recover, seal
from odrm.format import Invalid
from transport import CLEAN_ENV, Problem


def prepare(folder):
    if folder.exists():
        raise Invalid("Choose a new private fixture directory.")
    fixture(folder, seconds=26)
    short = (folder / "cc.vtt").read_text().replace("00:10:00.000", "00:00:25.000")
    (folder / "first.vtt").write_text(short)
    (folder / "second.srt").write_text(
        "1\n00:00:01,100 --> 00:00:05,000\nTest track two hidden\n"
    )
    movie = folder / "compact.mkv"
    args = [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-i",
        folder / "input.mp4",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=880:sample_rate=48000:duration=26",
        "-i",
        folder / "first.vtt",
        "-i",
        folder / "second.srt",
        "-map",
        "0:v",
        "-map",
        "0:a",
        "-map",
        "1:a",
        "-map",
        "2:s",
        "-map",
        "3:s",
        "-c:v",
        "copy",
        "-c:a:0",
        "copy",
        "-c:a:1",
        "aac",
        "-b:a:1",
        "64k",
        "-c:s",
        "srt",
        "-metadata:s:a:0",
        "language=eng",
        "-metadata:s:a:1",
        "language=spa",
        "-metadata",
        "title=Private synthetic transport check",
        "-metadata:s:s:0",
        "language=eng",
        "-metadata:s:s:1",
        "language=fra",
        "-t",
        "26",
        movie,
    ]
    subprocess.run(args, check=True)
    carrier = seal(movie, folder / "tus.mp4", folder / "tus.odrg")
    proof = Proof.read(folder / "tus.odrg")
    result = recover(carrier.path, proof, folder / "tus-local.mkv")
    return dict(
        sourceBytes=result["bytes"], carrierBytes=carrier.size, seconds=carrier.seconds
    )


def publish(folder):
    proof = Proof.read(folder / "tus.odrg")
    carrier = proof.carrier(folder / "tus.mp4")
    if (
        not stream.CHUNK < carrier.size <= 20 * 1024**2
        or not 100 <= carrier.seconds <= 140
        or checksum(folder / "compact.mkv") != proof.digest
        or checksum(folder / "tus-local.mkv") != proof.digest
    ):
        raise Invalid("Prepare and locally verify the bounded synthetic fixture.")
    stream.verify_connection(stream.account(), stream._token())
    job = Cloudflare.Job(carrier.seconds)
    job.carrier = carrier.path
    record = {
        "v": 1,
        "provider": "cloudflare",
        "issuer": hashlib.sha256(stream.account().encode()).hexdigest(),
        "carrier": proof.uploaded,
        "reference": None,
    }
    real = stream.httpx.request
    sent = []
    resumed = []
    lost = False

    def drop_ack(method, url, **kw):
        nonlocal lost
        if method in ("PATCH", "HEAD"):
            stream.require_url(url, True)
            if "Authorization" in kw["headers"]:
                raise AssertionError
        response = real(method, url, **kw)
        if method == "PATCH" and response.status_code == 204:
            offset = int(response.headers["upload-offset"])
            sent.append([int(kw["headers"]["Upload-Offset"]), offset])
            if not lost and offset == stream.CHUNK:
                lost = True
                raise ConnectionError("Simulated lost acknowledgement")
        elif method == "HEAD" and response.status_code in (200, 204):
            resumed.append(int(response.headers["upload-offset"]))
        return response

    with (folder / "job.odrmreceipt").open("xb") as f:
        os.fchmod(f.fileno(), 0o600)
        with patch.object(stream.httpx, "request", drop_ack):
            try:
                # Exercise the real resumable path with a bounded two-piece
                # fixture regardless of the desktop's automatic 200 MB switch.
                try:
                    stream.tus_reserve(job)
                except Problem:
                    if not lost or not job.uid or not job.tus_url:
                        raise
                    stream.tus_send(job)
            finally:
                record["reference"] = job.uid
                f.write(json.dumps(record).encode())
                f.flush()
                os.fsync(f.fileno())
    if (
        sent != [[0, stream.CHUNK], [stream.CHUNK, carrier.size]]
        or resumed != [stream.CHUNK]
        or job.tus_url is not None
    ):
        raise Invalid("Unexpected resume offset. Inspect the same private job.")
    stream.private(job.uid)
    return dict(
        upload=carrier.size,
        seconds=carrier.seconds,
        sent=sent,
        resumed=resumed,
        signedOnly=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--prepare", action="store_true", help="Local synthetic media only"
    )
    mode.add_argument("--confirm-private-upload", action="store_true")
    args = parser.parse_args()
    try:
        os.umask(0o077)
        if args.prepare:
            with patch.dict(os.environ, CLEAN_ENV, clear=True):
                print(json.dumps(prepare(args.folder)))
        else:
            print(json.dumps(publish(args.folder)))
    except (Invalid, Problem) as exc:
        sys.exit(str(exc))
    except Exception:
        sys.exit("Check failed. Inspect the same receipt before any further upload.")
