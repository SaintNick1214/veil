'use strict';
// One timeline is already playing in a visible, opt-in
// HTML video. We accept transport rows on the existing private Port. The
// host gets no media requests and never receives an unwrapped record.
function receiveGridRecords({id,tabId,grid},signal,onProgress) {
  signal.throwIfAborted();
  const mainWidth=grid.step===8 ? 4038 : grid.step===24 ? 438 : 0;
  const size=grid.size;
  if (!mainWidth || !isID(id) || !Number.isSafeInteger(size) ||
      size<=2*24*4038 || size>0xffffffff ||
      grid.blocks!==Math.ceil((size+16)/(24*mainWidth)) ||
      !/^[a-f0-9-]{36}$/.test(grid.tag) || grid.progressive!==true) throw Error();
  // Store only the finite ciphertext for backward seeks. Each channel
  // proposes a contiguous prefix. Never concatenate unrelated candidates.
  function layer(width,label) {
    const stride=24*width, count=Math.ceil((size+16)/stride);
    // The size hint is untrusted until the ODRB manifest authenticates.
    // Allocate only groups the browser actually delivered.
    return {label,stride,count,parts:new Map(),next:0};
  }
  const main=layer(mainWidth,grid.step===24?'base':'single');
  const fine=grid.step===24 ? layer(4038,'fine') : null;
  let chosen=null,available=0,closed=false,complete=false;
  const waiting=new Set();
  const port=api.tabs.connect(tabId,{name:'grid-'+grid.tag,frameId:0});
  let compared=0;
  const scratch=new Set();
  function range(channel,start,end,track=false) {
    const {stride,parts}=channel;
    const first=Math.floor(start/stride);
    if(Math.floor((end-1)/stride)===first)return parts.get(first).subarray(start-first*stride,end-first*stride);
    const output=new Uint8Array(end-start);
    let cursor=start;
    while(cursor<end) {
      const index=Math.floor(cursor/stride),skip=cursor-index*stride;
      const part=parts.get(index).subarray(skip,Math.min(stride,end-index*stride));
      output.set(part,cursor-start);
      cursor+=part.length;
    }
    if(track) {
      if(scratch.size>=32)for(const ref of scratch)if(!ref.deref())scratch.delete(ref);
      scratch.add(new WeakRef(output));
    }
    return output;
  }
  function clearLayer(channel) {
    if(!channel)return;
    for(const data of channel.parts.values())data.fill(0);
    channel.parts.clear();
  }
  function disconnect() {
    port.onDisconnect.removeListener(failed);
    port.onMessage.removeListener(receive);
    port.disconnect();
  }
  function failed() {
    if (closed) return;
    closed=true;
    if (!complete) disconnect();
    signal.removeEventListener('abort',failed);
    clearLayer(main);
    clearLayer(fine);
    for(const ref of scratch)ref.deref()?.fill(0);
    scratch.clear();
    for (const waiter of waiting) waiter.reject(new GridReadError('Incomplete Grid. Replay the visible video from the beginning.'));
    waiting.clear();
  }
  function read(start,end) {
    signal.throwIfAborted();
    if (closed || !Number.isSafeInteger(start) || !Number.isSafeInteger(end) ||
        start<0 || end<=start || end>size) throw new GridReadError('Grid input closed.');
    if (end<=available) return range(chosen,16+start,16+end,true);
    return new Promise((resolve,reject)=>waiting.add({start,end,resolve,reject}));
  }
  function receive(packet) {
    if (closed || complete) return;
    try {
      if (packet?.ready) return;
      const {body,index}=packet;
      const channel=packet.fine ? fine : main;
      if (!channel || !Number.isSafeInteger(index) || index<0 || index>=channel.count ||
          channel.parts.has(index) || typeof body!=='string' ||
          body.length!==4*Math.ceil(channel.stride/3)) return failed();
      const data=Uint8Array.from(atob(body),x=>x.charCodeAt(0));
      if (data.length!==channel.stride) return failed();
      channel.parts.set(index,data);
      if (index!==channel.next) return;
      while (channel.parts.has(channel.next)) channel.next++;
      const end=Math.min(size,channel.next*channel.stride-16);
      if (end<=available) return;
      const h=new DataView(channel.parts.get(0).buffer);
      if (h.getUint32(0)!==0x5645494c || h.getUint32(4)!==0x47423031 ||
          h.getUint32(8)!==0 || h.getUint32(12)!==size ||
          (end===size && channel.parts.get(channel.count-1).subarray(size+16-(channel.count-1)*channel.stride).some(Boolean))) return failed();
      if (chosen && chosen!==channel) {
        // Compare only newly overlapping ciphertext, in bounded slices.
        while (compared<available+16) {
          const stop=Math.min(available+16,compared+65536);
          const a=range(chosen,compared,stop),b=range(channel,compared,stop);
          for(let n=0;n<a.length;n++)if(a[n]!==b[n])return failed();
          compared=stop;
        }
      }
      chosen=channel;
      available=end;
      for (const w of waiting) {
        if (w.end>available) continue;
        waiting.delete(w);
        w.resolve(range(chosen,16+w.start,16+w.end,true));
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
    const {sha256}=await import('./sha2.js');
    const digest=sha256.create();
    for(let start=0;start<source.size;start+=262144) {
      signal.throwIfAborted();
      digest.update(await source.read(start,Math.min(source.size,start+262144)));
    }
    const encrypted=Array.from(digest.digest(),x=>x.toString(16).padStart(2,'0')).join('');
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
  if (!await Vault.current() || !await siteEnabled(origin)) throw Error();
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
