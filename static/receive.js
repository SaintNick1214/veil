// Browser-only readback. No account credentials, saved keys or plaintext here.
import {createFile} from './mp4box.all.mjs'

const progress=(label,percent)=>postMessage({label,percent})
function fail(message){throw Object.assign(Error(message),{safe:true})}
const delivery=(s,base)=>{
  const u=new URL(s,base)
  if(u.protocol!=='https:'||u.username||u.password||u.port||u.hash||
     !/^(?:[a-z0-9-]+\.)*(?:videodelivery\.net|cloudflarestream\.com)$/.test(u.hostname))
    fail('Unexpected Stream delivery host.')
  return u.href
}
async function get(url){
  const r=await fetch(delivery(url),{mode:'cors',credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store'})
  if(r.status===403||r.status===401)fail('Stream denied access. The link may have expired.')
  if(!r.ok)fail('Stream could not return this movie. Check the link or try again.')
  return {url:delivery(r.url),blob:await r.blob()}
}
async function manifest(url){
  const r=await get(url),lines=(await r.blob.text()).trim().split(/\r?\n/).map(s=>s.trim()).filter(Boolean)
  if(lines[0]!=='#EXTM3U')fail('Stream did not return an HLS playlist.')
  return {url:r.url,lines}
}
async function download({url,height,n}){
  const master=await manifest(url)
  let media
  for(let i=0;i<master.lines.length-1;i++){
    const line=master.lines[i]
    if(!line.startsWith('#EXT-X-STREAM-INF:'))continue
    const dim=/[,:]RESOLUTION=(\d+)x(\d+)/.exec(line)
    if(dim&&+dim[2]===height&&+dim[1]<=1920&&Math.abs(+dim[1]/height-16/9)<.06)
      media=delivery(master.lines[i+1],master.url)
  }
  if(!media)fail('The verified resolution is no longer available.')
  const playlist=await manifest(media),urls=[]
  let init=null
  for(const line of playlist.lines){
    if(line.startsWith('#EXT-X-BYTERANGE')||(line.startsWith('#EXT-X-KEY:')&&!line.includes('METHOD=NONE')))
      fail('This HLS format is unsupported.')
    if(line.startsWith('#EXT-X-MAP:')){
      const uri=/[,:]URI="([^"]+)"/.exec(line)
      if(!uri||urls.length||init)fail('Unexpected initialization segment.')
      init=delivery(uri[1],playlist.url)
    }else if(!line.startsWith('#'))urls.push(delivery(line,playlist.url))
  }
  if(!urls.length)fail('Missing Stream segments.')
  return {init:init?(await get(init)).blob:null,urls}
}

// Mirrors fec.py: 24 data rows and 0–10 Cauchy repair rows. Legacy cadence is 30 frames.
const exp=new Uint8Array(510),log=new Uint8Array(256)
for(let i=0,x=1;i<255;i++){
  exp[i]=exp[i+255]=x;log[x]=i;x<<=1
  if(x&256)x^=0x11d
}
const mul=(a,b)=>a&&b?exp[log[a]+log[b]]:0
const inv=a=>exp[255-log[a]]
const coeff=(i,j)=>i<24?Number(i===j):inv(i^j)
const crcTable=Uint32Array.from({length:256},(_,i)=>{
  for(let j=0;j<8;j++)i=(i>>>1)^(i&1?0xedb88320:0)
  return i
})
function valid(row,step,n,count){
  const view=new DataView(row.buffer,row.byteOffset,row.length)
  if(row[0]!==79||row[1]!==68||row[2]!==step||view.getUint32(3)>=n||row[7]>=count)return false
  let crc=0xffffffff
  for(let j=0;j<row.length-4;j++)crc=crcTable[(crc^row[j])&255]^(crc>>>8)
  return view.getUint32(row.length-4)===((crc^0xffffffff)>>>0)
}
function add(dst,src,k){
  if(k)for(let j=0;j<dst.length;j++)dst[j]^=mul(k,src[j])
}
function erasures(rows){
  const ids=Array.from(rows.keys()).sort((a,b)=>a-b).slice(0,24)
  const data=ids.map(i=>rows.get(i).slice())
  if(ids[23]===23)return data
  const mat=ids.map(i=>Uint8Array.from({length:24},(_,j)=>coeff(i,j)))
  for(let c=0;c<24;c++){
    let p=c
    while(p<24&&!mat[p][c])p++
    if(p===24)fail('Insufficient independent video rows.')
    for(const a of [mat,data]){
      const tmp=a[c];a[c]=a[p];a[p]=tmp
    }
    const k=inv(mat[c][c])
    for(const a of [mat[c],data[c]])for(let j=0;j<a.length;j++)a[j]=mul(k,a[j])
    for(let i=0;i<24;i++)if(i!==c&&mat[i][c]){
      const f=mat[i][c];add(data[i],data[c],f);add(mat[i],mat[c],f)
    }
  }
  return data
}
// Correct up to four flipped bits in a byte column when row erasures alone
// cannot recover it. Every candidate still has to pass AES-GCM and SHA-256.
let flips
const code=a=>a.reduce((v,b)=>v*256+b,0)
function corrections(){
  if(flips)return flips
  flips=new Map()
  const cols=[]
  for(let i=0;i<240;i++){
    const row=i>>3,mask=128>>(i&7)
    const v=Uint8Array.from({length:6},(_,j)=>mul(row<24?coeff(24+j,row):Number(row===24+j),mask))
    flips.set(code(v),[i])
    cols.forEach((prev,k)=>flips.set(code(v.map((x,j)=>x^prev[j])),[i,k]))
    cols.push(v)
  }
  return flips
}
// Split a 48-bit syndrome into two values in the one/two-bit table.
// JS bitwise operators truncate to 32 bits, so XOR two 24-bit halves.
function locate(s){
  const table=corrections(),direct=table.get(s)
  if(direct)return direct
  const high=s/0x1000000,low=s&0xffffff
  for(const [x,first] of table){
    const rest=(high^(x/0x1000000))*0x1000000+(low^(x&0xffffff))
    const second=table.get(rest)
    if(second)return first.concat(second)
  }
}
function repair(rows,width){
  const synd=rows.slice(24).map((r,k)=>{
    const out=r.slice()
    for(let i=0;i<24;i++)add(out,rows[i],coeff(24+k,i))
    return out
  })
  for(let j=0;j<width;j++){
    const s=code(synd.map(v=>v[j]))
    if(!s)continue
    const fixes=locate(s)
    if(!fixes)fail('Too much data was lost in this rendition. Ask the sender for another resolution.')
    for(const i of fixes)rows[i>>3][j]^=128>>(i&7)
  }
  return rows.slice(0,24)
}

function sampler(w,h,{index,b}){
  const coords=(n,length)=>[.35,.65].map(d=>Int32Array.from({length:n},(_,i)=>(i+d)*length/n))
  const [x1,x2]=coords(240,w),[y1,y2]=coords(135,h),cells=new Float32Array(240*135)
  return (buf,{offset,stride},width)=>{
    for(let r=0,p=0;r<135;r++){
      const a=offset+y1[r]*stride,c=offset+y2[r]*stride
      for(let j=0;j<240;j++)cells[p++]=(buf[a+x1[j]]+buf[a+x2[j]]+buf[c+x1[j]]+buf[c+x2[j]])*.25
    }
    const row=new Uint8Array(12+width)
    const bit=(i,val)=>{if(val>=0)row[i>>3]|=128>>(i&7)}
    if(!b){
      for(let i=0;i<8*row.length;i++)bit(i,cells[i]-126)
    }else{
      for(let r=0;r<45;r++)for(let j=0;j<80;j++){
        const pos=r*720+j*3
        let sum=0
        for(let k=0;k<720;k+=240)sum+=cells[pos+k]+cells[pos+k+1]+cells[pos+k+2]
        if(index)bit(r*80+j,sum-9*126)
        else for(let k=0;k<720;k+=240)for(let x=pos+k;x<pos+k+3;x++)bit(x,cells[x]-(sum>=9*126?198:54))
      }
    }
    return row
  }
}
async function extract(bytes,geometry,accept,readSample=null){
  const {height,n,a,b,index,repair}=geometry,width=index?b:a,count=24+repair
  const mp4=createFile()
  let malformed=false
  mp4.onError=()=>{malformed=true}
  bytes.fileStart=0
  mp4.appendBuffer(bytes);mp4.flush()
  const tracks=mp4.getInfo().videoTracks,v=tracks[0]
  if(readSample&&(mp4.getInfo().isFragmented||mp4.getInfo().tracks.length!==1))fail('Expected one Mux video track.')
  if(malformed||tracks.length!==1||!/^avc[13]\./i.test(v.codec)||v.video.height!==height||
     v.video.width>1920||Math.abs(v.video.width/height-16/9)>.06)fail('This player requires a compatible H.264 MP4 rendition.')
  const samples=mp4.getTrackSamplesInfo(v.id),box=samples[0]?.description?.avcC
  if(!box||samples.length>n*count+32)fail('Incomplete or unsupported video frames.')
  const config={codec:v.codec,codedWidth:v.video.width,codedHeight:height,
    description:bytes.slice(box.start+box.hdr_size,box.start+box.size)}
  if(!self.VideoDecoder||!(await VideoDecoder.isConfigSupported(config)).supported)
    fail('This browser needs WebCodecs with H.264 support. Try current Chrome or Safari.')
  const sample=sampler(v.video.width,height,geometry)
  const q=[]
  let error=false,submitted=0,drained=false,flushing,buf
  const decoder=new VideoDecoder({output:f=>q.push(f),error:()=>{error=true}})
  try{
    decoder.configure(config)
    for(let i=0;i<samples.length;i++){
      while(submitted<Math.min(samples.length,i+20)){
        const s=samples[submitted++]
        const data=readSample?await readSample(s):new Uint8Array(bytes,s.offset,s.size)
        decoder.decode(new EncodedVideoChunk({type:s.is_sync?'key':'delta',
          timestamp:Math.round(s.cts*1e6/v.timescale),data}))
      }
      if(!flushing&&submitted===samples.length)flushing=decoder.flush().then(()=>{drained=true},()=>{error=true})
      const t=performance.now()
      while(!q.length){
        if(drained||error||performance.now()-t>15000)fail('The browser could not decode this video.')
        await new Promise(r=>setTimeout(r,2))
      }
      const f=q.shift()
      try{
        if(!['I420','NV12','I422','I444'].includes(f.format)||f.visibleRect.height!==height||f.visibleRect.width!==v.video.width)
          fail('This device cannot read the carrier pixels. Try a different browser.')
        const size=f.allocationSize()
        if(!buf||buf.length<size)buf=new Uint8Array(size)
        const [y]=await f.copyTo(buf)
        accept(sample(buf,y,width))
      }finally{f.close()}
    }
    await flushing
    if(error||q.length)fail('Incomplete carrier frames.')
  }finally{
    if(decoder.state!=='closed')decoder.close()
    for(const f of q)f.close()
  }
}

// Stream's independent fMP4 segments each start on a keyframe. Reuse the init
// box. Retain one alignment window plus unfinished erasure groups, not the
// full compressed rendition or a movie-sized JS array.
async function recover(data){
  const {n,a,b,index}=data,width=index?b:a
  // Internal callers may omit cadence only for original 30-frame messages.
  const repairFrames=data.repair===undefined?6:data.repair,count=24+repairFrames
  if(!Number.isInteger(repairFrames)||repairFrames<0||repairFrames>10||
      !Number.isSafeInteger(n)||n<1||n>36000||n*count>30*36000||
      !Number.isSafeInteger(a)||a<1||a>4038||
      !Number.isSafeInteger(b)||b<0||b>438||
      !Number.isInteger(index)||index<0||index>(b?1:0))fail('Invalid carrier geometry.')
  data={...data,repair:repairFrames}
  const parts=new Array(n),groups=new Map(),aligned=[]
  let frames=0,repaired=false
  const accept=row=>{
    if(++frames>n*count+32)fail('Unexpected number of carrier frames.')
    const payload=row.subarray(8,8+width)
    if(valid(row,index?24:8,n,count)){
      const seq=new DataView(row.buffer).getUint32(3)
      if(!parts[seq]){
        const set=groups.get(seq)||new Map()
        set.set(row[7],payload)
        if(set.size===24){
          parts[seq]=new Blob(erasures(set));groups.delete(seq)
        }else groups.set(seq,set)
      }
    }
    // Keep the original aligned bit-repair algorithm only for its 30-row code.
    if(repairFrames===6){
      aligned.push(payload)
      if(aligned.length===count){
        const seq=frames/count-1
        if(seq<n&&!parts[seq]){
          try{
            parts[seq]=new Blob(repair(aligned.map(x=>x.slice()),width))
            groups.delete(seq);repaired=true
          }catch(e){if(!e.safe)throw e}
        }
        aligned.length=0
      }
    }
    if(frames%15===0)progress('Recovering movie data',5+Math.round(89*Math.min(frames/(n*count),1)))
  }
  if(data.mux){
    const {muxSource}=await import('./mux-source.js')
    const source=await muxSource(data,fail)
    await extract(source.header,data,accept,source.sample)
  }else{
    const {init,urls}=await download(data)
    for(const path of urls){
      const {blob}=await get(path)
      if(!blob.size)fail('Stream returned an empty segment.')
      const segment=init?new Blob([init,blob]):blob
      await extract(await segment.arrayBuffer(),data,accept)
    }
  }
  if((repaired&&frames!==n*count)||parts.includes(undefined))fail('Too many missing frames to verify this movie.')
  return new Blob(parts)
}
self.onmessage=async({data})=>{
  try{
    const cipher=await recover(data)
    postMessage({cipher})
  }catch(e){
    postMessage({error:e.safe?e.message:data.mux?'Mux unavailable. Check the signed link, CORS and WebCodecs support.':'Stream unavailable. Check the signed link, permitted origins and browser support.'})
  }
}
