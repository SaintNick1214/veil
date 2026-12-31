// Feed the packaged decoder the encoder's exact luma crops without a codec.
// Browser tests independently exercise the real AV1 and canvas path.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import {pathToFileURL} from 'node:url';

const [dir, fixture] = process.argv.slice(2);
const {panelFits} = await import(pathToFileURL(path.join(dir, 'local-timing.mjs')));
for (const [size, duration, fits] of JSON.parse(fs.readFileSync(path.join(fixture, 'limits.json')))) {
  assert.equal(panelFits(size, duration), fits, [size, duration].join('/'));
}
const data = fs.readFileSync(path.join(fixture, 'panels.bin'));
const payload = fs.readFileSync(path.join(fixture, 'envelope.bin'));
const size = 512 * 256;
const step = 512 * 2 + size;
const video = {videoWidth:1920, videoHeight:1080};
let number, omitted, corrupt, source, header;
function canvas() {
  const element = {};
  element.getContext = () => ({
    canvas:element,
    drawImage(v,x,y,w,h) {
      assert.equal(v,video);
      assert.equal(w,512);
      if (h===2) {
        assert.equal(y,1024);
        source=header;
        return;
      }
      assert.equal(h,256);
      const at=x/512+y/256*3;
      const id=number-((number-at+12)%12);
      source=id<0 || omitted.includes(id) ? Buffer.alloc(size,128) :
        data.subarray(id*step+1024,(id+1)*step);
    },
    getImageData(x,y,w,h) {
      assert.equal(source.length,w*h);
      const rgba=new Uint8Array(w*h*4);
      for (let i=0;i<w*h;i++) rgba[i*4+1]=source[i];
      if (corrupt && h===256) {
        // One bad symbol in each of eight rows, no recomputed CRC.
        for (let lane=0;lane<8;lane++) {
          const at=4*(1024+lane*4050*4+66)+1;
          rgba[at]=rgba[at]>130?32:224;
        }
      }
      return {data:rgba};
    },
  });
  return element;
}
const context=vm.createContext({document:{createElement:canvas}, Uint8Array, DataView});
for (const name of ['grid-rows.js','grid-panels.js']) {
  vm.runInContext(fs.readFileSync(path.join(dir,name),'utf8'),context);
}
// A paused host cannot burn the read-ahead reserve. A second jump
// replaces the target. Completion releases the hold immediately.
const host={currentTime:9.5,ended:false};
const clock=context.gridPanelClock(host);
assert(!clock.hold(false));
host.currentTime=2;
assert(clock.hold(true));
assert(clock.hold(false));
host.currentTime=3.499;
assert(clock.hold(false));
host.currentTime=3.5;
assert(!clock.hold(false));
host.currentTime=1;
assert(clock.hold(true));
host.currentTime=0;
assert(clock.hold(true));
host.currentTime=1.501;
assert(!clock.hold(false));
assert(clock.hold(true));
assert(clock.verified());
assert(!clock.hold(false));
assert(!clock.hold(true));
assert(!clock.verified());
function trial(lost,damage=false) {
  omitted=lost;
  corrupt=damage;
  const groups=Array.from({length:4},()=>new Map());
  const reader=context.gridPanelReader(video,(row,group)=>{
    const parts=groups[group];
    assert(!parts.has(row[7]),'Duplicate row');
    parts.set(row[7],row.subarray(8,-4));
    return true;
  });
  for (number=0;number<13;number++) {
    header=data.subarray(number*step,number*step+1024);
    const damaged=Buffer.from(header);
    damaged.fill(128,0,256);
    damaged.fill(128,512,768);
    if (!number) {
      header=damaged;
      assert.equal(reader.read(),false);
      assert(groups.every(g=>!g.size));
      header=data.subarray(number*step,number*step+1024);
    }
    reader.read();
    reader.read();
  }
  if (damage) {
    assert(groups.every(g=>!g.size));
  } else if (lost.length>1) {
    assert(groups.every(g=>g.size===22));
  } else {
    const restored=Buffer.concat(groups.flatMap(g=>Array.from(context.veilGridRows.erasures(g))));
    assert(restored.equals(payload));
    video.videoWidth=1280;video.videoHeight=720;
    assert.throws(()=>reader.read(),/native resolution/);
    video.videoWidth=1920;video.videoHeight=1080;
  }
  reader.clear();
}
trial([]);
trial([0]);
trial([5]);
trial([11,12]);
trial([],true);
console.log('PASS Panel Grid timing, headers, CRC, erasure repair, repeat reads, resize and excess loss');
