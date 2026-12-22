// Real packaged ByteWatch byte path and a real HTTP range store, without Chromium.
// DOM, media element, and service-worker capabilities are simulated.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const input = JSON.parse(await new Promise(resolve => {
  let text = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', b => {text += b});
  process.stdin.on('end', () => resolve(text));
}));
const js = name => readFile(path.join(input.build, name), 'utf8');

Object.assign(globalThis, {
  window: {isSecureContext: true},
  location: {href:'https://example.invalid/', pathname:'/', hash:'', origin:'https://example.invalid'},
  document: {createElement: type => type === 'video' ? {canPlayType: ()=>'probably'} : {remove(){}}},
});
const row = (id, visible = true) => ({
  dataset: {veilId: id}, currentSrc: '', getAttribute: () => null,
  textContent: '', getClientRects: () => visible ? [1] : [],
});
let nodes = [];
document.querySelectorAll = () => nodes;
const scan = new Function((await js('detect.js')) + '\nreturn readMarkedItem()');
assert.equal(scan(), null);
nodes = [row(input.id),row('9'.repeat(32),false)];
assert.equal(scan(), input.id);
nodes.push(row('9'.repeat(32)));
assert.equal(scan(), null);
nodes = [{...row(undefined),currentSrc: input.storage + '/' + input.id + '.odrb?test=ignore'}];
assert.equal(scan(), input.id);
location.pathname = '/web/index.html';
location.hash = '#!/details?id=synthetic';
nodes = [{...row(undefined),textContent:'Synthetic [VEIL:'+input.id+']'}];
assert.equal(scan(), input.id);

// No network. Simulate publicly visible HTML media fields only.
{
  const origin='https://library.example',item='abc1'.repeat(8),asset='abc2'.repeat(8);
  const video={controls:false,readyState:2,duration:35,closest:()=>null,matches:()=>true,
    getClientRects:()=>[1],getBoundingClientRect:()=>({width:320,height:180,top:0,left:0,right:320,bottom:180})};
  const config={store:input.storage,issuerOnly:true,surfaces:{[origin]:[origin]},
    jellyfin:{[origin]:{[item]:{id:asset,ms:35000}}}};
  const host={};host.top=host;
  const detect=new Function('window','document','location','isSecureContext','innerWidth','innerHeight','config','performance',
    (await js('detect.js'))+'\nreturn readEvidence(config, location.origin, false, true)');
  const test=(path,at=origin)=>{video.currentSrc=path;
    return detect(host,{querySelectorAll:()=>[video]},{origin:at,hash:'#/video'},true,500,500,config,
      {getEntriesByName:()=>[{initiatorType:'video',serverTiming:[{name:'veil',description:'odrb2.'+asset}]}]});};
  const good=origin+'/Videos/'+item+'/stream.mp4';
  assert.deepEqual(await test(good+'?visit=ignored'),{id:asset,pair:{origin,item,durationMs:35000}});
  for (const bad of [good.replace(item,asset),good+'/extra',good.replace(origin,origin+':8443'),
      good.replace('/stream.mp4','/master.m3u8'),good.replace('/Videos','/elsewhere/Videos')]) assert.equal(await test(bad),null);
  assert.equal(await test(good,'https://library.example:8443'),null);
  video.duration=38; assert.equal(await test(good),null);
  video.duration=35; video.controls=true; assert.equal(await test(good),null);
  video.controls=false; video.mediaKeys={}; assert.equal(await test(good),null);
  console.log('PASS exact item, separate origin, wrong duration, no timing spoof, no query propagation, DRM rejected');
}

const c = await js('bytes.js');
const moduleSource = (await js('origins.js')) + c.replace(
  "import('./sha2.js')", "import(" + JSON.stringify(pathToFileURL(path.join(input.build,'sha2.js')).href) + ")"
) + '\nexport default ByteWatch;';
const {default: watch} = await import('data:text/javascript;base64,' + Buffer.from(moduleSource).toString('base64'));
// Standard packages have no preapproved stores. Supply only our synthetic origin.
assert.throws(() => watch.parse(input.link), /unapproved storage origin/);
const link = watch.parse(input.link, [input.storage]);
assert.throws(() => watch.parse(input.badOrigin, [input.storage]), /unapproved storage origin/);
const video = {children: [],append(el){this.children.push(el)}};
const control = new AbortController();
await assert.rejects(() => watch.start(link,input.wrong,video,control.signal,()=>{},()=>{}), /Authentication failed/);
assert.equal(video.children.length, 0);
const result = await watch.start(link,input.key,video,control.signal,()=>{},()=>{});
assert.equal(result.streaming,false);
assert.equal(result.original,true);
const contents = await (await fetch(result.src)).arrayBuffer();
assert.equal(createHash('sha256').update(Buffer.from(contents)).digest('hex'), input.sha);
const captions = await (await fetch(video.children[0].src)).text();
assert.match(captions, /First caption/);
control.abort();
await assert.rejects(() => fetch(result.src));
console.log('PASS: explicit generic/Jellyfin markers; ambiguity and hidden markers; wrong key; exact verified media; caption bytes; Blob revocation.');

// Run the packaged vault with Web Crypto, a memory-backed storage adapter and
// two independent extension contexts. Never print test credentials.
let saved = {};
const browser = {storage:{local:{
  get: async () => structuredClone(saved),
  set: async data => { saved = structuredClone({...saved, ...data}); },
}}};
const make = new Function('chrome','navigator', (await js('origins.js')) + (await js('sites.js')) + '\n' +
  (await js('vault.js')) + '\nreturn {Vault,siteFor};');
const context = () => make(browser,{locks:{request:async (_,callback)=>callback()}});
const {Vault,siteFor} = context();
for (const site of ['www.youtube.com','youtube-nocookie.com','youtu.be','app.plex.tv','video.example']) {
  assert.equal(siteFor('https://'+site+'/watch?local=1'),'https://'+site);
}
assert.equal(siteFor('https://www.youtube.com./watch'),null);
assert.equal(siteFor('https://user@app.plex.tv/'),null);
assert.equal(siteFor('https://example.org:8888/a?discard=1'),'https://example.org:8888');
assert.equal(siteFor('javascript:void(0)'),null);
// Website access is independent of the issuer and storage trust checks.
assert.equal(siteFor('http://127.0.0.1:8787/'),'http://127.0.0.1:8787');
assert.equal(siteFor('http://video.example:8000/movie?x=1'),'http://video.example:8000');
for (const page of ['file:///tmp/video.mp4','about:config','chrome://settings/',
                    'http://user@example.org','http://example.org:0/']) {
  assert.equal(siteFor(page),null);
}
const access = new Function((await js('access.js')) + '\nreturn VeilAccess;')();
assert.equal(access.parse(input.key).type, 'key');
assert.equal(access.parse(input.link).type, 'watch');
assert.equal(access.parse(input.link + ' ' + input.key).id, input.id);
assert.equal(access.parse(input.link + '\n' + input.key).id, input.id);
assert.throws(() => access.parse(input.link.replace(/^https?:\/\/[^/]+/, 'http://video.example')), access.InvalidAccess);
assert.throws(() => access.parse(input.key + ' ' + input.wrong), access.InvalidAccess);
assert.throws(() => access.parse('ordinary text'), access.InvalidAccess);
assert.equal(siteFor('https://user:pass@example.org'),null);
const secret = crypto.randomUUID().slice(0,8);
await assert.rejects(() => Vault.unlock(secret.slice(0,7),true));
assert.equal(await Vault.exists(),false);
await Vault.unlock(secret,true);
const empty = structuredClone(saved.vault);
await Vault.change(input.id,{key:input.key,grant:input.link,origin:input.storage});
assert.notDeepEqual(saved.vault.iv,empty.iv);
for (const value of [input.key,input.link,secret,input.id]) {
  assert.equal(JSON.stringify(saved).includes(value),false);
}
Vault.lock();
assert.equal(Vault.unlocked(),false);
assert.ok(!Vault.get(input.id));
const other = context().Vault;
await assert.rejects(() => other.unlock(crypto.randomUUID(),false));
assert.equal(other.unlocked(),false);
const sealed = structuredClone(saved.vault);
saved.vault.box = (sealed.box[0]==='A'?'B':'A') + sealed.box.slice(1);
await assert.rejects(() => other.unlock(secret,false));
assert.equal(other.unlocked(),false);
saved.vault = sealed;
await other.unlock(secret,false);
assert.ok(other.get(input.id).key === input.key);
await Vault.unlock(secret,false);
await other.change(input.id,null);
await assert.rejects(() => Vault.change(input.id,{key:input.key,grant:input.link}));
await Vault.unlock(secret,false);
assert.deepEqual(Vault.ids(),[]);
console.log('PASS: encrypted-only vault, fresh IV, wrong passphrase, tamper rejection, stale-write protection, forget, source restrictions.');

// Neither a website nor a tab displaying a packaged resource is a player.
const fromPlayer = new Function((await js('detect.js')) + '\nreturn fromPlayer;')();
const manifest = JSON.parse(await js('manifest.json'));
const runtime = {
  id:'veil-test', getManifest:()=>manifest, getURL:name=>'moz-extension://local/' + name
};
const source = {id:runtime.id, url:runtime.getURL(
  manifest.background.service_worker || '_generated_background_page.html')};
assert.equal(fromPlayer(source, {runtime}), true);
for (const change of [{tab:{id:4}}, {frameId:2}, {id:'other'},
  {url:runtime.getURL('popup.html')}, {url:runtime.getURL('surface.html')}, {url:input.storage}]) {
  assert.equal(fromPlayer({...source, ...change}, {runtime}), false);
}
assert.equal(fromPlayer({id:runtime.id}, {runtime}), !!manifest.background.service_worker);

// Simulate suspended timers, a wall-clock rollback and a shorter preference.
// A late event must never revive an already expired unlock.
let wall = 0, monotonic = 0, expires = 0, callback;
const idleLock = new Function('Date','performance','setTimeout','clearTimeout',
  (await js('idle.js')) + '\nreturn idleLock;')(
  {now:()=>wall}, {now:()=>monotonic},
  fn=>{callback=fn;return 1;}, ()=>{callback=undefined;}
);
const idle = idleLock(()=>{expires++; Vault.lock();}, ()=>{});
assert.equal(idle.minutes(),15);
idle.configure(0);
assert.equal(idle.minutes(),15);
idle.configure(1);
Vault.guard(idle.check);
idle.begin();
wall=monotonic=45000;
idle.activity();
wall=monotonic=61000;
callback();
assert(Vault.unlocked());
wall=-500;
monotonic=105000;
idle.activity();
assert.equal(expires,1);
assert(!Vault.unlocked());
assert.equal(callback,undefined);
idle.begin();
wall+=60001;
assert(!idle.check());
assert.equal(expires,2);
idle.configure(15);
idle.begin();
wall+=120000;
idle.configure(1);
assert.equal(expires,3);
console.log('PASS background sender checks, elapsed-time lock, activity and suspended timer.');
