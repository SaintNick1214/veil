// Pure loopback transport unit tests. Browser/cryptographic checks run separately.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const code=readFileSync(new URL('../integrations/browser-extension/grid-records.js',import.meta.url),'utf8');
const size=248832, stride=24*4038, coarse=24*438;
const id='a'.repeat(32),tag=crypto.randomUUID();
const grid={size,tag,step:8,blocks:Math.ceil((size+16)/stride),progressive:true};
const expected=new Uint8Array(size+16);
expected.set(new TextEncoder().encode('VEILGB01'));
new DataView(expected.buffer).setUint32(12,size);
for (let n=16;n<expected.length;n++) expected[n]=(n*137+11)%251;

class Listener {
  handlers=new Set();
  addListener(fn){this.handlers.add(fn);}
  removeListener(fn){this.handlers.delete(fn);}
  emit(data){for(const fn of this.handlers)fn(data);}
}

function packet(index,{step=8,fine=false,modify}={}) {
  const width=step===24&&!fine?coarse:stride;
  const data=Buffer.alloc(width);
  data.set(expected.subarray(index*width,(index+1)*width));
  modify?.(data);
  return {index,fine,body:data.toString('base64')};
}

function start(patch={},objectId=id){
  const controller=new AbortController();
  const progress=[];
  const port={onMessage:new Listener(),onDisconnect:new Listener(),closed:false,
    disconnect(){this.closed=true;this.onDisconnect.emit();}
  };
  const api={tabs:{connect(tab,details){
    assert.equal(tab,12);assert.equal(details.name,'grid-'+tag);assert.equal(details.frameId,0);
    return port;
  }}};
  const receive=vm.runInNewContext('class GridReadError extends Error {}\n'+code+'\nreceiveGridRecords',
    {Uint8Array,DataView,api,atob,setTimeout,clearTimeout,isID:x=>/^[0-9a-f]{32}$/.test(x)});
  const source=receive({tabId:12,grid:{...grid,...patch},id:objectId},controller.signal,(...p)=>progress.push(p));
  return {controller,source,progress,port,send:v=>port.onMessage.emit(v)};
}

for (const args of [{size:300},{size:10*1024*1024},{size:NaN},{blocks:4},
  {step:44},{progressive:false},{tag:'unrelated'}]) assert.throws(()=>start(args));
assert.throws(()=>start({},'not-an-id'));
{
  const test=start();
  const {source,port,progress,controller,send}=test;
  const first=source.read(0,552);
  let seen=false;
  const final=source.read(size-24,size).then(x=>{seen=true;return x;});
  send({ready:true});
  send(packet(1));assert.equal(progress.length,0);
  send(packet(0));
  assert.deepEqual(await first,expected.subarray(16,568));
  assert.equal(seen,false);
  assert.deepEqual(progress,[[stride*2-16,size,'single']]);
  send(packet(2));
  assert.deepEqual(await final,expected.subarray(-24));
  const all=await source.read(0,size);
  assert.deepEqual(all,expected.subarray(16));
  assert(port.closed);
  assert.throws(()=>source.read(0,size+1));
  assert.throws(()=>source.read(-1,0));
  controller.abort();
  assert(!all.some(Boolean));
  assert.throws(()=>source.read(0,1));
}
for (const invalid of [
  {index:-1,body:''},{index:3,body:''},{index:0,body:'!'.repeat(4*Math.ceil(stride/3))},
  {index:'0',body:packet(0).body},packet(0,{fine:true}),packet(0,{modify:b=>b[2]^=1}),
  packet(0,{modify:b=>b[15]^=1}),packet(0,{modify:b=>b[10]^=1}),
  {error:'incomplete'},null
]){
  const {source,send,port}=start();
  const pending=assert.rejects(source.read(0,100),/Incomplete Grid/);
  send(invalid);
  await pending;
  assert(port.closed);
}
for (const mode of ['cancel','duplicate','padding','disconnect']) {
  const {source,send,port,controller}=start();
  const pending=assert.rejects(source.read(0,size),/Incomplete Grid/);
  send(packet(0));send(packet(1));
  if(mode==='duplicate')send(packet(0));
  if(mode==='padding')send(packet(2,{modify:b=>b[b.length-1]=1}));
  if(mode==='cancel')controller.abort();
  if(mode==='disconnect')port.onDisconnect.emit();
  await pending;
  assert(port.closed);
}
for(const disagree of [true,false]){
  const {source,send,controller,port}=start({step:24,blocks:Math.ceil((size+16)/coarse)});
  const pending=source.read(0,size);
  send(packet(0,{step:24}));
  assert.deepEqual(await source.read(0,552),expected.subarray(16,568));
  send(packet(0,{fine:true,modify:b=>{if(disagree)b[60]^=1;}}));
  if(disagree)await assert.rejects(pending,/Incomplete Grid/);
  else{
    send(packet(1,{fine:true}));send(packet(2,{fine:true}));
    assert.deepEqual(await pending,expected.subarray(16));
  }
  assert(port.closed);controller.abort();
}
console.log('PASS ordered, missing, malformed and duplicate inputs, prefix agreement, abort, bounded reads and buffer clearing.');

// Deterministically exercise both rejection orders. A late rejection
// from an aborted generation must never replace a newer player's status.
for (const order of ['media','verify','caption','interrupted','cancel']) {
  const controller=new AbortController(), failures=[];
  class GridReadError extends Error {}
  const guard=vm.runInNewContext(code+'\nguardGridReads',{
    GridReadError,
    fail(message){failures.push(message);controller.abort();}
  });
  const interrupted=order==='interrupted';
  const rejected=()=>Promise.reject(interrupted ? new GridReadError('Incomplete Grid.') :
    new Error('Authentication failed.'));
  let reject;
  const full=new Promise((_,fn)=>{reject=fn;});
  const output={read:rejected,getCaptions:rejected};
  guard(output,controller.signal,()=>full);
  if (order==='cancel') controller.abort();
  if (order==='verify') {
    reject(new Error('Authentication failed.'));
    assert.equal(await output.authenticated,false);
  }
  const op=order==='caption'?output.getCaptions:output.read;
  await assert.rejects(op(0),interrupted?/Incomplete Grid/:/Authentication failed/);
  assert(controller.signal.aborted);
  reject(new Error('Late verification failure.'));
  assert.equal(await output.authenticated,false);
  const expected=interrupted?'Incomplete Grid.':'Authentication failed. The private player closed.';
  assert.deepEqual(failures,order==='cancel'?[]:[expected]);
}
console.log('PASS rejected Grid records report once across media, verification, captions and cancellation.');
