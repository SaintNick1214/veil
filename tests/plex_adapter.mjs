// No network or credentials. Check the exact adapter shipped in the built archive.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash,webcrypto} from 'node:crypto';
import {join} from 'node:path';
const origin='https://127.0.0.1:32866',machine='abcd'.repeat(10),key='48';
const part='/library/parts/4/1779270000/file.mp4',asset='2'.repeat(32);
const handle=createHash('sha256').update(['veil-plex-web-direct-v1',machine,key,part].join('\n')).digest('hex').slice(0,32);
const config={store:origin,issuerOnly:true,surfaces:{[origin]:[origin]},jellyfin:{[origin]:{[handle]:{id:asset,ms:35001}}}};
const host={};host.top=host;
const src=origin+part+'?X-Plex-Token=synthetic-only';
const hash='#!/server/'+machine+'/details?key=%2Flibrary%2Fmetadata%2F48&context=home';
const video={isConnected:true,currentSrc:src,controls:false,readyState:3,duration:35.001237,
  closest:()=>null,matches:pattern=>pattern.includes('Player-fullPlayerContainer-'),
  getClientRects:()=>[1],getBoundingClientRect:()=>({width:320,height:180,top:0,left:0,right:320,bottom:180})};
for (const build of process.argv.slice(2)){
 const js=await readFile(join(build,'detect.js'),'utf8');
 const detect=new Function('window','document','location','isSecureContext','innerWidth','innerHeight','config','crypto',js+'\nreturn readEvidence(config, location.origin, false, true)');
 const test=(extra={},route=hash,n=1,site=origin,secure=true)=>detect(host,
   {querySelectorAll:()=>Array(n).fill(null).map(()=>({...video,...extra}))},
   {origin:site,hash:route,pathname:'/web/index.html'},secure,400,400,config,webcrypto);
 const ok={id:asset,pair:{origin,item:handle,durationMs:35001}};
 // A positive frame identification is final even when the library also
 // has a valid pairing. Consult the adapter only after a negative probe.
 Object.assign(config,{rendered:true,standard:true});
 try {
   const grid={tag:'test',size:4096},id='1'.repeat(32);
   assert.equal(await test(),null);
   globalThis.veilGrid={match:()=>null,pending:()=>true};
   assert.equal(await test(),null);
   globalThis.veilGrid={match:()=>null,pending:()=>true,missingPrefix:()=>true};
   assert.deepEqual(await test(),{...ok,needsLibraryGrant:true});
   const badge=new Function('window','document','location','isSecureContext','config',js+'\nreturn readEvidence(config, location.origin)');
   const unpaired = {...config,issuerOnly:false,jellyfin:{}};
   assert.equal(await badge(host,{}, {origin},true,unpaired),'partial');
   assert.equal(await detect(host,{}, {origin},true,400,400,unpaired,webcrypto),null);
   assert.equal(await test({},hash.replace('48','49')),null);
   assert.equal(await test({duration:91}),null);
   assert.equal(await test({},hash,2),null);
   globalThis.veilGrid.missingPrefix=target=>!target;
   assert.equal(await test(),null);
   globalThis.veilGrid={match:()=>({id,grid}),pending:()=>true};
   assert.deepEqual(await test(),{id,grid});
   config.rendered=false;
   assert.equal(await test(),null);
   config.rendered=true;
   globalThis.veilGrid={match:()=>null,pending:()=>false};
   assert.deepEqual(await test(),ok);
 } finally {
   delete globalThis.veilGrid;
   delete config.rendered;
   delete config.standard;
 }
 assert.deepEqual(await test(),ok);assert.deepEqual(await test({currentSrc:origin+part}),ok);
 for(const bad of [src.replace('/4/','/5/'),src.replace('/1779270000/','/1779270001/'),src.replace('32866','32865'),src.replace('file.mp4','master.m3u8'),'blob:'+src,src.replace('https://','https://user@')])
   assert.equal(await test({currentSrc:bad}),null);
 for(const route of [hash.replace(machine,'b'.repeat(40)),hash.replace('48','49'),hash+'&key=%2Flibrary%2Fmetadata%2F48','#/video'])
   assert.equal(await test({},route),null);
 for(const opt of [{mediaKeys:{}},{srcObject:{}},{duration:34},{controls:true},{readyState:0},{isConnected:false},{matches:()=>false},{getClientRects:()=>[]}])
   assert.equal(await test(opt),null);
 assert.equal(await test({},hash,2),null);
 assert.equal(await test({},hash,1,'https://other.invalid'),null);
 assert.equal(await test({},hash,1,origin,false),null);
 console.log('PASS public item handle, no query propagation, origin, ambiguity, clock, hidden player, transcode, unsupported sources and protected media',build);
}
