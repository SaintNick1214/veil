"""Verify the writer against the packaged decoder with non-secret dummy bytes."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "integrations/browser-extension"), str(ROOT)]
import build
from panel_checks import expect_rejection
import transcode_grid as grid


def boundaries(root):
    tests = []
    for groups in (3, 4, 5, 8, 9, 16, 79, 80, 141, 213, 467, 695):
        size = groups * grid.STRIDE - 16
        count = sum(1 for _ in grid.compact_pairs(groups))
        for budget, fps in ((3 * count, 30), (2 * count + 8, 60)):
            for ms in (1000 * (budget - 1) // fps, 1000 * (budget - 1) // fps + 1):
                fits = None
                for profile in ("hd", "hd60"):
                    try:
                        info = grid.layout(size, ms, profile)
                    except ValueError:
                        continue
                    slots = len(list(grid.spaced_groups(groups)))
                    available = (ms * 60 + 999) // 1000
                    spaced = profile == "hd60" and groups >= 4 and 3 * slots + 6 <= available
                    assert info[0] == groups and info[1] == (slots if spaced else count)
                    fits = profile
                    break
                tests.append([size, ms, fits])
    for size, ms in ((2 * grid.STRIDE, 6000), (400000, 0), (400000, 36000001),
                     (2**31 + 2**20 + 1, 36000000), (45000000, 54059)):
        tests.append([size, ms, None])
        for profile in grid.PROFILES:
            expect_rejection(lambda: grid.layout(size, ms, profile))
    assert grid.layout(20551486, 54000, "hd60") == (213, 1387, 3420)
    assert grid.layout(7690025, 54000, "uhd") == (80, 520, 1710)
    assert grid.layout(67311979, 1860000, "wide")[2] == 55950
    (root / "limits.json").write_text(json.dumps(tests))
    src, out = root / "bad.odrb", root / "output.mp4"
    src.write_bytes(bytes(260000))
    expect_rejection(lambda: grid.pack(src, out, 8000, "hd"))
    assert not out.exists()
    out.write_bytes(b"never replace")
    expect_rejection(lambda: grid.pack(src, out, 8000, "hd"))
    assert out.read_bytes() == b"never replace"


def staggered():
    for groups in (4, 5, 6, 7, 11, 32, 136, 213):
        schedule = list(grid.spaced_groups(groups))
        n = len(schedule)
        total = 3 * n + 6
        assert grid.spaced_count(groups, total - 1, "hd60") == 0
        assert grid.spaced_count(groups, total, "hd60") == n
        assert all(grid.spaced_count(groups, total, p) == 0 for p in ("hd", "wide", "uhd"))
        # Each lane must appear in public group order and close exactly
        # once. A two-update outage after the preamble costs two rows at most.
        order = [g for slot in schedule for g in slot if g < groups]
        assert list(dict.fromkeys(order)) == list(range(groups))
        assert all(order.count(g) == 26 for g in range(groups))
        assert all(len(set(slot)) == 4 for slot in schedule[9:])
        for i in range(9, n - 1):
            pair = schedule[i] + schedule[i + 1]
            assert all(pair.count(g) <= 2 for g in pair)
        size = groups * grid.STRIDE - 16
        assert grid.layout(size, total * 1000 // 60, "hd60")[1] == n
    assert grid.spaced_count(3, 600, "hd60") == 0


def sample(root):
    body = hashlib.shake_256(b"VEIL public transport fixture").digest(11 * grid.STRIDE - 91)
    prefix = b"VEILGB01" + len(body).to_bytes(8, "big")
    (root / "envelope.bin").write_bytes((prefix + body).ljust(11 * grid.STRIDE, b"\0"))
    for profile, (_, pitch, _, _) in grid.PROFILES.items():
        info = grid.layout(len(body), 8300, profile)
        clock = 0
        last = None
        unique = 0
        with (root / (profile + ".bin")).open("wb") as out:
            for frame in grid.frames(io.BytesIO(body), len(body), *info, profile):
                clock += 1
                crop = frame[:162 * pitch:pitch, :512 * pitch:pitch].tobytes()
                if crop != last:
                    out.write(crop)
                    last = crop
                    unique += 1
        assert unique == info[1] and clock == info[2]
    expect_rejection(lambda: list(grid.packets(io.BytesIO(body[:-1]), len(body), 11)))
    expect_rejection(lambda: list(grid.packets(io.BytesIO(body + b"0"), len(body), 11)))
    packages = root / "standard"
    build.build(packages)
    subprocess.run(["node", ROOT / "tests/transcode_rows.mjs", packages / "chrome", root], check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        boundaries(folder)
        staggered()
        sample(folder)
    print("PASS Transcode Grid schedules, exact rows, loss, corruption and profile rejection")
