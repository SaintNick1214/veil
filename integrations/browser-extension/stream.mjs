// Progressive ISO BMFF → MSE using the pinned MP4Box.js. This module runs
// inside the private frame. It sees verified records, never keys or locators.
import {createFile} from './mp4box.all.mjs';

const MiB=1024*1024;
function requireValue(ok) {
  if (!ok) throw Error('Unsupported playback track or media index.');
}

function sourceReader({chunk,size}, read, signal) {
  const cache=new Map();
  signal.addEventListener('abort',()=>cache.clear(),{once:true});
  return async function slice(start,count) {
    requireValue(Number.isSafeInteger(start) && start>=0 && Number.isSafeInteger(count) &&
      count>0 && count<=6*MiB && start+count<=size);
    const dest=new Uint8Array(count);
    for (let copied=0;copied<count;) {
      signal.throwIfAborted();
      const pos=start+copied,index=Math.floor(pos/chunk),offset=pos%chunk;
      let block=cache.get(index);
      if (!block) {
        block=await read(index);
        signal.throwIfAborted();
        requireValue(block.length===Math.min(chunk,size-index*chunk));
        if (cache.size>=Math.floor(3*MiB/chunk)) cache.delete(cache.keys().next().value);
        cache.set(index,block);
      }
      const take=Math.min(block.length-offset,count-copied);
      dest.set(block.subarray(offset,offset+take),copied);
      copied+=take;
    }
    return dest;
  };
}

export async function indexOfMovie(slice,size) {
  // Skip mdat by its declared length, including when moov is at the end.
  // Never follow an external data reference. Read only this approved asset.
  let ftyp;
  for (let pos=0,n=0;pos<size && n<64;n++) {
    const head=await slice(pos,Math.min(16,size-pos));
    const view=new DataView(head.buffer);
    const type=String.fromCharCode(...head.subarray(4,8));
    let length=view.getUint32(0);
    if (length===1) length=Number(view.getBigUint64(8));
    requireValue(Number.isSafeInteger(length) && length>=8 && pos+length<=size);
    if (!pos) {
      requireValue(type==='ftyp' && length<=4096);
      ftyp=await slice(0,length);
    } else if (type==='moov') {
      const moov=await slice(pos,length);
      const header=new Uint8Array(ftyp.length+moov.length);
      header.set(ftyp);
      header.set(moov,ftyp.length);
      header.buffer.fileStart=0;
      const file=createFile();
      file.onError=()=>requireValue(false);
      file.appendBuffer(header.buffer);
      const info=file.getInfo();
      requireValue(!info.isFragmented && info.videoTracks?.length===1 &&
        info.audioTracks.length<=1 && info.tracks.length===1+info.audioTracks.length &&
        Number.isFinite(info.duration/info.timescale) && info.duration/info.timescale>0);
      const tracks=info.tracks.map(t=>{
        const video=t.type==='video';
        const mime=(video?'video':'audio')+'/mp4; codecs="'+t.codec+'"';
        requireValue((video?/^avc[13]\.[a-z0-9]{6}$/i:/^mp4a\.40\.\d+$/).test(t.codec) &&
          MediaSource.isTypeSupported(mime));
        const samples=file.getTrackById(t.id).samples;
        requireValue(samples.length>0 && samples.length<=500000 && samples[0].is_sync);
        for (const s of samples) requireValue(Number.isSafeInteger(s.offset) && s.offset>=0 &&
          s.size>0 && s.size<=4*MiB && s.offset+s.size<=size && s.timescale>0 && s.duration>0);
        file.setSegmentOptions(t.id,null,{nbSamples:24});
        return {id:t.id,mime,samples,video,at:0};
      });
      file.onSegment=()=>{};
      const init=file.initializeSegmentation('per-track');
      return {file,tracks,init,duration:info.duration/info.timescale,indexEnd:pos+length};
    }
    pos+=length;
  }
  requireValue(false);
}

function update(buffer,action,signal) {
  return new Promise((ok,fail)=>{
    signal.throwIfAborted();
    const done=event=>{
      signal.removeEventListener('abort',done);
      for (const name of ['error','abort','updateend']) buffer.removeEventListener(name,done);
      if (event?.type==='updateend') ok();
      else fail(Error('Media buffer unavailable.'));
    };
    signal.addEventListener('abort',done,{once:true});
    for (const name of ['error','abort','updateend']) buffer.addEventListener(name,done);
    try {action();} catch {done();}
  });
}
const seconds=s=>s.dts/s.timescale;
function startAt(track,time) {
  const samples=track.samples;
  let low=0,high=samples.length;
  while (low<high-1) {
    const mid=(low+high)>>1;
    if (seconds(samples[mid])>time) high=mid;
    else low=mid;
  }
  while (low>0 && !samples[low].is_sync) low--;
  return low;
}

export async function streamMovie(video,descriptor,read,signal,urls,onError,panels=false) {
  const slice=sourceReader(descriptor,read,signal);
  const {file,tracks,init,duration}=await indexOfMovie(slice,descriptor.size);
  signal.throwIfAborted();
  // A custom player's controls require equal clocks. Its duration may
  // still grow as fragments arrive, so only reject an overrun early.
  // This is a denial hint. It never authorizes placement.
  if (descriptor.grid && Number.isFinite(descriptor.hostSeconds) && descriptor.hostSeconds>duration+.25)
    throw new DOMException('Incompatible carrier duration','CarrierDurationError');
  const source=new MediaSource();
  const url=URL.createObjectURL(source);
  urls.push(url);
  const opened=new Promise((resolve,reject)=>{
    source.addEventListener('sourceopen',resolve,{once:true,signal});
    signal.addEventListener('abort',()=>reject(Error()),{once:true});
  });
  video.src=url;
  await opened;
  source.duration=duration;
  // Some engines close the set of allowed SourceBuffers after the
  // first initialization segment changes the element's readyState.
  for (const track of tracks) track.buffer=source.addSourceBuffer(track.mime);
  for (const track of tracks) {
    const sb=track.buffer;
    await update(sb,()=>sb.appendBuffer(init.find(i=>i.id===track.id).buffer),signal);
  }
  // Optical records arrive in order. Seeking past the last appended
  // sample must not discard the only replayable prefix while a later
  // read is waiting for frames. The complete source is bounded here.
  const boundedGrid = descriptor.grid && descriptor.size<=8*MiB;
  let generation=0,active=false,timer,reset=false,trimmed=0,ended=false;
  function wake(delay=0) {
    if (signal.aborted || active) return;
    clearTimeout(timer);
    timer=setTimeout(pump,delay);
  }
  signal.addEventListener('abort',()=>clearTimeout(timer),{once:true});
  video.addEventListener('seeking',()=>{
    if (boundedGrid) return wake();
    const ranges=video.buffered, t=video.currentTime;
    for (let i=0;i<ranges.length;i++)
      if (t>=ranges.start(i) && t<ranges.end(i)) return;
    generation++;reset=true;wake();
  },{signal});

  async function fill(track,epoch) {
    const {samples,buffer,id,at}=track;
    let end=at,total=0;
    // Shorter batches let both tracks make progress within a Panel Grid
    // group. The authenticated record boundaries are unchanged.
    const until=seconds(samples[at])+(panels ? .25 : 1);
    try {
      // MP4Box 2.6.0 accepts complete samples for createFragment. Retain
      // only this run, never an mdat or a growing list of decoded samples.
      while (end<samples.length && end-at<256 && seconds(samples[end])<until) {
        const s=samples[end];
        if (total+s.size>4*MiB) break;
        const data=await slice(s.offset,s.size);
        if (epoch!==generation) return;
        s.data=data;s.alreadyRead=s.size;
        total+=s.size;end++;
      }
      const segment=file.createFragment(id,at,end-1).buffer;
      await update(buffer,()=>buffer.appendBuffer(segment),signal);
      track.at=end;
    } finally {
      for (let i=at;i<end;i++) {
        samples[i].data=undefined;samples[i].alreadyRead=0;
      }
    }
  }
  async function pump() {
    if (active || signal.aborted) return;
    active=true;
    let delay=0;
    try {
      const epoch=generation,t=video.currentTime;
      if (reset) {
        reset=false;ended=false;
        const main=tracks.find(track=>track.video);
        const start=startAt(main,Math.max(0,t-.2));
        const keyTime=seconds(main.samples[start]);
        for (const track of tracks) {
          track.at=track.video?start:startAt(track,keyTime);
          const b=track.buffer;
          if (b.buffered.length) await update(b,()=>b.remove(0,Infinity),signal);
        }
        trimmed=keyTime;
      }
      // Bounded optical input may still be awaiting a later record when
      // the host seeks back. Keep the presented prefix available for replay.
      if (!boundedGrid && t>trimmed+15) {
        for (const track of tracks) {
          const b=track.buffer;
          await update(b,()=>b.remove(0,t-9),signal);
        }
        trimmed=t-9;
      }
      const next=tracks.filter(tr=>tr.at<tr.samples.length)
        .sort((a,b)=>seconds(a.samples[a.at])-seconds(b.samples[b.at]))[0];
      if (epoch!==generation) return;
      if (!next) {
        if (!ended && source.readyState==='open') source.endOfStream();
        // SourceBuffer.remove() reopens an ended MediaSource. Stop pumping
        // here until a new unbuffered seek explicitly requests a new run.
        ended=true;delay=-1;
      } else if (seconds(next.samples[next.at])>t+6) delay=160;
      else await fill(next,epoch);
    } catch (err) {
      delay=-1;
      if (!signal.aborted) onError(err);
    } finally {
      active=false;
      if (delay>=0) wake(reset?0:delay);
    }
  }
  wake();
}
