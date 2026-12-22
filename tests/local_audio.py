"""Verify playback at the disposable Linux runner's virtual output only."""

import json
import os
import subprocess
import tempfile
from contextlib import contextmanager

import numpy as np


def check_notes(raw):
    # 100 ms intervals of decoded mono PCM. Ignore silence as the browser
    # starts up, require at least a second of each distinct note in order.
    samples = np.frombuffer(raw, dtype="<i2").astype(float) / 32768
    bins = samples[:len(samples) // 4800 * 4800].reshape(-1, 4800)
    loud = bins[np.mean(bins ** 2, axis=1) > .01 ** 2]
    peaks = np.abs(np.fft.rfft(loud * np.hanning(4800))).argmax(axis=1) * 10
    for hz in (440, 880, 660):
        matches = np.flatnonzero(abs(peaks - hz) <= 10)
        assert len(matches) >= 10, f"Missing {hz} Hz in the browser output"
        peaks = peaks[matches[9] + 1:]
    print("PASS unmuted browser output, 440 → 880 → 660 Hz", flush=True)


@contextmanager
def monitor_tones():
    # Fail closed before starting the unmuted browser. Never open a
    # microphone, the system monitor or a physical playback device.
    if os.environ.get("PULSE_SINK") != "veil_test":
        raise RuntimeError("Select the disposable veil_test sink to check audio.")
    sinks = json.loads(subprocess.check_output(["pactl", "--format=json", "list", "sinks"]))
    if not any(s["name"] == "veil_test" and s["driver"] == "module-null-sink.c"
               and s["monitor_source"] == "veil_test.monitor" for s in sinks):
        raise RuntimeError("The isolated test sink is unavailable.")
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen([
            "parec", "--device=veil_test.monitor", "--raw", "--format=s16le",
            "--rate=48000", "--channels=1", "--latency-msec=50",
        ], stdout=output) as recorder:
            try:
                yield
                assert recorder.poll() is None, "Test output monitor stopped early"
            finally:
                recorder.terminate()
        output.seek(0)
        check_notes(output.read())
