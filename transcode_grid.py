"""Pack an encrypted VEIL ODRB v2 file into a silent AV1 Transcode Grid MP4.

This is an offline, local transport writer. No key, passphrase, entitlement,
plaintext, video service or account information is needed.
"""
import argparse
from functools import lru_cache
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile
import zlib

import numpy as np

from panel_grid import LEVELS, STRIDE, local_file, programs, rows

# Public transport profiles. Frame rate, pixel pitch, version, tail in seconds.
PROFILES = {"hd": (30, 1, 1, 3), "hd60": (60, 1, 1, 3),
            "wide": (30, 2, 1, 5), "uhd": (30, 2, 209, 3)}


def graph():
    """Fixed shifts of the public 5:4 optical parity code, in 900-bit columns."""
    # This fixed permutation describes how to place error-correction symbols.
    # Only the caller's *already encrypted* bytes are read. No key uses this PRNG.
    rnd = random.Random(139135)
    layers = [[] for _ in range(36)]
    for _ in range(3):
        order = list(range(144))
        rnd.shuffle(order)
        for column in order:
            eligible = [r for r in layers if all(c != column for c, _ in r)]
            smallest = min(map(len, eligible))
            layer = rnd.choice([r for r in eligible if len(r) == smallest])
            layer.append((column, rnd.randrange(900)))
    return layers


@lru_cache(maxsize=1)
def indices():
    result = np.zeros((12, 36, 900), dtype=np.int32)
    for i, layer in enumerate(graph()):
        if len(layer) != 12:
            raise ValueError("Unsupported optical parity table.")
        for j, (column, rotation) in enumerate(layer):
            result[j, i] = column * 900 + (np.arange(900) + rotation) % 900
    return result


def encode(lanes):
    """Map four intact 4,050-byte Grid packets to 81,000 Gray-coded cells."""
    bits = np.unpackbits(np.asarray(lanes, dtype=np.uint8))
    if bits.size != 129600:
        raise ValueError("Expected four full Grid rows.")
    parity = np.bitwise_xor.reduce(bits[indices()], axis=0)
    parity = np.bitwise_xor.accumulate(parity, axis=0)
    word = np.concatenate((bits, parity.ravel()))
    return LEVELS[2 * word[::2] + word[1::2]]


@lru_cache(maxsize=1)
def phases():
    # Fixed public interleaver. A missing picture becomes soft erasures in
    # many codewords, instead of erasing one entire four-row codeword.
    seed = 0x52BD1199
    phase = np.empty(81000, dtype=np.int32)
    for i in range(len(phase)):
        seed = (1664525 * seed + 1013904223) & 0xffffffff
        phase[i] = (seed >> 16) % 26
    return phase


def compact_pairs(groups):
    # Two rows per group per exposure. Stagger completions so the next
    # authenticated prefix need not wait for two whole groups each time.
    for _ in range(9):
        yield 0, 1
    for _ in range(4):
        yield 2, 0
        yield 2, 1
    lanes, lengths, following = [2, 3], [8, 0], 4
    while min(lanes) < groups:
        yield tuple(lanes)
        for i in range(2):
            lengths[i] += 1
            if lengths[i] == 13:
                lanes[i], lengths[i] = following, 0
                following += 1


def spaced_groups(groups):
    """Stagger four groups to survive the loss of two consecutive updates."""
    # Keep a short opening so a receiver can identify the first movie and
    # begin authentication quickly. Then each exposure contributes at most
    # one row to a group. Two lost exposures still fit its two repair rows.
    for _ in range(6):
        yield 0, 0, 1, 1
    for _ in range(3):
        yield 0, 0, 2, 2
    lanes, sent, following = [0, 1, 2, 3], [18, 12, 6, 0], 4
    while min(lanes) < groups:
        yield tuple(lanes)
        for j in range(4):
            sent[j] += 1
            if sent[j] == 26:
                lanes[j], sent[j] = following, 0
                following += 1


def spaced_count(groups, frames, profile):
    if profile != "hd60" or groups < 4:
        return 0
    count = sum(1 for _ in spaced_groups(groups))
    return count if 3 * count + 6 <= frames else 0


def hold(profile, index):
    if profile == "uhd":
        if index < 52:
            return 2
        if index < 78:
            j = index - 52
            return (j + 1) * 61 // 26 - j * 61 // 26
    if profile == "hd60":
        return 10 if index == 0 else 2
    return 3


def layout(size, duration_ms, profile):
    if profile not in PROFILES:
        raise ValueError("Choose a supported Transcode Grid profile.")
    if type(size) is not int or not 2 * STRIDE < size <= 2 * 1024**3 + 1024**2:
        raise ValueError("Choose a progressive VEIL object larger than two Grid groups, from a movie up to 2 GiB.")
    if type(duration_ms) is not int or not 1 <= duration_ms <= 36_000_000:
        raise ValueError("Use the source movie duration in milliseconds, up to ten hours.")
    fps, _, _, tail = PROFILES[profile]
    groups = (size + 16 + STRIDE - 1) // STRIDE
    frames = (duration_ms * fps + 999) // 1000
    if profile == "uhd":
        updates = 13 * ((groups + 1) // 2) if groups <= 8 else 52 + 26 * ((groups - 5) // 4)
    else:
        updates = spaced_count(groups, frames, profile) or sum(1 for _ in compact_pairs(groups))
    if sum(hold(profile, i) for i in range(updates)) > frames:
        raise ValueError("Too much data for this profile and duration. Use a lower bitrate movie or direct Panel Grid.")
    return groups, updates, frames + tail * fps


def packets(src, size, groups):
    prefix = struct.pack(">8sQ", b"VEILGB01", size)
    remaining = size
    for group in range(groups):
        count = min(remaining, STRIDE - len(prefix))
        data = src.read(count)
        if len(data) != count:
            raise ValueError("The encrypted file changed during packaging.")
        yield rows((prefix + data).ljust(STRIDE, b"\x00"), group)
        remaining -= count
        prefix = b""
    if remaining or src.read(1):
        raise ValueError("The encrypted file changed during packaging.")


def compact(source, groups, *, spaced=False):
    active = {}
    blank = np.zeros(4050, dtype=np.uint8)
    order = spaced_groups(groups) if spaced else (
        (a, a, b, b) for a, b in compact_pairs(groups))
    for slot in order:
        lanes = []
        for group in slot:
            if group >= groups:
                lanes.append(blank)
                continue
            if group not in active:
                active[group] = next(source), 0
            data, first = active[group]
            lanes.append(data[first])
            if first == 25:
                del active[group]
            else:
                active[group] = data, first + 1
        yield encode(lanes)


def stripes(source, groups):
    # First four stripes are shorter, to reduce startup latency. The
    # remaining stripes occupy four consecutive groups. Zero unused lanes
    # have neither a row header nor a CRC and cannot enter the Grid reader.
    zero = np.zeros((26, 4050), dtype=np.uint8)
    start = 0
    while start < groups:
        count, length = (2, 13) if start < 8 else (4, 26)
        group = [next(source) if start + j < groups else zero for j in range(count)]
        codewords = np.stack([encode([group[j % count][r + 13 * (j // count)]
                                      for j in range(4)]) for r in range(length)])
        columns = np.arange(81000)
        for row in range(length):
            yield codewords[(row + phases()) % length, columns]
        start += count


def patch(cells, pitch, version, index):
    head = struct.pack(">4sBBBBI", b"VLS2", 5, pitch, 4, version, index)
    head += struct.pack(">I", zlib.crc32(head))
    area = np.full((162, 512), 128, dtype=np.uint8)
    area[:2] = np.repeat(32 + 192 * np.unpackbits(np.frombuffer(head, np.uint8)), 4)
    area[2:].flat[:81000] = cells
    return area if pitch == 1 else area.repeat(2, 0).repeat(2, 1)


def frames(src, size, groups, updates, total, profile):
    fps, pitch, version, tail = PROFILES[profile]
    width, height = (3840, 2160) if version == 209 else (1920, 1080)
    frame = np.full((height * 3 // 2, width), 128, dtype=np.uint8)
    source = packets(src, size, groups)
    available = total - tail * fps
    spaced = bool(spaced_count(groups, available, profile))
    stream = stripes(source, groups) if version == 209 else compact(source, groups, spaced=spaced)
    # Favor an extra display opportunity whenever the same protected
    # bytes fit at twenty updates per second instead of thirty.
    triple = profile == "hd60" and 3 * updates + 6 <= available
    tick = 0
    for i, cells in enumerate(stream):
        index = tick if profile in ("hd", "hd60") else i
        frame[:162 * pitch, :512 * pitch] = patch(cells, pitch, version, index)
        dwell = (9 if i == 0 else 3) if triple else hold(profile, i)
        for _ in range(dwell):
            yield frame
            tick += 1
    if next(source, None) is not None or i + 1 != updates or tick > total:
        raise ValueError("Incomplete public transmission schedule.")
    for _ in range(total - tick):
        yield frame


def pack(source, output, duration_ms, profile, *, progress=None):
    if output.suffix.lower() != ".mp4" or output.exists() or output.is_symlink():
        raise ValueError("Choose a new .mp4 destination. Existing files are never replaced.")
    # The codecs receive only generated pixels or our own intermediate IVF.
    env = {k: os.environ[k] for k in ("PATH", "LANG", "SYSTEMROOT", "WINDIR", "TEMP", "TMP")
           if k in os.environ}
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        work = Path(folder)
        with local_file(source) as (src, size):
            groups, updates, count = layout(size, duration_ms, profile)
            fps, _, version, _ = PROFILES[profile]
            width, height = (3840, 2160) if version == 209 else (1920, 1080)
            aom, ffmpeg = programs()
            cmd = [aom, "--quiet", "--ivf", "--i420", f"--width={width}", f"--height={height}",
                   f"--fps={fps}/1", f"--timebase=1/{fps}", "--passes=1", "--usage=1",
                   "--threads=2", "--cpu-used=8", "--lag-in-frames=0", f"--kf-max-dist={2 * fps}",
                   "--end-usage=q", "--cq-level=0", "--row-mt=1", "--enable-palette=1",
                   "--tune-content=screen", "--lossless=1", "-o", "video.ivf", "-"]
            with subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.PIPE) as proc:
                try:
                    for tick, frame in enumerate(frames(src, size, groups, updates, count, profile)):
                        proc.stdin.write(frame)
                        if progress and tick % fps == 0:
                            progress(tick, count)
                    proc.stdin.close()
                    if proc.wait(timeout=90):
                        raise ValueError("The AV1 encoder failed. Check aomenc and free disk space.")
                except BaseException:
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait()
                    raise
        subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-n", "-protocol_whitelist", "file",
                        "-f", "ivf", "-r", str(fps), "-i", "video.ivf", "-map", "0:v:0",
                        "-map_metadata", "-1", "-an", "-c:v", "copy", "-movflags", "+faststart",
                        "result.mp4"], check=True, timeout=180, cwd=work, env=env)
        staged = work / "result.mp4"
        if not staged.is_file() or staged.stat().st_size == 0:
            raise ValueError("The video container is empty.")
        # Link only a complete result. A concurrent writer keeps its file.
        os.link(staged, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("source", type=Path, help="Encrypted .odrb file, never the original movie")
    parser.add_argument("output", type=Path, help="New silent AV1 .mp4 file")
    parser.add_argument("--duration-ms", type=int, required=True, help="Original movie length in milliseconds")
    parser.add_argument("--profile", choices=sorted(PROFILES), required=True,
                        help="hd or hd60 for 1080p, wide for larger HD symbols, uhd for striped 2160p")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        pack(args.source, args.output, args.duration_ms, args.profile,
             progress=lambda at, total: print(f"\rCreating Transcode Grid {at * 100 // total}%", end="", flush=True))
    except KeyboardInterrupt:
        parser.exit(130, "\nCancelled. Check the destination before retrying.\n")
    except ValueError as error:
        parser.exit(1, f"\n{error}\n")
    except (OSError, subprocess.SubprocessError):
        parser.exit(1, "\nCould not write the file. Check storage, aomenc and FFmpeg.\n")
    print(f"\rCreated silent Transcode Grid MP4, {args.output.stat().st_size:,} bytes. Keep the access file private.")


if __name__ == "__main__":
    main()
