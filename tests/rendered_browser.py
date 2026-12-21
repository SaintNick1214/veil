"""Private loopback test. One raw Admin carrier and no object-serving route."""

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import subprocess
import tempfile
import time
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

from rendered_local import compact_signal, setup
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from sharing_browser import process
from sharing_demo import HOST, listen
from sharing_export import (
    Owner,
    browser,
    find,
    open_player,
    origin,
    port,
    toolbar,
    wait,
)
from smoke import jellyfin, running
from rendered_local import digest
from odrm.format import HEADER, TAG
from owner_media import CHUNK, ENVELOPE, GROUP

from grants.api import Service
from odrm.files import save_private
from odrm.format import encode
from odrm.http import Handler, Server
from owner_media import carrier as write_carrier
from owner_media import encrypt

PUBLIC = origin(31911)
ISSUER = origin(31912)
WATCH = origin(31910)


def probe(path):
    fields = "format=duration:stream=codec_name,width,height,avg_frame_rate"
    return json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                fields,
                "-of",
                "json",
                path,
            ]
        )
    )


def timed_source(work):
    # Fifteen full Grid groups, 26 frames each at 30 fps = 13 seconds.
    # Fit the synthetic input before Admin encryption. Never edit the export.
    source = work / "input.mp4"
    for kbps in (805, 795, 820, 780, 840):
        rate = str(kbps) + "k"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=1280x720:r=30:d=13",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:sample_rate=48000:duration=13",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-g",
                "30",
                "-b:v",
                rate,
                "-minrate",
                rate,
                "-maxrate",
                rate,
                "-bufsize",
                "1600k",
                "-x264-params",
                "nal-hrd=cbr:force-cfr=1",
                "-c:a",
                "aac",
                "-b:a",
                "72k",
                "-movflags",
                "+faststart",
                "-shortest",
                source,
            ],
            check=True,
        )
        size = source.stat().st_size
        framed = size + HEADER + TAG * ((size + CHUNK - 1) // CHUNK) + ENVELOPE.size
        if 14 * GROUP < framed <= 15 * GROUP:
            return source
    raise RuntimeError("Cannot fit 13 seconds of synthetic input on this encoder.")


def rectangle(d, selector):
    return d.execute_script(
        """const {x,y,width,height}=document.querySelector(arguments[0]).getBoundingClientRect();
        return [x,y,width,height]""",
        selector,
    )


def visit(d, url, no_marker=True):
    d.get(url)
    wait(
        d,
        lambda: d.execute_script(
            "return document.querySelector('video')?.readyState>=2"
        ),
    )
    assert d.current_url == url
    assert d.execute_script("""const v=document.querySelector('video');
        return !!v && (v.controls || !!document.querySelector("#toggle")) && !v.mediaKeys && !v.srcObject && !v.dataset.veilId &&
          !document.hidden && !frames.length && v.videoWidth>=320 && v.paused""")
    if no_marker:
        assert d.execute_script("""return performance.getEntriesByType('resource').every(
           r=>!(r.serverTiming||[]).some(t=>t.name==='veil'))""")
    return rectangle(d, "video")


def begin(d):
    movie = find(d, "video")
    if movie.get_property("controls"):
        d.execute_script("arguments[0].focus()", movie)
        d.switch_to.active_element.send_keys(Keys.SPACE)
    else:
        find(d, "#toggle").click()
    wait(
        d,
        lambda: d.execute_script(
            "return document.querySelector('video').currentTime>.1"
        ),
    )


def untouched(d, rect):
    assert d.execute_script("""const v=document.querySelector('video')
        return !frames.length && !v.nextElementSibling?.shadowRoot &&
          v.style.display!=='none' && v.style.opacity!=='0' && (v.controls || !!document.querySelector('#toggle')) && v.currentTime>.1""")
    assert rect == rectangle(d, "video")


def enroll(d, code, secret):
    for f in ("#pass", "#confirm"):
        find(d, f).send_keys(secret)
    find(d, "#deviceInvite").send_keys(code)
    wait(
        d,
        lambda: (
            find(d, "#deviceJoin").is_enabled()
            and ISSUER in find(d, "#deviceJoin").text
        ),
    )
    assert PUBLIC in find(d, "#deviceNote").text
    find(d, "#deviceJoin").click()
    wait(d, lambda: "Grant saved" in find(d, "#deviceNote").text)
    assert (
        not find(d, "#deviceInvite").get_property("value") and code not in d.page_source
    )


def switch_surface(d, name):
    if name == "firefox":
        d.switch_to.frame(0)
    else:
        d.switch_to.frame(
            find(d, "video + div").shadow_root.find_element(By.CSS_SELECTOR, "iframe")
        )


def displayed_pattern(d, box, restored):
    """Check final composition on this private synthetic fixture only.
    WebDriver belongs to the test harness, never the extension. No image is saved."""
    import numpy as np

    scope = d.execute_script("""return {origin:location.origin,w:innerWidth,h:innerHeight,
        visible:!document.hidden,video:document.querySelectorAll('video').length}""")
    assert (
        scope["origin"] in {PUBLIC, origin(31913), origin(31914)} and scope["visible"]
    )
    assert scope["video"] == 1
    w, h = scope["w"], scope["h"]
    assert 650 <= w <= 2400 and 420 <= h <= 1400
    rgb = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "image2pipe",
            "-i",
            "pipe:0",
            "-frames:v",
            "1",
            "-vf",
            f"scale={w}:{h}:flags=area",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ],
        input=d.get_screenshot_as_png(),
        timeout=5,
    )
    img = np.frombuffer(rgb, dtype=np.uint8).reshape(h, w, 3)
    x, y, bw, bh = box
    scale = min(bw / 1280, bh / 720)
    cx, top = x + bw / 2, y + (bh - 720 * scale) / 2
    result = {}
    for label, start in (("teal", 202), ("gold", 292)):
        strip = img[
            round(top + start * scale) : round(top + (start + 40) * scale),
            round(cx - 240 * scale) : round(cx + 240 * scale),
        ].astype(np.int16)
        red, green, blue = strip.transpose(2, 0, 1)
        if restored:
            valid = (
                (green - red > 31) & (blue - red > 27)
                if label == "teal"
                else (red - blue > 45) & (red - green > 10)
            )
        else:
            valid = (strip.max(axis=2) - strip.min(axis=2)) < 12
        result[label] = round(float(valid.mean()), 3)
        assert result[label] > 0.70, (label, result, restored)
    return result


def marker_state(d, movie):
    # Sample only a single scan line of the authorized synthetic original
    # inside its private frame. Keep only the position, time and tone flag.
    return d.execute_script(
        """const v=arguments[0],c=document.createElement('canvas');
        c.width=1280;c.height=1;const x=c.getContext('2d');
        x.drawImage(v,0,486,1280,1,0,0,1280,1);
        const a=x.getImageData(0,0,1280,1).data;
        let n=0,s=0;
        for(let i=0;i<1280;i++) if(a[i*4]>210 && a[i*4+1]>210 && a[i*4+2]>210){n++;s+=i}
        return {time:v.currentTime,center:n?s/n:-1,tone:hasSignal()}
        """,
        movie,
    )


def uninterrupted(d, movie, duration):
    # Start once, then wait for natural end. Do not issue seeks or Play
    # while auditing this pass. Allow the MSE muxer a fraction of a second.
    begin = time.monotonic()
    assert abs(duration - 68) < 0.25
    d.execute_script(
        """
        const v=arguments[0];window.interruptions={pause:0,waiting:0,seeking:0,stalled:0};
        for (const key in interruptions) v.addEventListener(key,()=>{
          if (!v.ended && v.currentTime<v.duration-.25) interruptions[key]++
        })""",
        movie,
    )
    observations = []
    while time.monotonic() - begin < duration + 20:
        if movie.get_property("ended"):
            break
        s = marker_state(d, movie)
        if observations:
            assert s["time"] > observations[-1]["time"], s
        assert abs(s["center"] - (24 + 1232 * s["time"] / duration)) < 35, s
        observations.append(s)
        if len(observations) % 10 == 1:
            print("Sustained playback", s, flush=True)
        time.sleep(1.4)
    elapsed = round(time.monotonic() - begin, 3)
    quality = d.execute_script(
        """const v=arguments[0],q=v.getVideoPlaybackQuality();
          return {ended:v.ended,time:v.currentTime,events:interruptions,frames:q.totalVideoFrames,dropped:q.droppedVideoFrames}""",
        movie,
    )
    print("Natural end", quality, elapsed, "seconds", flush=True)
    assert (
        quality["ended"]
        and abs(quality["time"] - duration) < 0.25
        and not any(quality["events"].values())
    )
    assert (
        len(observations) >= 42
        and observations[0]["time"] < 2
        and observations[-1]["time"] > duration - 2.5
    )
    assert sum(s["tone"] for s in observations) >= len(observations) - 1
    return {"elapsed": elapsed, "playback": quality, "observations": observations}


def check_live(d, player, name, url, expected, owner, code, secret, mode, started=None):
    stock = mode.startswith("stock-")
    clock = mode.startswith("mse-clock") or stock
    before = started if started is not None else time.monotonic()
    if started is None:
        begin(d)
    try:
        wait(
            d,
            lambda: d.execute_script(
                "const v=document.querySelector('video');return v.nextElementSibling?.matches('div') && v.nextElementSibling.getBoundingClientRect().width>0"
            ),
            30,
        )
    except Exception:
        print(
            "No placement",
            mode,
            d.execute_script("""const v=document.querySelector('video')
              return [v.duration,v.currentTime,v.ended,v.readyState,frames.length]"""),
            flush=True,
        )
        d.switch_to.window(player)
        print(
            "Private status",
            find(d, "#status").text,
            find(d, "#object").text == owner.ident,
            flush=True,
        )
        raise
    delay = round(time.monotonic() - before, 3)
    progressive = d.execute_script("""const v=document.querySelector('video')
        return !!v.getClientRects().length && !v.style.opacity &&
          v.nextElementSibling?.style.position==='absolute'""")
    arrival = {}
    if owner.sustained:
        assert progressive
    if progressive:
        playhead = d.execute_script("""const v=document.querySelector('video');
            return {hostAtPlacement:v.currentTime,carrierDuration:v.duration,playing:!v.paused}""")
        print(name, mode, "authenticated incremental view", playhead, flush=True)
        assert (playhead["playing"] or clock) and playhead[
            "hostAtPlacement"
        ] < playhead["carrierDuration"] - 1.5
        arrival.update(playhead)
    assert d.current_url == url
    assert not any(
        term in d.page_source
        for term in (owner.ident, code, secret, "ODRK2.", "#odrm=", "/objects/")
    )
    assert d.execute_script("""const v=document.querySelector('video');
       if ((v.controls && !v.paused && v.nextElementSibling.style.position!=="absolute") || v.nextElementSibling.shadowRoot || document.querySelector('iframe'))return false
       if(!frames.length)return true
       try{void frames[0].document;return false}catch(e){return e.name==='SecurityError'}""")
    actual = rectangle(d, "video + div")
    assert max(abs(x - y) for x, y in zip(expected, actual)) <= 0.5
    switch_surface(d, name)
    assert d.execute_script("return location.protocol").endswith("-extension:")
    movie = find(d, "video")
    wait(d, lambda: movie.get_property("videoWidth") == 1280)
    assert d.execute_script(
        """const v=arguments[0],r=v.getBoundingClientRect();
        return v.controls===arguments[3] && Math.abs(r.width-arguments[1])<=.5 &&
          Math.abs(r.height-arguments[2])<=.5 && r.x===0 && r.y===0""",
        movie,
        *actual[2:],
        not clock,
    )
    time.sleep(0.65)
    initial = d.execute_script(
        """const v=arguments[0];
         return {paused:v.paused,time:v.currentTime,muted:v.muted,volume:v.volume,duration:v.duration}""",
        movie,
    )
    if progressive and not arrival["playing"]:
        # An autoplay denial pauses the native clock until the user accepts
        # the visible Play prompt. Both the prompt and resumption are required.
        assert clock and initial["paused"]
    if initial["paused"]:
        if clock:
            # A real user gesture in the private frame is required by some browsers.
            wait(d, lambda: find(d, "#start").is_displayed(), 3)
            find(d, "#start").click()
        else:
            d.execute_script("arguments[0].focus()", movie)
            d.switch_to.active_element.send_keys(Keys.SPACE)
    wait(d, lambda: not movie.get_property("paused"), 4)
    print(
        name, mode, "placed", actual, "latency", delay, "initial", initial, flush=True
    )
    d.execute_script(
        """
        const v=arguments[0],ctx=new AudioContext(),meter=ctx.createAnalyser(),gate=ctx.createGain()
        gate.gain.value=0;ctx.createMediaElementSource(v).connect(meter);meter.connect(gate);gate.connect(ctx.destination)
        window.hasSignal=()=>{const a=new Float32Array(meter.fftSize);meter.getFloatTimeDomainData(a);return a.some(x=>Math.abs(x)>.002)}
        ctx.resume()
    """,
        movie,
    )
    wait(
        d,
        lambda: d.execute_script(
            "return hasSignal() && document.querySelector('video').currentTime>.3"
        ),
        8,
    )
    if progressive:
        d.switch_to.default_content()
        wait(
            d,
            lambda: d.execute_script("return !document.querySelector('video').paused"),
            3,
        )
        arrival["hostAtAudio"] = d.execute_script(
            "return document.querySelector('video').currentTime"
        )
        assert arrival["hostAtAudio"] < arrival["carrierDuration"] - 0.8
        if owner.sustained:
            arrival["visibleBands"] = displayed_pattern(d, actual, True)
            print(name, mode, "visible bands", arrival["visibleBands"], flush=True)
        switch_surface(d, name)
        movie = find(d, "video")
    motion = []
    complete_run = owner.sustained and mode == "native"
    if complete_run:
        arrival["uninterrupted"] = uninterrupted(d, movie, initial["duration"])
    elif owner.sustained:
        wait(d, lambda: movie.get_property("currentTime") > 11, 18)
        assert d.execute_script("return hasSignal()")
    for seek_number, t in enumerate((52.4, 9.1) if owner.sustained else (7.3, 2.5)):
        if stock:
            d.switch_to.default_content()
            assert d.current_url == url and rectangle(d, "video") == expected
            d.execute_script(
                "document.querySelector('video').currentTime=arguments[0]", t
            )
            switch_surface(d, name)
            movie = find(d, "video")
        elif clock:
            # Operate only the visible host controls of this synthetic page.
            d.switch_to.default_content()
            assert d.current_url == url and rectangle(d, "video") == expected
            if seek_number == 0:
                find(d, "#toggle").click()
                switch_surface(d, name)
                wait(d, lambda: find(d, "video").get_property("paused"), 3)
                d.switch_to.default_content()
            find(d, "#forward" if seek_number == 0 else "#back").click()
            if seek_number == 0:
                find(d, "#toggle").click()
            switch_surface(d, name)
            movie = find(d, "video")
        else:
            d.execute_script("arguments[0].currentTime=arguments[1]", movie, t)
            if complete_run and movie.get_property("paused"):
                d.execute_script("arguments[0].focus()", movie)
                d.switch_to.active_element.send_keys(Keys.SPACE)
        seek_start = time.monotonic()
        try:
            wait(
                d,
                lambda t=t, movie=movie: d.execute_script(
                    "return hasSignal() && !arguments[0].seeking && arguments[0].currentTime>arguments[1] && arguments[0].currentTime<arguments[1]+2",
                    movie,
                    t + 0.1,
                ),
                16 if progressive else 5,
            )
        except Exception:
            d.switch_to.default_content()
            print(
                "Seek failed",
                t,
                d.execute_script("""const v=document.querySelector("video");
                return {t:v.currentTime,ended:v.ended,frames:frames.length}"""),
                flush=True,
            )
            d.switch_to.window(player)
            print("Private diagnostic", find(d, "#status").text[:120], flush=True)
            raise
        if progressive:
            arrival.setdefault("seeks", []).append(
                {"target": t, "wait": round(time.monotonic() - seek_start, 3)}
            )
            print(name, "incremental seek", arrival["seeks"][-1], flush=True)
        if owner.compact or owner.sustained:
            m = marker_state(d, movie)
            if owner.captions:
                m["subtitle"] = current_subtitle(d, movie, t)
            motion.append(m)
            assert (
                abs(m["center"] - (24 + 1232 * m["time"] / initial["duration"])) < 55
            ), m
    if motion:
        assert motion[0]["center"] > motion[1]["center"] + 210, motion
    d.switch_to.default_content()
    assert d.current_url == url
    if owner.captions:
        assert not any(
            phrase in d.page_source
            for phrase in ("Marker on the left", "Marker on the right")
        )
        assert d.execute_script(
            "return document.querySelector('video').textTracks.length===0"
        )
        print(
            name, mode, "PASS private authenticated WebVTT after both seeks", flush=True
        )
    if progressive:
        if not owner.sustained:
            wait(
                d,
                lambda: d.execute_script("""const v=document.querySelector('video')
                 return v.ended || v.currentTime >= v.duration-.02"""),
                185,
            )
        assert (
            rectangle(d, "video") == expected and rectangle(d, "video + div") == actual
        )
        d.switch_to.window(player)
        wait(d, lambda: d.find_elements(By.ID, "frame-proof"), 5)
        proof = find(d, "#frame-proof")
        arrival["bytesAtPlacement"] = int(
            proof.get_attribute("data-bytes-at-placement")
        )
        arrival["total"] = int(proof.get_attribute("data-total"))
        arrival["completionAfterPlacementMs"] = int(
            proof.get_attribute("data-complete-ms")
        ) - int(proof.get_attribute("data-placement-ms"))
        assert arrival["completionAfterPlacementMs"] > 0
        assert proof.get_attribute("data-complete-before-placement") == "false"
        assert 0 < arrival["bytesAtPlacement"] < arrival["total"]
        print(
            name,
            "verified whole movie after initial playback",
            {k: v for k, v in arrival.items() if k != "uninterrupted"},
            flush=True,
        )
    print(
        name,
        mode,
        "PASS original location, isolation, audio and bidirectional seek",
        flush=True,
    )
    return {
        "mode": mode,
        "native": expected,
        "private": actual,
        "prepareSeconds": delay,
        "motion": motion,
        "initial": initial,
        **({"incremental": arrival} if progressive else {}),
    }


def negatives(work, owner, carrier, objects, files, pages, route, remote):
    """Exercise one ordinary synthetic clip and invalid, untrusted inputs."""
    normal = work / "ordinary.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=640x360:rate=30:duration=5",
            "-vcodec",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "2",
            "-movflags",
            "+faststart",
            normal,
        ],
        check=True,
    )
    files["/plain.mp4"] = normal
    files["/dual.mp4"] = carrier
    cases = {}
    for mode in (
        "plain",
        "label",
        "multiple",
        "cross-origin",
        "encrypted-event",
        "unrelated",
        "wrong-key",
        "damaged",
        *(
            ("late-damage", "late-media-event", "during-seek", "during-route")
            if owner.sustained
            else ()
        ),
    ):
        title = "Ordinary video"
        markup = ""
        src = "/plain.mp4"
        if mode == "label":
            title = f"[VEIL:{owner.ident}]"
        if mode == "multiple":
            src = "/dual.mp4"
            markup = '<video width="320" height="180" controls src="/dual.mp4"></video>'
        if mode == "cross-origin":
            src = remote + "/fixture.mp4"
        if mode == "encrypted-event":
            src = "/dual.mp4"
        if mode in ("late-media-event", "during-seek", "during-route"):
            src = "/dual.mp4"
        if mode in ("unrelated", "wrong-key", "damaged", "late-damage"):
            # Different asset, separately keyed synthetic object with the
            # same *public* ID, or corruption of our own final record.
            if mode == "unrelated":
                new = encode(
                    normal,
                    work / "unrelated-objects",
                    work / "other-private" / "unrelated.odrk",
                )
                bad = work / "unrelated-objects" / (new["id"] + ".odrb")
            elif mode == "wrong-key":

                class Synthetic:
                    async def stream(self):
                        yield normal.read_bytes()

                bad = work / "wrong-key.odrb"
                asyncio.run(
                    encrypt(Synthetic(), bad, owner.ident, normal.stat().st_size)
                )
            else:
                bad = work / (mode + ".odrb")
                sample = bytearray((objects / (owner.ident + ".odrb")).read_bytes())
                # Use a copy of our own synthetic object. Damage one byte in
                # its first media record, or in its final authentication tag.
                sample[600 if owner.sustained and mode == "damaged" else -1] ^= 1
                bad.write_bytes(sample)
            src = "/" + mode + ".mp4"
            files[src] = work / (mode + ".mp4")
            write_carrier(bad, files[src], large_cells=True)
        target = route + "&control=" + mode
        cases[mode] = PUBLIC + target
        pages[target] = (
            f"<!doctype html><title>Controls</title><h1>{title}</h1>"
            f'<video width="640" height="360" style="display:block" controls src="{src}"></video>'
            + markup
        ).encode()
    return cases


def check_negatives(d, name, web, player, counts, cases):
    outcomes = {}
    for mode, url in cases.items():
        before = counts["issue"]
        reached = counts["challenge"]
        d.switch_to.window(web)
        rect = visit(d, url)
        if mode == "encrypted-event":
            # A synthetic stop signal on our clear fixture. No EME session.
            d.execute_script(
                """document.querySelector('video').dispatchEvent(new Event('encrypted'))"""
            )
        begin(d)
        after = mode in (
            "late-damage",
            "late-media-event",
            "during-seek",
            "during-route",
        )
        if after:
            wait(
                d,
                lambda: d.execute_script("""const v=document.querySelector("video");
              return v.nextElementSibling?.matches("div") && v.nextElementSibling.offsetWidth>0;"""),
                8,
            )
            assert rectangle(d, "video + div") == rect
            if mode == "late-media-event":
                d.execute_script(
                    "document.querySelector('video').dispatchEvent(new Event('encrypted'))"
                )
            if mode == "during-seek":
                d.execute_script("document.querySelector('video').currentTime=35")
            if mode == "during-route":
                d.execute_script("history.pushState({},'','/another-film')")
            wait(
                d,
                lambda: d.execute_script(
                    "return !frames.length && !document.querySelector('video + div')"
                ),
                15,
            )
        else:
            # Include enough time for the first 128 KiB even in the longer test.
            time.sleep(3.3 if mode == "damaged" else 1.7)
        untouched(d, rect)
        assert d.current_url == (
            PUBLIC + "/another-film" if mode == "during-route" else url
        )
        if mode == "cross-origin":
            # The test site itself tries one standard read of its own
            # synthetic fixture. A denial is final, as it is for VEIL.
            assert (
                d.execute_script("""const canvas=document.createElement('canvas');
                const ctx=canvas.getContext('2d');ctx.drawImage(document.querySelector('video'),0,0,1,1);
                try {ctx.getImageData(0,0,1,1);return 'readable'}catch(e){return e.name}""")
                == "SecurityError"
            )
        d.switch_to.window(player)
        if mode == "unrelated":
            wait(d, lambda: "Access denied" in find(d, "#status").text)
        same_id = mode in ("damaged", "wrong-key") or after
        if mode in ("damaged", "wrong-key", "late-damage"):
            wait(d, lambda: "Authentication failed" in find(d, "#status").text)
        wait(
            d,
            lambda: (
                not d.find_elements(By.CSS_SELECTOR, "#frame-proof,#frame-progress")
            ),
        )
        delta = counts["issue"] - before
        assert delta == int(same_id) and counts["objects"] == 0
        if not same_id:
            assert reached == counts["challenge"]
        outcomes[mode] = {
            "issued": delta,
            "nativeRestored": True,
            "partialDisplay": after,
        }
        if not after:
            outcomes[mode]["carrierUntouched"] = True
        if mode == "cross-origin":
            outcomes[mode]["canvas"] = "SecurityError"
        print(
            name,
            mode,
            "PASS private view closed" if after else "PASS unchanged",
            "key issues",
            delta,
            flush=True,
        )
    return outcomes


def stock_play(d, stock, owner):
    """Open an unmodified disposable Web client via its own credentials and play button."""
    origin, _version, password, item = stock

    def visible(selector):
        return next(
            (
                el
                for el in d.find_elements(By.CSS_SELECTOR, selector)
                if el.is_displayed()
            ),
            None,
        )

    details = origin + "/web/index.html#!/details?id=" + item
    d.get(details)
    # Firefox can still be leaving the player of the previous library.
    # A normal front-door visit is safe only on this private test server.
    try:
        wait(d, lambda: visible("input[type=text]") or visible(".btnPlay"), 9)
    except TimeoutException:
        print(
            "Retry stock home",
            origin,
            d.execute_script("""return [
            location.origin,document.readyState,document.hidden,document.scripts.length,
            document.body.childElementCount]"""),
            flush=True,
        )
        d.get(origin + "/web/index.html")
        wait(
            d,
            lambda: (
                visible("input[type=text]")
                or visible(".btnPlay")
                or visible(".homePage")
                or visible(".homeSectionsContainer")
            ),
            18,
        )
        if not visible("input[type=text]"):
            d.get(details)
    if visible("input[type=text]"):
        visible("input[type=text]").send_keys("local-test")
        wait(d, lambda: visible("input[type=password]"))
        visible("input[type=password]").send_keys(password, Keys.ENTER)
        wait(d, lambda: not visible("input[type=password]"))
        d.get(details)
    wait(d, lambda: visible(".btnPlay"), 20)
    assert "[VEIL:" not in d.page_source and owner.ident not in d.page_source
    started = time.monotonic()
    visible(".btnPlay").click()
    wait(
        d,
        lambda: d.execute_script("""const v=document.querySelector('video');
        return v?.videoWidth===1920 && v.currentTime>.15 && v.getBoundingClientRect().width>100"""),
        20,
    )
    assert d.execute_script("""const v=document.querySelector('video');
       return !v.srcObject && !v.mediaKeys && !v.dataset.veilId && !v.controls &&
       new URL(v.currentSrc).origin===location.origin && !document.hidden""")
    box = rectangle(d, "video")
    url = d.current_url
    assert "video" in url and url.startswith(origin + "/web/")
    return url, box, started


def stock_native(d, web, stock, owner, name, expected=None, *, leave=True):
    d.switch_to.window(web)
    url, box, _ = stock_play(d, stock, owner)
    if expected is not None:
        assert (url, box) == expected
    time.sleep(1.6)
    assert d.execute_script("""const v=document.querySelector('video');
        return !frames.length && !v.paused && v.currentTime>1 && !v.style.opacity &&
        v.getClientRects().length && v.videoWidth===1920""")
    assert d.current_url == url and rectangle(d, "video") == box
    if owner.sustained:
        owner.mono[stock[0]] = displayed_pattern(d, box, False)
    print(
        name,
        stock[0],
        "stock version",
        stock[1],
        "native unmarked carrier",
        box,
        flush=True,
    )
    if leave:
        d.get("about:blank")
        time.sleep(0.55)
        if not d.current_url.startswith("about:blank"):
            d.get("about:blank")
        wait(
            d,
            lambda: (
                d.current_url.startswith("about:blank")
                and d.execute_script("return !document.querySelector('video')")
            ),
        )
    return url, box


def test_stock(d, web, player, stock, expected, owner, code, secret, name, counts):
    observations = []
    for i, lib in enumerate(stock):
        d.switch_to.window(web)
        before = counts["issue"]
        url, box, started = stock_play(d, lib, owner)
        if expected:
            assert (url, box) == expected[i]
        time.sleep(1.15)
        summary = d.execute_script("""const v=document.querySelector('video'),p=v.parentElement;
            const a=v.getBoundingClientRect(),b=p.getBoundingClientRect();
            return {v:getComputedStyle(v).position,p:getComputedStyle(p).position,
             count:document.querySelectorAll('video').length,
             active:!!v.style.opacity, time:v.currentTime,duration:v.duration,
             same:['x','y','width','height'].every(k=>Math.abs(a[k]-b[k])<=.5)}""")
        print(
            name,
            "stock",
            lib[0],
            "layout",
            summary,
            "issues",
            counts["issue"] - before,
            flush=True,
        )
        row = check_live(
            d,
            player,
            name,
            url,
            box,
            owner,
            code,
            secret,
            "stock-" + str(i + 1),
            started,
        )
        assert counts["issue"] == before + 1 and counts["objects"] == 0
        d.switch_to.window(player)
        proof = find(d, "#frame-proof").get_property("textContent")
        assert owner.original_hash in proof and owner.object_hash in proof
        row.update(
            version=lib[1],
            origin=lib[0],
            pairing=False,
            hashesMatched=True,
            sameURL=bool(expected),
            audioAfterBothSeeks=True,
            layer="fine" if "fine layer" in proof else "base",
        )
        observations.append(row)
        d.switch_to.window(web)
        d.get("about:blank")
        d.switch_to.window(player)
        wait(d, lambda: find(d, "#stop").get_property("hidden"), 8)
        time.sleep(0.55)
    return observations


def prepare_variants(directory, carrier, files, pages, route, codec_filter):
    """Only the checksum-matched local outputs of rendered_renditions."""
    if not directory:
        return {}
    from rendered_renditions import CASES

    results = json.loads((directory / "result.json").read_text())
    assert results["carrierSha256"] == digest(carrier)
    targets = {}
    for codec, height, _ in CASES:
        if codec_filter and codec_filter != codec:
            continue
        name = f"{codec}{height}" + (".webm" if codec == "vp9" else ".mp4")
        path = directory / name
        item = results["variants"][name]
        assert digest(path) == item["sha256"]
        target = route + "&optical=" + name
        files["/sweep/" + name] = path
        pages[target] = (
            "<!doctype html><title>Local film</title><h1>Film</h1>"
            f'<video controls playsinline width="800" height="450" style="margin-left:32px;display:block" src="/sweep/{name}"></video>'
        ).encode()
        targets[name] = (PUBLIC + target, item["sha256"])
    return targets


def measure_variants(d, web, player, name, owner, code, secret, counts, targets):
    observed = {}
    for mode, (url, sha) in targets.items():
        print(name, mode, "starting playback check", flush=True)
        before = counts["issue"]
        d.switch_to.window(web)
        d.get(url)
        wait(
            d,
            lambda: d.execute_script(
                """const v=document.querySelector('video');return v?.readyState>=2||!!v?.error"""
            ),
            10,
        )
        unsupported = d.execute_script(
            "return document.querySelector('video').error?.code||0"
        )
        if unsupported:
            assert counts["issue"] == before
            observed[mode] = {
                "outcome": "native codec unavailable",
                "mediaError": unsupported,
                "sha256": sha,
            }
            print(name, mode, "native media error", unsupported, flush=True)
            continue
        box = rectangle(d, "video")
        start = time.monotonic()
        begin(d)
        wait(
            d,
            lambda: d.execute_script("""const v=document.querySelector('video');
            return v.ended || (v.style.display==='none' && v.nextElementSibling?.matches('div'))"""),
            22,
        )
        placed = d.execute_script(
            "return document.querySelector('video').style.display==='none'"
        )
        if placed:
            row = check_live(
                d, player, name, url, box, owner, code, secret, mode, start
            )
            assert counts["issue"] == before + 1
            d.switch_to.window(player)
            details = find(d, "#frame-proof").get_property("textContent")
            assert owner.original_hash in details and owner.object_hash in details
            row.update(
                outcome="exact",
                layer="fine" if "fine layer" in details else "base",
                hashesMatched=True,
                audioAfterBothSeeks=True,
            )
        else:
            time.sleep(0.3)
            untouched(d, box)
            assert d.current_url == url
            d.switch_to.window(player)
            assert not d.find_elements(By.CSS_SELECTOR, "#frame-proof")
            status = find(d, "#status").text
            row = {
                "outcome": "incomplete" if counts["issue"] > before else "no signal",
                "native": box,
                "untouched": True,
            }
            if status.startswith("Received "):
                row["received"] = status.split(".")[0]
        row.update(sha256=sha, issued=counts["issue"] - before)
        assert counts["objects"] == 0
        observed[mode] = row
        print(name, mode, row["outcome"], "issues", row["issued"], flush=True)
        d.switch_to.window(web)
        d.get("about:blank")
        d.switch_to.window(player)
        wait(d, lambda: find(d, "#stop").get_property("hidden"))
    return observed


def limit_commands(d):
    # Keep a single stalled browser command from blocking the entire run.
    d.command_executor.client_config.timeout = 40
    d.set_page_load_timeout(22)
    d.set_script_timeout(18)


def with_subtitles(work, store, local, video):
    """Exercise the existing two-track encoder and local issuer. No external data."""
    from grants.policy import execute

    subtitles = work / "private.vtt"
    subtitles.write_text(
        "WEBVTT\n\n00:00:00.050 --> 00:00:05.900\nMarker on the left\n\n00:00:06.000 --> 00:00:13.500\nMarker on the right\n"
    )
    with tempfile.TemporaryDirectory(dir=work) as keydir:
        keyfile = Path(keydir) / "synthetic.odrk"
        result = encode(video, local.store, keyfile, captions=subtitles)
        ident = result["id"]
        assert result["records"] == 2 and result["bytes"] + 16 <= 21024
        payload = local.store / (ident + ".odrb")
        movie = local.store.parent / f"VEIL-{ident}.mp4"
        write_carrier(payload, movie, large_cells=True)
        save_private(*local.receipt(ISSUER, ident))
        execute(
            store,
            "asset",
            {
                "issuer": ISSUER,
                "name": "Captioned marker",
                "key": keyfile.read_text().strip(),
                "link": local.renewal(ISSUER, ident),
            },
        )
    local.exports[ident] = (ISSUER, movie)
    local.previews[secrets.token_hex(16)] = (ident, movie, movie.lstat())
    return digest(subtitles)


def current_subtitle(d, movie, target):
    """The test driver inspects only this fixture's private extension player."""
    expected = "Marker on the right" if target > 6 else "Marker on the left"

    def sample():
        return d.execute_script(
            """
            const v=arguments[0],t=v.textTracks[0];
            if(v.textTracks.length!==1 || t.mode!=='showing') return null;
            const cues=Array.from(t.activeCues || [],x=>x.text);
            return cues.length===1 && cues[0]===arguments[1] ? cues[0] : null;
        """,
            movie,
            expected,
        )

    return wait(d, sample, 2.5)


def host_hls(work, carrier, player, files, cdn_files, cdn, *, ordinary=False):
    """Remux synthetic media for an independent hls.js host."""
    expected = "f7e2119b620b9e46b765e9fb85c4ef8a6295b07cf29b87907425103d76518a7f"
    if not player or digest(player) != expected:
        raise ValueError(
            "Use the pinned hls.js 1.7.5 dist/hls.light.min.js for this test page."
        )
    folder = work / "segmented"
    folder.mkdir()
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            carrier,
            "-map",
            "0:v:0",
            # Only the unrelated test card has a clear audio track.
            *(["-map", "0:a:0"] if ordinary else []),
            "-c",
            "copy",
            "-f",
            "hls",
            "-hls_playlist_type",
            "vod",
            "-hls_time",
            "2",
            "-hls_flags",
            "independent_segments",
            "-hls_segment_type",
            "fmp4",
            "-hls_fmp4_init_filename",
            "init.mp4",
            "-hls_segment_filename",
            "piece%04d.m4s",
            "test.m3u8",
        ],
        cwd=folder,
        check=True,
    )
    playlist = (folder / "test.m3u8").read_text()
    assert "#EXT-X-ENDLIST" in playlist and "#EXT-X-KEY" not in playlist
    assert '#EXT-X-MAP:URI="init.mp4"' in playlist
    parts = [p for p in playlist.splitlines() if p and not p.startswith("#")]
    assert len(parts) >= 3 and parts == [f"piece{i:04d}.m4s" for i in range(len(parts))]
    files["/host-player.js"] = player
    for filename in ("test.m3u8", "init.mp4", *parts):
        cdn_files["/" + filename] = folder / filename
    source = f"""<script src="/host-player.js"></script><script>
      const h=new Hls({{enableWorker:false,maxBufferLength:9,maxMaxBufferLength:15}});
      h.loadSource("{cdn}/test.m3u8");
      h.attachMedia(document.querySelector('video'));
    </script>"""
    return source, {
        "player": "hls.js light 1.7.5",
        "librarySha256": expected,
        "segments": len(parts),
        "format": "fMP4 VOD",
        "playlistSha256": digest(folder / "test.m3u8"),
        "remuxOnly": True,
    }


def ordinary_files(work):
    """Independent test card, 660 Hz tone and subtitles for unmodified playback."""
    movie = work / "ordinary-stock.mp4"
    subs = work / "ordinary.en.forced.vtt"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=1920x1080:rate=15:duration=20",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=660:sample_rate=48000:duration=20",
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-preset",
            "ultrafast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "15",
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            "-movflags",
            "+faststart",
            "-shortest",
            movie,
        ],
        check=True,
    )
    subs.write_text(
        "WEBVTT\n\n00:00:00.100 --> 00:00:09.800\nRiver crossing\n\n00:00:10.000 --> 00:00:19.900\nOver the ridge\n"
    )
    return movie, subs


def ordinary_fixture(stack, work):
    """Only this generated title and subtitle enter a second disposable server."""
    movie, subs = ordinary_files(work)
    site = work / "ordinary-library"
    site.mkdir()
    details = stack.enter_context(
        jellyfin(
            os.environ["VEIL_JELLY"],
            site,
            None,
            carrier=movie,
            subtitle=subs,
            port=31914,
        )
    )
    return (origin(31914), *details)


def ordinary_check(d, web, owner, name, counts):
    """Use the normal Jellyfin Play action with an enrolled, unlocked extension."""
    d.switch_to.window(web)
    before = tuple(counts[k] for k in ("challenge", "issue", "objects"))
    url, box, _ = stock_play(d, owner.ordinary, owner)

    def state():
        return d.execute_script("""
        const v=document.querySelector('video');
        if(!v)return null;
        const tracks=Array.from(v.textTracks,t=>({mode:t.mode,
            cues:[...(t.activeCues||[])].map(c=>c.text.replace(/^[\\u200e\\u200f]/,""))}));
        const captions=['River crossing','Over the ridge'].filter(c=>
            document.body.innerText.includes(c) || tracks.some(t=>t.mode==='showing' && t.cues.includes(c)));
        return {tracks,captions,visible:getComputedStyle(v).opacity==='1' && v.getClientRects().length>0 && !frames.length,
            time:v.currentTime, width:v.videoWidth,playing:!v.paused && !v.ended && !v.seeking && v.readyState>=2,
            audioBytes:v.webkitAudioDecodedByteCount??null,hasAudio:v.mozHasAudio??null,
            unmuted:!v.muted && v.volume>0,frames:v.getVideoPlaybackQuality().totalVideoFrames};
        """)

    seen = []
    for t, cue in (
        (1.5, "River crossing"),
        (12.1, "Over the ridge"),
        (4.1, "River crossing"),
    ):
        if seen:
            d.execute_script(
                "document.querySelector('video').currentTime=arguments[0]", t
            )

        def correct(t=t, cue=cue):
            s = state()
            if s and s["playing"] and t < s["time"] < t + 3 and cue in s["captions"]:
                return s

        try:
            view = wait(d, correct, 6)
        except TimeoutException:
            print(name, "ordinary player", state(), flush=True)
            raise
        assert view["visible"] and view["width"] == 1920 and view["unmuted"], view
        assert d.current_url == url and rectangle(d, "video") == box
        assert view["hasAudio"] or (view["audioBytes"] or 0) > 0, view
        assert not seen or seen[-1]["frames"] < view["frames"], view
        seen.append(view)
    assert before == tuple(counts[k] for k in ("challenge", "issue", "objects"))
    d.get("about:blank")
    print(
        name,
        "PASS ordinary stock Web",
        box,
        "caption changes, audio present and both seeks, no issuer requests",
        flush=True,
    )
    return {
        "version": owner.ordinary[1],
        "sameURL": True,
        "box": box,
        "issuerRequests": 0,
        "observations": seen,
    }


def forget_local(d, player):
    """Remove only the isolated synthetic enrollment while the issuer grant is live."""
    d.switch_to.window(player)
    assert find(d, "#deviceChoice").is_enabled()
    find(d, "#deviceForget").click()
    alert = d.switch_to.alert
    assert (
        alert.text
        == "Forget this local device? Rejoining needs a new invite. Ask the owner to revoke the old device."
    )
    alert.accept()
    wait(d, lambda: "Device forgotten on this browser." in find(d, "#deviceNote").text)
    assert not find(d, "#deviceChoice").is_enabled()
    assert not find(d, "#deviceForget").is_enabled()


def after_forget(
    name, binary, packages, root, owner, counts, secret, url, expected, stock, refs
):
    before = tuple(counts[k] for k in ("challenge", "issue", "objects", "enroll"))
    with browser(
        name, binary, packages, root / "recipient", local_ui=True, default_media=True
    ) as (d, base):
        limit_commands(d)
        web, player = open_player(d, base)
        assert not find(d, "#confirm").is_displayed()
        find(d, "#pass").send_keys(secrets.token_urlsafe(22))
        find(d, "#unlock").click()
        wait(d, lambda: "Could not unlock" in find(d, "#status").text)
        assert not find(d, "#lock").is_displayed()
        find(d, "#pass").send_keys(secret)
        find(d, "#unlock").click()
        wait(d, lambda: find(d, "#lock").is_displayed())
        assert not find(d, "#deviceChoice").is_enabled()
        d.switch_to.window(web)
        rect = visit(d, url)
        assert rect == expected
        begin(d)
        time.sleep(2.4)
        untouched(d, rect)
        assert d.current_url == url
        d.switch_to.window(player)
        wait(d, lambda: find(d, "#object").text == owner.ident)
        assert not find(d, "#deviceChoice").is_enabled()
        assert find(d, "#stop").get_property("hidden")
        for lib, ref in zip(stock, refs, strict=True):
            stock_native(d, web, lib, owner, name, ref, leave=False)
            d.switch_to.window(player)
            wait(
                d,
                lambda lib=lib: (
                    find(d, "#object").text == owner.ident
                    and find(d, "#source").text == lib[0]
                ),
            )
            assert not find(d, "#deviceChoice").is_enabled()
            assert find(d, "#stop").get_property("hidden")
    assert before == tuple(
        counts[k] for k in ("challenge", "issue", "objects", "enroll")
    )
    owner.revoke()
    print(
        name,
        "PASS forget while live, restart, wrong passphrase, native playback with no challenge",
        flush=True,
    )
    return {
        "forgottenBeforeRevocation": True,
        "nativeStockChecks": len(stock),
        "restart": True,
        "wrongPassphraseRejected": True,
        "noDevice": True,
        "carrierUntouched": True,
        "detected": True,
        "challenges": 0,
        "issues": 0,
    }


def session(
    name,
    binary,
    packages,
    root,
    owner,
    paths,
    counts,
    quick,
    controls,
    summary,
    stock,
    variants,
):
    root.mkdir()
    owner.mono = {}
    rects = {}
    refs = []
    summary["fullRestartRun"] = not quick
    if not quick:
        with browser(name, binary, packages, root / "without", default_media=True) as (
            d,
            base,
        ):
            limit_commands(d)
            web, player = open_player(d, base)
            d.switch_to.window(web)
            for lib in stock:
                refs.append(stock_native(d, web, lib, owner, name))
            url = next(iter(paths.values()))
            rect = visit(d, url)
            before = counts["challenge"]
            begin(d)
            time.sleep(1.2)
            untouched(d, rect)
            assert before == counts["challenge"]
            d.get(url)
            toolbar(
                d,
                web,
                player,
                name,
                "No VEIL signal available. Ordinary playback stays unchanged.",
            )
            find(d, "#enable").click()
            wait(d, lambda: find(d, "#disable").is_displayed())
            before = counts["issue"]
            unapproved = counts["challenge"]
            for mode, url in paths.items():
                d.switch_to.window(web)
                rects[mode] = visit(d, url)
                begin(d)
                time.sleep(1.1)
                untouched(d, rects[mode])
                if owner.sustained:
                    owner.mono[mode] = displayed_pattern(d, rects[mode], False)
                assert d.current_url == url
                d.switch_to.window(player)
                wait(d, lambda: find(d, "#object").text == owner.ident)
                assert "VEIL video detected" in find(d, "#status").text
            assert counts["challenge"] == unapproved
            assert counts["issue"] == before and counts["objects"] == 0
            print(
                name,
                "PASS nonrecipient detection, native playback and zero requests",
                flush=True,
            )
    results = []
    code = owner.invite()
    secret = secrets.token_urlsafe(22)
    for after in [False] if quick else [False, True]:
        with browser(
            name,
            binary,
            packages,
            root / "recipient",
            # Firefox WebDriver requires privileged UI mode to interact with
            # the add-on's own vault tab. No media or origin override.
            local_ui=True,
            default_media=True,
        ) as (d, base):
            limit_commands(d)
            web, player = open_player(d, base)
            if not after:
                if not quick:
                    d.switch_to.window(web)
                    visit(d, next(iter(paths.values())))
                    toolbar(
                        d,
                        web,
                        player,
                        name,
                        "No VEIL signal available. Ordinary playback stays unchanged.",
                    )
                    assert not find(d, "#enable").get_property("hidden")
                enroll(d, code, secret)
                if not quick:
                    find(d, "#lock").click()
                    continue
            else:
                assert not find(d, "#confirm").is_displayed()
                d.switch_to.window(web)
                mode, url = next(iter(paths.items()))
                assert visit(d, url) == rects[mode]
                locked_checks = counts["challenge"]
                before = counts["issue"]
                begin(d)
                time.sleep(1.1)
                untouched(d, rects[mode])
                assert counts["challenge"] == locked_checks
                assert counts["issue"] == before
                d.get("about:blank")
                d.switch_to.window(player)
                find(d, "#pass").send_keys(secret)
                find(d, "#unlock").click()
                wait(d, lambda: find(d, "#lock").is_displayed())
                wait(d, lambda: find(d, "#deviceChoice").is_enabled())
                print(
                    name,
                    "PASS saved grant after restart, locked playback untouched",
                    flush=True,
                )
            summary["browserVersion"] = d.capabilities["browserVersion"]
            if controls:
                summary["negative"] = check_negatives(
                    d, name, web, player, counts, controls
                )
            for mode, url in paths.items():
                d.switch_to.window(web)
                before = counts["issue"]
                playlists, segments = counts["hostPlaylist"], counts["hostSegments"]
                rect = visit(d, url)
                assert rect == rects.get(mode, rect)
                result = check_live(
                    d, player, name, url, rect, owner, code, secret, mode
                )
                assert counts["issue"] == before + 1 and counts["objects"] == 0
                d.switch_to.window(player)
                details = find(d, "#frame-proof").get_property("textContent")
                assert owner.original_hash in details and owner.object_hash in details
                result["layer"] = next(
                    layer
                    for layer in ("base", "fine", "single")
                    if layer + " layer" in details
                )
                print(
                    name,
                    mode,
                    "PASS both frame-derived hashes, layer",
                    result["layer"],
                    flush=True,
                )
                result["hashesMatched"] = True
                result["audioAfterBothSeeks"] = True
                result["sameURL"] = True
                result["hostControls"] = mode.startswith("mse-clock")
                if mode == "mse-clock-cdn":
                    assert counts["hostCors"] >= 1
                    result["hostCors"] = True
                if mode == "mse-clock-hls":
                    result["hostCors"] = True
                    result["hostPlaylists"] = counts["hostPlaylist"] - playlists
                    result["hostSegments"] = counts["hostSegments"] - segments
                    assert result["hostPlaylists"] >= 1 and result["hostSegments"] >= 2
                results.append(result)
                d.switch_to.window(web)
                if mode in ("native", "mse-clock"):
                    # Only the disposable fixture. No player API is modified.
                    d.execute_script("history.pushState({}, '', '/different-film')")
                    wait(
                        d,
                        lambda: d.execute_script(
                            """const v=document.querySelector('video');
                        return !frames.length && !v.style.opacity && v.style.display!=='none'"""
                        ),
                        3,
                    )
                    assert rectangle(d, "video") == rect
                    result["routeChangeClosed"] = True
                d.get("about:blank")
                d.switch_to.window(player)
                wait(d, lambda: find(d, "#stop").get_property("hidden"))
            if stock:
                summary["stock"] = test_stock(
                    d, web, player, stock, refs, owner, code, secret, name, counts
                )
            if variants:
                summary["sweep"] = measure_variants(
                    d, web, player, name, owner, code, secret, counts, variants
                )
            if owner.ordinary:
                summary["ordinaryStock"] = ordinary_check(d, web, owner, name, counts)
            if owner.forget_check:
                forget_local(d, player)
                continue
            owner.revoke()
            before = counts["issue"]
            checked = counts["challenge"]
            d.switch_to.window(web)
            rect = visit(d, url)
            begin(d)
            # The missing-row control has no repair packets. Leave the
            # host visible for the next cycle if the first frame was missed.
            wait(d, lambda checked=checked: counts["challenge"] > checked, 14)
            time.sleep(1.2)
            untouched(d, rect)
            assert d.current_url == url and counts["issue"] == before
            summary["freshDeniedOn"] = next(k for k, v in paths.items() if url == v)
            d.switch_to.window(player)
            wait(d, lambda: "Access denied" in find(d, "#status").text)
            assert counts["issue"] == before and counts["objects"] == 0
            print(
                name,
                "PASS revocation blocked new playback, carrier still plays",
                flush=True,
            )
            if stock:
                checked = counts["challenge"]
                stock_native(
                    d,
                    web,
                    stock[0],
                    owner,
                    name,
                    refs[0] if refs else None,
                    leave=False,
                )
                assert counts["challenge"] > checked
                d.switch_to.window(player)
                wait(d, lambda: "Access denied" in find(d, "#status").text)
                assert counts["issue"] == before and counts["objects"] == 0
    if owner.forget_check:
        first = next(iter(paths))
        summary["localForget"] = after_forget(
            name,
            binary,
            packages,
            root,
            owner,
            counts,
            secret,
            paths[first],
            rects[first],
            stock,
            refs,
        )
    else:
        summary["revokeDenied"] = True
    if owner.sustained and not quick:
        summary["visibleNativeGrayscale"] = owner.mono
    if not quick:
        summary.update(nonrecipient=True, locked=True, restart=True, siteOptIn=True)
    return results


def sustained_signal(work):
    """A 68 second, 60-group dual-layer example. One fast-start original."""
    from odrm.format import HEADER, TAG
    from owner_media import CHUNK, ENVELOPE, LARGE_GROUP

    path = work / "sustained.mp4"
    src = (
        "color=0x153347:size=1280x720:rate=10:duration=68,"
        "drawbox=x=0:y=180:w=1280:h=90:color=0x40ac9a:t=fill,"
        "drawbox=x=0:y=270:w=1280:h=90:color=0xe5ae5b:t=fill[base];"
        "color=white:size=48x72:rate=10:duration=68[mark];"
        "[base][mark]overlay=x='8*round(154*t/68)':y=456:shortest=1"
    )
    kbps = 44
    for _ in range(8):
        rate = f"{kbps}k"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-y",
                "-f",
                "lavfi",
                "-i",
                src,
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:sample_rate=24000:duration=68",
                "-c:v",
                "libx264",
                "-threads",
                "3",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-g",
                "20",
                "-b:v",
                rate,
                "-minrate",
                rate,
                "-maxrate",
                rate,
                "-bufsize",
                str(kbps * 2) + "k",
                "-x264-params",
                "nal-hrd=cbr:force-cfr=1",
                "-c:a",
                "aac",
                "-b:a",
                "28k",
                "-movflags",
                "+faststart",
                "-shortest",
                path,
            ],
            check=True,
        )
        size = path.stat().st_size
        n = size + ENVELOPE.size + HEADER + TAG * ((size + CHUNK - 1) // CHUNK)
        print("Sustained signal", size, "bytes", kbps, "kbps video", flush=True)
        if 59 * LARGE_GROUP < n <= 60 * LARGE_GROUP:
            return path
        delta = round((59.5 * LARGE_GROUP - n) / 8400)
        kbps += delta or (1 if n <= 59 * LARGE_GROUP else -1)
        if not 30 <= kbps <= 58:
            break
    raise RuntimeError("Could not align 68 seconds with the host clock.")


def small_signal(work):
    # Choose a synthetic moving test pattern and tone that fit 12 coarse
    # groups exactly. The raw Admin export remains unmodified.
    path = work / "small.mp4"
    for kbps in (36, 38, 34, 40, 32, 42, 30, 44):
        rate = f"{kbps}k"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc=s=1280x720:r=30:d=13.6",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:sample_rate=24000:duration=13.6",
                "-c:v",
                "libx264",
                "-threads",
                "3",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-g",
                "60",
                "-b:v",
                rate,
                "-minrate",
                rate,
                "-maxrate",
                rate,
                "-bufsize",
                "76k",
                "-x264-params",
                "nal-hrd=cbr:force-cfr=1",
                "-c:a",
                "aac",
                "-b:a",
                "28k",
                "-movflags",
                "+faststart",
                "-shortest",
                path,
            ],
            check=True,
        )
        size = path.stat().st_size
        if 11 * 10512 < size + 584 <= 12 * 10512:
            print("Timed large-cell source", size, flush=True)
            return path
    raise RuntimeError("Could not fit a 13.6-second demonstration source.")


def transcode(source, work, mode):
    """Encode only this test's synthetic Admin export locally."""
    height = 720 if mode.endswith("720") else 1080
    width = 1280 if height == 720 else 1920
    if mode.startswith("avc"):
        bitrate = "2200k" if height == 720 else "4500k"
        params = [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-maxrate",
            bitrate,
            "-bufsize",
            bitrate,
        ]
        ext = ".mp4"
    elif mode.startswith("vp9"):
        bitrate = "1500k" if height == 720 else "2800k"
        params = [
            "-c:v",
            "libvpx-vp9",
            "-row-mt",
            "1",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
        ]
        ext = ".webm"
    else:
        raise ValueError(mode)
    result = work / (mode + ext)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-i",
            source,
            "-map",
            "0:v:0",
            "-an",
            "-vf",
            f"scale={width}:{height}:flags=bicubic",
            "-g",
            "60",
            *params,
            "-b:v",
            bitrate,
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "3",
            result,
        ],
        check=True,
    )
    print("Synthetic conversion", mode, result.stat().st_size, "bytes", flush=True)
    return result, {
        "target": bitrate,
        "sha256": digest(result),
        "bytes": result.stat().st_size,
        "probe": probe(result),
    }


def run(
    root,
    work,
    packages,
    names,
    modes,
    quick,
    large,
    compact,
    resume,
    negative,
    library_count,
    variant_dir,
    codec_filter,
    desktop,
    sustained=False,
    ordinary_stock=False,
    hls_player=None,
    forget_check=False,
    captions=False,
):
    import server

    signer = secrets.token_bytes(32)
    state = work / "session" if resume or desktop else root
    store, local, previous = setup(state, signer, resume)
    objects = work / "desk" / "objects" if desktop else local.store
    server.admin_console.media = local
    token = secrets.token_urlsafe(32).encode()
    save_private(work / "admin.key", token)
    service = Service(store, hashlib.sha256(token).digest(), [WATCH])
    counts = Counter()

    async def counted(scope, receive, send):
        if scope.get("method") == "POST" and scope["path"].startswith("/v1/device/"):
            counts[scope["path"].split("/")[-1]] += 1
        await service(scope, receive, send)

    files = {}
    pages = {}
    other = port()
    remote = origin(other)
    cdn_port = port()
    cdn = origin(cdn_port)
    cdn_files = {}

    class MediaOrigin(Handler):
        # The host fixture explicitly permits one other synthetic origin.
        # No extension operation, credential or URL override is involved.
        def do_GET(self):
            if (
                self.headers.get("Host") != f"{HOST}:{cdn_port}"
                or self.headers.get("Origin") != PUBLIC
                or any(
                    h in self.headers for h in ("Authorization", "Referer", "Cookie")
                )
                or self.path not in cdn_files
            ):
                return self.empty(403)
            counts["hostCors"] += 1
            if self.path.endswith(".m3u8"):
                counts["hostPlaylist"] += 1
                return self.file(cdn_files[self.path], "application/vnd.apple.mpegurl")
            if self.path.endswith(".m4s"):
                counts["hostSegments"] += 1
                return self.file(cdn_files[self.path], "video/iso.segment")
            return self.file(cdn_files[self.path], "video/mp4")

    class Publisher(Handler):
        def do_GET(self):
            if self.headers.get("Host") != f"{HOST}:31911":
                return self.empty(403)
            if self.path.startswith("/objects/"):
                counts["objects"] += 1
                return self.empty(404)
            if self.path == "/host-player.js" and self.path in files:
                return self.file(files[self.path], "text/javascript")
            if self.path in files:
                counts["carriers"] += 1
                return self.file(
                    files[self.path],
                    "video/webm" if self.path.endswith(".webm") else "video/mp4",
                )
            if self.path in pages:
                body = pages[self.path]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.send_header(
                    "Content-Security-Policy",
                    f"default-src 'none'; media-src 'self' blob: {remote}; connect-src 'self' {cdn}; frame-src chrome-extension: moz-extension:; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'",
                )
                self.end_headers()
                self.wfile.write(body)
                return
            if local.serve(self, identify=False):
                return
            return self.empty(404)

    with ExitStack() as stack:
        if "mse-clock-cdn" in modes or "mse-clock-hls" in modes:
            edge = Server((HOST, cdn_port), work / "empty", signer, PUBLIC)
            edge.RequestHandlerClass = MediaOrigin
            stack.enter_context(running(edge))
        storage = Server((HOST, 31911), work / "empty", signer, WATCH)
        storage.RequestHandlerClass = Publisher
        stack.enter_context(running(storage))
        stack.enter_context(listen(counted, 31912))
        root_page = origin(server.PORT) + "/"
        if desktop:
            env = {
                k: v
                for k, v in os.environ.items()
                if k in {"PATH", "HOME", "LANG", "TMPDIR"}
            }
            env["VEIL_ISSUER"] = ISSUER
            stack.enter_context(
                process(
                    [
                        "./Start VEIL.command",
                        "--no-browser",
                        "--port",
                        str(server.PORT),
                        "--local-dir",
                        objects.parent,
                    ],
                    root_page,
                    env,
                )
            )
        else:
            stack.enter_context(listen(server.app, server.PORT))
        owner = Owner(work, Path(os.environ["VEIL_CHROME"]))
        stack.callback(owner.d.quit)
        limit_commands(owner.d)
        video = (
            None
            if previous
            else (
                sustained_signal(work)
                if sustained
                else compact_signal(work)
                if compact
                else small_signal(work)
                if large
                else timed_source(work)
            )
        )
        owner.captions = (previous or {}).get("subtitleSha256")
        if captions:
            owner.captions = with_subtitles(work, store, local, video)
        owner.prepare(
            root_page if desktop else root_page + "admin",
            ISSUER,
            work / "admin.key",
            video,
            objects,
            False,
            publisher=origin(8911) if desktop else PUBLIC,
            large_cells=large,
            resume=bool(previous) or captions,
        )
        carrier = owner.download / f"VEIL-{owner.ident}.mp4"
        assert digest(carrier) == digest(objects.parent / carrier.name)
        proof = {
            "fixture": "local-grid-v1",
            "asset": owner.ident,
            "carrierSha256": digest(carrier),
            "inputSha256": previous["inputSha256"] if previous else digest(video),
            "odrbSha256": digest(objects / f"{owner.ident}.odrb"),
            "carrier": probe(carrier),
            "input": previous["input"] if previous else probe(video),
            "freshEncryption": not previous,
            "ownerEntry": "Start VEIL.command > Admin > Sharing"
            if desktop
            else "local /admin > Sharing",
            "quick": quick,
            "packages": {
                p.name: digest(p)
                for p in packages.iterdir()
                if p.suffix in (".zip", ".xpi")
            },
            "conversions": {},
            "browsers": {},
            "checks": {},
        }
        if owner.captions:
            proof["subtitleSha256"] = owner.captions
            if captions:
                proof["ownerEntry"] = (
                    "ODRB encoder with WebVTT > local issuer > Admin > Sharing"
                )
        owner.compact = compact
        owner.sustained = sustained
        owner.original_hash = proof["inputSha256"]
        owner.object_hash = proof["odrbSha256"]
        route = "/watch?clip=" + secrets.token_hex(8)
        paths = {}
        variants = {}
        if compact:
            assert abs(float(proof["input"]["format"]["duration"]) - 13.6) < 0.125
            assert abs(float(proof["carrier"]["format"]["duration"]) - 13.6) < 0.125
        for mode in modes:
            if mode == "admin":
                paths[mode] = owner.url
                continue
            target = route + "&mode=" + mode
            paths[mode] = PUBLIC + target
            file = carrier
            js = ""
            src = 'src="/film.mp4"'
            conversion = mode.removeprefix("mse-clock-")
            if conversion in ("avc720", "avc1080", "vp9720", "vp91080"):
                if conversion not in variants:
                    variants[conversion], proof["conversions"][conversion] = transcode(
                        carrier, work, conversion
                    )
                file = variants[conversion]
                src = f'src="/{file.name}"'
            if mode == "mse-clock-hls":
                js, proof["hls"] = host_hls(
                    work, carrier, hls_player, files, cdn_files, cdn
                )
                src = ""
            elif mode.startswith("mse"):
                if file.suffix == ".webm":
                    mime = 'video/webm; codecs="vp9"'
                else:
                    source = file
                    file = work / (mode + ".mp4")
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-v",
                            "error",
                            "-nostdin",
                            "-i",
                            source,
                            "-map",
                            "0:v:0",
                            "-c",
                            "copy",
                            "-movflags",
                            "+frag_keyframe+empty_moov+default_base_moof",
                            file,
                        ],
                        check=True,
                    )
                    data = file.read_bytes()
                    offset = data.index(b"avcC") + 5
                    mime = (
                        'video/mp4; codecs="avc1.'
                        + data[offset : offset + 3].hex()
                        + '"'
                    )
                js = f"""<script>
                  // This is the host loading its own synthetic file. The
                  // extension does not receive this path or request it.
                  const v=document.querySelector('video'),media=new MediaSource();v.src=URL.createObjectURL(media);
                  media.addEventListener('sourceopen',async()=>{{
                    const b=media.addSourceBuffer('{mime}');b.onupdateend=()=>media.endOfStream();
                    b.appendBuffer(await (await fetch('/{file.name}')).arrayBuffer());
                  }},{{once:true}});
                  </script>"""
                if mode == "mse-clock-cdn":
                    # Append ordinary authorized chunks in the *host* using
                    # its own CORS endpoint. Never expose extension data.
                    js = f"""<script>
                      const v=document.querySelector('video'),media=new MediaSource();
                      v.src=URL.createObjectURL(media);
                      media.addEventListener('sourceopen',async()=>{{
                        const b=media.addSourceBuffer('{mime}');
                        const r=await fetch('{cdn}/{file.name}',{{
                          mode:'cors',referrerPolicy:'no-referrer',credentials:'omit',redirect:'error'
                        }});
                        if(!r.ok || r.type!=='cors') throw Error();
                        const bytes=new Uint8Array(await r.arrayBuffer());
                        media.duration=13.6;
                        let offset=0;
                        function append() {{
                          if (offset>=bytes.length) return media.endOfStream();
                          b.appendBuffer(bytes.subarray(offset,offset+262144));
                          offset+=262144;
                        }}
                        b.onupdateend=()=>setTimeout(append,40);
                        append();
                      }},{{once:true}});
                      </script>"""
                src = ""
            path = "/film.mp4" if mode == "native" else "/" + file.name
            if mode == "mse-clock-cdn":
                cdn_files[path] = file
            elif mode != "mse-clock-hls":
                files[path] = file
            if mode.startswith("mse-clock"):
                pages[target] = (
                    """<!doctype html><title>Local film</title><h1>Film</h1>
                    <section style="width:800px;height:450px;margin-left:32px;position:relative">
                    <video playsinline style="display:block;position:absolute;inset:0;width:100%;height:100%"></video>
                    <nav style="position:absolute;bottom:0;left:0;z-index:2">
                    <button id="toggle">Play or pause</button>
                    <button id="forward">Jump to 7.3 seconds</button>
                    <button id="back">Jump to 2.5 seconds</button></nav></section>
                    <script>
                      const film=document.querySelector('video');
                      document.querySelector('#toggle').onclick=()=>film.paused ? film.play() : film.pause();
                      document.querySelector('#forward').onclick=()=>film.currentTime=7.3;
                      document.querySelector('#back').onclick=()=>film.currentTime=2.5;
                    </script>"""
                    + js
                ).encode()
                if sustained:
                    pages[target] = (
                        pages[target].replace(b"7.3", b"52.4").replace(b"2.5", b"9.1")
                    )
                continue
            pages[target] = (
                f'<!doctype html><title>Local film</title><h1>Film</h1><video controls playsinline width="800" height="450" style="margin-left:32px;display:block" {src}></video>'
                + js
            ).encode()
        controls = {}
        if negative:

            class SecondOrigin(Handler):
                def do_GET(self):
                    if (
                        self.path != "/fixture.mp4"
                        or self.headers.get("Host") != f"{HOST}:{other}"
                    ):
                        return self.empty(404)
                    return self.file(carrier, "video/mp4")

            other_server = Server((HOST, other), work / "empty", signer, WATCH)
            other_server.RequestHandlerClass = SecondOrigin
            stack.enter_context(running(other_server))
            controls = negatives(
                work, owner, carrier, objects, files, pages, route, remote
            )
        owner.forget_check = forget_check
        owner.ordinary = ordinary_fixture(stack, work) if ordinary_stock else None
        stock = []
        for index in range(library_count):
            site = work / ("test-library-" + str(index))
            site.mkdir()
            number = 31913 + index
            details = stack.enter_context(
                jellyfin(
                    os.environ["VEIL_JELLY"], site, None, carrier=carrier, port=number
                )
            )
            stock.append((origin(number), *details))
            print("Disposable stock Web", details[0], origin(number), flush=True)
        if len(stock) == 2:
            assert stock[0][-1] != stock[1][-1]
        measurements = prepare_variants(
            variant_dir, carrier, files, pages, route, codec_filter
        )
        for index, name in enumerate(names):
            if index:
                owner.el("#share-grant [name=name]").send_keys("Other recipient")
                owner.submit("grant")
            binary = Path(os.environ["VEIL_CHROME" if name == "chrome" else "VEIL_FF"])
            proof["browsers"][name] = session(
                name,
                binary,
                packages,
                work / name,
                owner,
                paths,
                counts,
                quick,
                controls,
                proof["checks"].setdefault(name, {}),
                stock,
                measurements,
            )
            save_private(
                root / (name + "-completed.json"),
                (
                    json.dumps(
                        {
                            "browsers": proof["browsers"][name],
                            "checks": proof["checks"][name],
                            "countsAtCompletion": dict(counts),
                        },
                        indent=2,
                    )
                    + "\n"
                ).encode(),
            )
        assert counts["objects"] == 0
        proof["requests"] = {"objects": counts["objects"], **counts}
        save_private(root / "proof.json", (json.dumps(proof, indent=2) + "\n").encode())
        print("PASS no object requests at the fixture", counts, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--packages", type=Path, required=True)
    p.add_argument("--private-output", type=Path, required=True)
    p.add_argument("--large-cells", action="store_true")
    p.add_argument("--compact", action="store_true")
    p.add_argument(
        "--sustained",
        action="store_true",
        help="68-second synthetic marker with dual-layer Grid.",
    )
    p.add_argument(
        "--measure",
        type=Path,
        help="Evaluate the conversion matrix from rendered_renditions.",
    )
    p.add_argument(
        "--resume",
        type=Path,
        help="Reuse the exact encrypted MP4 from a local completed synthetic run, with fresh grants.",
    )
    p.add_argument(
        "--hls-player",
        type=Path,
        help="Pinned hls.js light 1.7.5. Used only by the generated host page.",
    )
    p.add_argument("--codec", choices=["avc", "vp9", "av1"])
    p.add_argument(
        "--forget-check",
        action="store_true",
        help="Verify forgetting a still-valid enrollment after a second restart. Replaces the fresh revocation check.",
    )
    p.add_argument(
        "--captions",
        action="store_true",
        help="Add authenticated WebVTT using the repository encoder for a fresh compact test.",
    )
    p.add_argument("--quick", action="store_true")
    p.add_argument("--negative", action="store_true")
    p.add_argument(
        "--desktop",
        action="store_true",
        help="Use the Mac launcher in an isolated temporary directory, then publish only the downloaded carrier to the synthetic test page.",
    )
    p.add_argument(
        "--ordinary-stock",
        action="store_true",
        help="Check an extra stock Jellyfin Web server with ordinary video and subtitles on port 31914.",
    )
    p.add_argument("--stock", type=int, choices=(0, 1, 2), default=0)
    p.add_argument(
        "--browsers",
        nargs="+",
        choices=["chrome", "firefox"],
        default=["chrome", "firefox"],
    )
    p.add_argument(
        "--modes",
        nargs="+",
        choices=[
            "admin",
            "native",
            "mse",
            "mse-clock",
            "mse-clock-cdn",
            "mse-clock-hls",
            "mse-clock-avc720",
            "mse-clock-vp9720",
            "avc720",
            "avc1080",
            "vp9720",
            "vp91080",
        ],
        default=["native", "mse"],
    )
    args = p.parse_args()
    if args.captions and (args.desktop or args.resume or not args.compact):
        p.error("Use --captions with a fresh --compact synthetic fixture.")
    if args.quick and args.forget_check:
        p.error("Use a full run for --forget-check.")
    if ("mse-clock-hls" in args.modes) != bool(args.hls_player):
        p.error("Use --hls-player with --modes mse-clock-hls.")
    if args.ordinary_stock and args.stock == 2:
        p.error(
            "The ordinary title needs the second local server port. Choose --stock 0 or 1."
        )
    if args.sustained and (args.compact or args.large_cells):
        p.error("Choose a single synthetic signal.")
    if args.desktop and (args.resume or "admin" in args.modes):
        p.error(
            "--desktop encrypts a fresh source. Choose the separate synthetic native or MediaSource page."
        )
    if args.codec and not args.measure:
        p.error("--codec selects a subset of --measure")
    os.umask(0o077)
    for variable in ("OWNER_ORIGIN", "CF_ACCOUNT_ID", "cf_key"):
        os.environ.pop(variable, None)
    os.environ["PORT"] = str(port())
    if "mse-clock-cdn" in args.modes and not args.compact:
        p.error("The host CORS fixture requires the 13.6 second --compact signal")
    root = args.private_output.resolve()
    root.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="veil-frames-") as temp:
        run(
            root,
            Path(temp).resolve(),
            args.packages.resolve(),
            args.browsers,
            args.modes,
            args.quick,
            args.large_cells or args.compact or args.sustained,
            args.compact,
            args.resume,
            args.negative,
            args.stock,
            args.measure,
            args.codec,
            args.desktop,
            args.sustained,
            args.ordinary_stock,
            args.hls_player,
            args.forget_check,
            args.captions,
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions.")
    main()
