'use strict';
// Top-level extension page only. A content script can send candidate
// ciphertext. It never receives a key, clear bytes or a signed locator.
class GridReadError extends Error {}
function observeObject(placement,signal,onProgress) {
  const {grid,id,tabId}=placement;
  const width=grid.step===8 ? 4038 : grid.step===24 ? 438 : 0;
  if (!width || !isID(id) || !Number.isSafeInteger(grid.size) ||
      grid.size<=552 || grid.size>8*1024*1024 ||
      grid.blocks!==Math.ceil((grid.size+16)/(24*width)) ||
      !/^[a-f0-9-]{36}$/.test(grid.tag)) throw Error();
  function layer(width) {
    const stride=24*width;
    const blocks=Math.ceil((grid.size+16)/stride);
    return {stride,blocks,bytes:new Uint8Array(stride*blocks),received:new Set()};
  }
  return new Promise((resolve,reject)=>{
    signal.throwIfAborted();
    const main=layer(width);
    const fine=grid.step===24 ? layer(4038) : null;
    const port=api.tabs.connect(tabId,{name:'grid-'+grid.tag,frameId:0});
    let done=false;
    // End-of-stream, source change, permission loss, lock and disconnect
    // close the request. An ordinary pause has no arbitrary expiry.
    function clear(){
      done=true;
      signal.removeEventListener('abort',failed);
      port.disconnect();
    }
    function failed(){
      if (done) return;
      clear();
      main.bytes.fill(0);
      fine?.bytes.fill(0);
      reject(new GridReadError('Received '+main.received.size+' of '+grid.blocks+' verified groups. Keep the original video visible and play it from the beginning.'));
    }
    port.onDisconnect.addListener(failed);
    signal.addEventListener('abort',failed,{once:true});
    port.onMessage.addListener(packet=>{
      if (done) return;
      try {
        if (packet?.ready) { onProgress(0,grid.blocks); return; }
        const {index,body}=packet;
        const channel=packet.fine ? fine : main;
        if (!channel) return failed();
        const {stride,blocks,bytes:framed,received}=channel;
        if (!Number.isSafeInteger(index) || index<0 || index>=blocks || received.has(index) ||
            typeof body!=='string' || body.length!==4*Math.ceil(stride/3)) return failed();
        const bytes=Uint8Array.from(atob(body),s=>s.charCodeAt(0));
        if (bytes.length!==stride) return failed();
        framed.set(bytes,index*stride);
        received.add(index);
        if (channel===main) onProgress(received.size,grid.blocks);
        if (received.size!==blocks) return;
        const view=new DataView(framed.buffer);
        if (view.getUint32(0)!==0x5645494c || view.getUint32(4)!==0x47423031 ||
            view.getUint32(8)!==0 || view.getUint32(12)!==grid.size ||
            framed.subarray(16+grid.size).some(Boolean)) return failed();
        clear();
        if (channel!==main) main.bytes.fill(0);
        if (channel!==fine) fine?.bytes.fill(0);
        resolve({object:framed.subarray(16,16+grid.size),layer:packet.fine?'fine':grid.step===24?'base':'single'});
      } catch { failed(); }
    });
  });
}

async function playRendered(placement,signal) {
  const {id,origin,grid}=placement;
  const config = await mediaConfig(VEIL_SURFACE,origin);
  if (!config?.rendered || !config.surfaces[origin]?.includes(origin) || !grid || !await siteEnabled(origin)) throw Error();
  for (const key of ['begin','received','verified','placed']) performance.clearMarks('veil-grid-'+key);
  performance.mark('veil-grid-begin');
  statusText('Grid video detected. Checking your saved access…');
  if (!await Vault.current() || !await api.permissions.contains({origins:[pattern(origin)]})) throw Error();
  const saved=VEIL_SURFACE.standard && Vault.get(id);
  const access=saved?.offline && saved.key ?
    {key:await VeilAccess.importKey(id,saved.key)} :
    await DeviceAccess.resolve(id,signal,null,origin,true);
  let object, layer, verified;
  try {
    signal.throwIfAborted();
    if (!await Vault.current() || !await siteEnabled(origin)) throw Error();
    statusText('Play the original video from the beginning. VEIL is verifying its visible frames…');
    if (grid.progressive && VEIL_SURFACE.progressive) return await streamRendered(placement,signal,access);
    ({object,layer}=await observeObject(placement,signal,(count,total)=>{
      statusText('Reading the visible carrier · '+count+' of '+total+' groups');
    }));
    performance.mark('veil-grid-received');
    const sha=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
      x=>x.toString(16).padStart(2,'0')).join('');
    statusText('Authenticating the recovered video…');
    verified=await ByteWatch.prepareRendered(id,object,access.key,signal);
    const [encrypted,original]=await Promise.all([sha(object),sha(await verified.movie.arrayBuffer())]);
    signal.throwIfAborted();
    // Nonsecret checksums for test comparison. Keep them inside the vault
    // and remove them immediately when the viewing session closes.
    performance.mark('veil-grid-verified');
    const proof=document.createElement('details');
    proof.id='frame-proof';
    const summary=document.createElement('summary');
    summary.textContent='Verified from visible frames · '+layer+' layer';
    proof.append(summary,document.createTextNode('Encrypted SHA-256 '+encrypted+' · Video SHA-256 '+original));
    proof.style.overflowWrap='anywhere';
    $('status').after(proof);
    signal.addEventListener('abort',()=>proof.remove(),{once:true});
  } finally {
    object?.fill(0);
    access.key=null;
  }
  signal.throwIfAborted();
  if (!await Vault.current() || !await siteEnabled(origin)) throw Error();
  signal.throwIfAborted();
  await showAtSource(placement,verified,signal,()=>{
    if (!signal.aborted) fail('In-page session closed.');
  },statusText);
  performance.mark('veil-grid-placed');
}
