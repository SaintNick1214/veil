"""Check synthetic tones in the private player or a disposable Linux sink."""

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
    check_sequence(peaks)
    print("PASS unmuted browser output, 440 → 880 → 660 Hz", flush=True)


def check_sequence(peaks):
    for hz in (440, 880, 660):
        matches = np.flatnonzero(abs(peaks - hz) <= 10)
        assert len(matches) >= 10, f"Missing {hz} Hz in the browser output"
        peaks = peaks[matches[9] + 1:]


def decoded_notes(driver):
    """Measure the synthetic clip inside the private player, before silent output."""
    result = driver.execute_async_script("""
      const done=arguments[arguments.length-1], v=document.querySelector('video');
      if (!location.protocol.endsWith('-extension:') || !v || v.paused || v.muted || v.volume<=0)
        return done(null);
      const ctx=new AudioContext(), probe=ctx.createAnalyser(), silent=ctx.createGain();
      silent.gain.value=0;
      probe.fftSize=8192;
      probe.smoothingTimeConstant=0;
      ctx.createMediaElementSource(v).connect(probe).connect(silent).connect(ctx.destination);
      const levels=new Float32Array(probe.frequencyBinCount), peaks=[];
      const deadline=performance.now()+15000;
      let last=-1;
      ctx.resume();
      const tick=setInterval(()=>{
        if (v.ended || v.error || performance.now()>=deadline) {
          clearInterval(tick);
          ctx.close();
          done(v.ended && !v.error ? peaks : null);
          return;
        }
        const slot=Math.floor(v.currentTime*10);
        if (slot<=last || v.muted || v.volume<=0 || v.paused || ctx.state!=='running') return;
        last=slot;
        probe.getFloatFrequencyData(levels);
        let bin=0;
        for (let i=1;i<levels.length;i++) if (levels[i]>levels[bin]) bin=i;
        if (levels[bin]>-45) peaks.push(Math.round(bin*ctx.sampleRate/probe.fftSize));
      },30);
    """)
    assert result is not None, "The unmuted private player did not reach the end"
    check_sequence(np.asarray(result))
    print("PASS decoded player PCM before silent output, 440 → 880 → 660 Hz", flush=True)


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
