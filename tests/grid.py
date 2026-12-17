"""Offline regression vectors, container timing and authenticated transport inputs."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import transport as t

# Digests of the independently exercised lab writer. Picture 121 crosses the
# closed-GOP boundary. The inputs are deterministic patterns, not movie keys.
VECTORS = {
    (4038, 0): '59b99d4c16086ca3c8b58b7fe6f91ccc26f8267b933d1909768363216a410e99',
    (3001, 318): 'd1154aa86eb04f62a357949374650838b61b0c7ee65a0c61dd20cb7dc7a2c5c3',
    (1, 0): '497c686e18c94f2784f33d8dfe7a386be017ee1dc32108ee14379f25b294debe',
    (1, 438): '336189520e26a5352e2a3b402bbaa78e51174a4a051b490038af90cc800a8111',
    (4008, 0): '431ffb68e4c4db7aae402b2fddf06bf51dc17249d70f8db9f30fccf04225d3a7',
    (4009, 0): 'da124866a320df5b9961f58f4b791e0859be5ff54aabbf34fe79227384534d13',
}


def vectors():
    for (a, b), expected in VECTORS.items():
        u, v = a + 12, b + 12 if b else 0
        source = hashlib.shake_256(b'O-DRM Grid v1').digest((u + v) * 121)
        pattern = bytearray()
        for pos in range(0, len(source), u + v):
            pattern += source[pos:pos+u].ljust(4050, b'\0')
            if b:
                pattern += source[pos+u:pos+u+v].ljust(450, b'\0')
        stream = subprocess.check_output([str(t.GRID), str(a), str(b)], env=t.CLEAN_ENV,
                                         input=pattern, timeout=30)
        assert hashlib.sha256(stream).hexdigest() == expected, (a, b)
    cases = [
        (['0', '0'], bytes(4050)), (['4039', '0'], bytes(4050)),
        (['4038', '439'], bytes(4500)), (['-1', '0'], bytes(4050)),
        (['2', '0'], b''), (['2', '1'], bytes(4499)), (['4038', '0'], bytes(4051)),
        (['1', '0'], bytes(4049) + b'\1'), (['1', '1'], bytes(4499) + b'\1')
    ]
    for args, source in cases:
        r = subprocess.run([str(t.GRID), *args], env=t.CLEAN_ENV, input=source, timeout=20,
                           capture_output=True)
        assert r.returncode != 0, args
    print('Matched all six lab streams and rejected malformed or nonempty padding rows.')


def roundtrip(folder, a, b, n):
    cipher = hashlib.shake_256(b'Generated transport test').digest(n * 24 * (a + b))
    path = folder / 'grid.mp4'
    progress = []
    t.make_carrier(path, n, (a, b), cipher, progress.append, encoder='grid', repair=6)
    assert progress == [(s + 1) / n for s in range(n)]
    fields = 'stream=codec_name,width,height,profile,pix_fmt,color_space,color_range,nb_frames,avg_frame_rate,duration'
    info = json.loads(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-show_entries', fields, '-of', 'json', str(path)], env=t.CLEAN_ENV))
    stream, = info['streams']
    assert (stream['codec_name'], stream['profile'], stream['width'], stream['height']) == ('h264', 'High', 1920, 1080)
    assert (stream['pix_fmt'], stream['color_space'], stream['color_range']) == ('yuv420p', 'bt709', 'tv')
    assert stream['avg_frame_rate'] == '30/1' and float(stream['duration']) == n
    assert int(stream['nb_frames']) == n * 30
    frame = subprocess.check_output(t.FF + ['-i', str(path), '-frames:v', '1', '-vf', 'extractplanes=y',
                                     '-f', 'rawvideo', '-'], env=t.CLEAN_ENV)
    main = np.unpackbits(t.packets(cipher, 0, a, 0, 0)[0]).reshape(135, 240)
    if b:
        base = np.unpackbits(t.packets(cipher, 1, b, 24*a*n, 0)[0]).reshape(45, 80)
        grid = 30 + 48 * main + 144 * base.repeat(3, 0).repeat(3, 1)
    else:
        grid = 72 + 108 * main
    assert frame == grid.repeat(8, 0).repeat(8, 1).tobytes()
    for w, h in ([(1920, 1080), (640, 360)] if b else [(1920, 1080)]):
        target = folder / 'returned.mp4'
        t.local_pass(path, target, w, h)
        report, returned = t.extract(target, w, h, n, (a, b), lambda p: None)
        assert report['frames'] == 30 * n
        assert returned == (cipher if h == 1080 else cipher[24*a*n:]), report
    print('Exact carrier and local recovery', (a, b), path.stat().st_size, 'upload bytes', n, 's')


def failures(folder):
    target = folder / 'protected.mp4'
    target.write_bytes(b'unchanged')

    def reject(encoder):
        try:
            t.make_carrier(target, 1, (1, 0), bytes(24), lambda p: None, encoder=encoder)
        except t.Problem:
            assert target.read_bytes() == b'unchanged'
            assert not list(folder.glob('grid-*'))
            return
        raise AssertionError('Failed encodes must not publish an MP4')

    reject('../unknown')
    with patch.object(t, 'GRID', folder / 'missing'):
        assert not t.grid_available()
        reject('grid')
    with patch.object(t, 'FF', [sys.executable, '-c', 'raise SystemExit(1)']):
        reject('grid')
    print('Missing writer and failed mux left no partial output.')


if __name__ == '__main__':
    if not t.grid_available():
        raise SystemExit('Run python3 grid/build.py before this test.')
    vectors()
    with tempfile.TemporaryDirectory() as name:
        directory = Path(name)
        failures(directory)
        for widths in [(4038, 0, 5), (3001, 318, 2), (31, 0, 1)]:
            roundtrip(directory, *widths)
