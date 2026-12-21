"""Measure only the synthetic carrier created and registered by rendered_browser."""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from rendered_local import digest

import transport
from odrm.files import save_private
from owner_media import ENVELOPE, LARGE_GROUP, LARGE_REPAIR, LARGE_WIDTH, MAGIC, WIDTH

CASES = [
    ("avc", 1080, 4500),
    ("avc", 720, 2200),
    ("avc", 480, 900),
    ("avc", 360, 500),
    ("vp9", 1080, 2800),
    ("vp9", 720, 1500),
    ("vp9", 480, 750),
    ("vp9", 360, 420),
    ("av1", 1080, 2200),
    ("av1", 720, 1200),
    ("av1", 480, 600),
    ("av1", 360, 320),
]


def make(path, out, codec, height, k):
    width = {360: 640, 480: 854, 720: 1280, 1080: 1920}[height]
    parameters = {
        "avc": [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-maxrate",
            f"{k}k",
            "-bufsize",
            f"{k}k",
        ],
        "vp9": [
            "-c:v",
            "libvpx-vp9",
            "-row-mt",
            "1",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
        ],
        "av1": ["-c:v", "libsvtav1", "-preset", "10", "-svtav1-params", "lp=3"],
    }[codec]
    dest = out / (f"{codec}{height}" + (".webm" if codec == "vp9" else ".mp4"))
    cmd = transport.FF + [
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-an",
        "-vf",
        f"scale={width}:{height}:flags=bicubic",
        "-g",
        "60",
        *parameters,
        "-b:v",
        f"{k}k",
        "-pix_fmt",
        "yuv420p",
        "-threads",
        "3",
        str(dest),
    ]
    if not dest.exists():
        subprocess.run(cmd, check=True, stderr=subprocess.PIPE, env=transport.CLEAN_ENV)
    return dest, width


def inspect(dest, w, h, raw):
    # Measure intact rows and the exact reassembled object. No soft repair.
    blocks = (len(raw) + LARGE_GROUP - 1) // LARGE_GROUP
    count = 24 + LARGE_REPAIR
    ys = [((np.arange(135) + v) * h / 135).astype(int) for v in (0.35, 0.65)]
    xs = [((np.arange(240) + v) * w / 240).astype(int) for v in (0.35, 0.65)]
    args = transport.FF + [
        "-i",
        str(dest),
        "-an",
        "-vf",
        f"scale={w}:{h},format=yuv420p,extractplanes=y",
        "-fps_mode",
        "passthrough",
        "-frames:v",
        "408",
        "-f",
        "rawvideo",
        "-",
    ]
    groups = [{} for _ in range(blocks)]
    intact = 0
    complete = None
    first = None
    frames = 0
    early = set()
    with subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=transport.CLEAN_ENV
    ) as proc:
        while True:
            frame = proc.stdout.read(w * h)
            if not frame:
                break
            assert len(frame) == w * h
            fine, base = transport.demodulate(frame, w, h, xs, ys)
            frames += 1
            packet = transport.parse(base, LARGE_WIDTH, 1, blocks, count)
            if packet is None:
                continue
            intact += 1
            index, shard, data = packet
            if first is None and index == 0:
                first = frames
            groups[index][shard] = data
            if (
                index == 0
                and h >= 700
                and transport.parse(fine, WIDTH, 0, blocks, count)
            ):
                early.add(shard)
            if complete is None and all(len(g) >= 24 for g in groups):
                complete = frames
        assert proc.wait(timeout=30) == 0
    assert frames == 408
    exact = False
    if complete:
        decoded = []
        gen = transport.fec.generator(LARGE_REPAIR)
        for g in groups:
            ids = sorted(g)[:24]
            table = np.array([g[i] for i in ids], dtype=np.uint8)
            decoded.append(
                transport.fec.product(transport.fec.invert(gen[ids]), table).tobytes()
            )
        body = b"".join(decoded)
        exact = body[: len(raw)] == raw and not any(body[len(raw) :])
    return {
        "frames": frames,
        "baseIntact": intact,
        "baseUnique": [len(g) for g in groups],
        "firstValidBaseFrame": first,
        "baseCompletionFrame": complete,
        "exactBase": exact,
        "fineIntactFirstGroup": len(early),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_fixture", type=Path)
    parser.add_argument("private_output", type=Path)
    args = parser.parse_args()
    root = args.private_fixture.resolve()
    out = args.private_output.resolve()
    out.mkdir(mode=0o700)
    evidence = json.loads((root / "proof.json").read_text())
    assert (
        evidence.get("fixture") == "local-grid-v1"
        and evidence["requests"].get("objects", 0) == 0
    )
    ident = evidence["asset"]
    assert len(ident) == 32 and len(bytes.fromhex(ident)) == 16
    carrier = root / f"VEIL-{ident}.mp4"
    encrypted = root / "objects" / (ident + ".odrb")
    assert (
        digest(carrier) == evidence["carrierSha256"]
        and digest(encrypted) == evidence["odrbSha256"]
    )
    raw = ENVELOPE.pack(MAGIC, encrypted.stat().st_size) + encrypted.read_bytes()
    assert (
        LARGE_GROUP < len(raw) <= 2 * LARGE_GROUP
        and abs(float(evidence["carrier"]["format"]["duration"]) - 13.6) < 0.02
    )
    result = {
        "carrierSha256": digest(carrier),
        "ffmpeg": subprocess.check_output(["ffmpeg", "-version"])
        .decode()
        .splitlines()[0],
        "method": "Local transcode. Exact CRC rows, repeated passes and existing Grid erasures. Offline fixture only.",
        "variants": {},
    }
    for codec, h, k in CASES:
        dest, w = make(carrier, out, codec, h, k)
        item = inspect(dest, w, h, raw)
        item.update(
            targetKbps=k,
            actualKbps=round(dest.stat().st_size * 8 / 13600),
            sha256=digest(dest),
        )
        result["variants"][dest.name] = item
        print(
            dest.name,
            "target",
            k,
            "actual",
            item["actualKbps"],
            "rows",
            item["baseUnique"],
            "exact",
            item["exactBase"],
            "frame",
            item["baseCompletionFrame"],
            flush=True,
        )
    save_private(out / "result.json", (json.dumps(result, indent=2) + "\n").encode())


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    main()
