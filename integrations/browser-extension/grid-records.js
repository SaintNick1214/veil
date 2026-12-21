'use strict';
// One timeline is already playing in a visible, opt-in
// HTML video. We accept transport rows on the existing private Port. The
// host gets no media requests and never receives an unwrapped record.
function receiveGridRecords({id,tabId,grid},signal,onProgress) {
  signal.throwIfAborted();
  const mainWidth=grid.step===8 ? 4038 : grid.step===24 ? 438 : 0;
  const size=grid.size;
  if (!mainWidth || !isID(id) || !Number.isSafeInteger(size) ||
      size<=2*24*4038 || size>8*1024*1024 ||
      grid.blocks!==Math.ceil((size+16)/(24*mainWidth)) ||
      !/^[a-f0-9-]{36}$/.test(grid.tag) || grid.progressive!==true) throw Error();
  // Store only the finite ciphertext for backward seeks. Each channel
  // proposes a contiguous prefix. Never concatenate unrelated candidates.
  function layer(width,label) {
    const stride=24*width, count=Math.ceil((size+16)/stride);
    return {label,stride,count,seen:new Set(),next:0,buffer:new Uint8Array(stride*count)};
  }
  const main=layer(mainWidth,grid.step===24?'base':'single');
  const fine=grid.step===24 ? layer(4038,'fine') : null;
  let chosen=null,available=0,closed=false,complete=false;
  const waiting=new Set();
  const port=api.tabs.connect(tabId,{name:'grid-'+grid.tag,frameId:0});
  const timeout=setTimeout(failed,200000);
  function disconnect() {
    clearTimeout(timeout);
    port.onDisconnect.removeListener(failed);
    port.onMessage.removeListener(receive);
    port.disconnect();
  }
  function failed() {
    if (closed) return;
    closed=true;
    if (!complete) disconnect();
    signal.removeEventListener('abort',failed);
    main.buffer.fill(0);
    fine?.buffer.fill(0);
    for (const waiter of waiting) waiter.reject(new GridReadError('Incomplete Grid. Replay the visible video from the beginning.'));
    waiting.clear();
  }
  function read(start,end) {
    signal.throwIfAborted();
    if (closed || !Number.isSafeInteger(start) || !Number.isSafeInteger(end) ||
        start<0 || end<=start || end>size || waiting.size>=4) throw new GridReadError('Grid input closed.');
    if (end<=available) return chosen.buffer.subarray(16+start,16+end);
    return new Promise((resolve,reject)=>waiting.add({start,end,resolve,reject}));
  }
  function receive(packet) {
    if (closed || complete) return;
    try {
      if (packet?.ready) return;
      const {body,index}=packet;
      const channel=packet.fine ? fine : main;
      if (!channel || !Number.isSafeInteger(index) || index<0 || index>=channel.count ||
          channel.seen.has(index) || typeof body!=='string' ||
          body.length!==4*Math.ceil(channel.stride/3)) return failed();
      const data=Uint8Array.from(atob(body),x=>x.charCodeAt(0));
      if (data.length!==channel.stride) return failed();
      channel.buffer.set(data,index*channel.stride);
      channel.seen.add(index);
      if (index!==channel.next) return;
      while (channel.seen.has(channel.next)) channel.next++;
      const end=Math.min(size,channel.next*channel.stride-16);
      if (end<=available) return;
      const h=new DataView(channel.buffer.buffer);
      if (h.getUint32(0)!==0x5645494c || h.getUint32(4)!==0x47423031 ||
          h.getUint32(8)!==0 || h.getUint32(12)!==size ||
          (end===size && channel.buffer.subarray(size+16).some(Boolean))) return failed();
      if (chosen && chosen!==channel) {
        for (let n=0;n<available+16;n++) if (channel.buffer[n]!==chosen.buffer[n]) return failed();
      }
      chosen=channel;
      available=end;
      for (const w of waiting) {
        if (w.end>available) continue;
        waiting.delete(w);
        w.resolve(chosen.buffer.subarray(16+w.start,16+w.end));
      }
      onProgress(available,size,channel.label);
      if (available===size) {
        complete=true;
        disconnect();
      }
    } catch {failed();}
  }
  port.onMessage.addListener(receive);
  port.onDisconnect.addListener(failed);
  signal.addEventListener('abort',failed,{once:true});
  return {size,read};
}

async function streamRendered(placement,signal,access) {
  const {origin,id}=placement;
  const config = await mediaConfig(VEIL_SURFACE,origin);
  if (!config?.rendered || !config.progressive ||
      !config.surfaces[origin]?.includes(origin)) throw Error();
  let available=0,channel='',placed=false;
  const started=performance.now();
  const proof=document.createElement('details');
  proof.id='frame-progress';
  proof.style.overflowWrap='anywhere';
  const summary=document.createElement('summary'),progress=document.createElement('p');
  const digests=document.createTextNode('');
  proof.append(summary,progress,digests);
  $('status').after(proof);
  signal.addEventListener('abort',()=>proof.remove(),{once:true});
  const source=receiveGridRecords(placement,signal,(arrived,size,label)=>{
    available=arrived;
    channel=label;
    if (arrived===size) performance.mark('veil-grid-received');
    progress.textContent='Recovered '+arrived+' of '+size+' encrypted bytes from visible frames.';
  });
  summary.textContent='Verifying the first records…';
  const output=await ByteWatch.prepareGridStream(id,source,access.key,signal);
  access.key=null;
  signal.throwIfAborted();
  summary.textContent='First record verified. Checking the rest of the movie…';
  const finish=async()=>{
    const original=await output.verify();
    const object=await source.read(0,source.size);
    const encrypted=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',object)),
      x=>x.toString(16).padStart(2,'0')).join('');
    signal.throwIfAborted();
    summary.textContent='Verified from visible frames · '+channel+' layer';
    digests.textContent='Encrypted SHA-256 '+encrypted+' · Video SHA-256 '+original;
    performance.mark('veil-grid-verified');
    proof.id='frame-proof';
    proof.dataset.completeBeforePlacement=String(!placed);
    proof.dataset.completeMs=String(Math.round(performance.now()-started));
  };
  // Continue authenticating in sequence even if the owner seeks past a
  // damaged record. Abort and remove the private player on any failure.
  output.authenticated=finish().then(()=>true,error=>{
    if (!signal.aborted) fail(error instanceof GridReadError ? error.message :
      'Authentication failed. The private player closed.');
    return false;
  });
  if (!await Vault.current() || !(await sites())[origin]) throw Error();
  signal.throwIfAborted();
  await showAtSource(placement,output,signal,()=>{
    if (!signal.aborted) fail('The private streaming session closed.');
  },statusText);
  signal.throwIfAborted();
  performance.mark('veil-grid-placed');
  placed=true;
  proof.dataset.placementMs=String(Math.round(performance.now()-started));
  proof.dataset.bytesAtPlacement=String(available);
  proof.dataset.total=String(source.size);
}
