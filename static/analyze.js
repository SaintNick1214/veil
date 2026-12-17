'use strict';
// No keys or provider calls. This worker owns the clear source and the candidate MP4s.
const progress=(text,pct)=>postMessage({text,pct})
function stop(message){throw Object.assign(new Error(message),{safe:true})}
const unsupported='Quality analysis needs a constant-frame-rate H.264 MP4. Use 100 · Exact file to keep this video unchanged.'
const one=(v,name)=>{if(!v)stop(name||unsupported);return v}
const readFile=async file=>{
  const {createFile}=await import('/mp4box.all.mjs')
  const bytes=await file.arrayBuffer(), mp4=createFile()
  bytes.fileStart=0
  let failed=false
  mp4.onError=()=>{failed=true}
  mp4.appendBuffer(bytes);mp4.flush()
  const info=mp4.getInfo()
  one(!failed && info.videoTracks.length===1)
  const sound=info.audioTracks.map(t=>mp4.getTrackSamplesInfo(t.id))
  const captions=info.tracks.filter(t=>t.id!==info.videoTracks[0].id&&!info.audioTracks.some(a=>a.id===t.id))
  one(captions.every(t=>/^tx3g|^wvtt/.test(t.codec)))
  const textTracks=captions.map(t=>mp4.getTrackSamplesInfo(t.id))
  const v=info.videoTracks[0],audio=info.audioTracks[0]
  one(/^avc[13]\./i.test(v.codec) && v.nb_samples>1)
  const samples=mp4.getTrackSamplesInfo(v.id)
  const avc=one(samples[0]?.description?.avcC)
  const avcc=bytes.slice(avc.start+avc.hdr_size,avc.start+avc.size)
  one(new Uint8Array(avcc)[0]===1)
  const ordered=[...samples].sort((a,b)=>a.cts-b.cts)
  const origin=ordered[0].cts
  const times=ordered.map(b=>(b.cts-origin)/v.timescale)
  const getData=sample=>new Uint8Array(bytes,sample.offset,sample.size)
  const audioSamples=audio?mp4.getTrackSamplesInfo(audio.id):[]
  return {bytes,v,audio,samples,ordered,avcc,times,getData,origin,audioSamples,sound,textTracks}
}
function independent(b,nb){
  // Only ordinary non-reference AVC slices. Reject unusual or mixed packets.
  let pos=0
  if(!b.length)return false
  while(pos<b.length){
    if(pos+nb>=b.length)return false
    let len=0
    for(let j=0;j<nb;j++)len=len*256+b[pos++]
    if(!len||pos+len>b.length||b[pos]!==1)return false
    pos+=len
  }
  return pos===b.length
}
function inspect(input){
  const {v,ordered,times,samples,avcc}=input
  const {width,height}=v.video
  one(width>0&&height>0)
  // Normalize only the reference and candidate planes when they exceed
  // the WebAssembly meter's supported geometry. This never resizes output.
  const scale=Math.min(1,4096/width,4096/height,Math.sqrt(4500000/(width*height)))
  const scaled=x=>Math.max(64,Math.floor(x*scale/2)*2)
  const mw=scaled(width),mh=scaled(height)
  const meter=mw===width&&mh===height?'':mw+'×'+mh
  const dt=times.at(-1)/(times.length-1),fps=1/dt
  one(Number.isFinite(fps)&&fps>0&&times.every((t,i)=>Math.abs(t-i*dt)<Math.max(.0001,.015*dt)))
  one(!v.edits?.length||(v.edits.length===1&&Math.abs(v.edits[0].media_time-input.origin)<2))
  const nbytes=(new Uint8Array(avcc)[4]&3)+1
  const eligible=new Set()
  for(let i=1;i<ordered.length-1;i++){
    const s=ordered[i]
    if(!s.is_sync&&!eligible.has(i-1)&&independent(input.getData(s),nbytes))eligible.add(i)
  }
  one(samples.every((s,i)=>s.number===i&&s.size>0&&s.offset>=0&&s.offset+s.size<=input.bytes.byteLength))
  return {fps,eligible,width,height,mw,mh,meter}
}
function packetMatch(input,a,output,b){
  if(!a||!b||a.size!==b.size)return false
  const x=input.getData(a),y=output.getData(b)
  for(let i=0;i<x.length;i++)if(x[i]!==y[i])return false
  return true
}
function tracksMatch(input,output,muted){
  const sounds=muted?[]:input.sound
  if(sounds.length!==output.sound.length||input.textTracks.length!==output.textTracks.length)return false
  const same=(a,b)=>a.length===b.length&&a.every((s,i)=>packetMatch(input,s,output,b[i]))
  if(!sounds.every((a,i)=>same(a,output.sound[i])))return false
  // MP4 remuxers can add an empty final text sample. Verify each nonempty cue.
  const cues=a=>a.filter(s=>s.size>2)
  return input.textTracks.every((a,i)=>same(cues(a),cues(output.textTracks[i])))
}
async function checkMovie(input,blob,omits,muted){
  const r=await readFile(blob),ordered=input.ordered
  if(r.ordered.length!==ordered.length-omits.size||r.v.codec!==input.v.codec)return false
  if(r.avcc.byteLength!==input.avcc.byteLength||new Uint8Array(r.avcc).some((b,i)=>b!==new Uint8Array(input.avcc)[i]))return false
  if(r.v.edits?.length&&(r.v.edits.length!==1||Math.abs(r.v.edits[0].media_time-r.origin)>2))return false
  for(let i=0,j=0;i<ordered.length;i++)if(!omits.has(i)){
    if(Math.abs(input.times[i]-r.times[j])>.0002||!packetMatch(input,ordered[i],r,r.ordered[j]))return false
    j++
  }
  return tracksMatch(input,r,muted)
}
function filter(input,dropped){
  const terms=[...dropped].map(k=>'eq(n,'+input.ordered[k].number+')')
  const groups=[]
  while(terms.length)groups.push('('+terms.splice(0,16).join('+')+')')
  return "noise=drop='"+groups.join('+')+"'"
}
async function muxer(file,input){
  importScripts('/media-command.js')
  function run(args,notify){
    return mediaCommand(file,['-hide_banner','-loglevel','error','-protocol_whitelist','file','-i','/input/source',...args],notify)
  }
  let muted=false
  if(input.audio && input.sound.length===1){
    try{
      const pcm=await run(['-map','0:a:0','-vn','-xerror','-f','f32le','audio.pcm'])
      const a=input.audio.audio
      const duration=pcm.byteLength/(4*a.sample_rate*a.channel_count)
      muted=pcm.byteLength>0&&Math.abs(duration-input.audio.duration/input.audio.timescale)<.12&&new Float32Array(pcm.buffer,pcm.byteOffset,pcm.byteLength/4).every(x=>x===0)
    }catch{}
  }
  async function mux(dropped){
    const args=['-map','0:v:0','-map_metadata','-1','-map_chapters','-1','-c:v','copy']
    if(muted||!input.audio)args.push('-an')
    else args.push('-map','0:a','-c:a','copy')
    if(input.textTracks.length)args.push('-map','0:s','-c:s','copy')
    if(dropped.size)args.push('-bsf:v',filter(input,dropped))
    const bytes=await run([...args,'-movflags','+faststart','planned.mp4']).catch(()=>null)
    const blob=bytes&&new Blob([bytes],{type:'video/mp4'})
    one(blob&&await checkMovie(input,blob,dropped,muted),'This file could not be repacked with matching pictures and timing. Choose 100 · Exact file.')
    return blob
  }
  async function reencode(goal){
    const crf=Math.round(49-.35*goal)
    const args=['-map','0:v:0','-map_metadata','-1','-map_chapters','-1',
      '-c:v','libx264','-threads','1','-preset','veryfast','-crf',String(crf),
      '-pix_fmt','yuv420p','-vsync','0','-bf','0']
    if(muted||!input.audio)args.push('-an')
    else args.push('-map','0:a','-c:a','copy')
    if(input.textTracks.length)args.push('-map','0:s','-c:s','copy')
    const bytes=await run([...args,'-movflags','+faststart','candidate.mp4'],time=>{
      const f=Math.min(1,time/1e6/input.times.at(-1))
      if(Number.isFinite(f))progress('Encoding candidate in this tab · CRF '+crf,3+27*f)
    }).catch(()=>null)
    if(!bytes)return null
    const blob=new Blob([bytes],{type:'video/mp4'})
    const movie=await readFile(blob)
    const timed=movie.times.length===input.times.length&&movie.times.every((v,i)=>Math.abs(v-input.times[i])<.0003)
    const sound=tracksMatch(input,movie,muted)
    if(!timed||!sound||movie.v.video.width!==input.v.video.width||movie.v.video.height!==input.v.video.height)return null
    return {blob,movie,crf}
  }
  return {mux,muted,reencode}
}

// Average source luma over matching rectangles in both frames. Replicate
// samples for tiny inputs that require a larger plane in libvmaf.
function normalizeLuma(src,y,dest,stride,{width,height,mw,mh}){
  for(let r=0;r<mh;r++){
    const top=Math.floor(r*height/mh),bottom=Math.max(top+1,Math.floor((r+1)*height/mh))
    for(let c=0;c<mw;c++){
      const left=Math.floor(c*width/mw),right=Math.max(left+1,Math.floor((c+1)*width/mw))
      let sum=0
      for(let j=top;j<bottom;j++){
        const at=y.offset+j*y.stride
        for(let i=left;i<right;i++)sum+=src[at+i]
      }
      dest[r*stride+c]=Math.round(sum/((right-left)*(bottom-top)))
    }
  }
}
async function* decoderPlanes(input,spec,api,stride,other){
  const {width,height,eligible}=spec
  const {v,samples,origin,avcc,times,getData}=input
  const why='Scoring needs a browser with WebCodecs and 8-bit SDR H.264 decoding. Try desktop Chrome or choose Exact file.'
  one(self.VideoDecoder,why)
  const config={codec:v.codec,codedWidth:width,codedHeight:height,description:avcc,hardwareAcceleration:'prefer-software'}
  one((await VideoDecoder.isConfigSupported(config)).supported,why)
  const q=[]
  let error=false,submitted=0,drained=false,flushing,buffer
  const decoder=new VideoDecoder({output:f=>q.push(f),error:()=>{error=true}})
  try{
    decoder.configure(config)
    for(let i=0;i<samples.length;i++){
      while(submitted<Math.min(samples.length,i+20)){
        const s=samples[submitted++]
        decoder.decode(new EncodedVideoChunk({type:s.is_sync?'key':'delta',
          timestamp:Math.round((s.cts-origin)*1e6/v.timescale),data:getData(s)}))
      }
      if(!flushing&&submitted===samples.length)flushing=decoder.flush().then(()=>{drained=true},()=>{error=true})
      const then=performance.now()
      while(!q.length){
        one(!drained&&!error&&performance.now()-then<15000,why)
        await new Promise(resolve=>setTimeout(resolve,2))
      }
      const frame=q.shift()
      try{
        one(Math.abs(frame.timestamp-times[i]*1e6)<3&&frame.visibleRect.width===width&&frame.visibleRect.height===height)
        one(['I420','NV12','I422','I444'].includes(frame.format)&&!['pq','hlg'].includes(frame.colorSpace.transfer),why)
        const need=frame.allocationSize()
        if(!buffer||buffer.length<need)buffer=new Uint8Array(need)
        const [y]=await frame.copyTo(buffer)
        const dest=new Uint8Array(api.memory.buffer,api.plane(i+other),stride*spec.mh)
        if(spec.meter)normalizeLuma(buffer,y,dest,stride,spec)
        else if(stride===width&&y.stride===width)dest.set(buffer.subarray(y.offset,y.offset+width*height))
        else for(let row=0,p=y.offset;row<height;row++,p+=y.stride)dest.set(buffer.subarray(p,p+width),row*stride)
      }finally{frame.close()}
      yield i
    }
    await flushing
    one(!error&&!q.length,why)
  }finally{
    if(decoder.state!=='closed')decoder.close()
    for(const f of q)f.close()
  }
}
async function scoreFrames(input,spec,candidate=null){
  const {width,height,eligible}=spec, {times}=input
  const why='Scoring was unavailable in this browser. Choose 100 for an exact file.'
  const {instance}=await WebAssembly.instantiate(await(await fetch('/meter.wasm')).arrayBuffer(),{
    wasi_snapshot_preview1:{fd_write:()=>8,fd_seek:()=>8,fd_close:()=>8,random_get:()=>8}})
  const api=instance.exports
  api._initialize()
  const stride=api.setup(spec.mw,spec.mh)
  one(stride>=spec.mw,why)
  const frames=decoderPlanes(input,spec,api,stride,0)
  const test=candidate&&decoderPlanes(candidate,spec,api,stride,1)
  try{
    for await(const i of frames){
      if(test)one((await test.next()).value===i)
      one(!api.measure(i,+(!!candidate||eligible.has(i))),why)
      if(i%4===0)progress('Measuring VMAF'+(spec.meter?' at '+spec.meter:'')+' · '+(i+1)+' of '+times.length+' frames',
        candidate?31+63*(i+1)/times.length:4+90*(i+1)/times.length)
    }
    if(test)one((await test.next()).done)
  }finally{await test?.return()}
  one(!api.finish(),why)
  const baseline=times.map((_,i)=>api.read_score(i,0))
  const held=times.map((_,i)=>api.read_score(i,+(!!candidate||eligible.has(i))))
  one([...baseline,...held].every(n=>n>=0&&n<=100),why)
  return {baseline,held}
}
function summary(scores,input,spec){
  const mean=a=>a.reduce((x,y)=>x+y,0)/a.length
  const width=Math.max(1,Math.round(spec.fps)),mins=[]
  for(let i=0;i<scores.length;i+=width)mins.push(mean(scores.slice(i,i+width)))
  const worst=scores.reduce((a,b)=>Math.min(a,b),Infinity)
  return {mean:mean(scores),low:mins.reduce((a,b)=>Math.min(a,b),Infinity),worst,minAt:input.times[scores.indexOf(worst)]}
}
function planHolds(input,{fps,eligible},{baseline,held},goal){
  const dropped=new Set(),scores=baseline.slice(),width=Math.max(1,Math.round(fps))
  const mean=a=>a.reduce((x,y)=>x+y,0)/a.length
  const cost=k=>Math.max(0,baseline[k]-held[k])
  const price=k=>cost(k)/input.ordered[k].size
  // Only isolated non-reference frames are eligible. Motion depends solely on the reference.
  const windows=Array.from({length:Math.ceil(scores.length/width)},(_,i)=>scores.slice(i*width,(i+1)*width))
  for(const k of [...eligible].sort((a,b)=>price(a)-price(b))){
    const window=windows[Math.floor(k/width)]
    if(mean(window)-cost(k)/window.length<goal+.03)continue
    scores[k]=window[k%width]=held[k];dropped.add(k)
  }
  const low=windows.reduce((a,b)=>Math.min(a,mean(b)),Infinity), worst=scores.reduce((a,b)=>Math.min(a,b),Infinity)
  return {dropped,mean:mean(scores),low,worst,minAt:input.times[scores.indexOf(worst)]}
}
self.onmessage=async({data:{file,goal,cached}})=>{
  try{
    progress('Checking frame timing and audio locally',1)
    const input=await readFile(file),spec=inspect(input),{mux,muted,reencode}=await muxer(file,input)
    const all=await mux(new Set())
    const profiles={all:{blob:all,held:0}}
    let holdScores
    if(goal!=='all'){
      one(Number.isInteger(goal)&&goal>=5&&goal<100)
      if(goal<90){
        const trial=await reencode(goal)
        let fallbackReason='The smaller encode could not preserve timing and audio.'
        if(trial){
          const scores=await scoreFrames(input,spec,trial.movie)
          const stats=summary(scores.held,input,spec)
          if(stats.low>=goal&&trial.blob.size<all.size)
            profiles[goal]={...stats,blob:trial.blob,held:0,crf:trial.crf}
          else fallbackReason=stats.low<goal?'The compressed movie missed the target.':'Repacking was smaller than re-encoding.'
        }
        if(!profiles[goal]){
          const scores=cached||await scoreFrames(input,spec)
          holdScores=scores
          const {dropped,...stats}=planHolds(input,spec,scores,goal)
          profiles[goal]=stats.low<goal?{unavailable:true}:{...stats,blob:dropped.size?await mux(dropped):all,held:dropped.size,fallbackReason}
        }
      }else{
        holdScores=cached||await scoreFrames(input,spec)
        for(const target of new Set([goal,90,95,98])){
          const {dropped,...stats}=planHolds(input,spec,holdScores,target)
          progress('Verifying picture timing · VMAF '+target,96)
          profiles[target]=stats.low<target?{unavailable:true}:{...stats,blob:dropped.size?await mux(dropped):all,held:dropped.size}
        }
      }
    }
    postMessage({done:true,profiles,holdScores,muted,frameCount:input.samples.length,meter:spec.meter,fps:spec.fps,hasAudio:!!input.audio})
  }catch(e){postMessage({done:true,error:e.safe?e.message:'Could not score this file. Choose 100 for the exact file or try a compact clip.'})}
}
