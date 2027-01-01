'use strict';
// VLS2 (5, pitch, 4, v). Version 1 carries four interleaved regular Grid
// rows. Version 209 spreads those symbols across a short stripe on a UHD
// carrier. The original Grid row and ODRB record formats do not change.
function gridTranscodeStamp(pixels) {
  if (pixels.length<4096) return null;
  const a=new Uint8Array(16);
  for (let i=0;i<128;i++) {
    const j=i*16+5;
    if (pixels[j]+pixels[j+4]+pixels[j+2048]+pixels[j+2052]>=512) a[i>>3]|=128>>(i&7);
  }
  const view=new DataView(a.buffer);
  if (view.getUint32(0)!==0x564c5332 || a[4]!==5 || a[6]!==4 ||
      ![1,2].includes(a[5]) || !(a[7]===1 || (a[7]===209 && a[5]===2))) return null;
  let crc=0xffffffff;
  for (let i=0;i<12;i++) {
    crc^=a[i];
    for (let b=0;b<8;b++) crc=(crc>>>1)^((crc&1)?0xedb88320:0);
  }
  if (((crc^0xffffffff)>>>0)!==view.getUint32(12)) return null;
  return {pitch:a[5],version:a[7],frame:view.getUint32(8)};
}

function gridTranscodeReader(video,submit,hint) {
  let closed=false,profile,last=-1,attempts=0,decoder,stripe,canvas,ctx;
  const luminance=Uint8Array.from({length:256},(_,x)=>x<56?0:x<130?1:x<205?3:2);
  // Exact or lightly changed pixels often already contain all four
  // packet CRCs. Try them before allocating the soft decoder. Any failure
  // falls through to the same bounded optical repair and CRC validation.
  function intact(pixels,version) {
    const packets=[];
    for (let j=0,p=4097;j<4;j++) {
      const row=new Uint8Array(4050);
      for (let i=0;i<4050;i++,p+=16) {
        row[i]=(luminance[pixels[p]]<<6)|(luminance[pixels[p+4]]<<4)|
          (luminance[pixels[p+8]]<<2)|luminance[pixels[p+12]];
      }
      if (globalThis.veilGridRows.valid(row,8,0xffffffff,26)) packets.push(row);
      else if (row.some(x=>x)) return false;
    }
    if (!packets.length) return false;
    for (const row of packets) if (!closed) submit(row,id(row),version);
    return true;
  }
  const id=row=>new DataView(row.buffer,row.byteOffset,row.byteLength).getUint32(3);
  function crop(pitch,height) {
    canvas??=document.createElement('canvas');
    ctx??=canvas.getContext('2d',{willReadFrequently:true});
    const phase=pitch===4/3 && height===162;
    const w=phase?683:512,h=phase?216:height;
    if (canvas.width!==w || canvas.height!==h) {canvas.width=w;canvas.height=h;}
    ctx.imageSmoothingEnabled=!phase && pitch!==1;
    if (ctx.imageSmoothingEnabled) ctx.imageSmoothingQuality='low';
    ctx.drawImage(video,0,0,phase?w:512*pitch,phase?h:height*pitch,0,0,w,h);
    const pixels=ctx.getImageData(0,0,w,h).data;
    if (!phase) return pixels;
    try { return gridOpticalPhase(pixels); } finally {pixels.fill(0);}
  }
  // A damaged marker can explain why an authorized video stayed public.
  // Require four distinct, changing checksum fields with the same strong
  // fixed prefix. This can only request a warning. Neither the address nor
  // any row is derived from these samples, even on a near-perfect match.
  const hints=new Map();
  function observePrefix(pixels,pitch) {
    if (video.paused || video.seeking || !Number.isFinite(video.currentTime)) return;
    const bit=i=>{
      const j=i*16+5;
      return (pixels[j]+pixels[j+4]+pixels[j+2048]+pixels[j+2052])/4;
    };
    // Compact, wide, UHD and an earlier high-density experimental carrier.
    for (const word of [0x05010401,0x05020401,0x050204d1,0x10010001]) {
      const expect=i=>((i<32?0x564c5332:word)>>>(31-(i&31)))&1;
      let hi=0,lo=0,n=0;
      for (let i=0;i<64;i++) {
        if (expect(i)) {hi+=bit(i);n++;} else lo+=bit(i);
      }
      hi/=n;
      lo/=(64-n);
      if (hi-lo<42) continue;
      const threshold=(hi+lo)/2;
      let errors=0;
      for (let i=0;i<64;i++) errors+=Number(bit(i)>threshold)^expect(i);
      if (errors>5) continue;
      let crc=0;
      for (let i=96;i<128;i++) crc=(crc<<1)|Number(bit(i)>threshold);
      const at=video.currentTime;
      let state=hints.get(pitch);
      if (!state || state.word!==word || at<state.start || at-state.start>8) {
        state={word,start:at,last:-1,seen:new Set()};
        hints.set(pitch,state);
      }
      if (at-state.last<.024 || state.seen.has(crc)) return;
      state.last=at;
      if (state.seen.size<4) state.seen.add(crc);
      if (state.seen.size===4 && at-state.start>=.28) hint();
      return;
    }
  }
  function probe(pitch,track=false) {
    const head=crop(pitch,2);
    try {
      const mark=gridTranscodeStamp(head);
      if (track && !mark) observePrefix(head,pitch);
      return mark;
    } finally {head.fill(0);}
  }
  function detect() {
    const w=video.videoWidth,h=video.videoHeight;
    if (profile && profile.width===w && profile.height===h) return profile;
    if (Math.abs(w-h*16/9)>1 || h<240 || h>2160 || video.duration<3) return null;
    // Header-only probes at smaller pitches can suggest restarting at
    // native resolution. They never authorize a stream or produce data.
    for (const pitch of [1,2]) {
      const actual=pitch*h/1080;
      if (actual>2 || actual*512>w || actual*162>h) continue;
      const mark=probe(actual,!profile);
      if (!mark) continue;
      const hd=mark.version===1 && mark.pitch===pitch &&
        (h===1080 || (pitch===2 && h===720));
      const uhd=mark.version===209 && pitch===1 && (h===2160 || h===1440);
      if (!hd && !uhd) {hint();return null;}
      if (profile && (profile.version!==mark.version || profile.pitch!==mark.pitch))
        throw Error('Changed Grid profile.');
      if (!profile && mark.frame>=(uhd?26:32)) {hint();return null;}
      profile={pitch:mark.pitch,version:mark.version,actual,width:w,height:h};
      return profile;
    }
    return null;
  }

  // The first four stripes span two groups apiece. Later stripes rotate
  // four adjacent groups. A single bounded bank is reused for the movie.
  function createStripe() {
    const phase=new Uint8Array(81000);
    let seed=0x52bd1199;
    for (let i=0;i<phase.length;i++) {
      seed=(Math.imul(1664525,seed)+1013904223)>>>0;
      phase[i]=(seed>>>16)%26;
    }
    const bank=new Uint16Array(26*81000),sample=new Uint16Array(81000);
    let index=-1,received=0,done=false;
    function flush() {
      if (closed || done || index<0) return;
      done=true;
      const first=index<4,length=first?13:26,base=first?2*index:8+4*(index-4);
      if (received<length-Math.floor(length/5)) return;
      for (let r=0;r<length && !closed;r++) {
        for (let i=0;i<81000;i++) {
          const t=r-(first?phase[i]%13:phase[i]);
          sample[i]=bank[(t<0?t+length:t)*81000+i];
        }
        decoder.decode(sample,0,1,(row,j)=>{
          const group=base+(first?(j&1):j);
          if (!closed && id(row)===group && row[7]===r+(first && j>=2?13:0))
            submit(row,group,'stripe');
        },34);
      }
      sample.fill(0);
    }
    function add(frame,pixels) {
      const first=frame<52;
      const next=first?Math.floor(frame/13):4+Math.floor((frame-52)/26);
      const slot=first?frame%13:(frame-52)%26;
      if (next!==index) {
        flush();
        if (closed) return;
        index=next;
        bank.fill(256);
        received=0;
        done=false;
      }
      if (done) return;
      const start=81000*slot;
      if (bank[start]===256) received++;
      for (let i=0;i<81000;i++) bank[start+i]=pixels[4097+4*i];
      if (slot===(first?12:25)) flush();
    }
    return {add,clear(){bank.fill(0);sample.fill(0);}};
  }
  function read() {
    if (closed) return false;
    const mode=detect();
    if (!mode) {
      if (profile) throw Error('Unsupported Grid rendition.');
      return false;
    }
    // Filter repeated UHD pictures before the expensive resampling pass.
    // At 1080p one canvas read is cheaper than resizing it twice per frame.
    if (mode.actual===4/3) {
      const head=probe(mode.actual);
      if (!head || head.version!==mode.version || head.pitch!==mode.pitch ||
          (head.frame===last && (attempts>=3 || mode.version===209))) return true;
    }
    const pixels=crop(mode.actual,162);
    try {
      // A presented frame can change between the inexpensive probe and
      // the payload read. Validate the copy actually used for decoding.
      const b=gridTranscodeStamp(pixels);
      if (!b || b.pitch!==mode.pitch || b.version!==mode.version ||
          b.frame<last || b.frame>=2900000 ||
          (b.frame===last && (attempts>=3 || mode.version===209))) return true;
      if (b.frame!==last) {last=b.frame;attempts=0;}
      ++attempts;
      const schedule=mode.pitch===2?'wide':'compact';
      if (mode.version===1 && intact(pixels,schedule)) {
        attempts=3;
        return true;
      }
      decoder??=gridOpticalDecoder();
      if (mode.actual!==4/3) gridOpticalFit(pixels);
      if (mode.version===209) {
        stripe??=createStripe();
        stripe.add(last,pixels);
      } else {
        const done=decoder.decode(pixels,4097,4,row=>{
          if (!closed) submit(row,id(row),schedule);
        },9);
        if (done===15) attempts=3;
      }
      return true;
    } finally {pixels.fill(0);}
  }
  function clear() {
    closed=true;
    hints.clear();
    stripe?.clear();
    decoder?.clear();
    if (canvas) canvas.width=0;
    stripe=decoder=profile=ctx=canvas=null;
  }
  return {read,clear};
}
