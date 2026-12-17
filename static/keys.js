'use strict';
// Shared between the page and the sealing worker. Each test uses a new random
// 128-bit salt. HKDF separates layers, file metadata and different movies.
const MovieCrypto=(()=>{
  const random=n=>crypto.getRandomValues(new Uint8Array(n))
  const text=s=>new TextEncoder().encode(s)
  const hex=a=>Array.from(a,x=>x.toString(16).padStart(2,'0')).join('')
  const bytes=(v,n)=>{
    if(typeof v!=='string'||v.length!==2*n||!/^[0-9a-f]+$/.test(v))throw Error('Invalid field')
    return Uint8Array.from(v.match(/../g),s=>parseInt(s,16))
  }
  async function master(raw){
    try{
      const id=hex(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)).subarray(0,12))
      const key=await crypto.subtle.importKey('raw',raw,'HKDF',false,['deriveKey'])
      return {id,key}
    }finally{raw.fill(0)}
  }
  const derive=(root,salt,purpose,extractable=false)=>crypto.subtle.deriveKey({
    name:'HKDF',hash:'SHA-256',salt,info:text('O-DRM/4/'+purpose)
  },root,{name:'AES-GCM',length:256},extractable,['encrypt','decrypt'])
  const layer=(root,salt,index)=>derive(root,salt,'movie/'+index)
  async function wrapKey(password,salt){
    const base=await crypto.subtle.importKey('raw',text(password),'PBKDF2',false,['deriveKey'])
    return crypto.subtle.deriveKey({name:'PBKDF2',salt,iterations:600000,hash:'SHA-256'},base,
      {name:'AES-GCM',length:256},false,['encrypt','decrypt'])
  }
  // A Stream connection is separate from every movie or viewer key. A fresh
  // salt, IV and type-specific associated data protect each saved record.
  const connectionFormat='odrm-stream-connection-1'
  async function sealConnection(account,token,password){
    const salt=random(16),iv=random(12),key=await wrapKey(password,salt)
    const raw=text(JSON.stringify([account,token]))
    try{
      const box=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:text(connectionFormat)},key,raw)
      return {format:connectionFormat,salt:hex(salt),iv:hex(iv),sealed:hex(new Uint8Array(box))}
    }finally{raw.fill(0)}
  }
  async function openConnection(record,password){
    if(record?.format!==connectionFormat||typeof record.sealed!=='string'||
      record.sealed.length<32||record.sealed.length>3072||record.sealed.length%2)throw Error('Invalid connection')
    const key=await wrapKey(password,bytes(record.salt,16))
    const raw=new Uint8Array(await crypto.subtle.decrypt({
      name:'AES-GCM',iv:bytes(record.iv,12),additionalData:text(connectionFormat)
    },key,bytes(record.sealed,record.sealed.length/2)))
    try{
      const data=JSON.parse(new TextDecoder().decode(raw))
      if(!Array.isArray(data)||data.length!==2||typeof data[0]!=='string'||typeof data[1]!=='string'||
        !/^[a-f0-9]{32}$/.test(data[0])||!/^[!-~]{12,512}$/.test(data[1]))throw Error('Invalid connection')
      return {account:data[0],token:data[1]}
    }finally{raw.fill(0)}
  }
  // Admin profiles use the same KDF with separate authenticated types.
  // Never accept one provider's encrypted data as another provider's.
  const adminFormat='odrm-admin-1'
  async function sealProfile(kind,config,password){
    if(!/^[a-z0-9]+$/.test(kind)||password.trim().length<12)throw Error()
    const salt=random(16),iv=random(12),key=await wrapKey(password,salt)
    const raw=text(JSON.stringify(config))
    try{
      if(raw.byteLength>29984)throw Error()
      const sealed=new Uint8Array(await crypto.subtle.encrypt({
        name:'AES-GCM',iv,additionalData:text(adminFormat+'/'+kind)
      },key,raw))
      return {format:adminFormat,kind,salt:hex(salt),iv:hex(iv),sealed:hex(sealed)}
    }finally{raw.fill(0)}
  }
  async function openProfile(kind,record,password){
    if(record?.format!==adminFormat||record.kind!==kind||typeof record.sealed!=='string'||
       record.sealed.length<32||record.sealed.length>60000||record.sealed.length%2)throw Error()
    const key=await wrapKey(password,bytes(record.salt,16))
    const raw=new Uint8Array(await crypto.subtle.decrypt({
      name:'AES-GCM',iv:bytes(record.iv,12),additionalData:text(adminFormat+'/'+kind)
    },key,bytes(record.sealed,record.sealed.length/2)))
    try{return JSON.parse(new TextDecoder().decode(raw))}finally{raw.fill(0)}
  }
  async function generate(password){
    const raw=random(32),salt=random(16),iv=random(12)
    try{
      const key=await wrapKey(password,salt)
      const sealed=new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:text('O-DRM/key/1')},key,raw))
      const active=await master(raw)
      return {record:{format:'odrm-key-1',id:active.id,salt:hex(salt),iv:hex(iv),sealed:hex(sealed)},active}
    }finally{raw.fill(0)}
  }
  // Export just one authenticated rendition key. The root stays nonextractable.
  const temporary=async()=> (await master(random(32))).key
  const viewFormat='odrm-stream-key-1'
  async function issueView(root,detail,header,url,password){
    const meta=detail.meta,link=await Viewer.fingerprint(url)
    const material=await derive(root,meta.slice(4,20),'movie/'+meta[20],true)
    const secret=new Uint8Array(await crypto.subtle.exportKey('raw',material))
    let payload
    try{
      const fields={v:1,link,...header,meta:hex(meta),hash:hex(detail.hash)}
      if(password===null){
        payload=Viewer.pack(secret,{...fields,url})
        return Viewer.encode(payload)
      }
      payload=Viewer.pack(secret,fields)
      const salt=random(16),iv=random(12),key=await wrapKey(password,salt)
      const box=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:text(viewFormat)},key,payload)
      return {format:viewFormat,id:link.slice(0,24),salt:hex(salt),iv:hex(iv),sealed:hex(new Uint8Array(box))}
    }finally{secret.fill(0);payload?.fill(0)}
  }
  async function unlockView(record,password){
    const key=await wrapKey(password,bytes(record.salt,16))
    const data=await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes(record.iv,12),additionalData:text(viewFormat)},
      key,bytes(record.sealed,record.sealed.length/2))
    const viewer=await Viewer.unpack(new Uint8Array(data))
    if(record.id!==viewer.link.slice(0,24)||viewer.url!==undefined)throw Error('Invalid viewing key')
    return {id:record.id,viewer}
  }
  async function unlock(record,password){
    if(record?.format===viewFormat)return unlockView(record,password)
    if(record?.format!=='odrm-key-1')throw Error('Invalid key backup')
    const key=await wrapKey(password,bytes(record.salt,16))
    const raw=await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes(record.iv,12),additionalData:text('O-DRM/key/1')},
      key,bytes(record.sealed,48))
    const active=await master(new Uint8Array(raw))
    if(record.id!==active.id)throw Error('Wrong ID')
    return active
  }
  async function pack(active,record){
    if(record.id!==active.id)throw Error('Unlock the key used by this test.')
    const salt=random(16),iv=random(12),magic=text('ODR4')
    const key=await derive(active.key,salt,'archive')
    const {meta,hash,mime}=record
    const info=text(JSON.stringify({meta:hex(meta),hash:hex(hash),mime}))
    const header=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:magic},key,info)
    const len=new Uint8Array(4)
    new DataView(len.buffer).setUint32(0,header.byteLength)
    return new Blob([magic,salt,iv,len,header,record.cipher],{type:'application/octet-stream'})
  }
  // Local archives are independent of the Stream carrier format.
  // The header and every 4 MiB block use AES-GCM under a fresh per-file key.
  // Counter 0 is reserved for the manifest. A clear audio file, when present,
  // is authenticated by its digest in that manifest and remains readable.
  const chunkSize=4*1024*1024, maximum=Math.min(Number.MAX_SAFE_INTEGER,chunkSize*0xffffffff)
  const ivFor=i=>{const iv=new Uint8Array(12);new DataView(iv.buffer).setUint32(8,i);return iv}
  const digest=async blob=>{
    const hash=await hashwasm.createSHA256()
    for(let i=0;i<blob.size;i+=chunkSize)hash.update(new Uint8Array(await blob.slice(i,i+chunkSize).arrayBuffer()))
    return hash.digest('hex')
  }
  const localKey=(active,salt)=>derive(active.key,salt,'local-movie/5')
  async function packLocal(active,file,clear,progress=()=>{}){
    if(!active||!file.size||file.size>maximum||!Number.isSafeInteger(file.size+(clear?.size||0)))throw Error('Use a saved key and a movie within the browser’s addressable file size.')
    const salt=random(16),key=await localKey(active,salt)
    const header=text(JSON.stringify({size:file.size,mime:file.type||'video/mp4',audio:clear?.size||0,
      audioHash:clear?await digest(clear):''}))
    if(header.length>2000)throw Error('Unknown file type.')
    const prefix=new Uint8Array(24)
    prefix.set(text('ODR5'));prefix.set(salt,4)
    new DataView(prefix.buffer).setUint32(20,header.length+16)
    const seal=(i,data)=>crypto.subtle.encrypt({name:'AES-GCM',iv:ivFor(i),additionalData:prefix},key,data)
    const parts=[prefix,await seal(0,header)]
    for(let offset=0,i=1;offset<file.size;offset+=chunkSize,i++){
      const part=file.slice(offset,offset+chunkSize)
      parts.push(new Blob([await seal(i,await part.arrayBuffer())]))
      progress(100*(offset+part.size)/file.size)
    }
    if(clear)parts.push(clear)
    return new Blob(parts,{type:'application/octet-stream'})
  }
  async function openLocal(active,file){
    const prefix=new Uint8Array(await file.slice(0,24).arrayBuffer())
    const len=new DataView(prefix.buffer).getUint32(20)
    if(len>2016||len<=16)throw Error('Invalid archive')
    const key=await localKey(active,prefix.slice(4,20))
    const read=async(i,start,n)=>crypto.subtle.decrypt({name:'AES-GCM',iv:ivFor(i),additionalData:prefix},
        key,await file.slice(start,start+n).arrayBuffer())
    const h=JSON.parse(new TextDecoder().decode(await read(0,24,len)))
    const n=Math.ceil(h.size/chunkSize)
    if(!Number.isSafeInteger(h.size)||h.size<1||h.size>maximum||!Number.isSafeInteger(h.audio)||
        h.audio<0||24+len+h.size+16*n+h.audio!==file.size)throw Error('Invalid length')
    const clear=h.audio?file.slice(file.size-h.audio,file.size,'audio/mp4'):null
    if(clear&&await digest(clear)!==h.audioHash)throw Error('Audio has changed')
    const parts=[]
    for(let i=0;i<n;i++){
      parts.push(new Blob([await read(i+1,24+len+i*(chunkSize+16),Math.min(chunkSize,h.size-i*chunkSize)+16)]))
    }
    const movie=new Blob(parts,{type:/^video\/[\w.+-]+$/.test(h.mime)?h.mime:'video/mp4'})
    return clear?LocalMedia.join(movie,clear):movie
  }
  async function open(active,file){
    if(await file.slice(0,4).text()==='ODR5')return openLocal(active,file)
    if(file.size<96)throw Error('Invalid archive size')
    const data=new Uint8Array(await file.slice(0,36+2048).arrayBuffer()),magic=data.subarray(0,4)
    const nbytes=new DataView(data.buffer).getUint32(32)
    if(hex(magic)!=='4f445234'||nbytes>2048||36+nbytes>=file.size)throw Error('Invalid archive')
    const key=await derive(active.key,data.subarray(4,20),'archive')
    const decoded=await crypto.subtle.decrypt({name:'AES-GCM',iv:data.subarray(20,32),additionalData:magic},
      key,data.subarray(36,36+nbytes))
    const header=JSON.parse(new TextDecoder().decode(decoded))
    const meta=bytes(header.meta,32),hash=bytes(header.hash,32),view=new DataView(meta.buffer)
    const n=blockCount(meta,view),width=view.getUint16(22),length=view.getUint32(24)
    const {repair,dual}=cadenceMeta(meta)
    if(n<1||n>36000||n*(24+repair)>30*36000||width<1||width>(meta[20]?438:4038)||length<1||length>n*(width*24-20)||meta[20]>(dual?1:0))throw Error('Invalid header')
    const mediaKey=await layer(active.key,meta.slice(4,20),meta[20])
    const movie=await recoverMovie(file.slice(36+nbytes),{meta,hash,width,length,key:mediaKey},n)
    return movie.slice(0,movie.size,/^video\/[\w.+-]+$/.test(header.mime)?header.mime:'video/mp4')
  }
  return {layer,generate,unlock,pack,packLocal,open,temporary,viewFormat,issueView,sealConnection,openConnection,connectionFormat,sealProfile,openProfile,adminFormat}
})()
