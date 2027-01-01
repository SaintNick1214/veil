'use strict';
// Sample one visible, unprotected video through the browser’s normal canvas API.
// This isolated world receives no keys, invites, plaintext, URLs or grants.
function startGridObserver(config, signal, report, rescan) {
  const math = Math;
  const api = globalThis.browser ?? chrome;
  const {valid, erasures} = globalThis.veilGridRows;
  // The current Grid envelope has a zero high word and a uint32 byte length.
  const limit = config.progressive ? 0xffffffff : 8 * 1024 * 1024;
  const layouts = [
    {step:8, width:4038, frames:26},
    {step:24, width:438, frames:34},
  ];
  const blocked = new WeakSet();
  let current;
  const authorized = config.rendered && config.surfaces[location.origin]?.includes(location.origin) &&
    (config.standard ? /^https?:$/.test(location.protocol) :
      location.hostname === '127.0.0.1' && isSecureContext) && window.top === window;
  if (!authorized) return {match:()=>null,pending:()=>true};

  // The player and controls stay put. The private iframe follows the video's
  // measured rectangle even when the host adds letterboxing or side panels.
  function clockLayout(video) {
    return !!video.parentElement && ['static','relative','absolute','fixed'].includes(getComputedStyle(video).position);
  }
  // Ignore all query parameters, including any private host playback
  // tokens. Never retain a signed locator or send a path to the extension.
  const localSource=v=>v.currentSrc.split(/[?#]/,1)[0];
  function eligible(video) {
    if (!video || !video.isConnected || (!video.controls && !clockLayout(video)) || !video.currentSrc ||
        video.srcObject || video.mediaKeys || video.webkitKeys || blocked.has(video) || video.error ||
        video.closest('.ad-showing,.ad-interrupting') ||
        document.hidden || document.pictureInPictureElement === video ||
        video.closest('[hidden]') || video.readyState < 2 || !Number.isFinite(video.duration) ||
        video.duration <= 0 || !video.videoWidth || !video.videoHeight ||
        (video.checkVisibility && !video.checkVisibility({visibilityProperty:true,opacityProperty:true}))) return false;
    let source;
    try { source = new URL(localSource(video)); } catch { return false; }
    // Cross-origin frames must already be readable by ordinary canvas.
    // Never request a stream or change a video's CORS settings.
    if (![location.protocol,'https:','blob:'].includes(source.protocol) || source.username || source.password ||
        (!config.standard && source.origin !== location.origin)) return false;
    const rect = video.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0 && rect.right > 0 && rect.bottom > 0 &&
      rect.left < innerWidth && rect.top < innerHeight;
  }
  function single() {
    const visible = [...document.querySelectorAll('video')].filter(eligible);
    if (current?.notified && visible.includes(current.video)) return current.video;
    if (visible.length === 1) return visible[0];
    const moving=visible.filter(v=>!v.paused&&!v.ended);
    const area=v=>{const r=v.getBoundingClientRect();return r.width*r.height;};
    moving.sort((a,b)=>area(b)-area(a));
    return moving.length && (!moving[1] || area(moving[0])>area(moving[1])) ? moving[0] : null;
  }
  function match() {
    const s = current;
    return s?.notified && s.route === location.href && single() === s.video && localSource(s.video) === s.src ?
      {id:s.id,video:s.video,grid:s.grid,clock:!s.video.controls} : null;
  }
  // A restart or a late first frame can skip the public prefix. Later
  // rows identify the format only. They cannot supply an asset or a key.
  function missingPrefix(video = null) {
    const s=current;
    return !!(s?.advanced && (!video || video === s.video) && !s.grid && !s.notified && !s.stopped &&
      s.route===location.href && !s.video.seeking && single()===s.video &&
      localSource(s.video)===s.src);
  }
  function panelHint() {
    const s=current;
    return !!(s?.panelHint && !s.layout && !s.stopped && s.route===location.href &&
      !s.video.seeking && single()===s.video && localSource(s.video)===s.src);
  }
  function pending() {
    if (current && !current.layout && current.misses>=12 && !current.soft.suspected()) return false;
    if (current?.notified || (current && !current.stopped)) return true;
    if (current?.stopped) return false;
    // Give loadeddata / playing a chance to inspect the first frames.
    return [...document.querySelectorAll('video')].some(v => !v.mediaKeys &&
      !v.srcObject && !v.error && v.currentSrc && v.readyState < 2 && !blocked.has(v));
  }
  function finish(s) {
    clearTimeout(s.timer);
    if (s.frame !== undefined) s.video.cancelVideoFrameCallback(s.frame);
    if(!s.stopped && (s.notified || s.layout)) progress(s,s.earlyReady||s.completed.size===s.blocks?'received':'stopped',true);
    s.stopped = true;
    s.groups.clear();
    s.fine.clear();
    s.soft.clear();
    s.panelReader?.clear();
    s.transcodeReader?.clear();
    s.ctx.canvas.width = 0;
    if (!s.notified) rescan();
  }
  function stop(s, reason = 'closed') {
    if (s !== current || !s) return;
    finish(s);
    s.pending.clear();
    s.early.clear();
    if (s.port) {
      try { s.port.postMessage({error:reason}); } catch {}
      s.port = null;
    }
    current = null;
    report(null);
  }
  function announce(s, bytes) {
    const view = new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
    // VEILGB01, length, ODRB v2 prefix and public object ID. A candidate
    // can select a matching enrollment only. Authentication happens later.
    if (view.getUint32(0) !== 0x5645494c || view.getUint32(4) !== 0x47423031 ||
        view.getUint32(8) !== 0 || view.getUint32(16) !== 0x4f445242 ||
        view.getUint32(20) !== 0x02000000) throw Error();
    const size = view.getUint32(12);
    const blocks = math.ceil((size+16)/(24*s.layout.width));
    // Delivery frame rate and presentation length can change independently.
    // The authenticated record reader verifies lengths before rendering.
    if (size <= 552 || size > limit) throw Error();
    s.blocks = blocks;
    s.id = Array.from(bytes.subarray(24,40), x=>x.toString(16).padStart(2,'0')).join('');
    // randomUUID is unavailable on HTTP. The port tag only correlates
    // local messages and is never used as an authentication credential.
    const tag = Array.from(crypto.getRandomValues(new Uint8Array(18)),
      n => n.toString(16).padStart(2,'0')).join('');
    s.grid = {tag,size,blocks,step:s.layout.step};
    if (s.panels || s.transcode) s.grid.panels=true;
    if (s.transcode) s.grid.transcode=s.transcode;
    if (config.progressive && size>2*24*4038 &&
        (s.video.controls || clockLayout(s.video))) s.grid.progressive=true;
  }
  function notify(s) {
    if (s.notified || !s.grid) return;
    s.notified=true;
    report(s.id);
  }
  function send(s, index, bytes, fine=false) {
    let data = '';
    for (let i=0; i<bytes.length; i+=8192) data += String.fromCharCode(...bytes.subarray(i,i+8192));
    s.port.postMessage({index,body:btoa(data),fine});
  }
  function accept(s, layout, row) {
    const index = new DataView(row.buffer).getUint32(3);
    if (!s.layout) {
      if (index > 3) return;
      s.layout = layout;
      s.blocks = math.ceil((limit+16)/(24*layout.width));
    }
    if (s.layout !== layout || index >= s.blocks || s.completed.has(index)) return;
    // Permit neighbors that finish first. Keep only a bounded amount of
    // untrusted ciphertext while the private player decides whether to open.
    if (!s.port && !s.groups.has(index) && s.groups.size + s.pending.size >= 4) return;
    if (!s.groups.has(index)) s.groups.set(index,new Map());
    const rows = s.groups.get(index);
    const shard = row[7];
    if (rows.has(shard)) return;
    const payload = row.subarray(8,-4);
    rows.set(shard,payload);
    if (!index && !shard && !s.grid) announce(s,payload);
    if (index>0 && rows.size>=6 && !s.grid && !s.advanced && !s.video.paused) {
      s.advanced=true;
      rescan();
    }
    // A player may open a temporary first frame, seek and reload it.
    // Require advancing, distinct, CRC-checked rows before an issuer check.
    if (!index && rows.size>=6 && !s.video.paused) notify(s);
    if (rows.size !== 24) return;
    const data = new Uint8Array(24*layout.width);
    erasures(rows).forEach((part,i)=>data.set(part,i*layout.width));
    if (!index && !s.grid) announce(s,data);
    if (!index) notify(s);
    s.groups.delete(index);
    s.completed.add(index);
    const before=s.prefix;
    while (s.completed.has(s.prefix)) ++s.prefix;
    if (s.prefix>before) s.coveredUntil=s.video.currentTime;
    if (s.port) send(s,index,data);
    else s.pending.set(index,data);
    if (s.completed.size === s.blocks) finish(s);
  }

  // The existing two-layer Grid carries the same object in its fine
  // channel. Use it only when its own header and packet CRC agree.
  function fineRow(s, rgba, coarse) {
    if (s.stopped || s.layout?.step!==24) return;
    const index = new DataView(coarse.buffer).getUint32(3);
    const count = s.grid ? math.ceil((s.grid.size + 16)/(24*4038)) : 1;
    if (index >= count || s.fineDone.has(index)) return;
    let rows=s.fine.get(index);
    if (rows?.has(coarse[7])) return;
    const row=new Uint8Array(4050);
    for (let k=0;k<32400;k++) {
      const tile=math.floor(k/720)*80+math.floor((k%240)/3);
      const bit=(coarse[tile>>3]>>(7-(tile&7)))&1;
      if (rgba[4*k+1]>=(bit ? 212 : 44)) row[k>>3]|=128>>(k&7);
    }
    if (!valid(row,8,count,34) || row[7]!==coarse[7] ||
        new DataView(row.buffer).getUint32(3)!==index) return;
    if (!rows) s.fine.set(index,rows=new Map());
    rows.set(row[7],row.subarray(8,-4));
    if (rows.size!==24) return;
    const data=new Uint8Array(24*4038);
    erasures(rows).forEach((block,i)=>data.set(block,i*4038));
    s.fine.delete(index);
    s.fineDone.add(index);
    if (s.port) send(s,index,data,true);
    else s.early.set(index,data);
    if (s.grid && s.fineDone.size===count) {
      s.earlyReady=true;
      finish(s);
    }
  }

  // In a dual Grid the fine symbols are sometimes padding. Their mean
  // changes the coarse luminance midpoint from ~126 to ~100 in canvas RGB.
  // A downscaled cell can include a neighbour. Try the centre, area mean
  // and a centre-weighted mean. Keep only a row with its original CRC.
  const levels=[126,100,112,94,118,106,132];
  function coarseSamples(rgba,count) {
    const center=new Uint8Array(count),mean=new Uint8Array(count),weighted=new Uint8Array(count);
    for (let bit=0; bit<count; bit++) {
      const start=4*(math.floor(bit/80)*720+3*(bit%80))+1;
      let sum=0;
      for (let dy=0;dy<3;dy++) {
        const j=start+dy*960;
        sum+=rgba[j]+rgba[j+4]+rgba[j+8];
      }
      const c=rgba[start+964];
      center[bit]=c;
      mean[bit]=math.round(sum/9);
      weighted[bit]=math.round((9*c+sum)/18);
    }
    return [center,mean,weighted];
  }
  function header(samples,threshold) {
    let result=0;
    for(let i=0;i<24;i++) result=result*2+Number(samples[i]>=threshold);
    return result;
  }
  function decode(layout,rgba) {
    const total=math.ceil((limit+16)/(24*layout.width));
    if (layout.step===8) {
      const row=new Uint8Array(4050);
      for(let i=0;i<32400;i++) if(rgba[4*i+1]>=126) row[i>>3]|=128>>(i&7);
      return valid(row,8,total,layout.frames) ? row : null;
    }
    const channels=coarseSamples(rgba,3600);
    const row=new Uint8Array(450);
    for (const threshold of levels) {
      for (const samples of channels) {
        if (header(samples,threshold)!==0x4f4418) continue;
        row.fill(0);
        for (let p=0;p<3600;p++) if (samples[p]>=threshold) row[p>>3]|=128>>(p&7);
        if (valid(row,24,total,layout.frames)) return row;
      }
    }
    return null;
  }
  function prefix(layout,first) {
    if (layout.step===8) {
      let head=0;
      for (let i=0;i<24;i++) head=head*2+Number(first[4*i+1]>=126);
      return head===0x4f4408;
    }
    return coarseSamples(first,24).some(samples=>
      levels.some(t=>header(samples,t)===0x4f4418));
  }

  // A stock player may legitimately seek backwards while a progressive
  // carrier is still arriving. Permit only its already recovered prefix.
  // Loading a new source, skipping unseen groups or changing route ends it.
  function bufferedSeek(s) {
    const v=s.video;
    return !!(s.grid?.progressive && s.port && !v.controls && globalThis.veilSlotActive &&
      v.isConnected && !v.mediaKeys && !v.srcObject && !v.error && !document.hidden &&
      s.route===location.href && localSource(v)===s.src && s.prefix>0 &&
      v.currentTime < s.coveredUntil);
  }

  function sample(s){
    const v=s.video,g=s.ctx,canvas=g.canvas;
    const w=v.videoWidth,h=v.videoHeight
    const natural=Number.isInteger(w)&&Number.isInteger(h)&&w>1&&h>1&&w<=480&&h<=270&&(w!==240||h!==135)
    const cw=natural?w:240,ch=natural?h:135
    if(canvas.width!==cw||canvas.height!==ch){canvas.width=cw;canvas.height=ch}
    g.imageSmoothingEnabled=true
    if('imageSmoothingQuality' in g)g.imageSmoothingQuality='high'
    g.drawImage(v,0,0,cw,ch)
    const raw=g.getImageData(0,0,cw,ch).data
    if(!natural)return raw
    // Low-resolution playback can map fewer than two source pixels
    // to a cell. Use bilinear centers even on nearest-only renderers.
    const dst=new Uint8Array(240*135*4)
    try{
      for(let y=0;y<135;y++){
        const py=math.max(0,(y+.5)*h/135-.5),ay=math.floor(py),by=math.min(ay+1,h-1),v=py-ay
        for(let x=0;x<240;x++){
          const px=math.max(0,(x+.5)*w/240-.5),ax=math.floor(px),bx=math.min(ax+1,w-1),u=px-ax
          const a=raw[4*(ay*w+ax)+1]*(1-u)+raw[4*(ay*w+bx)+1]*u
          const b=raw[4*(by*w+ax)+1]*(1-u)+raw[4*(by*w+bx)+1]*u
          dst[4*(y*240+x)+1]=math.round(a*(1-v)+b*v)
        }
      }
      return dst
    }finally{raw.fill(0)}
  }

  function progress(s,event='reading',force=false){
    // Never announce ordinary videos, canvas failures or their dimensions.
    if (config.standard && !s.layout && !s.notified) return;
    const now=performance.now();
    if(!force && s.lastReport && now-s.lastReport<900)return;
    s.lastReport=now;
    const groups=[...s.groups.entries()].slice(-4).map(([n,rows])=>[n,rows.size]);
    api.runtime.sendMessage({type:'veil-frame-progress',event,scanned:s.scanned,
      missingPrefix:!!(s.advanced && !s.grid),
      height:s.video.videoHeight,width:s.video.videoWidth,complete:s.completed.size,
      total:s.grid?.blocks||0,groups}).catch(()=>{});
  }
  function read(s, presented=false) {
    if (s !== current || s.stopped) return;
    const v = s.video;
    // Avoid layout work and frame reads on each callback for ordinary
    // video. New load, seek, visibility and navigation events still reset.
    if (s.misses>=12 && !s.layout && !s.soft.suspected() &&
        s.route===location.href && localSource(v)===s.src &&
        performance.now()-s.probed<900) return;
    if ((v.seeking || (s.seeking && v.readyState<2)) && bufferedSeek(s)) {
      s.seeking=true;
      return;
    }
    s.seeking=false;
    if (s.route !== location.href || single() !== v || localSource(v) !== s.src || v.seeking) return stop(s);
    // A decoded frame can arrive before the media clock or quality
    // counter advances. On a confirmed Transcode Grid use the stamp as
    // the identity. Its inexpensive header also rejects repeated polls.
    const frameReady=s.transcode || (presented && !s.layout);
    if (!frameReady && s.last === v.currentTime) return;
    const count=v.getVideoPlaybackQuality?.().totalVideoFrames;
    // Repeated polls within a displayed frame contain the same data.
    if (!frameReady && count && count===s.lastCount && v.currentTime>=s.last &&
        v.currentTime-s.last<.1) return;
    s.lastCount=count;
    s.last = v.currentTime;
    try {
      // A short initial probe backs off for ordinary playback. This lets
      // a single-page player reuse its element without a new load event.
      s.probed=performance.now();
      if (config.standard && config.progressive && (!s.layout || s.panels)) {
        s.panelReader??=gridPanelReader(v,(row,index)=>{
          // Never accumulate distant, unauthenticated groups behind a
          // gap. Keep the existing pre-connection and erasure limits.
          if (s.stopped || (!s.layout && index>3)) return false;
          if (index>s.prefix+7) throw Error('Missing Panel Grid data.');
          s.panels=true;
          accept(s,layouts[0],row);
          return s.completed.has(index) || s.groups.get(index)?.has(row[7]);
        });
        if (s.panelReader.read()) {
          s.scanned++;
          if (!s.stopped) progress(s);
          return;
        }
      }
      if (config.standard && config.progressive && (!s.layout || s.transcode)) {
        s.transcodeReader??=gridTranscodeReader(v,(row,index,version)=>{
          if (s.stopped || (!s.layout && index>3)) return;
          if (index>s.prefix+7) throw Error('Missing Transcode Grid data.');
          if (s.transcode && s.transcode!==version) throw Error('Changed Grid profile.');
          s.transcode=version;
          accept(s,layouts[0],row);
        },()=>{
          if (!s.transcodeHint) {
            s.transcodeHint=true;
            s.panelHint=true;
            rescan();
          }
        });
        if (s.transcodeReader.read()) {
          s.scanned++;
          if (!s.stopped) progress(s);
          return;
        }
        if (s.transcode) throw Error('Lost Transcode Grid data.');
      }
      const rgba=sample(s);
      try {
        s.scanned++;
        if (config.standard && config.progressive && !s.layout) {
          const hint=!!s.transcodeHint || (v.videoWidth!==1920 || v.videoHeight!==1080 || v.currentTime>.65) &&
            gridPanelHint(rgba);
          if (hint!==!!s.panelHint) {
            s.panelHint=hint;
            rescan();
          }
        }
        for (const layout of s.layout ? [s.layout] : layouts) {
          if (!prefix(layout,rgba) && !(layout.step===24 && s.soft.suspected())) continue;
          const packet=decode(layout,rgba);
          const repaired=layout.step===24 ? s.soft.observe(rgba,packet?[packet]:[]) : null;
          if (packet) {
            accept(s,layout,packet);
            if(layout.step===24 && !s.stopped)fineRow(s,rgba,packet);
          }
          if (repaired && !s.stopped) accept(s,layout,repaired);
          const nearEnd = v.duration - v.currentTime <= .07;
          for (const row of s.soft.drain(nearEnd)) {
            if (s.stopped) break;
            accept(s,layouts[1],row);
          }
          if (packet || repaired || s.stopped) break;
        }
        if (!s.stopped)progress(s);
        if (!s.layout && ++s.misses===12 && !s.soft.suspected()) rescan();
      } finally { rgba.fill(0); }
    } catch (error) {
      // A refused read, unsupported layout or inconsistent header ends
      // sampling for this element. No alternative capture or stream fetch.
      progress(s,error.name==='SecurityError'?'blocked':'unsupported',true);
      blocked.add(v);
      stop(s,'unreadable');
    }
  }

  function start() {
    if (signal.aborted || globalThis.veilSlotActive) return;
    const video = single();
    if (current && (current.route !== location.href || current.video !== video || localSource(video) !== current.src)) stop(current);
    if (current || !video) return;
    const canvas = document.createElement('canvas');
    canvas.width = 240; canvas.height = 135;
    const ctx = canvas.getContext('2d',{willReadFrequently:true,alpha:false});
    if (!ctx) return;
    const s = current = {video,route:location.href,src:localSource(video),ctx,misses:0,prefix:0,groups:new Map(),
      pending:new Map(),completed:new Set(),fine:new Map(),early:new Map(),fineDone:new Set(),
      soft:globalThis.veilGridRepair.temporal(coarseSamples,header), scanned:0, lastReport:0};
    function frame() {
      if (s !== current || s.stopped) return;
      read(s,true);
      if (!s.stopped && typeof video.requestVideoFrameCallback==='function' &&
          (s.layout || s.misses<12 || s.soft.suspected())) {
        s.frame = video.requestVideoFrameCallback(frame);
      } else s.frame = undefined;
    }
    // rVFC is best-effort. Supplement it while identifying or reading a
    // carrier. After the initial probe, ordinary videos sleep between probes.
    function poll() {
      if (s !== current || s.stopped) return;
      if (!video.paused) read(s);
      if (s.stopped) return;
      const ordinary = s.misses >= 12 && !s.layout && !s.soft.suspected();
      if (!ordinary && s.frame === undefined && typeof video.requestVideoFrameCallback==='function')
        s.frame = video.requestVideoFrameCallback(frame);
      s.timer = setTimeout(poll, ordinary ? 950 : video.paused ? 180 : 12);
    }
    frame();
    poll();
  }
  function listen(port) {
    const s = current;
    if (!s?.grid || port.name !== 'grid-'+s.grid.tag || s.port ||
        !fromPlayer(port.sender, api)) return;
    if (s.used || !match() || (s.stopped && !s.earlyReady && s.completed.size !== s.blocks)) {
      port.disconnect();return;
    }
    s.used = true;
    s.port = port;
    port.postMessage({ready:true});
    port.onDisconnect.addListener(()=>{
      if (s.port !== port) return;
      s.port = null;
      if (!s.stopped) finish(s);
      s.pending.clear();
      s.early.clear();
    });
    try {
      for (const [index,bytes] of s.early) send(s,index,bytes,true);
      s.early.clear();
      for (const [index,bytes] of s.pending) send(s,index,bytes);
      s.pending.clear();
    } catch { stop(s); }
  }
  api.runtime.onConnect.addListener(listen);
  const opts = {capture:true,passive:true,signal};
  for (const event of ['loadeddata','canplay','play','playing','seeked','pageshow','resize','scroll'])
    window.addEventListener(event,start,opts);
  for (const event of ['emptied','loadstart','encrypted','error','seeking','ended'])
    window.addEventListener(event, e=>{
      if (e.type === 'encrypted') blocked.add(e.target);
      if (e.type === 'emptied' && !e.target.mediaKeys && !e.target.webkitKeys) blocked.delete(e.target);
      const s=current;
      if (s?.video !== e.target || (globalThis.veilSlotActive && (!s.grid?.progressive || s.stopped))) return;
      if (e.type === 'seeking' && bufferedSeek(s)) {
        s.seeking=true;
        return;
      }
      if (e.type==='ended' && !s.stopped) {
        for (const packet of s.soft.drain(true)) {
          if (s.stopped) break;
          accept(s,layouts[1],packet);
        }
      }
      if (e.type === 'ended' && (s.earlyReady || s.completed.size === s.blocks)) return;
      stop(s, e.type === 'ended' ? 'incomplete' : 'closed');
    },opts);
  document.addEventListener('visibilitychange',()=>{
    if (document.hidden) {
      if (!globalThis.veilSlotActive || (current?.grid?.progressive && !current.stopped)) stop(current);
    } else start();
  },{signal});
  window.addEventListener('pagehide',()=>stop(current),{signal});
  signal.addEventListener('abort',()=>{
    api.runtime.onConnect.removeListener(listen);
    stop(current);
  },{once:true});
  start();
  return {match,pending,missingPrefix,panelHint};
}
