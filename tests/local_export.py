"""Offline interop tests for the packaged, local encryption release."""
from __future__ import annotations

import hashlib
import json
import math
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "integrations/browser-extension")]
from build import build
from byte_checks import cli
from odrm.format import key_text


def synthetic(dest, *, small=False, silent=False):
    video = ("testsrc=size=480x270:rate=10:duration=7" if small else
             "testsrc2=size=640x360:rate=15:duration=10")
    # Three ordered notes distinguish the authorized soundtrack from noise
    # or a single unrelated tone on the isolated test output.
    audio = ["-f", "lavfi", "-i",
             "sine=f=440:r=48000:d=2[a];sine=f=880:r=48000:d=2[b];"
             "sine=f=660:r=48000:d=3[c];[a][b][c]concat=n=3:v=0:a=1"] if small and not silent else []
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", video, *audio,
        "-c:v", "libx264", "-threads", "3", "-pix_fmt", "yuv420p", "-crf", "28" if small else "25",
        "-g", "20", *(["-c:a", "aac", "-ac", "2", "-b:a", "96k"] if audio else []),
        "-movflags", "+faststart", dest,
    ], check=True)
    return dest


def audio_digest(path):
    tracks = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
        "stream=codec_name", "-of", "json", path,
    ]))["streams"]
    if not tracks:
        return None
    assert tracks == [{"codec_name": "aac"}]
    return subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-i", path, "-map", "0:a:0",
        "-c:a", "pcm_s16le", "-f", "hash", "-hash", "sha256", "-",
    ], text=True).strip()


def unwrap(path, password):
    data = path.read_bytes()
    assert len(data) == 100 and data[:8] == b"VEILKEY1"
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), data[24:40], 600000, 32)
    raw = AESGCM(key).decrypt(data[40:52], data[52:], data[:52])
    assert len(raw) == 32 and raw not in data
    return key_text(data[8:24].hex(), raw)


def check_grid(movie, data, fps):
    import transport
    from owner_media import ENVELOPE, GROUP, MAGIC, REPAIR, WIDTH

    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,codec_type,width,height,avg_frame_rate:format=duration", "-of", "json", movie,
    ]))
    assert info["streams"] == [{"codec_name": "h264", "codec_type": "video",
                               "width": 1920, "height": 1080, "avg_frame_rate": f"{fps}/1"}]
    assert data[:8] == b"ODRB\x02\0\0\0"
    groups = math.ceil((len(data) + ENVELOPE.size) / GROUP)
    report, recovered = transport.extract(
        movie, 1920, 1080, groups, (WIDTH, 0), lambda _: None, repair=REPAIR
    )
    assert report["layers"]["main"]["blocks"] == groups
    assert ENVELOPE.unpack_from(recovered) == (MAGIC, len(data))
    assert recovered[16:16+len(data)] == data and not any(recovered[16+len(data):])
    return float(info["format"]["duration"])


def check_admin_cycle(encrypted, movie, slow, work):
    """Compare every data and repair picture with Admin for this exact ODRB."""
    import transport
    from owner_media import ENVELOPE, GROUP, REPAIR, carrier

    def pictures(path):
        # Compare only the coded pictures. MP4 timestamps, parameter sets
        # and the number of presentation repeats differ between muxers.
        lines = subprocess.check_output([
            "ffmpeg", "-nostdin", "-v", "error", "-i", path, "-map", "0:v:0",
            "-c:v", "copy", "-bsf:v", "filter_units=pass_types=1|5",
            "-f", "framehash", "-hash", "sha256", "-",
        ], text=True).splitlines()
        return [line.rsplit(",", 1)[1].strip() for line in lines if line and not line.startswith("#")]

    reference = work / "admin-grid.mp4"
    carrier(encrypted, reference)
    cycle = pictures(reference)
    groups = math.ceil((encrypted.stat().st_size + ENVELOPE.size) / GROUP)
    assert REPAIR == transport.DEFAULT_REPAIR
    assert len(cycle) == groups * transport.frame_count(REPAIR)
    for path in (movie, slow):
        actual = pictures(path)
        assert len(actual) >= len(cycle)
        assert all(frame == cycle[i % len(cycle)] for i, frame in enumerate(actual))
    print(f"PASS both rates match all {len(cycle)} Admin pictures, "
          f"{REPAIR} repair frames per {transport.fec.K} data frames", flush=True)


def check_carrier(movie, encrypted, original, access, password, work, slow):
    data = encrypted.read_bytes()
    standard_duration = check_grid(movie, data, 20)
    low_rate_duration = check_grid(slow, data, 8)
    assert low_rate_duration + .1 >= standard_duration
    check_admin_cycle(encrypted, movie, slow, work)
    expected = unwrap(access, password)
    assert expected.split(".")[1] == data[8:24].hex()
    try:
        unwrap(access, password + "!")
        raise AssertionError("Wrong sharing password accepted")
    except InvalidTag:
        pass
    for secret in (original.name.encode(), expected.encode(), password.encode()):
        assert all(secret not in path.read_bytes() for path in (movie, slow, encrypted, access))
    # No source or key is published. This private, synthetic CLI key is
    # discarded along with all outputs and the test profile.
    keyfile = work / "synthetic.odrk"
    keyfile.write_text(expected)
    keyfile.chmod(0o600)
    output = work / "original.mp4"
    assert cli("restore", encrypted, "--key", keyfile, "--out", output)["verified"]
    assert output.read_bytes() == original.read_bytes()
    bad = work / "bad.odrb"
    bad.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    cli("restore", bad, "--key", keyfile, "--out", work / "bad.mp4", error=True)
    assert not (work / "bad.mp4").exists()
    print("PASS no clear audio in 1080p20 or 1080p8, exact Grid envelopes, independent password unwrap and CLI byte restore", flush=True)


def check_native(work):
    import transport
    from owner_media import WIDTH, REPAIR

    actual = (work / "grid.h264").read_bytes()
    ref = subprocess.check_output(
        [transport.GRID, str(WIDTH), "0"], input=(work / "symbols").read_bytes()
    )
    assert actual == ref
    rows = (work / "rows").read_bytes()
    group = b"".join(rows[i * 4050 + 8:(i + 1) * 4050 - 4] for i in range(24))
    ref = transport.packets(bytes(len(group) * 257) + group, 0, WIDTH, 0, 257, REPAIR)
    assert ref.tobytes() == rows
    print("PASS all 26 packets and 245 H.264 pictures match native Grid byte for byte", flush=True)


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        source = synthetic(root / "private-title.mp4")
        preview, repeat = root / "local", root / "repeat"
        build(preview, reviewer_source=True)
        build(repeat, reviewer_source=True)
        for path in preview.iterdir():
            if path.is_file():
                assert path.read_bytes() == (repeat / path.name).read_bytes()
        for name in ("chrome", "firefox"):
            print("Checking", name, flush=True)
            package = preview / name
            manifest = json.loads((package / "manifest.json").read_text())
            assert set(manifest["permissions"]) == {"storage", "scripting", "contextMenus"}
            assert manifest["content_scripts"][0]["js"][-1] == "local-links.js"
            assert not (package / "veil-import.html").exists()
            assert b"{{" not in (preview / "veil-import.html").read_bytes()
            for path in package.glob("local*.*js"):
                code = path.read_text()
                for blocked in ("fetch(", "XMLHttpRequest", "storage.sync", "navigator.clipboard",
                                "window.postMessage(", "console.", "eval(", "new Function("):
                    assert blocked not in code, (path.name, blocked)
                subprocess.run(["node", "--check", path], check=True)
            work = root / name
            work.mkdir()
            password = "é " + secrets.token_urlsafe(24) + " 🔐"
            subprocess.run(["node", ROOT / "tests/local_export.mjs", package, work, source],
                           check=True, input=password.encode())
            check_native(work)
            check_carrier(work / "carrier.mp4", work / "object.odrb", source,
                          work / "access.veilkey", password, work, work / "slow.mp4")


if __name__ == "__main__":
    main()
