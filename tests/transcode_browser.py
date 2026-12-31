"""Exercise Transcode Grid with the packaged browser UI and the offline writer.

This loopback test checks the public and private media paths. It cannot
establish compatibility with any particular third-party video service.
"""
import argparse
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from selenium.webdriver.common.by import By

import local_browser as ui
from panel_browser import create, ending


def fixture(dest):
    # Keep both pictures at 1080p. Test-only tones make a missing audio track
    # detectable independently of its header or the recovered file hashes.
    subprocess.run([
        "ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi", "-i",
        "testsrc2=size=1920x1080:rate=24:duration=8", "-f", "lavfi", "-i",
        "sine=frequency=770:sample_rate=48000:duration=8",
        "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-g", "24",
        "-bf", "0", "-b:v", "1670k", "-maxrate", "1670k", "-bufsize", "500k",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", "-b:a", "96k",
        "-movflags", "+faststart", dest,
    ], check=True)
    return dest


def pack(command, obj, movie):
    subprocess.run([sys.executable, command, obj, movie, "--profile", "hd60",
                    "--duration-ms", "8000"], check=True)
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,width,height,duration,r_frame_rate", "-of", "json", movie,
    ]))["streams"]
    assert streams == [dict(codec_name="av1", width=1920, height=1080,
                            duration="11.000000", r_frame_rate="60/1")]
    return movie


def rejected(d, name, movie, *, late):
    """Even a correctly encoded set of public rows must fail closed on bad ciphertext."""
    class Public(ui.Handler):
        def do_GET(self):
            if self.path == "/movie.mp4":
                try:
                    return self.file(movie, "video/mp4")
                except (BrokenPipeError, ConnectionResetError):
                    return
            if self.path != "/":
                return self.empty(404)
            page = b"""<!doctype html><main style="position:relative;width:640px;height:360px">
            <video controls playsinline width="640" src="/movie.mp4"></video></main>
            <button id="go" onclick="document.querySelector('video').play()">Play</button>
            <script>
            window.presented=false;
            function monitor(){
              if (document.querySelector('video + div')?.getBoundingClientRect().width)
                window.presented=true;
              requestAnimationFrame(monitor);
            }
            monitor();
            </script>"""
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

    control = d.current_window_handle
    server = ThreadingHTTPServer(("127.0.0.1", 0), Public)
    with ui.running(server) as site:
        server.watch = site
        d.switch_to.new_window("tab")
        d.get(site + "/")
        ui.wait(d, lambda: d.execute_script("return document.querySelector('video').readyState>=2"))
        d.find_element(By.ID, "go").click()
        ui.wait(d, lambda: d.execute_script("""
            const v=document.querySelector('video');
            return v.currentTime > arguments[0] && !document.querySelector('video + div') &&
                   !frames.length && !v.error;
        """, 8.5 if late else 3.5), 16)
        assert d.execute_script("return window.presented") == late
        host = d.current_window_handle
        d.switch_to.window(control)
        ui.open_action(d, name)
        state = ui.popup(d, """
            return view.request('state').then(({model:{playback:p}})=>({
              closed:!p.active, identified:!!p.id, cleared:!p.proof,
              rejected:/Authentication failed/.test(p.status),
              transport:/incomplete|interrupted|missing/i.test(p.status),
              stopped:/session closed|private playback stopped/i.test(p.status),
              failed:/could not|cannot|failed/i.test(p.status),
              noDigest:!/[0-9a-f]{64}/.test(el('frame-proof').textContent)}));
        """)
        assert all(state[k] for k in ("closed", "identified", "cleared", "rejected", "noDigest")), state
        ui.close_action(d)
        d.switch_to.window(host)
        d.close()
        d.switch_to.window(control)
    print(name, "PASS rejected a damaged", "final" if late else "first", "record", flush=True)


def run(name, packages, command):
    binary = os.environ["VEIL_CHROME" if name == "chrome" else "VEIL_FF"]
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        source = fixture(root / "chart.mp4")
        downloads = root / "downloads"
        downloads.mkdir()
        password, separate = secrets.token_urlsafe(24), secrets.token_urlsafe(23)
        with ui.browser(name, binary, packages, root / "creator", local_ui=True, downloads=downloads) as (d, base):
            ui.panel(d, name, base)
            ui.create_vault(d, password)
            obj, access, key = create(d, name, source, downloads, password, separate, profile="hd60")
        good = pack(command, obj, root / "carrier.mp4")
        failures = []
        for record, offset in (("first", 552), ("last", -1)):
            content = bytearray(obj.read_bytes())
            content[offset] ^= 1
            damaged = root / (record + ".odrb")
            damaged.write_bytes(content)
            failures.append(pack(command, damaged, root / (record + ".mp4")))
        with ui.browser(name, binary, packages, root / "recipient", local_ui=True,
                        downloads=downloads, accelerated=name == "chrome") as (d, base):
            ui.panel(d, name, base)
            ui.create_vault(d, secrets.token_urlsafe(20))
            ui.import_access(d, name, access, separate, key, root)
            rejected(d, name, failures[0], late=False)
            rejected(d, name, failures[1], late=True)
            ui.playback(d, name, good, 1920, 1, source, obj, observe=ending)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=["chrome", "firefox"])
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--command", type=Path, default=ui.ROOT / "transcode_grid.py")
    args = parser.parse_args()
    run(args.browser, args.packages.resolve(), args.command.resolve())
