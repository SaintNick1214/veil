"""Pack a local VEIL ODRB v2 export as a silent 1080p Panel Grid MP4.

Input is already encrypted. No keys, passwords, URLs or plaintext movie
are needed. All record bytes and the encrypted manifest stay unchanged.
"""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import tempfile
import zlib

import numpy as np
import fec

FPS = 60
PERIOD = 360
SLOTS = 12
WIDTH = 4038
STRIDE = fec.K * WIDTH
REPAIR = 2
MARK = 0x560C0000
# Gray-coded symbol pairs at video-range luma levels.
LEVELS = np.array([32, 96, 224, 160], dtype=np.uint8)
SYMBOLS = LEVELS[(np.arange(256)[:, None] >> np.array([6, 4, 2, 0])) & 3]


def position(index):
    """Leave about 24 frames before each six-second reset."""
    if index == 0:
        return 0
    if index < 169:
        return 14 + 25 * index // 13
    cycle, slot = divmod(index - 169, 176)
    return (cycle + 1) * PERIOD + 25 * slot // 13


def layout(size, duration_ms):
    if not 552 < size <= 2 * 1024**3 + 1024**2:
        raise ValueError("Choose an encrypted VEIL object from a nonempty video up to 2 GiB.")
    if type(duration_ms) is not int or not 1 <= duration_ms <= 36_000_000:
        raise ValueError("Use the original video duration in milliseconds, up to ten hours.")
    groups = (size + 16 + STRIDE - 1) // STRIDE
    updates = (groups + 3) // 4 * 13
    frames = (duration_ms * FPS + 999) // 1000
    if updates > 65536 or position(updates - 1) + 25 > frames:
        raise ValueError("Too much data for this duration. Use standard Grid or a lower bitrate source.")
    return groups, updates, frames


def stamp(index):
    head = struct.pack(">4sBBBBI", b"VLS2", 8, 1, 0, 1, index)
    head += struct.pack(">I", zlib.crc32(head))
    return np.repeat(32 + 192 * np.unpackbits(np.frombuffer(head, np.uint8)), 4)


def rows(data, group):
    parts = np.frombuffer(data, dtype=np.uint8).reshape(fec.K, WIDTH)
    parity = fec.product(fec.generator(REPAIR)[fec.K:], parts)
    result = np.empty((fec.K + REPAIR, WIDTH + 12), np.uint8)
    for shard, part in enumerate(np.vstack((parts, parity))):
        packet = fec.HEADER.pack(b"OD", 8, group, shard) + part.tobytes()
        result[shard] = np.frombuffer(packet + fec.CRC.pack(zlib.crc32(packet)), np.uint8)
    return result


def panels(src, size, groups):
    prefix = struct.pack(">8sQ", b"VEILGB01", size)
    remaining = size
    for first in range(0, groups, 4):
        bundle = []
        for group in range(first, min(first + 4, groups)):
            count = min(remaining, STRIDE - len(prefix))
            part = src.read(count)
            if len(part) != count:
                raise ValueError("The encrypted file changed during packaging.")
            bundle.append(rows((prefix + part).ljust(STRIDE, b"\x00"), group))
            remaining -= count
            prefix = b""
        for pair in range(13):
            # Leave any unused lanes in the last panel neutral gray.
            panel = np.full((256, 512), 128, np.uint8)
            panel[:2] = stamp(first // 4 * 13 + pair)
            for lane, group in enumerate(bundle):
                values = SYMBOLS[group[2 * pair:2 * pair + 2]].reshape(-1)
                start = 1024 + lane * values.size
                panel.flat[start:start + values.size] = values
            yield panel
    if remaining or src.read(1):
        raise ValueError("The encrypted file changed during packaging.")


def frames(src, size, groups, updates, count):
    # Each panel contains two rows from each of four groups. A missed
    # panel loses at most the two repairable rows in any affected group.
    picture = np.full((1080 * 3 // 2, 1920), 128, dtype=np.uint8)
    # A constant format signpost survives a resize. It contains no locator,
    # identity or access information and is never accepted as an address.
    bits = np.unpackbits(np.frombuffer(b"VEIL PANEL 1080!", np.uint8)).reshape(8, 16)
    picture[64:192, 1600:1856] = (32 + 192 * bits).repeat(16, 0).repeat(16, 1)
    parts = panels(src, size, groups)
    index = 0
    for tick in range(count):
        if index < updates and tick == position(index):
            if tick % PERIOD == 0:
                picture[:1024, :1536] = 128
            y, x = divmod(index % SLOTS, 3)
            picture[256*y:256*(y+1), 512*x:512*(x+1)] = next(parts)
            picture[1024:1026, :512] = stamp(MARK | index)
            index += 1
        yield picture
    if index != updates or next(parts, None) is not None:
        raise ValueError("Incomplete panel sequence.")


def programs():
    tools = []
    for name in ("aomenc", "ffmpeg"):
        binary = shutil.which(name)
        if not binary:
            raise ValueError(f"Install {name} and make it available on PATH.")
        tools.append(str(Path(binary).resolve(strict=True)))
    return tools


@contextmanager
def local_file(path):
    if path.suffix.lower() != ".odrb" or path.is_symlink() or not path.is_file():
        raise ValueError("Choose a regular .odrb file saved by VEIL.")
    with path.open("rb") as src:
        info = os.fstat(src.fileno())
        if not stat.S_ISREG(info.st_mode) or src.read(8) != b"ODRB\x02\x00\x00\x00":
            raise ValueError("Expected a VEIL ODRB v2 object. Do not supply the original movie.")
        src.seek(0)
        yield src, info.st_size
        final = os.fstat(src.fileno())
        if (info.st_size, info.st_mtime_ns) != (final.st_size, final.st_mtime_ns):
            raise ValueError("The encrypted file changed during packaging.")


def pack(source, output, duration_ms, *, progress=None):
    if output.suffix.lower() != ".mp4" or output.exists() or output.is_symlink():
        raise ValueError("Choose a new .mp4 destination. Existing files are never replaced.")
    # The codecs receive only generated pixels or our own intermediate MP4.
    env = {k: os.environ[k] for k in ("PATH", "LANG", "SYSTEMROOT", "WINDIR", "TEMP", "TMP")
           if k in os.environ}
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        work = Path(folder)
        with local_file(source) as (src, size):
            groups, updates, count = layout(size, duration_ms)
            aom, ffmpeg = programs()
            cmd = [aom, "--quiet", "--ivf", "--i420", "--width=1920", "--height=1080",
                   "--fps=60/1", "--timebase=1/60", "--passes=1", "--usage=1",
                   "--threads=2", "--cpu-used=8", "--lag-in-frames=0", "--kf-max-dist=360",
                   "--end-usage=q", "--cq-level=0", "--row-mt=1", "--enable-palette=1",
                   "--tune-content=screen", "--lossless=1", "-o", "video.ivf", "-"]
            with subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.PIPE) as proc:
                try:
                    for tick, frame in enumerate(frames(src, size, groups, updates, count)):
                        proc.stdin.write(frame)
                        if progress and tick % FPS == 0:
                            progress(tick, count)
                    proc.stdin.close()
                    if proc.wait(timeout=90):
                        raise ValueError("The AV1 encoder failed. Check aomenc and free disk space.")
                except BaseException:
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait()
                    raise
        base = [ffmpeg, "-v", "error", "-nostdin", "-n", "-protocol_whitelist", "file"]
        copy = ["-map", "0:v:0", "-map_metadata", "-1", "-an", "-c:v", "copy",
                "-video_track_timescale", "90000"]
        subprocess.run(base + ["-f", "ivf", "-r", "60", "-i", "video.ivf", *copy,
                               "timed.mp4"], check=True, timeout=180, cwd=work, env=env)
        last = duration_ms * 90 - (count - 1) * 1500
        clock = f"setts=duration='if(eq(N,{count - 1}),{last},1500)'"
        subprocess.run(base + ["-f", "mov", "-i", "timed.mp4", *copy, "-bsf:v", clock,
                               "-movflags", "+empty_moov+frag_keyframe+default_base_moof",
                               "-frag_duration", "500000", "result.mp4"],
                       check=True, timeout=180, cwd=work, env=env)
        staged = work / "result.mp4"
        if not staged.is_file() or staged.stat().st_size == 0:
            raise ValueError("The video container is empty.")
        # Link only a complete result. A concurrent writer keeps its file.
        os.link(staged, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("source", type=Path, help="Encrypted .odrb file, never the original movie")
    parser.add_argument("output", type=Path, help="New silent 1920x1080 AV1 .mp4 file")
    parser.add_argument("--duration-ms", type=int, required=True, help="Original movie length in milliseconds")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        pack(args.source, args.output, args.duration_ms,
             progress=lambda at, total: print(f"\rCreating Panel Grid {at * 100 // total}%", end="", flush=True))
    except KeyboardInterrupt:
        parser.exit(130, "\nCancelled. Check the destination before retrying.\n")
    except ValueError as error:
        parser.exit(1, f"\n{error}\n")
    except (OSError, subprocess.SubprocessError):
        parser.exit(1, "\nCould not write the file. Check storage, aomenc and FFmpeg with setts support.\n")
    print(f"\rCreated silent Panel Grid MP4, {args.output.stat().st_size:,} bytes. Keep the access file private.")


if __name__ == "__main__":
    main()
