'use strict';
const write32=(a,i,v)=>new DataView(a.buffer,a.byteOffset,a.byteLength).setUint32(i,v);
// ODC2/3 store an 8-bit count; ODC4–7 authenticate a wide count/index.
// ODC2–5 always have six repair frames. ODC6/7 authenticate cadence at byte 21.
const wideMeta=meta=>meta[3]>=52&&meta[3]<=55
const blockCount=(meta,v)=>wideMeta(meta)?v.getUint16(28):meta[21]
const cadenceMeta=meta=>{
  const kind=meta[3],repair=kind>=54?meta[21]:6
  if(meta.length!==32||meta[0]!==79||meta[1]!==68||meta[2]!==67||
      kind<50||kind>55||repair>10||!Number.isInteger(repair))throw Error('Invalid carrier metadata.')
  return {repair,dual:kind===50||kind===53||kind===55}
}
async function recoverMovie(cipher,detail,n){
  const {repair}=cadenceMeta(detail.meta);
  if(n*(24+repair)>30*36000||n!==blockCount(detail.meta,new DataView(detail.meta.buffer,detail.meta.byteOffset,32)))throw Error('Invalid encrypted carrier length.')
  const size=detail.width*24;
  if((cipher.size??cipher.length)!==size*n)throw Error('The selected layer has missing blocks.');
  const {sha256}=await import('./sha2.js')
  const meta=detail.meta.slice(),view=new DataView(meta.buffer),parts=[],sha=sha256.create();
  let at=0;
  for(let start=0;start<n;start+=64){
    const end=Math.min(start+64,n);
    const chunk=cipher instanceof Blob?new Uint8Array(await cipher.slice(start*size,end*size).arrayBuffer()):cipher.subarray(start*size,end*size);
    const bytes=new Uint8Array(Math.min((end-start)*(size-20),detail.length-at));
    let used=0;
    for(let i=start;i<end;i++){
      const iv=new Uint8Array(12);write32(iv,8,i);
      if(wideMeta(meta))view.setUint16(30,i);else write32(meta,28,i);
      const block=chunk.subarray((i-start)*size,(i-start+1)*size);
      const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv,additionalData:meta,tagLength:128},detail.key,block);
      const count=new DataView(plain).getUint32(0);
      if(count>plain.byteLength-4||used+count>bytes.length)throw Error('Invalid encrypted block size.');
      bytes.set(new Uint8Array(plain,4,count),used);used+=count;
    }
    const data=bytes.subarray(0,used);sha.update(data);parts.push(new Blob([data]));at+=used;
  }
  if(at!==detail.length || !sha.digest().every((x,i)=>x===detail.hash[i]))throw Error('The recovered file did not match the encoded one.');
  return new Blob(parts,{type:'video/mp4'});
}

// The hosted viewer and desktop app use the same verification path.
// The transport worker receives a signed URL and public geometry only.
const Viewer=(()=>{
  const utf8=s=>new TextEncoder().encode(s)
  const hex=a=>Array.from(a,x=>x.toString(16).padStart(2,'0')).join('')
  const raw=(v,n)=>{
    if(typeof v!=='string'||v.length!==2*n||!/^[0-9a-f]+$/.test(v))throw Error('Invalid viewing key.')
    return Uint8Array.from(v.match(/../g),b=>parseInt(b,16))
  }
  const encode=data=>btoa(String.fromCharCode(...data)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'')
  const decode=s=>{
    if(!/^[A-Za-z0-9_-]{100,16000}$/.test(s))throw Error('The watch link is incomplete.')
    return Uint8Array.from(atob(s.replaceAll('-','+').replaceAll('_','/')),c=>c.charCodeAt(0))
  }
  const muxEnabled=()=>typeof ODRM_MUX!=='undefined'&&ODRM_MUX===true
  const isMux=url=>muxEnabled()&&
    /^https:\/\/stream\.mux\.com\/[a-zA-Z0-9_-]{1,256}\/highest\.mp4\?token=[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+$/.test(url)
  async function fingerprint(url){
    if(typeof url!=='string'||url.length>8192||(!isMux(url)&&!/^https:\/\/(?:customer-[a-z0-9-]+\.)?(?:cloudflarestream\.com|videodelivery\.net)\/[A-Za-z0-9_-]+={0,2}\.[A-Za-z0-9_-]+={0,2}\.[A-Za-z0-9_-]+={0,2}\/manifest\/video\.m3u8$/.test(url)))
      throw Error(muxEnabled()?'Use a signed Stream or Mux link from VEIL.':'Use the signed HLS link from Share stream.')
    return hex(new Uint8Array(await crypto.subtle.digest('SHA-256',utf8(url))))
  }
  function pack(secret,header){
    const body=utf8(JSON.stringify(header)),bytes=new Uint8Array(32+body.length)
    bytes.set(secret);bytes.set(body,32)
    return bytes
  }
  async function unpack(bytes){
    try{
      if(bytes.length<100||bytes.length>11000)throw Error()
      const obj=JSON.parse(new TextDecoder().decode(bytes.subarray(32)))
      const {a,b,height,expires,mime,link,clear,url}=obj
      const meta=raw(obj.meta,32),hash=raw(obj.hash,32),v=new DataView(meta.buffer)
      const index=meta[20],n=blockCount(meta,v),width=v.getUint16(22),length=v.getUint32(24)
      const {repair,dual}=cadenceMeta(meta)
      if(obj.v!==1||![a,b,height,expires].every(Number.isSafeInteger)||a<1||a>4038||b<0||b>438||
          height<200||height>1080||n<1||n>36000||n*(24+repair)>30*36000||index>(b?1:0)||dual!==!!b||
          width!==(index?b:a)||!length||length>n*(width*24-20)||typeof clear!=='boolean'||
          typeof link!=='string'||!/^[0-9a-f]{64}$/.test(link)||!/^video\/[\w.+-]{1,60}$/.test(mime))throw Error()
      const key=await crypto.subtle.importKey('raw',bytes.subarray(0,32),{name:'AES-GCM'},false,['decrypt'])
      return {url,link,expires,mime,clear,params:{n,a,b,index,height,repair},detail:{meta,hash,width,length,key}}
    }catch{throw Error('Invalid or incomplete viewing key.')}
    finally{bytes.fill(0)}
  }
  async function fromLink(value){
    try{
      const fragment=new URL(value).hash
      if(!fragment.startsWith('#watch='))throw Error()
      return await unpack(decode(fragment.slice(7)))
    }catch{throw Error('Paste the complete VEIL watch link, including the part after #watch=.')}
  }
  async function verify(view,url){
    if(!view)throw Error('Import and unlock the viewing key in Settings first.')
    if(view.expires<=Date.now()/1000)throw Error('This link expired. Ask the sender for a new share.')
    if(await fingerprint(url)!==view.link)throw Error('The viewing key does not match this link.')
  }
  async function receive(view,url,progress,signal){
    await verify(view,url)
    const mux=isMux(url)
    progress(mux?'Connecting to Mux':'Connecting to Stream',2)
    const cipher=await new Promise((resolve,reject)=>{
      const worker=new Worker('/receive.js',{type:'module'})
      let timer
      const stop=(err,data)=>{
        clearTimeout(timer);worker.terminate()
        signal?.removeEventListener('abort',abort)
        if(err)reject(Error(err));else resolve(data)
      }
      const abort=()=>stop('Playback canceled.')
      const arm=()=>{clearTimeout(timer);timer=setTimeout(()=>stop('Delivery timed out. Check your connection and try again.'),90000)}
      if(signal?.aborted)return abort()
      signal?.addEventListener('abort',abort,{once:true})
      worker.onerror=e=>{e.preventDefault();stop('The stream reader could not start. Use a current Safari or Chromium browser.')}
      worker.onmessage=({data})=>{
        if(data.error)stop(data.error)
        else if(data.cipher)stop(null,data.cipher)
        else{arm();progress(data.label,data.percent)}
      }
      arm();worker.postMessage({url,...view.params,mux})
    })
    progress('Verifying every block',96)
    try{
      const file=await recoverMovie(cipher,view.detail,view.params.n)
      return file.slice(0,file.size,view.mime)
    }catch{throw Error('Movie authentication failed. No unverified video was opened.')}
  }
  return {hex,fingerprint,pack,encode,unpack,fromLink,verify,receive}
})()
