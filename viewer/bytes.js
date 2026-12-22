'use strict'
// ODRB v2. A signed HTTP grant goes to the store. The AES key stays local.
const ByteWatch=(()=>{
  // The extension background provides a static module. Watch loads the
  // same pinned implementation on demand in its document.
  const hashes=()=>typeof veilHashes==='undefined' ? import('./sha2.js') : veilHashes
  const HEADER=552, TAG=16
  const utf8=new TextDecoder('utf-8',{fatal:true})
  const hex=bytes=>Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join('')
  const decode=s=>{
    if(typeof s!=='string'||!/^[-_a-zA-Z0-9]+$/.test(s))throw Error()
    const bytes=Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0))
    if(btoa(String.fromCharCode(...bytes)).split('=')[0].replace(/\+/g,'-').replace(/\//g,'_')!==s)throw Error()
    return bytes
  }
  function parse(input, approvedStores=ODRM_STORES){
    try{
      const fragment=new URL(input).hash
      if(!fragment.startsWith('#odrm=')||fragment.length>16006)throw Error()
      const data=JSON.parse(utf8.decode(decode(fragment.slice(6))))
      if(data.v!==2||typeof data.id!=='string'||!/^[a-f0-9]{32}$/.test(data.id)||
         typeof data.url!=='string'||('key' in data&&typeof data.key!=='string'))throw Error()
      const u=new URL(data.url)
      if(u.username||u.password||u.hash||!u.pathname.endsWith('/'+data.id+'.odrb')||
         ![location.origin,...approvedStores].includes(u.origin))throw Error()
      return {id:data.id,url:u.href,key:data.key}
    }catch{throw Error('Invalid watch link or unapproved storage origin.')}
  }

  async function importKey(link,text){
    try{
      const components=text.trim().split('.')
      if(components.length!==3||components[0]!=='ODRK2'||components[1]!==link.id||components[2].length!==43)throw Error()
      const raw=decode(components[2])
      try{return await crypto.subtle.importKey('raw',raw,'AES-GCM',false,['decrypt'])}
      finally{raw.fill(0)}
    }catch{throw Error('This viewing key does not match the link.')}
  }

  function manifest(bytes,total){
    try{
      const {chunk,tracks}=JSON.parse(utf8.decode(bytes))
      if(![64,128,256,512,1024].includes(chunk/1024)||!Number.isInteger(chunk)||
         !Array.isArray(tracks)||!tracks.length||tracks.length>3)throw Error()
      let offset=HEADER,first=1
      const result=Object.create(null)
      for(const {kind,mime,size,sha256} of tracks){
        if(typeof kind!=='string'||!['original','play','vtt'].includes(kind)||result[kind]||
           (!result.original&&kind!=='original')||!Number.isSafeInteger(size)||size<=0||
           typeof sha256!=='string'||!/^[a-f0-9]{64}$/.test(sha256))throw Error()
        if(kind==='vtt'?(mime!=='text/vtt'||size>4194304):
           !(mime==='video/mp4'||kind==='original'&&['video/webm','application/octet-stream'].includes(mime)))throw Error()
        const count=Math.ceil(size/chunk)
        result[kind]={kind,mime,size,chunk,first,offset,count,sha256}
        offset+=size+count*TAG;first+=count
      }
      if(!Number.isSafeInteger(offset)||offset!==total||first>2**32)throw Error()
      return result
    }catch{throw Error('The encrypted object is incomplete or unsupported.')}
  }

  // Only accept exact 206 replies, including an exposed Content-Range. Do not
  // buffer a server's accidental full-body response or accept a redirect.
  async function read(url,signal,start,end,expected){
    const abort=new AbortController()
    const cancel=()=>abort.abort()
    if(signal.aborted)cancel()
    signal.addEventListener('abort',cancel,{once:true})
    const timeout=setTimeout(cancel,30000)
    try{
      const response=await fetch(url,{signal:abort.signal,cache:'no-store',credentials:'omit',
        referrerPolicy:'no-referrer',redirect:'error',headers:{Range:'bytes='+start+'-'+(end-1)}})
      if([401,403].includes(response.status))throw Error('Access expired or was declined. Ask for a new link.')
      if(response.status===404)throw Error('This encrypted object is unavailable.')
      const range=/^bytes (\d+)-(\d+)\/(\d+)$/.exec(response.headers.get('content-range')||'')
      const total=Number(range?.[3])
      if(response.status!==206||!range||Number(range[1])!==start||Number(range[2])!==end-1||
         !Number.isSafeInteger(total)||total<end||expected&&total!==expected||
         Number(response.headers.get('content-length'))!==end-start||!response.body)
        throw Error('Storage did not return the requested byte range.')
      const output=new Uint8Array(end-start),reader=response.body.getReader()
      let used=0
      for(;;){
        const {value,done}=await reader.read()
        if(done)break
        if(used+value.byteLength>output.length)throw Error('Oversized encrypted range.')
        output.set(value,used);used+=value.byteLength
      }
      if(used!==output.length)throw Error('An encrypted range is incomplete.')
      return {output,total}
    }catch(e){
      if(e instanceof TypeError||abort.signal.aborted)throw Error('Storage could not be reached. Check the connection and CORS settings.')
      throw e
    }finally{
      clearTimeout(timeout);signal.removeEventListener('abort',cancel);cancel()
    }
  }

  async function open(link,secret,signal,readRecord=read){
    if(!(globalThis.isSecureContext ?? globalThis.window?.isSecureContext)||!crypto.subtle)throw Error('Use HTTPS or localhost to open Watch.')
    const key=secret instanceof CryptoKey ? secret : await importKey(link,secret)
    secret='';delete link.key
    const {output,total}=await readRecord(link.url,signal,0,HEADER)
    const prefix=output.slice(0,24)
    if(hex(prefix.slice(0,8))!=='4f44524202000000'||hex(prefix.slice(8))!==link.id)
      throw Error('The link and encrypted object do not match.')
    async function decrypt(seq,data){
      const iv=new Uint8Array(12),aad=new Uint8Array(28)
      new DataView(iv.buffer).setUint32(8,seq)
      aad.set(prefix);aad.set(iv.subarray(8),24)
      try{
        return new Uint8Array(await crypto.subtle.decrypt({name:'AES-GCM',iv,additionalData:aad},key,data))
      }catch{throw Error('Authentication failed. Check the key or request a fresh copy.')}
    }
    const tracks=manifest(await decrypt(0,output.subarray(24)),total)
    const media=tracks.play||tracks.original
    // The MV3 service worker has no DOM. Its isolated video frame checks
    // the codec before the host player can be replaced.
    if(media.mime==='application/octet-stream'||(typeof document!=='undefined'&&!document.createElement('video').canPlayType(media.mime)))
      throw Error('This original needs a compatible MP4 playback copy. The sender can add one during encryption.')
    const cache=new Map()
    // Safari can reopen overlapping ranges while seeking. Keep a bounded
    // byte window independent of record size, plus at most two active reads.
    const cacheRecords=Math.floor(3*1024*1024/media.chunk)
    // Bound work even if the native player opens concurrent seeks.
    let active=0
    const waiting=[]
    async function fetchRecord(track,index){
      if(active>=2)await new Promise(resolve=>waiting.push(resolve))
      else active++
      try{
        if(signal.aborted)throw Error('Playback closed.')
        const start=track.offset+index*(track.chunk+TAG)
        const length=Math.min(track.chunk,track.size-index*track.chunk)
        const record=await readRecord(link.url,signal,start,start+length+TAG,total)
        return await decrypt(track.first+index,record.output)
      }finally{
        if(waiting.length)waiting.shift()()
        else active--
      }
    }
    async function record(track,index){
      if(!Number.isSafeInteger(index)||index<0||index>=track.count)throw Error('Invalid media record.')
      const seq=track.first+index
      if(cache.has(seq)){
        const hit=cache.get(seq);cache.delete(seq);cache.set(seq,hit)
        return hit
      }
      if(waiting.length>=8)throw Error('Too many simultaneous reads. Try again.')
      const pending=fetchRecord(track,index)
      if(cache.size>=cacheRecords)cache.delete(cache.keys().next().value)
      cache.set(seq,pending)
      return pending
    }
    signal.addEventListener('abort',()=>cache.clear(),{once:true})
    async function blob(track){
      const {sha256}=await hashes()
      const sha=sha256.create(),parts=[]
      for(let i=0;i<track.count;i++){
        const bytes=await record(track,i)
        sha.update(bytes);parts.push(new Blob([bytes]))
      }
      if(hex(sha.digest())!==track.sha256)throw Error('The recovered track failed SHA-256 verification.')
      return new Blob(parts,{type:track.mime})
    }
    return {media,caption:tracks.vtt,record,blob}
  }

  function localURL(blob,signal){
    const url=URL.createObjectURL(blob)
    if(signal.aborted)URL.revokeObjectURL(url)
    else signal.addEventListener('abort',()=>URL.revokeObjectURL(url),{once:true})
    return url
  }
  function within(promise,msec){
    let timer
    const limit=new Promise((_,fail)=>{timer=setTimeout(()=>fail(Error('Player startup timed out.')),msec)})
    return Promise.race([limit,promise]).finally(()=>clearTimeout(timer))
  }
  async function connect(reader,signal,onFailure){
    const sw=navigator.serviceWorker
    if(!sw)throw Error('No service worker.')
    if(sw.controller&&new URL(sw.controller.scriptURL).pathname!=='/playback-worker.js')
      throw Error('Use a dedicated Watch origin.')
    const registration=await within(sw.register('/playback-worker.js',{scope:'/',updateViaCache:'none'}),6000)
    if(!registration)throw Error('Registration blocked.')
    await within(sw.ready,6000)
    if(!sw.controller)await within(new Promise(ok=>sw.addEventListener('controllerchange',ok,{once:true,signal})),3000)
    if(!sw.controller||new URL(sw.controller.scriptURL).pathname!=='/playback-worker.js'||signal.aborted)throw Error()
    const id=hex(crypto.getRandomValues(new Uint8Array(16)))
    const {media,record}=reader
    const info={id,size:media.size,mime:media.mime,chunk:media.chunk}
    sw.addEventListener('message',async event=>{
      const {data,ports,source}=event
      if(data?.id!==id||!ports[0]||source!==sw.controller)return
      const port=ports[0]
      if(data.type==='describe'){port.postMessage(info);return}
      if(data.type!=='read')return
      try{
        const {index,start,end}=data
        const part=await record(media,index)
        if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||end>part.length||start>=end)throw Error('Invalid range.')
        const bytes=part.slice(start,end)
        if(!signal.aborted)port.postMessage(bytes,[bytes.buffer])
      }catch(e){
        port.postMessage(null)
        if(!signal.aborted)onFailure(e)
      }finally{port.close()}
    },{signal})
    const channel=new MessageChannel()
    await within(new Promise(ok=>{
      channel.port1.onmessage=()=>{channel.port1.close();ok()}
      sw.controller.postMessage({type:'open',...info},[channel.port2])
    }),3000)
    signal.addEventListener('abort',()=>sw.controller?.postMessage({type:'close',id}),{once:true})
    return '/_odrm_media/'+id
  }

  async function start(link,key,video,signal,onFailure,progress){
    const reader=await open(link,key,signal)
    key=''
    progress('Checking the first record',45)
    await reader.record(reader.media,0)
    if(reader.caption){
      const track=document.createElement('track')
      track.kind='subtitles';track.label='Subtitles';track.default=true
      track.src=localURL(await reader.blob(reader.caption),signal)
      if(signal.aborted)return
      video.append(track)
      signal.addEventListener('abort',()=>track.remove(),{once:true})
    }
    let src,streaming=true
    progress('Preparing playback',75)
    try{src=await connect(reader,signal,onFailure)}
    catch{
      if(signal.aborted)return
      // Firefox extension pages lack the Watch service worker. Keep a finite
      // verified Blob fallback here, independent of the normal web limit.
      const firefoxExtension=location.protocol==='moz-extension:'
      if(reader.media.size>(firefoxExtension?64:32)*1024*1024)throw Error(firefoxExtension?
        'This browser needs a movie of 64 MiB or less in the Firefox extension.':
        'This browser needs service workers for large movies. Use a dedicated HTTPS Watch origin.')
      streaming=false
      progress('Verifying this small movie in memory',85)
      src=localURL(await reader.blob(reader.media),signal)
    }
    if(signal.aborted)return
    return {src,streaming,original:reader.media.kind==='original'}
  }
  async function prepareSurface(link,key,signal){
    const reader=await open(link,key,signal)
    if(reader.media.size>32*1024*1024){
      const {media,record}=reader
      if(media.mime!=='video/mp4')throw Error('This browser needs an indexed MP4 for large movies.')
      await record(media,0)
      const captions=reader.caption ? await reader.blob(reader.caption) : null
      signal.throwIfAborted()
      return {stream:{size:media.size,chunk:media.chunk},captions,read:index=>record(media,index)}
    }
    const movie=await reader.blob(reader.media)
    const captions=reader.caption ? await reader.blob(reader.caption) : null
    signal.throwIfAborted()
    return {movie,captions}
  }
  // Extension-only, finite Grid playback. The same authenticated ODRB reader
  // consumes the reconstructed object. No URL or network fallback exists.
  async function prepareRendered(id,object,key,signal){
    if (!/^(chrome|moz)-extension:$/.test(location.protocol) ||
        typeof VEIL_SURFACE==='undefined' || !VEIL_SURFACE.rendered ||
        !(object instanceof Uint8Array) || object.length<HEADER ||
        object.length>8*1024*1024 || !(key instanceof CryptoKey) || key.extractable) throw Error()
    const local=async (url,control,start,end,expected)=>{
      control.throwIfAborted()
      if(url!==undefined || start<0 || end>object.length || end<=start ||
         (expected!==undefined && expected!==object.length))throw Error()
      return {output:object.subarray(start,end),total:object.length}
    }
    const reader=await open({id},key,signal,local)
    const movie=await reader.blob(reader.media)
    const captions=reader.caption ? await reader.blob(reader.caption) : null
    signal.throwIfAborted()
    return {movie,captions}
  }
  // A finite, extension-only byte source. No URL or network fallback.
  // Use the normal ODRB manifest, per-record AEAD and bounded read cache.
  async function prepareGridStream(id,source,key,signal){
    if(!/^(chrome|moz)-extension:$/.test(location.protocol)||
       typeof VEIL_SURFACE==='undefined'||!VEIL_SURFACE.rendered||!VEIL_SURFACE.progressive||
       !(key instanceof CryptoKey)||key.extractable||!Number.isSafeInteger(source.size)||
       source.size<HEADER||source.size>0xffffffff)throw Error()
    const local=async(url,control,start,end,expected)=>{
      control.throwIfAborted()
      if(url!==undefined||control!==signal||!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||
         start<0||end>source.size||end<=start||(expected!==undefined&&expected!==source.size))throw Error()
      const output=await source.read(start,end)
      control.throwIfAborted()
      if(!(output instanceof Uint8Array)||output.length!==end-start)throw Error()
      return {output,total:source.size}
    }
    const {media,caption,record,blob}=await open({id},key,signal,local)
    const movieEnd=HEADER+media.size+media.count*TAG
    if(media.kind!=='original'||media.mime!=='video/mp4'||media.offset!==HEADER||
       (caption ? caption.offset!==movieEnd || movieEnd+caption.size+caption.count*TAG!==source.size :
         movieEnd!==source.size)) throw Error()
    // A normal ODRB caption track follows the movie. Verify it independently
    // as its records arrive, so playback can start before the last group.
    let cues
    const getCaptions=caption ? ()=>(cues ??= blob(caption)) : undefined
    await record(media,0)
    signal.throwIfAborted()
    async function verify(){
      const {sha256}=await hashes()
      const hash=sha256.create()
      for(let i=0;i<media.count;i++){
        const bytes=await record(media,i)
        signal.throwIfAborted()
        hash.update(bytes)
      }
      const digest=hex(hash.digest())
      if(digest!==media.sha256)throw Error('The recovered track failed SHA-256 verification.')
      if (getCaptions) await getCaptions()
      return digest
    }
    return {stream:{size:media.size,chunk:media.chunk,grid:true},read:index=>record(media,index),verify,getCaptions}
  }
  return {parse,start,prepareSurface,prepareRendered,prepareGridStream}
})()
