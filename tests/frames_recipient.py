"""WebDriver acceptance through the actual standard packages, on synthetic media only."""

import io
import os
import subprocess
import json
import secrets
import time
from urllib.parse import urlsplit

from PIL import Image
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from standard_recipient import approve, client, hosts


def picture(d, box, restored):
    """Compare the two synthetic color bands in the final composited browser view.
    No image leaves the disposable test driver or is retained on disk.
    """
    scope = d.execute_script(
        "return [innerWidth,innerHeight,!document.hidden,location.hostname]"
    )
    width, height, visible, host = scope
    assert visible and host.endswith(".localhost")
    x, y, bw, bh = box
    factor = min(bw / 1280, bh / 720)
    cx, top = x + bw / 2, y + (bh - 720 * factor) / 2
    start = time.time() * 1000
    raw = d.get_screenshot_as_png()
    end = time.time() * 1000
    pic = Image.open(io.BytesIO(raw)).convert("RGB")
    if pic.size != (width, height):
        pic = pic.resize((width, height))
    scores = []
    for index, offset in enumerate((202, 292)):
        area = (
            round(cx - 240 * factor),
            round(top + offset * factor),
            round(cx + 240 * factor),
            round(top + (offset + 40) * factor),
        )
        pixels = pic.crop(area).resize((80, 8))

        def ok(rgb):
            r, g, b = rgb
            if not restored:
                return max(rgb) - min(rgb) < 12
            return g - r > 29 and b - r > 24 if not index else r - b > 44 and r - g > 9

        scores.append(round(sum(map(ok, pixels.get_flattened_data())) / 640, 3))
    return (min(scores) > 0.70, scores, start, end)


def player(d, name, web, vault, e, action, refs, mode, permission, password, key_file=None):
    def el(key):
        return d.find_element(By.ID, key)

    js = d.execute_script
    switch = d.switch_to.window
    handles = set(d.window_handles)

    def wait(f, t=15):
        return WebDriverWait(d, t, poll_frequency=0.06).until(lambda _: f())

    def visible(selector):
        return next(
            (x for x in d.find_elements(By.CSS_SELECTOR, selector) if x.is_displayed()),
            None,
        )

    def surface():
        if name == "firefox":
            d.switch_to.frame(0)
        else:
            node = d.find_element(By.CSS_SELECTOR, "video + div")
            d.switch_to.frame(node.shadow_root.find_element(By.CSS_SELECTOR, "iframe"))
        assert js("return location.protocol.endsWith('-extension:')")

    def visit(what):
        switch(web)
        stock = what.startswith("library")
        if stock:
            item = e["stock"][int(what[-1]) - 1]
            origin = item["site"]
            item_id = item["ordinary" if "plain" in what else "item"]
            page = origin + "/web/index.html#!/details?id=" + item_id
            d.get(page)
            wait(lambda: visible("input[type=text]") or visible(".btnPlay"), 22)
            if visible("input[type=text]"):
                visible("input[type=text]").send_keys("local-test")
                wait(lambda: visible("input[type=password]")).send_keys(
                    item["password"], Keys.ENTER
                )
                wait(lambda: not visible("input[type=password]"))
                d.get(page)
            btn = wait(lambda: visible(".btnPlay"), 22)
        else:
            origin = (
                e["hls"]
                if what in ("adaptive", "ordinary-hls")
                else e["peer"]
                if what == "peer"
                else e["web"]
            )
            page = origin + "/" + ("movie" if what == "peer" else what)
            d.get(page)
            wait(lambda: js("return document.querySelector('video')?.readyState>=2"))
            assert js("return document.querySelector('video').paused && !frames.length")
            if what == "multiple":
                wait(lambda: js("return Array.from(document.querySelectorAll('video')).every(v=>v.readyState>=2)"))
            btn = el("play") if what in ("adaptive", "ordinary-hls", "multiple") else None
        assert js(
            "return location.origin===arguments[0] && isSecureContext && !document.hidden",
            origin,
        )
        js("""window.firstHostPicture=0;
            window.carrierEnded=0;
            document.addEventListener('ended',e=>{
              if(e.target.tagName==='VIDEO' && !window.carrierEnded)
                window.carrierEnded=performance.timeOrigin + performance.now()
            },true);
            document.addEventListener('playing',function stamp(e){
              if(e.target.tagName==='VIDEO' && !window.firstHostPicture)
                window.firstHostPicture=performance.timeOrigin + performance.now()
            },true)""")
        if not btn:
            js("document.querySelector('video').focus()")
        started = time.time() * 1000
        if btn:
            btn.click()
        else:
            d.switch_to.active_element.send_keys(Keys.SPACE)
        wait(
            lambda: js(
                "const v=document.querySelector('video');return v && v.videoWidth && v.currentTime>.09 && !v.paused && firstHostPicture"
            ),
            20,
        )
        address = d.current_url
        if stock:
            assert address.startswith(origin + "/web/") and "video" in address
        else:
            assert address == page
        bounds, duration, playing = js("""
            const v=document.querySelector('video'),r=v.getBoundingClientRect()
            if(v.mediaKeys||v.srcObject||v.hasAttribute('data-veil-id')||document.hidden||
              new URL(v.currentSrc).origin!==location.origin||
              performance.getEntriesByType('resource').some(r=>r.serverTiming?.some(t=>t.name==='veil')))return null
            return [[r.x,r.y,r.width,r.height],v.duration,firstHostPicture]""")
        assert min(bounds[2:]) >= 90 and e["asset"] not in d.page_source
        if mode == "clean":
            refs[what] = (address, bounds)
        if what in refs:
            assert refs[what] == (address, bounds)
        return address, bounds, started, playing, duration

    def close():
        d.switch_to.default_content()
        d.get("about:blank")
        switch(vault)
        wait(lambda: not el("stop").is_displayed(), 9)

    def untouched(what, why):
        before = action("stats")
        address, bounds, _, _, _ = visit(what)
        wait(lambda: js("return document.querySelector('video').currentTime>2.1"))
        if what == "multiple":
            assert js("""const videos=Array.from(document.querySelectorAll('video'));
                return videos.length===2 && videos.every(v=>!v.paused && v.currentTime>1 &&
                    v.getBoundingClientRect().top<innerHeight && !v.style.opacity &&
                    v.clientWidth===videos[0].clientWidth && v.clientHeight===videos[0].clientHeight)""")
        assert picture(d, bounds, False)[0]
        assert js(
            """const v=document.querySelector('video'),r=v.getBoundingClientRect();
          return !frames.length && !v.paused && v.videoWidth===1920 && v.style.display!=='none' &&
          !v.style.opacity && [r.x,r.y,r.width,r.height].every((x,i)=>x===arguments[0][i])""",
            bounds,
        )
        assert d.current_url == address
        after = action("stats")
        if why in ("revoked", "offline"):
            assert after.get("challenge", 0) == before.get(
                "challenge", 0
            ) + 1 and after.get("issue") == before.get("issue")
        else:
            assert before == after
        close()
        if why == "revoked":
            assert "denied" in el("status").text.lower()
        if why == "offline":
            assert "unreachable" in el("status").text.lower()
        print(name, what, why, "native and unchanged", bounds, flush=True)

    def select_source():
        # Open the actual browser toolbar action on the synthetic HTTPS site.
        switch(web)
        d.get(e["web"] + "/movie")
        wait(lambda: js("return document.querySelector('video')?.readyState>=2"))
        if name == "chrome":
            # Chrome does not grant activeTab to programmatic popup opens.
            # Assign the action a shortcut through Chrome's own UI only in
            # this throwaway control profile. This is a real user gesture.
            assert os.environ.get("VEIL_DISPOSABLE_XVFB") == "1" and os.environ.get(
                "DISPLAY"
            )
            d.get("chrome://extensions/shortcuts")
            edit = wait(
                lambda: js("""function find(root) {
                for(const el of root.querySelectorAll('*')) {
                    if (el.localName==='cr-shortcut-input') {
                        const btn=el.shadowRoot.querySelector('#edit');
                        if (btn?.getAttribute('aria-label')?.includes('VEIL')) return btn;
                    }
                    if(el.shadowRoot) { const result=find(el.shadowRoot); if(result)return result; }
                }
            }return find(document)""")
            )
            edit.click()
            time.sleep(0.4)
            key = ["xdotool", "key", "ctrl+shift+9"]
            subprocess.run(key, check=True)
            time.sleep(0.5)
            d.get(e["web"] + "/movie")
            wait(lambda: js("return document.querySelector('video')?.readyState>=2"))
            subprocess.run(key, check=True)
        else:
            with d.context("chrome"):
                js("document.querySelector('#unified-extensions-button').click()")
                sel = "#private-player_veil_invalid-BAP"
                wait(
                    lambda: js(
                        "return !!document.querySelector(arguments[0])?.getClientRects().length",
                        sel,
                    ),
                    6,
                )
                js("document.querySelector(arguments[0]).click()", sel)
        time.sleep(1.8)
        switch(vault)
        wait(
            lambda: el("source").text == e["web"] and el("enableFrames").is_displayed()
        )

    def detect_only():
        select_source()
        el("enableFrames").click()
        approve(d, name)
        wait(lambda: el("disable").is_displayed())
        assert hosts(d) == {"https://" + urlsplit(e["web"]).hostname + "/*"}
        untouched("movie", "no grant with detection")
        assert (
            el("object").text == e["asset"]
            and "VEIL video detected" in el("status").text
        )
        el("disable").click()
        wait(lambda: not hosts(d))
        print(
            name,
            "recognized without a grant, no key lookup, opt-in site permission released",
            flush=True,
        )

    def ordinary():
        # A separate, unprotected test card is served through every approved
        # player. Check the host's own seek, subtitles and decoded audio.
        surfaces = ["ordinary", "ordinary-hls"] + [
            "library-plain" + str(i + 1) for i in range(len(e["stock"]))
        ]
        for what in surfaces:
            before = action("stats")
            address, bounds, _, _, _ = visit(what)
            frames_seen = 0
            for target, cue in (
                (1.5, "River crossing"),
                (12.1, "Over the ridge"),
                (4.1, "River crossing"),
            ):
                if frames_seen:
                    js(
                        "document.querySelector('video').currentTime=arguments[0]",
                        target,
                    )

                def check(target=target, cue=cue):
                    return js(
                        """const v=document.querySelector('video'),r=v.getBoundingClientRect();
                        const text=arguments[1];
                        const caption=document.body.innerText.includes(text) ||
                          [...v.textTracks].some(t=>t.mode==='showing' && [...(t.activeCues||[])].some(c=>c.text.includes(text)));
                        return v.currentTime>arguments[0] && v.currentTime<arguments[0]+4 &&
                          !v.paused && !v.seeking && !v.ended && !v.muted && v.volume>0 &&
                          (v.mozHasAudio || v.webkitAudioDecodedByteCount>0) && caption &&
                          !frames.length && v.videoWidth===1920 && !v.style.display &&
                          getComputedStyle(v).opacity==='1' && v.controls===arguments[3] &&
                          [r.x,r.y,r.width,r.height].every((x,i)=>x===arguments[2][i]) &&
                          v.getVideoPlaybackQuality().totalVideoFrames>arguments[4] &&
                          v.getVideoPlaybackQuality().totalVideoFrames""",
                        target,
                        cue,
                        bounds,
                        what == "ordinary",
                        frames_seen,
                    )

                try:
                    frames_seen = wait(check, 8)
                except Exception:
                    print(
                        name,
                        what,
                        "ordinary test card",
                        js("""
                      const v=document.querySelector('video');
                      return [v.currentTime,v.paused,v.muted,v.volume,v.mozHasAudio,v.webkitAudioDecodedByteCount,
                          v.videoWidth,v.controls,v.style.display,getComputedStyle(v).opacity,frames.length,
                          [...v.textTracks].map(t=>[t.mode,t.activeCues?.length])]"""),
                        flush=True,
                    )
                    raise
                assert d.current_url == address and action("stats") == before
            close()
            print(
                name,
                what,
                "PASS ordinary title, audio, both cues and seeks, no issuer requests",
                flush=True,
            )
        untouched("multiple", "ambiguous")

    def live(what, revoke, *, offline_key=False):
        before = action("stats")
        address, bounds, start, playing, duration = visit(what)
        clock = what != "movie"
        # Observe the real composite before switching to privileged frame context.
        # Detect the first successful color sample, separate from stage/commit.
        gesture = False
        last = start
        cutoff = time.monotonic() + (65 if e["sustained"] else 15)
        while time.monotonic() < cutoff:
            if not js("""const v=document.querySelector('video'),w=v?.nextElementSibling;
                    return w?.matches('div') && w.getBoundingClientRect().width>0"""):
                last = time.time() * 1000
                time.sleep(0.035)
                continue
            ok, scores, stamp, first = picture(d, bounds, True)
            if ok:
                break
            last = stamp
            if clock and not gesture:
                surface()
                if el("start").is_displayed():
                    el("start").click()
                    gesture = True
                d.switch_to.default_content()
        else:
            print(
                "No visible image",
                what,
                action("stats"),
                js(
                    "const v=document.querySelector('video');return [v?.currentTime,v?.readyState,v?.ended,frames.length]"
                ),
                flush=True,
            )
            switch(vault)
            print("Player status", el("status").text[:95], flush=True)
            raise AssertionError("No restored image")
        assert d.current_url == address and set(d.window_handles) == handles
        actual = js("""const v=document.querySelector('video'),s=v.nextElementSibling,r=s.getBoundingClientRect();
            let readable=false;try{readable=!!frames[0].document}catch{}
            return !readable && !s.shadowRoot && !document.querySelector('iframe') &&
                   !window.deliveries && [r.x,r.y,r.width,r.height]""")
        assert actual == bounds, (actual, bounds)
        assert not any(
            k in d.page_source
            for k in [
                password,
                e["issuer"],
                e["store"],
                e["code"],
                e["asset"],
                "ODRK2.",
                "#odrm=",
                "Marker on the ",
            ]
        )
        assert js(
            """return performance.getEntriesByType('resource').every(r=>
            !r.name.startsWith(arguments[0])&&!r.name.startsWith(arguments[1]))""",
            e["issuer"],
            e["store"],
        )
        host_time = js("return document.querySelector('video').currentTime")
        delivery = None
        carrier_end = None
        surface()
        assert js(
            """const v=document.querySelector('video'),r=v.getBoundingClientRect();
            return v.videoWidth===1280 && v.controls===arguments[0] && r.x===0 && r.y===0 &&
                Math.abs(r.width-arguments[1])<=.5 && Math.abs(r.height-arguments[2])<=.5""",
            not clock,
            *bounds[2:],
        )
        startPosition = js("return document.querySelector('video').currentTime")
        assert startPosition < 1.8
        wait(
            lambda: js("return !document.querySelector('video').paused")
            or (clock and el("start").is_displayed())
            or not clock
        )
        if js("return document.querySelector('video').paused"):
            if clock:
                el("start").click()
            else:
                js("document.querySelector('video').focus()")
                d.switch_to.active_element.send_keys(Keys.SPACE)
            gesture = True
        wait(
            lambda: js(
                "const v=document.querySelector('video');return !v.paused && !v.muted && v.currentTime>.25"
            )
        )
        js("""const v=document.querySelector('video'),ctx=new AudioContext(),m=ctx.createAnalyser(),g=ctx.createGain();
            g.gain.value=0;ctx.createMediaElementSource(v).connect(m);m.connect(g);g.connect(ctx.destination);
            window.tone=()=>{const a=new Float32Array(m.fftSize);m.getFloatTimeDomainData(a);return a.some(x=>Math.abs(x)>.002)}
            window.frequency=()=>{
              const a=new Float32Array(m.frequencyBinCount);m.getFloatFrequencyData(a);
              const peak=Math.max(...a);
              return Number.isFinite(peak) ? Math.round(a.indexOf(peak)*ctx.sampleRate/m.fftSize) : 0
            };
            window.continuity={waiting:0,stalled:0,ended:0};
            for(const kind in continuity)v.addEventListener(kind,()=>continuity[kind]++);
            ctx.resume()""")
        wait(lambda: js("return tone() && Math.abs(frequency()-440)<17"), 7)
        frequency = js("return frequency()")
        continuity = None
        if e["sustained"]:
            wait(
                lambda: js(
                    "return document.querySelector('video').currentTime>10.5 && tone()"
                ),
                20,
            )
        if e["sustained"] and what == "movie":
            WebDriverWait(d, 75, poll_frequency=0.75).until(
                lambda _: js("return document.querySelector('video').ended")
            )
            continuity = js("""const v=document.querySelector('video'),q=v.getVideoPlaybackQuality()
                return {...continuity,time:v.currentTime,frames:q.totalVideoFrames,dropped:q.droppedVideoFrames}""")
            assert continuity["ended"] == 1 and abs(continuity["time"] - duration) < 0.2
            assert continuity["frames"] >= 660 and continuity["stalled"] == 0
            print(name, "natural end", continuity, flush=True)
        if clock and e["sustained"]:
            assert js(
                "return document.querySelector('video').textTracks[0]?.activeCues[0]?.text==='Marker on the right'"
            )
            privateTime = js("return document.querySelector('video').currentTime")
            d.switch_to.default_content()
            assert (
                abs(
                    js("return document.querySelector('video').currentTime")
                    - privateTime
                )
                < 0.65
            )
            surface()
        if e["sustained"] and what in ("movie", "adaptive"):
            # The underlying, silent carrier and the restored track have
            # different clocks. Observe the actual host end before seeking.
            if what == "adaptive":
                wait(
                    lambda: js(
                        "return document.querySelector('video').currentTime>65 && tone()"
                    ),
                    66,
                )
            d.switch_to.default_content()
            carrier_end = round(
                wait(lambda: js("return window.carrierEnded"), 9) - start
            )
            assert first - start < carrier_end
            if what == "adaptive":
                # Only the synthetic fixture uses this local CDN. Collect
                # browser response-end times for the first complete delivery
                # of each fMP4 segment, including prefetches before Play.
                times = js(
                    """
                    const ends = new Map();
                    for (const r of performance.getEntriesByType('resource')) {
                      const u = new URL(r.name);
                      if (u.origin!==arguments[0] || !/^[/]piece[0-9]{4}[.]m4s$/.test(u.pathname)
                          || !r.responseEnd || ends.has(u.pathname)) continue;
                      ends.set(u.pathname, performance.timeOrigin + r.responseEnd);
                    }
                    return [...ends.values()];
                """,
                    e["cdn"],
                )
                assert len(times) == e["segments"] and 0 < sum(
                    t <= first for t in times
                ) < len(times)
                delivery = {
                    "segments": len(times),
                    "segmentsAtPicture": sum(t <= first for t in times),
                    "lastSegmentMs": round(max(times) - start),
                }
                assert first - start < delivery["lastSegmentMs"] <= carrier_end
                print(
                    name,
                    "HLS delivery",
                    delivery,
                    "host ended ms",
                    carrier_end,
                    flush=True,
                )
            surface()
        if revoke:
            action("revoke")
        marker = []
        for t in (52.4, 2.5) if e["sustained"] else (7.3, 2.5):
            if clock:
                d.switch_to.default_content()
                assert d.current_url == address
                js("document.querySelector('video').currentTime=arguments[0]", t)
                if what == "adaptive" and js(
                    "return document.querySelector('video').paused"
                ):
                    el("play").click()
                surface()
            else:
                js("document.querySelector('video').currentTime=arguments[0]", t)
            if continuity and js("return document.querySelector('video').paused"):
                js("document.querySelector('video').focus()")
                d.switch_to.active_element.send_keys(Keys.SPACE)
            cue = "Marker on the right" if t > 6 else "Marker on the left"
            wait(
                lambda: js(
                    """const v=document.querySelector('video'),track=v.textTracks[0];
               return !v.paused && !v.seeking && v.currentTime>arguments[0]+.1 && v.currentTime<arguments[0]+2 &&
               tone() && track?.mode==='showing' && track.activeCues?.[0]?.text===arguments[1]""",
                    t,
                    cue,
                ),
                10,
            )
            marker.append(
                js("""const v=document.querySelector('video'),c=document.createElement('canvas');
                c.width=1280;c.height=1;const ctx=c.getContext('2d');ctx.drawImage(v,0,486,1280,1,0,0,1280,1);
                const pix=ctx.getImageData(0,0,1280,1).data;let sum=0,n=0;
                for(let i=0;i<1280;i++)if(pix[i*4]>210&&pix[i*4+1]>210&&pix[i*4+2]>210){sum+=i;n++}
                return n ? Math.round(sum/n) : -1""")
            )
        assert marker[0] > marker[1] + 200 and marker[1] >= 0
        d.switch_to.default_content()
        assert d.current_url == address
        after = action("stats")
        if offline_key:
            assert after == before
        else:
            assert (
                after["challenge"] == before.get("challenge", 0) + 1
                and after["issue"] == before.get("issue", 0) + 1
            )
        assert after["reads"] == after["leaks"] == 0
        switch(vault)
        metrics = js("""const p=document.querySelector('#frame-proof');
            return p && {proof:p.textContent,marks:Object.fromEntries(['begin','received','verified','placed'].map(k=>
            [k,performance.timeOrigin+performance.getEntriesByName('veil-grid-'+k).at(-1).startTime]))}""")
        assert metrics and all(
            e["proof"][k] in metrics["proof"] for k in ("object", "original")
        )
        marks = {k: round(x - start) for k, x in metrics["marks"].items()}
        assert (
            marks["begin"] < marks["received"] <= marks["verified"]
            and marks["placed"] <= first - start + 40
        )
        assert first - start < duration * 1000
        if e["sustained"]:
            assert first - start < marks["received"]
        print(
            "EVIDENCE",
            json.dumps(
                dict(
                    browser=name,
                    version=d.capabilities["browserVersion"],
                    surface=what,
                    bounds=bounds,
                    unchangedURL=True,
                    gesture=gesture,
                    hostPlayMs=round(playing - start),
                    firstPictureMs=round(first - start),
                    lastMissMs=round(last - start),
                    carrierAtPicture=round(host_time, 3),
                    carrierEndedMs=carrier_end,
                    hlsDelivery=delivery,
                    duration=round(duration, 3),
                    scores=scores,
                    marksMs=marks,
                    motion=marker,
                    firstClearSecond=round(startPosition, 3),
                    toneHz=frequency,
                    continuity=continuity,
                    direct=True,
                    audio=True,
                    captions=True,
                    seek=True,
                    activeAfterRevoke=revoke,
                    offlineKey=offline_key,
                )
            ),
            flush=True,
        )
        switch(web)
        close()

    cases = ("movie", "adaptive") + tuple(
        "library" + str(i + 1) for i in range(len(e["stock"]))
    )
    if mode == "clean":
        assert not hosts(d)
        for what in cases:
            untouched(what, "no grant")
        detect_only()
        return
    if mode == "enroll":
        assert not hosts(d)
        before = action("stats")
        el("pass").send_keys(password)
        el("confirm").send_keys(password)
        el("deviceInvite").send_keys(e["code"])
        assert e["issuer"] in el("deviceJoin").text and all(
            s in el("deviceNote").text for s in [e["issuer"], *e["sites"]]
        )
        if e["unlinked"]:
            assert (
                "no storage address" in el("deviceNote").text
                and e["store"] not in el("deviceNote").text
            )
        else:
            assert e["store"] in el("deviceNote").text
        assert not hosts(d) and before == action("stats")
        el("deviceJoin").click()
        approve(d, name)
        try:
            wait(lambda: "Grant saved" in el("deviceNote").text, 25)
        except Exception:
            print("Enrollment status", el("deviceNote").text[:88], flush=True)
            raise
        assert (
            not el("deviceInvite").get_property("value")
            and e["code"] not in d.page_source
        )
        assert action("stats") == {"enroll": 1, "reads": 0, "leaks": 0}
        assert hosts(d) == permission
        print(
            name,
            "one invitation, review then trust, exact hosts, no pairing or lookup",
            flush=True,
        )
        el("lock").click()
        untouched("movie", "locked")
        assert el("object").text == e["asset"] and "unlock" in el("status").text.lower()
        return
    assert hosts(d) == permission
    assert not el("confirm").is_displayed()
    el("pass").send_keys(password)
    el("unlock").click()
    wait(lambda: el("lock").is_displayed())
    assert action("stats") == {"enroll": 1, "reads": 0, "leaks": 0}
    print(name, "saved grant after browser restart", flush=True)
    ordinary()
    untouched("different", "unrelated asset")
    assert el("object").text == e["other"]
    untouched("peer", "unapproved port on same host")
    assert el("object").text == e["other"]
    action("offline")
    untouched("movie", "offline")
    action("online")
    for what in cases:
        live(what, what == cases[-1])
    for what in cases:
        untouched(what, "revoked")
    # Exercise Chrome/Firefox's actual permission removal notification.
    assert js(
        """return (globalThis.browser??chrome).permissions.remove({origins:[arguments[0]]})""",
        "https://" + urlsplit(e["web"]).hostname + "/*",
    )
    wait(
        lambda: js(
            """const site=arguments[0],api=globalThis.browser??chrome;
        return Promise.all([api.storage.local.get('enabled'),api.scripting.getRegisteredContentScripts()])
          .then(([store,scripts])=>!store.enabled?.[site] && !scripts.some(s=>
             s.matches.includes("https://"+new URL(site).hostname+"/*")))""",
            e["web"],
        )
    )
    untouched("movie", "browser permission withdrawn")
    el("deviceForget").click()
    WebDriverWait(d, 5).until(lambda drv: drv.switch_to.alert).accept()
    wait(lambda: "forgotten" in el("deviceNote").text and not hosts(d))
    assert js("""return (globalThis.browser??chrome).storage.local.get(['frameSites','enabled']).then(v=>
               !Object.keys(v.frameSites||{}).length&&!Object.keys(v.enabled||{}).length)""")
    print(
        name,
        "PASS active session after revoke, new sessions denied, device and permissions removed",
        action("stats"),
        flush=True,
    )


    if key_file is not None:
        # The same authorized synthetic carrier can still be opened with an
        # independently held viewing key. Exercise the real Shared access field.
        before = action("stats")
        select_source()
        el("deviceInvite").send_keys(key_file.read_text().strip())
        assert el("deviceJoin").text == "Save key and enable " + e["web"]
        assert "Offline viewing key" in el("deviceNote").text and not hosts(d)
        el("deviceJoin").click()
        approve(d, name)
        wait(lambda: "Viewing key saved" in el("deviceNote").text)
        assert not el("deviceInvite").get_property("value")
        assert hosts(d) == {"https://" + urlsplit(e["web"]).hostname + "/*"}
        live("movie", False, offline_key=True)
        assert action("stats") == before
        el("lock").click()
        untouched("movie", "locked after manual key")
        print(name, "PASS viewing key in original position without issuer or store requests", flush=True)


def run(name, binary, packages, root, ca, entry, action, key_file=None):
    password = secrets.token_urlsafe(22)
    refs = {}
    permission = {
        "https://" + urlsplit(x).hostname + "/*"
        for x in [entry["issuer"], *entry["sites"]]
    }
    for mode in ("clean", "enroll", "recipient"):
        profile = root / ("control" if mode == "clean" else "recipient")
        with client(name, binary, packages, profile, ca) as (d, web, vault):
            player(d, name, web, vault, entry, action, refs, mode, permission, password, key_file)
