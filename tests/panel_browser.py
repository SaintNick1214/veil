"""Real, disposable 0.5.7 upgrade and toolbar-to-Panel Grid round trip."""
import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile

from selenium.webdriver.common.by import By

import local_browser as ui
from local_export import synthetic, unwrap


def create(d, name, source, folder, vault_password, video_password, duration_ms=8000, *, profile=None):
    """Exercise the actual object-only path. No key leaves the test process."""
    prior = ui.launch(d, name, "encrypt-video")
    el = lambda field: d.find_element(By.ID, field)
    ui.choose(d, source)
    assert "2 repair frames per 24 data frames" in el("timing").text
    assert not el("object-only").is_selected()
    el("object-only").click()
    assert f"--duration-ms {duration_ms}" in el("timing").text
    if profile:
        assert f"transcode_grid.py --profile {profile} --duration-ms {duration_ms}" in el("timing").text
    ui.submit(d, video_password, video_password)
    assert el("done").text == "Video and audio encrypted"
    assert not el("extra").is_displayed() and not el("low-rate").is_displayed()
    assert f"--duration-ms {duration_ms}" in el("carrier-info").text
    if profile:
        assert f"transcode_grid.py --profile {profile} --duration-ms {duration_ms}" in el("carrier-info").text
    assert not el("download-slow").get_attribute("href")
    assert not list(folder.iterdir())
    ident = el("video-id").text
    files = []
    for field, suffix in [("download-video", ".odrb"), ("download-access", ".veilkey")]:
        item = el(field)
        path = folder / ("VEIL-" + ident + suffix)
        assert item.is_displayed() and item.get_attribute("download") == path.name
        assert item.get_attribute("href").startswith("blob:")
        item.click()
        ui.wait(d, lambda: path.is_file() and path.stat().st_size > 0)
        files.append(path)
    assert set(folder.iterdir()) == set(files)
    expected = unwrap(files[1], video_password)
    assert expected.split(".")[1] == ident
    ui.storage(d, expected, expected.split(".")[2], ident, vault_password, video_password, source.name)
    assert not d.execute_script("return performance.getEntriesByType('resource').some(r=>/^https?:/.test(r.name))")
    el("reset").click()
    assert not el("object-only").is_selected()
    assert not el("download-video").get_attribute("href")
    d.close()
    d.switch_to.window(prior)
    return files[0], files[1], expected


def upgrade(name, binary, previous, packages, root):
    # Preserve Chrome's path-derived ID. For Firefox, reinstall the temporary
    # XPI into the same isolated profile. Never open a real profile.
    profile = root / "upgrade"
    old = root / "installed"
    old.mkdir()
    downloads = root / "previous-downloads"
    downloads.mkdir()
    if name == "chrome":
        shutil.copytree(previous / name, old / name)
    else:
        old = previous
    source = synthetic(root / "seed.mp4", small=True)
    password, separate = secrets.token_urlsafe(20), secrets.token_urlsafe(20)
    with ui.browser(name, binary, old, profile, local_ui=True, downloads=downloads) as (d, base):
        ui.panel(d, name, base)
        assert ui.popup(d, "return api.runtime.getManifest().version==='0.5.7'")
        ui.create_vault(d, password)
        prior = ui.launch(d, name, "encrypt-video")
        ui.choose(d, source)
        ui.submit(d, separate, separate)
        access = d.find_element(By.ID, "download-access")
        path = downloads / access.get_attribute("download")
        access.click()
        ui.wait(d, lambda: path.exists() and path.stat().st_size == 100)
        key = unwrap(path, separate)
        ui.sealed_entry(d, password, key)
        d.close()
        d.switch_to.window(prior)
        ui.open_action(d, name)
        ui.lock(d)
    if name == "chrome":
        (old / name).rename(old / "previous")
        shutil.copytree(packages / name, old / name)
    else:
        old = packages
    with ui.browser(name, binary, old, profile, local_ui=True, downloads=downloads) as (d, base):
        ui.panel(d, name, base)
        assert ui.popup(d, "return api.runtime.getManifest().version==='0.6.0'")
        assert ui.Control(d, "state").text == "Locked"
        ui.unlock(d, password)
        ui.select_row(d, "key")
        ui.reveal(d, separate, None)
        ui.reveal(d, password, key)
        ui.lock(d)
        ui.masked(d)
    print(name, "PASS 0.5.7 generated key preserved through upgrade, reauthenticated and re-masked", flush=True)


def unsupported(d, name, movie, folder, *, overrun=False):
    """A resized file or overlong host clock must not expose private playback."""
    directory = folder / ("longer" if overrun else "resized")
    directory.mkdir()
    if overrun:
        # The intact opening can authenticate. A longer custom player
        # must still be refused before its private surface becomes visible.
        args = ["-stream_loop", "1", "-i", movie, "-t", "12", "-c:v", "copy",
                "-movflags", "+faststart"]
        controls, width, message = "", 1920, "The carrier is longer than the movie"
    else:
        args = ["-i", movie, "-t", "5", "-vf", "scale=1280:720", "-threads", "2",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "25"]
        controls, width, message = "controls", 1280, "Unsupported VEIL rendition"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", *args,
                    "-an", directory / "movie.mp4"], check=True)
    (directory / "index.html").write_text(
        f'<video {controls} src="movie.mp4" width="640"></video>'
        '<button id="go" onclick="document.querySelector(\'video\').play()">Play</button>'
    )

    class Public(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)

        def log_message(self, *_):
            pass

        def copyfile(self, source, outputfile):
            try:
                super().copyfile(source, outputfile)
            except (BrokenPipeError, ConnectionResetError):
                # The test closes the tab while its public video is still playing.
                pass
    control = d.current_window_handle
    with ui.running(ThreadingHTTPServer(("127.0.0.1", 0), Public)) as site:
        d.switch_to.new_window("tab")
        d.get(site + "/")
        d.find_element(By.ID, "go").click()
        ui.wait(d, lambda: d.execute_script("""
          const v=document.querySelector('video');
          return v.videoWidth===arguments[0] && v.currentTime>2.3 &&
            (!arguments[1] || v.duration>11) && !v.paused &&
            !document.querySelector('video + div') && frames.length===0;
        """, width, overrun), 7)
        d.switch_to.window(control)
        ui.open_action(d, name)
        ui.wait(d, lambda: ui.popup(d, """
          return view.request('state').then(({model:{playback:p}})=>
            !p.active && (!!p.id===arguments[0]) && !p.proof && el('status').textContent.includes(arguments[1]));
        """, overrun, message), 6)
        ui.close_action(d)
        d.switch_to.window(next(h for h in d.window_handles if h != control))
        d.close()
        d.switch_to.window(control)
    print(name, "PASS", message, "without private playback", flush=True)


def ending(d):
    # Measure nonzero samples in the private surface, upstream of the
    # isolated browser's silent output. No audio or frame data is saved.
    d.execute_script("""
      if (!location.protocol.endsWith('-extension:')) throw Error();
      const v=document.querySelector('video'), ctx=new AudioContext();
      const probe=ctx.createAnalyser(), wave=new Float32Array(probe.fftSize);
      const input=ctx.createMediaElementSource(v);
      const out=ctx.createGain();
      out.gain.value=0;
      input.connect(probe).connect(out).connect(ctx.destination);
      window.observer={sound:false, moving:false, stalled:false, waits:[], ctx:ctx.state};
      const initial=v.currentTime;
      v.addEventListener('waiting',()=>{
        observer.waits.push([v.currentTime, v.buffered.length ? v.buffered.end(0) : 0]);
        if (v.currentTime<v.duration-.1) observer.stalled=true;
      });
      ctx.resume();
      const tick=setInterval(()=>{
        observer.ctx=ctx.state;
        probe.getFloatTimeDomainData(wave);
        if (ctx.state==='running' && !v.muted && v.volume>0 &&
            wave.some(n=>Math.abs(n)>.002)) observer.sound=true;
        if (v.currentTime>initial+.5 && v.getVideoPlaybackQuality().totalVideoFrames>2)
          observer.moving=true;
        if (v.ended) clearInterval(tick);
      },35);
    """)
    ui.wait(d, lambda: d.execute_script("return document.querySelector('video').ended"), 20)
    result = d.execute_script("return observer")
    assert result["sound"] and result["moving"] and not result["stalled"], result
    print("PASS advancing picture and nonzero decoded audio through the ending", flush=True)


def run(name, packages, previous, command):
    binary = os.environ["VEIL_CHROME" if name == "chrome" else "VEIL_FF"]
    source = ui.ROOT / "static/orbit.mp4"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        if previous:
            upgrade(name, binary, previous, packages, root)
        downloads = root / "downloads"
        downloads.mkdir()
        password, video_password = secrets.token_urlsafe(24), secrets.token_urlsafe(23)
        with ui.browser(name, binary, packages, root / "creator", local_ui=True, downloads=downloads) as (d, base):
            ui.panel(d, name, base)
            ui.create_vault(d, password)
            obj, access, key = create(d, name, source, downloads, password, video_password)
        movie = root / "panel.mp4"
        subprocess.run([sys.executable, command, obj, movie, "--duration-ms", "8000"], check=True)
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,duration",
            "-of", "json", movie]))["streams"]
        assert probe == [dict(codec_name="av1", width=1920, height=1080, duration="8.000000")]
        print(name, "PASS silent AV1, 8 seconds, bytes", movie.stat().st_size, flush=True)
        with ui.browser(name, binary, packages, root / "recipient", local_ui=True,
                        downloads=downloads, accelerated=name=="chrome") as (d, base):
            ui.panel(d, name, base)
            ui.create_vault(d, secrets.token_urlsafe(20))
            ui.import_access(d, name, access, video_password, key, root)
            unsupported(d, name, movie, root)
            unsupported(d, name, movie, root, overrun=True)
            ui.playback(d, name, movie, 1280, 1, source, obj, observe=ending)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=["chrome", "firefox"])
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--previous-packages", type=Path)
    parser.add_argument("--command", type=Path, default=ui.ROOT / "panel_grid.py")
    args = parser.parse_args()
    run(args.browser, args.packages.resolve(), args.previous_packages, args.command.resolve())
