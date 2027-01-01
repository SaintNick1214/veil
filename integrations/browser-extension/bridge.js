'use strict';
// Only the trusted extension player holds the grant, locator and unwrapped key.
// Transfer already verified bytes via an extension-only Port to our own frame.
async function showAtSource(placement, output, signal, failed, status) {
  const {tabId,origin,id} = placement;
  const tag = Array.from(crypto.getRandomValues(new Uint8Array(32)),
    n => n.toString(16).padStart(2,'0')).join('');
  const control = (type,duration) => api.tabs.sendMessage(tabId, {type,tag,id,origin,duration,pair:placement.pair,grid:placement.grid?.tag}, {frameId:0});
  let active, closed = false;
  signal.addEventListener('abort', () => {
    closed = true;
    api.runtime.onMessage.removeListener(sync);
    active?.disconnect();
    control('surface-close').catch(() => {});
  },{once:true});
  function sync(msg, sender) {
    if (!closed && msg?.type==='surface-clock' && msg.tag===tag &&
        sender.id===api.runtime.id && sender.tab?.id===tabId && sender.frameId===0 &&
        siteFor(sender.url)===origin) active?.postMessage({type:'clock',state:msg.state});
  }
  const connected = new Promise((resolve,reject) => {
    const timer = setTimeout(() => { clear(); reject(Error()); },8000);
    function clear() {
      api.runtime.onConnect.removeListener(accept);
      clearTimeout(timer);
    }
    function accept(port) {
      const from = port.sender;
      if (closed || port.name !== 'surface-'+tag || from?.id !== api.runtime.id ||
          from.tab?.id !== tabId || !(from.frameId > 0) ||
          from.url?.split('#')[0] !== api.runtime.getURL('surface.html')) return;
      clear();
      active = port;
      port.onDisconnect.addListener(() => { if (!closed) failed(); });
      resolve(port);
    }
    api.runtime.onConnect.addListener(accept);
    signal.addEventListener('abort',()=>{clear();reject(Error());},{once:true});
  });
  const [port, staged] = await Promise.all([connected,control('surface-stage')]);
  if (!staged || closed) throw Error();
  function send(message) {
    return new Promise((resolve,reject) => {
      const timer = setTimeout(stop,message.stream?45000:12000);
      function clear() {
        clearTimeout(timer);
        port.onMessage.removeListener(receive);
        signal.removeEventListener('abort',stop);
      }
      function stop() {clear();reject(Error());}
      function receive(msg) {if (msg?.type !== 'read') {clear();resolve(msg);}}
      port.onMessage.addListener(receive);
      signal.addEventListener('abort',stop,{once:true});
      if (closed) return stop();
      try { port.postMessage(message); } catch {stop();}
    });
  }
  for (const [track,blob] of [output.movie,output.captions].entries()) {
    if (!blob) continue;
    for (let pos=0;pos<blob.size;pos+=128*1024) {
      const part = new Uint8Array(await blob.slice(pos,pos+128*1024).arrayBuffer());
      let binary='';
      for (let i=0;i<part.length;i+=8192) binary+=String.fromCharCode(...part.subarray(i,i+8192));
      if (await send({type:'piece',track,data:btoa(binary)}) !== 'next') throw Error();
    }
  }
  if (output.stream) {
    let busy=false;
    port.onMessage.addListener(async req=>{
      if (req?.type==='stream-failure' && !closed) {
        failed(req.category);
        return;
      }
      if (req?.type!=='read' || closed) return;
      if (busy || !Number.isSafeInteger(req.index) || req.index<0 ||
          req.index>=Math.ceil(output.stream.size/output.stream.chunk)) return failed();
      busy=true;
      try {
        const part=await output.read(req.index);
        if (closed) return;
        let binary='';
        for (let i=0;i<part.length;i+=8192) binary+=String.fromCharCode(...part.subarray(i,i+8192));
        port.postMessage({type:'record',index:req.index,data:btoa(binary)});
      } catch { if (!closed) failed(); }
      finally {busy=false;}
    });
  }
  const stream=output.stream?.grid && Number.isFinite(staged.hostSeconds) ?
    {...output.stream,hostSeconds:staged.hostSeconds} : output.stream;
  const reply = await send({type:'end',mime:output.movie?.type || 'video/mp4',stream,
    singleLayer:placement.grid?.step===8,
    transcode:['compact','wide','stripe'].includes(placement.grid?.transcode),
    panels:placement.grid?.panels===true && placement.grid?.step===8 && placement.grid?.progressive===true});
  if (reply?.type !== 'ready' || closed || !await siteEnabled(origin)) throw Error();
  const committed = await control('surface-commit',reply.duration);
  if (!committed || closed) throw Error();
  if (committed.clock) api.runtime.onMessage.addListener(sync);
  port.onMessage.addListener(state => {
    if (!closed && committed.clock && ['play-required','play-accepted'].includes(state)) {
      const show=state==='play-required';
      control(show?'surface-prompt':'surface-resume').then(result=>{
        if (closed) return;
        if (!result) return failed();
        if (show) status('Ready in the original video position. Select Play there.');
        port.postMessage(show?{type:'show-play'}:{type:'clock-resumed',state:result});
      }).catch(()=>{if (!closed) failed();});
    }
    if (!closed && state === 'active-playback') idle.activity();
    if (!closed && state === 'ended') status('Private playback finished.');
    if (!closed && state === 'refilling') status('Resuming after the seek. Keep the carrier playing.');
    if (!closed && ['paused','playing'].includes(state)) {
      status(state === 'playing' ? 'Playing in the original video position.' :
        'Ready in the original video position. Select Play there.');
    }
  });
  status('Ready in the original video position.');
  port.postMessage({type:'show',state:committed.clock});
  if (committed.clock && output.authenticated) {
    // Only the authenticated end of this finite object can realign its
    // silent host clock. No seek is requested from an unverified header.
    void output.authenticated.then(ok=>{
      if (!closed && ok) return control('surface-verified');
    }).catch(()=>{ if (!closed) failed(); });
  }
  if (output.getCaptions) {
    // Only an extension frame connected with the one-use surface tag receives
    // verified subtitles. The page's own tracks and clock are left alone.
    void output.getCaptions().then(async captions=>{
      if (captions.type!=='text/vtt' || !captions.size || captions.size>4*1024*1024) throw Error();
      for (let pos=0;pos<captions.size;pos+=128*1024) {
        const part=new Uint8Array(await captions.slice(pos,pos+128*1024).arrayBuffer());
        if (closed) return;
        let data='';
        for (let i=0;i<part.length;i+=8192) data+=String.fromCharCode(...part.subarray(i,i+8192));
        port.postMessage({type:'subtitles',data:btoa(data),last:pos+part.length===captions.size});
      }
    }).catch(()=>{if (!closed) failed();});
  }
}
