"""Synthetic Direct Play sources for the standard package's stock-library checks."""

import subprocess

from smoke import cli
from owner_media import carrier
from publish_direct import prepare


def synthetic_source(root, seconds):
    source = root / "original.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=s=640x360:r=24:d={seconds}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate=48000:duration={seconds}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "24",
            "-keyint_min",
            "24",
            "-sc_threshold",
            "0",
            *(
                [
                    "-b:v",
                    "880k",
                    "-maxrate",
                    "880k",
                    "-minrate",
                    "880k",
                    "-bufsize",
                    "1760k",
                    "-x264-params",
                    "nal-hrd=cbr:force-cfr=1",
                ]
                if seconds > 100
                else ["-crf", "21"]
            ),
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            "-shortest",
            str(source),
        ],
        check=True,
    )
    return source


def publish(root, seconds):
    source = synthetic_source(root, seconds)
    cc = root / "caption.vtt"
    cc.write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:07.500\nFirst cue\n\n00:00:08.000 --> 00:00:17.500\nSecond cue\n\n00:05:00.000 --> 00:05:59.000\nLate cue\n"
    )
    keyfile = root / "private" / "fixture.odrk"
    ident = cli(
        "encode",
        source,
        "--store",
        root / "objects",
        "--key-out",
        keyfile,
        "--captions",
        cc,
    )["id"]
    if seconds > 100:
        assert source.stat().st_size > 40 * 1024 * 1024
    raw = root / "grid.mp4"
    carrier(root / "objects" / (ident + ".odrb"), raw)

    timed = root / "presentation.mp4"
    actual = prepare(source, raw, timed)
    print(
        "Owned movie",
        source.stat().st_size,
        "carrier",
        timed.stat().st_size,
        "duration",
        actual,
        "packet equality verified",
        flush=True,
    )
    return timed, ident, keyfile.read_text().strip()
