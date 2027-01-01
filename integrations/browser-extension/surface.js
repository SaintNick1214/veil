'use strict';
// This is the only website-embeddable resource. No vault, invite or page messaging.
(() => {
  if (top === self || !/^#[a-f0-9]{64}$/.test(location.hash)) return;
  const ext = globalThis.browser ?? chrome;
  const port = ext.runtime.connect({name:'surface-' + location.hash.slice(1)});
  const video = document.querySelector('video');
  const urls = [], chunks = [[],[]];
  let done = false, total = 0, pending;
  const controller=new AbortController();
  function read(index) {
    return new Promise((resolve,reject)=>{
      if (done || pending) return reject(Error());
      pending={index,resolve,reject};
      port.postMessage({type:'read',index});
    });
  }
  function streamingFailure(err) {
    if (done) return;
    // Report only a bounded failure category within the private extension.
    const category = ['NotSupportedError','QuotaExceededError','InvalidStateError',
      'TypeError','RangeError','CarrierDurationError'].includes(err?.name) ? err.name : 'MediaError';
    controller.abort();
    port.postMessage({type:'stream-failure',category});
  }
  function destroy() {
    if (done) return;
    done = true;
    controller.abort();
    pending?.reject(Error());
    pending=undefined;
    video.pause();
    video.removeAttribute('src');
    video.replaceChildren();
    video.load();
    urls.forEach(url => URL.revokeObjectURL(url));
    chunks.forEach(track => track.length = 0);
    port.disconnect();
  }
  function media(index,type) {
    const url = URL.createObjectURL(new Blob(chunks[index],{type}));
    urls.push(url);
    chunks[index].length = 0;
    return url;
  }
  let captionBytes=0;
  function attachCaptions() {
    const captions = document.createElement('track');
    captions.kind = 'subtitles';
    captions.default = true;
    captions.label = 'Subtitles';
    captions.src = media(1,'text/vtt');
    video.append(captions);
  }
  const playButton = document.getElementById('start');
  // Only advancing playback in our own verified player counts towards
  // vault activity. Never accept keep-alive messages from a website.
  let lastActivity = 0, shown = false;
  video.addEventListener('timeupdate', () => {
    if (done || !shown || video.paused || video.seeking || video.ended) return;
    if (performance.now() - lastActivity >= 5000) {
      lastActivity = performance.now();
      port.postMessage('active-playback');
    }
  });
  let hostControlled = false, requested = false, waiting = false, gridStream = false, refilling = false;
  for (const event of ['playing', 'pause', 'ended']) video.addEventListener(event, () => {
    if (event === 'playing' && !hostControlled) {
      // The native controls can start playback instead of the prompt.
      waiting = false;
      playButton.hidden = true;
    }
    if (shown && !done) port.postMessage(event === 'pause' ? (refilling ? 'refilling' : 'paused') : event);
  });
  playButton.addEventListener('click', async event => {
    if (done || !waiting || !event.isTrusted || playButton.disabled) return;
    playButton.disabled=true;
    try {
      await video.play();
      if (done) return;
      playButton.hidden=true;
      if (hostControlled) port.postMessage('play-accepted');
    } catch {
      playButton.disabled=false;
    }
  });
  function follow(state) {
    if (!hostControlled || !state || !Number.isFinite(state.time) ||
        state.time < 0 || state.time > video.duration + .25 ||
        !Number.isFinite(state.rate) || state.rate < .25 || state.rate > 4 ||
        !Number.isFinite(state.volume) || state.volume < 0 || state.volume > 1) return destroy();
    video.volume=state.volume;
    video.muted=!!state.muted;
    video.playbackRate=state.rate;
    const delta = state.time-video.currentTime;
    // Carry a short optical lead through the end of Panel Grid. Host
    // play, pause, volume, rate and explicit seeks still control playback.
    const independent=gridStream && state.independent===true;
    refilling=independent && state.refilling===true;
    if (independent && state.jump===true && !state.exhausted && Math.abs(delta)>.08)
      video.currentTime=state.time;
    if (independent && (state.exhausted || (video.ended && !state.jump))) return;
    if (!independent && Math.abs(delta)>.35) {
      // A host clock may lead a progressive record by a fraction of a
      // second. Repeated seeks into that gap stall the decoder. Only jump
      // straight back into already buffered samples, or follow a real seek.
      const b=video.buffered;
      let ready=false;
      for (let i=0;i<b.length;i++) if (state.time>=b.start(i) && state.time<b.end(i)) ready=true;
      if (gridStream ? ready || Math.abs(delta)>2 : !video.seeking) video.currentTime=state.time;
    }
    if (waiting) return;
    if (state.paused) {
      if (!video.paused) video.pause();
      requested=false;
    } else if (!requested && video.paused) {
      requested=true;
      video.play().then(()=>{ if (!done) port.postMessage('playing'); },error=>{
        if (!requested || done) return;
        if (error.name!=='NotAllowedError') return destroy();
        // The user must actually interact with the extension frame. Never
        // override the host's permissions policy or change mute preferences.
        waiting=true;
        port.postMessage('play-required');
      });
    }
  }
  port.onDisconnect.addListener(destroy);
  window.addEventListener('pagehide', destroy, {once:true});
  video.addEventListener('error', destroy);
  port.onMessage.addListener(message => {
    if (done) return;
    if (message.type === 'show-play' && waiting) {
      playButton.hidden=false;
    } else if (message.type === 'clock-resumed' && waiting) {
      waiting=false;
      requested=true;
      port.postMessage('playing');
      follow(message.state);
    } else if (message.type === 'record') {
      if (!pending || pending.index!==message.index) return destroy();
      const request=pending;
      pending=undefined;
      request.resolve(Uint8Array.from(atob(message.data), c=>c.charCodeAt(0)));
    } else if (message.type === 'subtitles') {
      if (video.querySelector('track') || typeof message.data!=='string' || message.data.length>174764) return destroy();
      const data=Uint8Array.from(atob(message.data),c=>c.charCodeAt(0));
      captionBytes+=data.length;
      if (!data.length || captionBytes>4*1024*1024) return destroy();
      chunks[1].push(data);
      if (message.last) attachCaptions();
    } else if (message.type === 'piece') {
      const data = Uint8Array.from(atob(message.data), c => c.charCodeAt(0));
      total += data.length;
      if (total > 36*1024*1024 || ![0,1].includes(message.track)) return destroy();
      chunks[message.track].push(data);
      port.postMessage('next');
    } else if (message.type === 'end') {
      if (!['video/mp4','video/webm'].includes(message.mime)) return destroy();
      if (!video.canPlayType(message.mime)) return destroy();
      if (chunks[1].length) attachCaptions();
      const ready=()=>{
        if (done || controller.signal.aborted) return;
        if (message.stream?.grid) {
          // Host playback can pause for a browser Play gesture. Have a
          // playable prefix before handing control to that gesture, even
          // if no further optical record can arrive until playback resumes.
          // Transcode Grid sends adjacent groups together. Aim for two
          // playable quarter-second batches before starting its private clock.
          const target=message.panels ? (message.transcode===true ? .48 : .90) : message.singleLayer ? 3 : .5;
          const needed=Math.min(target,Math.max(0,video.duration-.1));
          if (video.readyState<3 || !video.buffered.length || video.buffered.end(0)<needed) {
            setTimeout(ready,message.panels ? 12 : 50);
            return;
          }
        }
        port.postMessage({type:'ready',duration:video.duration});
      };
      video.addEventListener('loadeddata',ready,{once:true});
      if (message.stream) {
        gridStream=!!message.stream.grid;
        import('./stream.mjs').then(({streamMovie})=>
          streamMovie(video,message.stream,read,controller.signal,urls,streamingFailure,message.panels===true)
        ).catch(streamingFailure);
      } else {
        video.src = media(0,message.mime);
        video.load();
      }
    } else if (message.type === 'clock') {
      follow(message.state);
    } else if (message.type === 'show') {
      shown = true;
      if (message.state) {
        hostControlled=true;
        video.controls=false;
        follow(message.state);
        return;
      }
      // One ordinary attempt, no mute trick, no synthetic user gesture.
      video.play().catch(error => {
        if (done || !video.paused) return;
        // A click on a grid with no clear audio need not grant autoplay
        // to the restored movie in this frame. Ask here, with sound intact.
        if (error.name === 'NotAllowedError') {
          waiting = true;
          playButton.hidden = false;
        }
        port.postMessage('paused');
      });
    }
  });
})();
