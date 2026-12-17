'use strict';
importScripts('/keys.js','/sha256.js');
// One isolated worker per test. WORKERFS reads the selected file by range.
const u32=(a,i,v)=>new DataView(a.buffer,a.byteOffset,a.byteLength).setUint32(i,v);
async function seal(input,index,n,asset,single=false,master=null,notify=()=>{},repair=2){
  const data=input instanceof Blob?input:new Blob([input]);
  const width=Math.ceil((Math.ceil(data.size/n)+20)/24);
  if(width>[4038,438][index])throw Error('This clip exceeded the carrier capacity. Try a longer selection or a lower resolution.');
  const key=master?await MovieCrypto.layer(master,asset,index):await crypto.subtle.generateKey({name:'AES-GCM',length:256},false,['encrypt','decrypt']);
  const size=width*24,cap=size-20;
  const parts=[],sha=await hashwasm.createSHA256();
  const meta=new Uint8Array(32),view=new DataView(meta.buffer);
  meta.set([79,68,67,single?54:55]);meta.set(asset,4);
  meta[20]=index;meta[21]=repair;view.setUint16(22,width);u32(meta,24,data.size);
  view.setUint16(28,n);
  // Batch file reads. Only one batch of plaintext and ciphertext needs a JS array.
  for(let start=0;start<n;start+=64){
    const end=Math.min(start+64,n),batch=new Uint8Array((end-start)*size);
    const bytes=new Uint8Array(await data.slice(start*cap,end*cap).arrayBuffer());
    sha.update(bytes);
    for(let i=start;i<end;i++){
      const j=i-start,block=bytes.subarray(j*cap,(j+1)*cap);
      const plain=new Uint8Array(size-16),iv=new Uint8Array(12);
      u32(plain,0,block.length);plain.set(block,4);u32(iv,8,i);
      view.setUint16(30,i);
      const out=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:meta,tagLength:128},key,plain);
      batch.set(new Uint8Array(out),j*size);
    }
    parts.push(new Blob([batch]));notify(end/n);
  }
  return {cipher:new Blob(parts),detail:{key,meta,width,length:data.size,hash:sha.digest('binary')}};
}
function combine(n,a,b){
  const head=new Uint8Array(11),v=new DataView(head.buffer);
  head.set(a.detail.meta.subarray(0,4));v.setUint16(4,n);v.setUint16(6,a.detail.width);v.setUint16(8,b?.detail.width||0);head[10]=a.detail.meta[21];
  return new Blob(b?[head,a.cipher,b.cipher]:[head,a.cipher]);
}
self.onmessage=async ({data:{file,start,duration,resolution,single=false,minSeconds=0,limit=36000,master=null,repair=2}})=>{
  let stage='loading the private encoder';
  const progress=(label,amount)=>postMessage({label,amount});
  try{
    if(!self.isSecureContext || !crypto.subtle)throw Error('Open the secure preview in a current browser.');
    if(!Number.isInteger(repair)||repair<0||repair>10||!Number.isSafeInteger(minSeconds)||minSeconds<0||
      !Number.isSafeInteger(limit)||limit<1)
      throw Error('The repair setting must be an integer from 0 through 10.')
    const maxGroups=Math.min(36000,Math.floor(30*Math.min(36000,limit)/(24+repair)))
    if(single){
      const n=Math.max(minSeconds,Math.ceil(file.size/96892));
      if(n<1 || n>maxGroups)throw Error('This file exceeds the carrier limit.');
      progress('Encrypting the selected movie in this browser',8);
      const layer=await seal(file,0,n,crypto.getRandomValues(new Uint8Array(16)),true,master,
        part=>progress('Encrypting the selected movie in this browser',8+Math.round(part*91)),repair);
      const packet=combine(n,layer);
      progress('Encrypted movie ready',100);
      postMessage({done:true,n,repair,single:true,mime:file.type||'video/mp4',packet,main:layer.detail});
      return;
    }
    progress('Loading the browser encoder',1);
    importScripts('/media-command.js');
    const n=Math.max(1,Math.ceil(duration-.00001));
    if(!Number.isSafeInteger(n)||n>maxGroups)throw Error('This selection exceeds the 36,000-second Stream upload duration.');
    const asset=crypto.getRandomValues(new Uint8Array(16));
    const layers=[];
    for(let k=0;k<2;k++){
      const height=k?144:resolution,w=Math.round(height*16/9),fps=k?12:24;
      const speed='veryfast';
      stage='encoding the '+height+'p '+(k?'fallback':'movie');
      progress('Encoding '+height+'p '+(k?'fallback':'movie'),k?67:6);
      const report=time=>{
        const pct=Math.min(Math.max(0,time/1e6/duration),1);
        if(Number.isFinite(pct))progress('Encoding '+height+'p '+(k?'fallback':'movie'),Math.round((k?67:6)+pct*(k?26:59)));
      };
      let data;
      for(let attempt=0;attempt<3;attempt++){
        const rate=(k?[42,32,22]:[540,440,340])[attempt];
        const vf='fps='+fps+',scale='+w+':'+height+':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=bicubic,pad='+w+':'+height+':(ow-iw)/2:(oh-ih)/2,setsar=1';
        const args=['-hide_banner','-loglevel','error','-protocol_whitelist','file','-ss',String(start),'-i','/input/source','-t',String(duration),'-map','0:v:0','-map','0:a:0?','-map_metadata','-1','-map_chapters','-1','-vf',vf,
          '-c:v','libx264','-threads','1','-preset',speed,'-pix_fmt','yuv420p','-g',String(fps*2),'-bf','0','-sc_threshold','0',
          '-b:v',rate+'k','-maxrate',rate+'k','-bufsize',Math.floor(rate/2)+'k','-c:a','aac','-ac','1','-ar','24000','-b:a',k?'16k':'48k','-movflags','+faststart','movie.mp4'];
        data=await mediaCommand(file,args,report);
        if(data.length<700)throw Error('This selection has too few frames. Choose a longer section.');
        if(data.length<=n*(k?10492:96892))break;
      }
      stage='encrypting the movie in this browser';
      layers.push(await seal(data,k,n,asset,false,master,undefined,repair));
    }
    const [a,b]=layers;
    const packet=combine(n,a,b);
    postMessage({done:true,n,repair,packet,main:a.detail,base:b.detail});
  }catch(e){
    const safe=/^(This |The browser |Open the )/.test(e.message);
    postMessage({error:safe?e.message:'Failed while '+stage+'. Try a shorter H.264 clip in desktop Chrome.'});
  }
};
