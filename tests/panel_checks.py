"""Panel Grid source package, sizing, transport and error-path regression tests."""
import hashlib
import io
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "integrations/browser-extension"), str(ROOT)]
import build
import panel_grid as panel
import panel_source
import transport


def expect_rejection(callback):
    try:
        callback()
    except ValueError:
        return
    raise AssertionError("Invalid input accepted")


def package(root):
    first = panel_source.package(root / "first")
    second = panel_source.package(root / "second")
    assert first.read_bytes() == second.read_bytes()
    license_template = (ROOT / "LICENSE").read_bytes()
    with zipfile.ZipFile(first) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == {
            "panel_grid.py", "transcode_grid.py", "fec.py", "docs/Panel-Grid.md", "docs/Transcode-Grid.md", "THIRD_PARTY.md",
            "VEIL-license.txt", "VEIL-scope.txt", "INPUTS-SHA256SUMS.txt",
        }
        for line in z.read("INPUTS-SHA256SUMS.txt").decode().splitlines():
            digest, name = line.split("  ")
            assert hashlib.sha256(z.read(name)).hexdigest() == digest
        body, _, scope = z.read("VEIL-license.txt").partition(b"\n## Release schedule\n\n")
        assert scope == z.read("VEIL-scope.txt") and hashlib.sha256(scope).hexdigest().encode() in body
        assert b"browser-extension-v" + build.VERSION.encode() in body
        assert body.endswith(license_template[license_template.index(b"Only the designated original portions"):])
        names = set()
        for row in scope.split(b"Original sources (SHA-256 and repository path)\n\n")[1].decode().splitlines():
            expected, name = row.split("  ")
            names.add(name)
            assert (ROOT / name).read_bytes() == z.read(name)
            assert hashlib.sha256(z.read(name)).hexdigest() == expected
        assert names == {"panel_grid.py", "transcode_grid.py", "fec.py", "docs/Panel-Grid.md", "docs/Transcode-Grid.md"}


def boundaries(root):
    assert panel.REPAIR == transport.DEFAULT_REPAIR == 2
    assert panel.layout(45243164, 54059) == (467, 1521, 3244)
    cases = []
    for groups in (1, 4, 5, 51, 52, 53, 104, 107, 467, 20164, 20165):
        size = groups * panel.STRIDE - 16
        last = ((groups + 3) // 4) * 13 - 1
        ticks = 25 + panel.position(last)
        for ms in ((ticks - 1) * 1000 // 60, (ticks - 1) * 1000 // 60 + 1):
            try:
                info = panel.layout(size, ms)
            except ValueError:
                fits = False
            else:
                assert info[0] == groups and info[2] >= ticks
                fits = True
            assert fits == (last < 65536 and (ms * 60 + 999) // 1000 >= ticks)
            cases.append((size, ms, fits))
    for size, duration in [(552, 8000), (1234, 0), (1245, 36000001), (2**32, 36000000), (8888, 1)]:
        expect_rejection(lambda: panel.layout(size, duration))
        cases.append((size, duration, False))
    (root / "limits.json").write_text(json.dumps(cases))
    # Reject plaintext and malformed headers before launching either tool.
    src = root / "bad.odrb"
    out = root / "movie.mp4"
    for header in (b"\0\0\0 ftyp", b"ODRB\x03\0\0\0"):
        src.write_bytes(header + bytes(800))
        expect_rejection(lambda: panel.pack(src, out, 8000))
        assert not out.exists()
    src.write_bytes(b"ODRB\x02\0\0\0" + bytes(800))
    out.write_bytes(b"keep this file")
    expect_rejection(lambda: panel.pack(src, out, 8000))
    assert out.read_bytes() == b"keep this file"


def optical(root):
    # Test only the public transport with dummy bytes. No key, grant or
    # decrypt operation is involved in this unit test.
    body = secrets.token_bytes(panel.STRIDE*4-16)
    envelope = b"VEILGB01" + len(body).to_bytes(8, "big") + body
    (root / "envelope.bin").write_bytes(envelope)
    with (root / "panels.bin").open("wb") as out:
        for index, data in enumerate(panel.panels(io.BytesIO(body), len(body), 4)):
            out.write(panel.stamp(panel.MARK | index).tobytes() * 2)
            out.write(data.tobytes())
        assert index == 12
    packages = root / "standard"
    build.build(packages)
    subprocess.run(["node", ROOT / "tests/panel_rows.mjs", packages / "chrome", root], check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        package(folder)
        boundaries(folder)
        optical(folder)
    print("PASS reproducible companion, scoped terms, capacity limits and no overwrite")
