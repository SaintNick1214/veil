'use strict';
// A format hint for a damaged or resized rendition. This exact fixed
// bit pattern contains no ID. It can only suggest a different rendition.
function gridPanelHint(rgba) {
  const text='VEIL PANEL 1080!';
  for (let i=0;i<128;i++) {
    const x=200+2*(i%16), y=8+2*(i>>4);
    const p=4*(240*y+x)+1;
    const value=rgba[p]+rgba[p+4]+rgba[p+960]+rgba[p+964];
    const bit=text.charCodeAt(i>>3)&(128>>(i&7));
    if (bit ? value<640 : value>384) return false;
  }
  return true;
}

// During an in-prefix host seek, both clocks jump to the requested point.
// Let the untouched carrier regain its lead before resuming private output.
// Count advancing media time so a paused or buffering host cannot exhaust
// the hold. A verified complete object needs no further optical input.
function gridPanelClock(video) {
  let complete=false, resumeAt=0;
  return {
    hold(jump) {
      if (jump && !complete) resumeAt=video.currentTime+1.5;
      if (video.currentTime>=resumeAt || video.ended) resumeAt=0;
      return resumeAt>0;
    },
    verified() {
      const held=resumeAt>0;
      complete=true;
      resumeAt=0;
      return held;
    },
  };
}

// One native 1080p frame holds a rolling window of twelve panels. A panel
// carries two ordinary Grid rows from each of four adjacent groups. Both
// the address and CRC are transport hints. Only the private reader can
// authenticate an ODRB record or authorize its presentation.
function gridPanelReader(video, submit) {
  const codes=Uint8Array.from({length:256},(_,x)=>x<56?0:x<131?1:x<205?3:2);
  const slots=new Array(12);
  let footer, image, latest=-1, found=false, closed=false;

  function context(height) {
    const canvas=document.createElement('canvas');
    canvas.width=512;
    canvas.height=height;
    const ctx=canvas.getContext('2d',{alpha:false,willReadFrequently:true});
    ctx.imageSmoothingEnabled=false;
    return ctx;
  }
  function crop(ctx,x,y) {
    const h=ctx.canvas.height;
    ctx.drawImage(video,x,y,512,h,0,0,512,h);
    return ctx.getImageData(0,0,512,h).data;
  }
  function address(pixels) {
    const bytes=new Uint8Array(16);
    const view=new DataView(bytes.buffer);
    // Each header bit spans a four by two patch. Sample the middle pair.
    for (let i=0;i<128;i++) {
      const at=16*i+5;
      if (pixels[at]+pixels[at+4]+pixels[at+2048]+pixels[at+2052]>=512)
        bytes[i>>3]|=128>>(i&7);
    }
    if (view.getUint32(0)!==0x564c5332 || view.getUint32(4)!==0x08010001) return -1;
    let crc=0xffffffff;
    for (let i=0;i<12;i++) {
      crc^=bytes[i];
      for (let b=0;b<8;b++) crc=(crc>>>1)^((crc&1)?0xedb88320:0);
    }
    return ((crc^0xffffffff)>>>0)===view.getUint32(12) ? view.getUint32(8) : -1;
  }
  function decode(slot,pixels) {
    const index=slot.index;
    // The frame can advance between reading the footer and this crop.
    if (address(pixels)!==index) return;
    for (let lane=0;lane<8 && !closed;lane++) {
      if (slot.done & (1<<lane)) continue;
      const group=4*Math.floor(index/13)+(lane>>1);
      const shard=2*(index%13)+(lane&1);
      let p=4097+lane*4050*16;
      const row=new Uint8Array(4050);
      for (let i=0;i<row.length;i++,p+=16)
        row[i]=(codes[pixels[p]]<<6)|(codes[pixels[p+4]]<<4)|
          (codes[pixels[p+8]]<<2)|codes[pixels[p+12]];
      if (new DataView(row.buffer).getUint32(3)!==group || row[7]!==shard ||
          !globalThis.veilGridRows.valid(row,8,group+1,26)) continue;
      if (submit(row,group)) {
        found=true;
        slot.done|=1<<lane;
      }
    }
  }
  function read() {
    if (video.videoWidth!==1920 || video.videoHeight!==1080) {
      if (found) throw Error('Panel Grid needs native resolution.');
      return false;
    }
    const head=crop(footer??=context(2),0,1024);
    let code;
    try { code=address(head); } finally { head.fill(0); }
    if ((code>>>16)!==0x560c) return found;
    const last=code&65535;
    if (last<latest || (!found && last>12)) return found;
    latest=last;
    for (let index=Math.max(0,last-11);index<=last && !closed;index++) {
      const at=index%12;
      if (slots[at]?.index!==index) slots[at]={index,done:0,attempts:0};
      const slot=slots[at];
      if (slot.done===255 || slot.attempts>=6) continue;
      slot.attempts++;
      const raw=crop(image??=context(256),512*(at%3),256*Math.floor(at/3));
      try { decode(slot,raw); } finally { raw.fill(0); }
    }
    return found;
  }
  function clear() {
    closed=true;
    if (footer) footer.canvas.width=0;
    if (image) image.canvas.width=0;
    slots.fill(null);
  }
  return {read,clear};
}
