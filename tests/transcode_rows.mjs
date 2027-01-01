// Exercise the packaged code using synthetic public pixels. The production
// record reader still authenticates every encrypted record in browser tests.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import {pathToFileURL} from 'node:url';

const [dir,fixture]=process.argv.slice(2);
const {transcodeProfile}=await import(pathToFileURL(path.join(dir,'local-timing.mjs')));
for (const [size,duration,profile] of JSON.parse(fs.readFileSync(path.join(fixture,'limits.json'))))
  assert.equal(transcodeProfile(size,duration),profile,[size,duration].join('/'));

const expected=fs.readFileSync(path.join(fixture,'envelope.bin'));
const pitchBytes=512*162;
let crop,fault;
function canvas() {
  const target={};
  target.getContext=()=>({
    canvas:target,
    drawImage(video,x,y,w,h) {
      assert.equal(x+y,0);
      this.span=w/512;
      assert(w<=video.videoWidth && h<=video.videoHeight);
    },
    getImageData(x,y,w,h) {
      const data=new Uint8Array(w*h*4);
      if (this.span===crop.pitch) {
        for (let i=0;i<w*h;i++) data[i*4+1]=crop.source[i];
        if (fault==='symbol' && h===162) {
          for (let lane=0;lane<4;lane++) {
            const p=4097+4*(lane*16200+94);
            data[p]=data[p]>130 ? 32 : 224;
          }
        }
        if (fault==='stamp') {
          // Corrupt the CRC of an otherwise well-formed header.
          for (let q of [0,2048]) for (let i=0;i<4;i++) data[q+127*16+1+4*i]^=255;
        }
        if (fault==='noise' && h===162) data.fill(128,4096);
      }
      return {data};
    }
  });
  return target;
}
const context=vm.createContext({document:{createElement:canvas},Uint8Array,DataView});
for (const name of ['grid-rows.js','grid-optical.js','grid-transcode.js'])
  vm.runInContext(fs.readFileSync(path.join(dir,name),'utf8'),context);

function run(profile,{damage,omit=-1,gap=1,onlyFirst=false,scaled=false}={}) {
  const uhd=profile==='uhd',wide=profile==='wide';
  const pitch=uhd||wide?2:1;
  const video={videoWidth:scaled?1280:uhd?3840:1920,videoHeight:scaled?720:uhd?2160:1080,duration:12};
  const groups=Array.from({length:11},()=>new Map());
  const mode=uhd?'stripe':wide?'wide':'compact';
  let hints=0;
  const reader=context.gridTranscodeReader(video,(row,group,version)=>{
    assert.equal(version,mode);
    assert(context.veilGridRows.valid(row,8,11,26));
    groups[group].set(row[7],row.subarray(8,-4));
  },()=>{hints++;});
  const data=fs.readFileSync(path.join(fixture,profile+'.bin'));
  for (let f=0;f<(onlyFirst?1:data.length/pitchBytes);f++) {
    if (omit>=0 && f>=omit && f<omit+gap) continue;
    fault=f===0?damage:null;
    crop={pitch:scaled?pitch*2/3:pitch,source:data.subarray(f*pitchBytes,(f+1)*pitchBytes)};
    reader.read();
    if (!onlyFirst) reader.read();
  }
  reader.clear();
  assert(!reader.read());
  if (onlyFirst) {
    assert(groups.every(g=>g.size===0));
    assert.equal(hints,scaled?1:0);
    return;
  }
  assert.equal(hints,0);
  assert(groups.every(g=>g.size>=24));
  const recovered=Buffer.concat(groups.flatMap(g=>Array.from(context.veilGridRows.erasures(g))));
  assert(recovered.equals(expected));
}
for (const profile of ['hd','hd60','uhd','wide']) run(profile);
run('hd',{omit:3});
run('hd60',{damage:'symbol'});
// At 60 fps with three displays per update these represent a full 100 ms
// without new symbols, including two opening and two later transitions.
for (const omit of [9,15,20,31,54,71]) run('hd60',{omit,gap:2});
run('uhd',{omit:4});
run('hd',{damage:'stamp',onlyFirst:true});
run('hd',{damage:'noise',onlyFirst:true});
run('hd',{scaled:true,onlyFirst:true});

// A damaged checksum may explain a failed rendition but cannot deliver
// a single row. Require a changing checksum field over advancing video.
function markerTest(changing,legacy,unrelated) {
  const video={videoWidth:1920,videoHeight:1080,duration:60,currentTime:0,paused:false};
  let hints=0;
  const reader=context.gridTranscodeReader(video,()=>assert.fail('Hint delivered a row'),()=>{hints++;});
  const data=fs.readFileSync(path.join(fixture,'hd.bin'));
  for (let i=0;i<6;i++) {
    const start=(changing?i:0)*pitchBytes;
    const source=Buffer.from(data.subarray(start,start+pitchBytes));
    if (legacy || unrelated) {
      for (let y=0;y<2;y++) {
        for (let bit=0;bit<32;bit++) {
          const p=512*y+4*(32+bit);
          source.fill(((0x10010001>>>(31-bit))&1)?224:32,p,p+4);
        }
        if (unrelated) source.fill(128,512*y,512*y+128);
      }
    }
    crop={pitch:1,source};
    fault='stamp';
    video.currentTime=.15*i;
    reader.read();
    if (i<3) assert.equal(hints,0);
  }
  reader.clear();
  return hints>0;
}
assert(!markerTest(false,false,false));
assert(!markerTest(true,false,true));
assert(markerTest(true,false,false));
assert(markerTest(true,true,false));
