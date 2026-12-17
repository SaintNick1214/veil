'use strict';
const $=id=>document.getElementById(id);
const cipher=$('cipher');
let filmShown=false,filmReady=false,filmFile=null,filmBusy=false,filmOffset=0,filmRatio=1,stepFilm=false;
const left=$('left'),right=$('right'),api=new Service();
const num = n=>Number(n.toFixed(3));
const size = n=>n>=1e9?(n/1e9).toFixed(2)+' GB':n>=1e6?(n/1e6).toFixed(2)+' MB':(n/1e3).toFixed(1)+' kB';
const time=s=>[Math.floor(s/60),Math.floor(s%60)].map(x=>String(x).padStart(2,'0')).join(':');
const dim=v=>LocalMedia.picture(v).join(' × ');
let selected=null,ready=false,paired=false,busy=false,example=true,playing=false,checking=false;
let start=0,duration=8,enc=null,urlA=null,urlB=null,urlPhoto=null,prevFrame,raf;
function replaceURL(old,obj){if(old)URL.revokeObjectURL(old);return obj?URL.createObjectURL(obj):null;}
function loadVideo(video,src){
  return new Promise((resolve,reject)=>{
    // Safari can fire loadeddata before the first HLS frame has dimensions.
    // Duration and the picture size may arrive in either order.
    const events=['loadeddata','resize','durationchange','canplay','canplaythrough'];
    const clear=()=>{
      for(const event of events)video.removeEventListener(event,check);
      video.removeEventListener('error',fail);
      clearTimeout(timer);
    };
    const check=()=>{
      if(video.readyState<2||!video.videoWidth||!video.videoHeight||
          !Number.isFinite(video.duration)||video.duration<=0)return;
      clear();resolve();
    };
    const fail=()=>{clear();reject(Error('The video player could not load this source.'));};
    const timer=setTimeout(fail,30000);
    for(const event of events)video.addEventListener(event,check);
    video.addEventListener('error',fail);
    video.src=src;video.load();
  });
}
function alignFilm(t){
  if(!filmShown)return;
  cipher.currentTime=Math.max(filmOffset,Math.min(filmOffset+t*filmRatio,cipher.duration-.001));
}
function hideFilm(){
  if(filmShown)pause();
  filmShown=false;cipher.pause();cipher.removeAttribute('src');cipher.load();
  filmFile=replaceURL(filmFile);filmOffset=0;filmRatio=1;stepFilm=false;
  $('cipherPane').hidden=true;$('deck').classList.remove('three');
  $('showCipher').setAttribute('aria-pressed','false');
  $('showCipher').querySelector('span').textContent='Show encrypted video';
  $('filmFromStill').textContent='Show encrypted video';
}
function offerFilm(){
  if(filmShown){hideFilm();return;}
  if(filmReady&&!busy&&!filmBusy)showFilm();
}
async function showFilm(){
  pause();
  if(!filmReady||busy||filmBusy)return;
  const t=+$('seek').value, s=api.state||exampleStats;
  filmBusy=true;hold(true);
  $('showCipher').querySelector('span').textContent='Loading encrypted video…';
  try{
    let url='/example-carrier.mp4';
    if(!example){
      const film=await api.call('film');
      if(film.size!==s.received)throw Error('This rendition changed. Reload the test before viewing the encrypted video.');
      filmFile=replaceURL(filmFile,film);url=filmFile;
    }
    await loadVideo(cipher,url);
    if(!Number.isFinite(cipher.duration)||!cipher.videoWidth)throw Error('The encrypted video could not be played in this browser.');
    filmOffset=cipher.seekable.length?cipher.seekable.start(0):0;
    filmRatio=enc?.single?(cipher.duration-filmOffset)/duration:1;
    cipher.muted=true;cipher.defaultMuted=true;speed();
    $('dimC').textContent=dim(cipher);$('cipherOrigin').textContent=s.mode==='stream'?'STREAM':'LOCAL';
    $('cipherPane').hidden=false;$('deck').classList.add('three');
    filmShown=true;alignFilm(t);
    $('showCipher').setAttribute('aria-pressed','true');
    $('showCipher').querySelector('span').textContent='Hide encrypted video';
    $('filmFromStill').textContent='Hide encrypted video';
    if(paired)notify('');
  }catch(e){hideFilm();notify('Could not show the encrypted rendition. '+e.message,null,true);}
  finally{filmBusy=false;hold(false);}
  if(filmShown&&!playing)await play();
}
function syncMeter(sec){
  sec=Math.max(0,Math.min(duration,sec));
  $('clock').textContent=time(sec);$('total').textContent=time(duration);
  $('seek').max=duration;$('seek').value=sec;
  $('seek').style.setProperty('--played',(sec*100/duration)+'%');
}
function seek(sec){
  sec=Math.max(0,Math.min(duration,sec));
  left.currentTime=start+sec;
  if(paired)right.currentTime=Math.min(sec,right.duration);
  alignFilm(sec);
  syncMeter(sec);
}
function pause(){
  playing=false;left.pause();right.pause();cipher.pause();cancelAnimationFrame(raf);
  $('toggle').querySelector('use').setAttribute('href','#play');$('toggle').setAttribute('aria-label','Play');
}
// WebKit suspends animation frames when the tab is hidden. Keep the two
// native media clocks aligned using playback events as a second clock.
left.addEventListener('timeupdate',()=>{if(document.hidden)syncPlayers()})
document.addEventListener('visibilitychange',syncPlayers)
function tick(){
  if(!playing)return
  syncPlayers()
  if(playing)raf=requestAnimationFrame(tick)
}
function syncPlayers(){
  if(!playing)return;
  const t=left.currentTime-start;
  if(t>=duration-.008 || left.ended){pause();syncMeter(duration);return;}
  if(paired && !left.seeking && !right.seeking && Math.abs(right.currentTime-t)>.095 && t<right.duration-.08)right.currentTime=t;
  if(filmShown&&!left.seeking&&!cipher.seeking&&Math.abs(cipher.currentTime-filmOffset-t*filmRatio)>(stepFilm ? .4 : .1)*Math.max(1,filmRatio)&&t<duration-.05)alignFilm(t);
  syncMeter(t);
}
async function play(){
  if(playing){pause();return;}
  if(!ready||busy)return;
  if(left.currentTime<start || left.currentTime>=start+duration-.04 || left.ended || +$('seek').value>=duration-.01)seek(0);
  audio();speed();
  if(paired)right.currentTime=Math.min(left.currentTime-start,right.duration);
  alignFilm(left.currentTime-start);
  playing=true;$('toggle').querySelector('use').setAttribute('href','#pause');$('toggle').setAttribute('aria-label','Pause');
  try{
    await Promise.all([left.play(),...(paired?[right.play()]:[]),...(filmShown&&!stepFilm?[cipher.play()]:[])]);
    cancelAnimationFrame(raf);tick();
  }catch(e){if(playing){pause();notify('Playback was interrupted. Press play to try again.',null,true);}}
}
function audio(){
  let track=$('audio').value;
  if(!paired && track==='right'){track='none';$('audio').value=track;}
  $('audio').options[2].disabled=!paired;
  $('audio').options[2].textContent=previewing?'Preview':'Decrypted';
  left.muted=track!=='left';right.muted=track!=='right';
  $('audioIcon').setAttribute('href',track==='none'?'#mute':'#vol');
  $('audLabel').textContent=$('audio').selectedOptions[0].textContent;
}
function speed(){
  left.playbackRate=right.playbackRate=Number($('speed').value);
  const rate=filmRatio*left.playbackRate;
  stepFilm=rate<.125||rate>16;
  try{cipher.playbackRate=stepFilm?1:rate;}catch{stepFilm=true;}
  if(stepFilm)cipher.pause();
  else if(playing&&filmShown&&cipher.paused)cipher.play().catch(()=>{stepFilm=true;});
  $('speedLabel').textContent=$('speed').selectedOptions[0].textContent;
}
function notify(text,percent=null,error=false){
  $('notice').hidden=!text;
  $('status').textContent=text||'';
  $('notice').classList.toggle('failed',error);$('progress').hidden=percent===null;
  $('pct').textContent=percent===null?'':Math.round(percent)+'%';
  if(percent!==null)$('progress').value=percent;
}
function needsConnection(){
  return !!api.state?.deniedRevision&&(!api.config?.enabled||api.state.deniedRevision===api.config.revision)
}
function showRetry(){
  const s=api.state
  if(!s?.deniedRevision)return
  const action=s.reserved?(s.resumable?'Resume upload':'Check Stream again'):'Retry upload'
  const fix=needsConnection()
  notify(fix?s.error:'Connection updated. Choose '+action+' to continue.',null,fix)
  markContext(s.reserved?'Stream test · '+s.name+' · Use the same account to continue this reservation.':
    'No video reserved · Your verified local video is ready to retry.')
}
function updateButtons(){
  if(api.config)displayConnection()
  $('openSettings').disabled=busy||!api.config;
  $('openAdmin').hidden=!api.config?.admin;
  $('openAdmin').disabled=!api.config?.admin;
  $('showCipher').disabled=!filmReady||busy||filmBusy;
  $('filmFromStill').disabled=!filmReady||busy||filmBusy;
  for(const id of ['choose','file','start','length','res','local','upload','rendition','restore','checkStatus','send','seek','restart','toggle'])$(id).disabled=busy;
  for(const id of ['start','length','res','local','upload','seek','restart','toggle'])$(id).disabled=busy||!ready;
  const current=api.state;
  const sent=!!current?.attempted;
  const next=requestMode(),full=next!=='compact',connected=api.config?.enabled;
  const unsupported=full&&(LocalMedia.over(next)||profile(next)?.unavailable);
  $('upload').disabled=busy||!api.config||sent||checking||!!(connected&&(!ready||unsupported));
  const fix=needsConnection()
  $('uploadLabel').textContent=fix?'Fix connection':!connected?'Connect Stream':current?.deniedRevision?'Retry upload':'Upload to Stream';
  $('upload').hidden=sent||checking;
  $('checkStatus').hidden=!(checking || sent && current.reserved);
  $('checkStatus').textContent=checking?'Resume test':fix?'Fix connection':current?.resumable?'Resume upload':current?.phase==='failed'?'Check Stream again':'Reload Stream';
  $('restore').hidden=example||busy;
  $('local').textContent=sent?'New local test':'Run local test';
  renderPlan();Vault.refresh();
  $('upload').title=fix||!connected?'Open Settings to verify a Cloudflare Stream token.':unsupported?$('planText').textContent:'Check locally and confirm the measured upload size.';
  $('previewPlan').className=$('local').disabled?'primary':'secondary'
  $('local').className=$('local').disabled?'secondary':'primary'
}
function hold(b){
  busy=b;if(b)pause();updateButtons();
}
function clearOutput(label='Ready for a test',description='Run a local test or upload privately to Stream.'){
  LocalMedia.detach(right,$('cc'));LocalMedia.release(right)
  Vault.forget();previewing=false;$('rightTitle').textContent='Decrypted';$('preflightTag').hidden=true;
  filmReady=false;hideFilm();paired=false;right.pause();right.removeAttribute('src');right.load();
  urlB=replaceURL(urlB);urlPhoto=replaceURL(urlPhoto);
  $('verified').hidden=true;$('placeholder').hidden=false;$('results').hidden=true;
  $('waiting').textContent=label;$('waitInfo').textContent=description;$('dimB').textContent='';
  $('mini').removeAttribute('src');audio();
}
async function clearJob(){
  enc=null;checking=false;
  if(api.id)try{await api.call('forget');}catch{}
  api.id=null;api.state=null;
}
function markContext(text){$('context').textContent=text;}
function assignSource(){
  $('filename').textContent=selected?selected.name:'Orbit.mp4';$('filename').title=$('filename').textContent;
  $('fileinfo').textContent=size(selected?selected.size:exampleStats.source)+' · '+(left.duration>=60?time(left.duration):num(left.duration)+' s')+(selected?LocalMedia.note(left):' · Sample');
  $('dimA').textContent=dim(left);LocalMedia.populate();
  $('start').max=Math.max(0,num(left.duration-.1));
  $('start').value=0;
  $('length').max=Math.min(cap(),num(left.duration));
  $('length').value=num(Math.min(8,left.duration));
  start=0;duration=Number($('length').value);
  seek(0);
  ready=true;
}
async function source(file){
  if(busy)return;
  hold(true);notify('');await clearJob();clearOutput();ready=false;
  LocalMedia.detach(left,$('sourceCC'));
  resetPlan();selected=file;example=!file;
  try{
    if(file)urlA=await LocalMedia.load(left,file,urlA)
    else{
      LocalMedia.release(left)
      urlA=replaceURL(urlA)
      await loadVideo(left,'/orbit.mp4')
    }
    if(!Number.isFinite(left.duration)||left.duration<.1||!left.videoWidth)throw Error('Choose a playable video at least 0.1 seconds long.');
    assignSource();
    if(file)LocalMedia.attach(left,$('sourceCC'),file);
    if(!file){
      $('res').value='360';
      await loadVideo(right,'/restored.mp4');
      showResults(exampleStats,'main','/example.png',true);
    }else{
      $('waiting').textContent='Preview your output'
      $('waitInfo').textContent='Choose settings and press Preview.'
      start=0;duration=left.duration;seek(0)
      markContext('On your device · No upload yet.');
    }
  }catch(e){
    $('filename').textContent='Choose another video';$('fileinfo').textContent='Unsupported source';$('dimA').textContent='';
    markContext('');notify(e.message,null,true);
  }finally{hold(false);}
}
async function onSettings(){
  if(!ready||busy||whole())return;
  pause();
  const clamp=(x,min,max)=>Math.max(min,Math.min(max,x));
  start=num(clamp(Number($('start').value)||0,0,Math.max(0,left.duration-.1)));
  duration=num(clamp(Number($('length').value)||.1,.1,Math.min(cap(),left.duration-start)));
  $('start').value=start;$('length').value=duration;
  $('length').max=num(Math.min(cap(),left.duration-start));
  // Invalidate previous keys before the next job. No Cloudflare assets are deleted.
  example=false;clearOutput();notify('');seek(0);
  const old=api.id;
  api.id=null;api.state=null;enc=null;checking=false;
  if(old)fetch('/api/forget',{method:'POST',headers:{'X-Test':old,'X-ODRM':api.config.csrf}}).catch(()=>{});
  markContext('Selection changed · Ready for a new test.');updateButtons();
}
function showResults(state,layer,photo,isExample=false){
  const cloud=state.mode==='stream';
  const n=isExample?state.n:enc.n;
  const carrierTime=isExample?n:state.carrierSeconds;
  const count=isExample?state.main:enc[layer].length;
  const fallback=layer==='base';
  filmReady=true;paired=true;$('dimB').textContent=dim(right);
  $('placeholder').hidden=true;$('verified').hidden=false;$('results').hidden=false;
  $('tag').textContent=isExample?'LOCAL EXAMPLE':cloud?'CLOUDFLARE STREAM':'LOCAL TEST';
  $('movieSize').textContent=size(count);$('quality').textContent=LocalMedia.picture(right)[1]+'p'+(fallback?' fallback':' movie')+LocalMedia.note(right);
  $('carrierSize').textContent=size(state.bytes);$('carrierDetail').textContent=carrierName(state.encoder)+' · 1080p · '+spanLabel(carrierTime)+' · 30 fps';
  $('delivery').textContent=size(state.received);$('receivedDetail').textContent=state.height+'p · '+(state.received*8/carrierTime/1e6).toFixed(2)+' Mbps';
  $('checkDetail').classList.remove('failure');$('blocks').textContent=n+' / '+n;$('checkDetail').textContent='AES-GCM · SHA-256';
  $('mini').src=photo;$('frameInfo').textContent=(cloud?'Private Stream':'Local transcode')+' · '+state.height+'p carrier. Open the encrypted video for synchronized playback.';
  const details=state.report.layers[layer];
  const status=details.corrections?' · '+details.corrections+' corrected bits':'';
  markContext(isExample?'Sample result · 360p compact clip · No Cloudflare upload':(cloud?'Private on Stream · '+state.name:'Local transcode · No Cloudflare upload')+' · '+(fallback?'144p fallback':'Main movie')+status);
  setRenditions(state);
  audio();speed();seek(0);
}
function setRenditions(state){
  $('which').hidden=!state.options?.length;
  if(state.options?.length){
    $('which').firstChild.textContent=state.mode==='stream'?'Stream rendition ':'Local rendition ';
    $('rendition').replaceChildren(...state.options.map(h=>new Option(h+'p',h,false,h===state.height)));
  }
}
async function readResult(s){
  notify('Authenticating recovered movie in this browser',99);
  const raw=await api.call('data');
  const photo=await api.call('photo');
  filmReady=true;
  let layer,blob;
  for(const id of ['main','base']){
    const info=s.report.layers[id];if(!info?.length)continue;
    try{blob=await recoverMovie(raw.slice(info.offset,info.offset+info.length),enc[id],enc.n);layer=id;break;}catch{}
  }
  if(!blob){
    $('results').hidden=false;setRenditions(s);
    $('tag').textContent=s.mode==='stream'?'CLOUDFLARE STREAM':'LOCAL TEST';
    $('movieSize').textContent='—';$('quality').textContent='No verified movie';
    $('carrierSize').textContent=size(s.bytes);$('carrierDetail').textContent=carrierName(s.encoder)+' · 1080p · '+spanLabel(s.carrierSeconds)+' · 30 fps';
    $('delivery').textContent=size(s.received);$('receivedDetail').textContent=s.height+'p';
    $('blocks').textContent='Failed';$('checkDetail').textContent='Playback blocked';$('checkDetail').classList.add('failure');
    urlPhoto=replaceURL(urlPhoto,photo);$('mini').src=urlPhoto;$('frameInfo').textContent='Still frame from the unverified rendition.';
    throw Error('This rendition could not be authenticated. Select a different carrier resolution to try again.');
  }
  const recoveredInfo=s.report.layers[layer];
  enc.verifiedLayer=layer;

  if(enc.single&&enc.mime)blob=blob.slice(0,blob.size,enc.mime);
  Vault.remember(enc.keyId,enc[layer],enc.mime,raw.slice(recoveredInfo.offset,recoveredInfo.offset+recoveredInfo.length),blob,enc.clear);
  if(enc.clear)blob=await LocalMedia.join(blob,enc.clear);
  urlPhoto=replaceURL(urlPhoto,photo);
  urlB=await LocalMedia.load(right,blob,urlB);
  if(enc.single)LocalMedia.attach(right,$('cc'),blob);
  showResults(s,layer,urlPhoto);notify('');
}
function fail(e){
  const network=e instanceof TypeError && /fetch|network|load failed/i.test(e.message);
  checking=!!api.id && (network||api.state?.phase==='working');
  const text=network?'Connection interrupted. Resume this test to check its status before starting another.':e.message;
  if(!paired){$('waiting').textContent='Playback unavailable';$('waitInfo').textContent='No unverified video will play.';}
  notify(text,null,true);
  if(!checking&&api.state?.deniedRevision&&e.message===api.state.error)showRetry()
  else if(api.state?.attempted)markContext('Stream test · '+api.state.name+' · Check this asset before another upload.');
}
async function run(action,body,fields={},beforeUpload=false){
  const cloud=['send','stream','check'].includes(action)||action==='status'&&api.state?.mode==='stream';
  // Retain the verified preview until a reservation succeeds. A refused token
  // must not force another encryption or discard the browser's temporary key.
  const keepLocal=paired&&!previewing&&enc?.verifiedLayer&&(action==='send'||action==='status')&&!api.state?.reserved
  if(keepLocal){pause();hideFilm()}
  else clearOutput(cloud?'Reading from Stream':'Testing the carrier','Please keep this tab open.');
  markContext(cloud?'Private Stream test · '+api.state.name:beforeUpload?'Checking locally first · Review the carrier size and confirm the upload next.':'Local test · Your original stays on this device.');
  const began=performance.now(),initial=enc?.single?5:40;
  let s
  try{
    s=await api.run(action,body,fields,v=>{
      const pct=action==='prepare'?initial+v.progress*(99-initial)/100:v.progress;
      notify(v.stage,pct);$('waiting').textContent=v.stage;
      $('waitInfo').textContent=Math.round(pct)+'% · '+time((performance.now()-began)/1000)+' elapsed · Keep this tab open.';
    });
  }finally{
    if(keepLocal&&api.state?.attempted&&api.state.phase!=='working')clearOutput('Reading from Stream','Please keep this tab open.')
  }
  checking=false;
  await readResult(s);
}
function canReuseUpload(){
  return ready&&!pendingPlan()&&paired&&!previewing&&carrierMatches()&&enc?.verifiedLayer&&
    enc.keyId===Vault.id&&api.state?.phase==='ready'&&!api.state.attempted
}
async function prepare(forStream=false){
  if(busy||!ready||pendingPlan()||(whole()?(!payload()||LocalMedia.over(mode)):Math.ceil(duration-.00001)>maxCarrierGroups()))return;
  pause();
  if(forStream&&canReuseUpload()){review();return;}
  hold(true);await clearJob();example=false;
  try{
    clearOutput(whole()?'Encrypting the movie':'Encoding and encrypting','Movie keys stay in your browser.');
    markContext(forStream?'Checking locally first · Review the carrier size and confirm the upload next.':'Preparing a local test · Nothing has been uploaded to Cloudflare.');
    notify('Loading video',0);
    const file=await plannedFile();
    const clear=LocalMedia.split(mode)
    const temporary=Vault.key?null:await MovieCrypto.temporary();
    enc=await encodeFile({file,start,duration,minSeconds:clear?Math.ceil(duration*30/(24+repairFrames)):0,repair:repairFrames,resolution:Number($('res').value),single:whole(),limit:cap(),master:Vault.key||temporary},(msg,pct)=>notify(msg,pct*(whole() ? .05 : .4)));
    enc.keyId=Vault.id;enc.temporary=temporary;
    enc.clear=clear
    const fields={'X-Encoder':carrier}
    if(clear)fields['X-Clear-Audio']=String(clear.size)
    await run('prepare',clear?new Blob([enc.packet,clear]):enc.packet,fields,forStream);
    enc.packet=null;
    if(forStream)review();
  }catch(e){fail(e);}finally{hold(false);}
}
function review(){
  if(!api.config?.enabled||!api.state||!paired||!carrierMatches()||api.state.attempted)return;
  approvedConnection=api.config.revision;
  $('summary').textContent='Send the '+size(api.state.bytes)+' encrypted '+carrierName(api.state.encoder)+' carrier ('+spanLabel(api.state.carrierSeconds)+') to the Cloudflare account ending in '+api.config.hint+'. The clear original and keys stay here.'+(enc.single?' This is the full movie with no fallback. A high rendition is required.':'');
  if(api.state.bytes>=200000000)$('summary').textContent+=' This upload uses resumable chunks. Keep this tab and app open.'
  $('summary').textContent+=' '+(enc.keyId?'Save the encrypted movie and a key backup to play it later.':'This test uses a temporary key. Closing the tab loses it.');
  if(enc.clear)$('summary').textContent+=' The audio is UNENCRYPTED. Anyone with playback access can hear it without the movie key. Stream may retain only one track.'
  $('testName').textContent=api.state.name;$('confirm').showModal();
}
async function operation(action,fields){
  if(busy)return;hold(true);
  try{await run(action,null,fields);}catch(e){fail(e);}finally{hold(false);}
}
$('showCipher').onclick=offerFilm;
$('dismissCipher').onclick=hideFilm;
$('filmFromStill').onclick=()=>{$('viewer').close();offerFilm();};
$('send').onclick=()=>{$('confirm').close();operation('send',{'X-Confirm':'private-upload','X-Connection':approvedConnection,...(enc.clear?{'X-Confirm-Audio':'unencrypted'}:{})});};
$('upload').onclick=async()=>{
  if(!api.config?.enabled||needsConnection()){$('openSettings').click();return;}
  const next=requestMode();
  if(pendingPlan()||next!=='compact'&&!paired&&!enc){
    await selectMode(next);
    if(!paired||pendingPlan()||next!==mode||!previewing||LocalMedia.over(mode))return;
  }
  await prepare(true);
};
$('checkStatus').onclick=()=>!checking&&needsConnection()?$('openSettings').click():operation(checking?'status':'check',{});
$('local').onclick=()=>prepare(false);
$('rendition').onchange=()=>operation(api.state.mode,{'X-Height':$('rendition').value});
$('restore').onclick=()=>source(null);
$('choose').onclick=()=>$('file').click();
$('file').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)source(f);};
for(const id of ['start','length','res'])$(id).onchange=onSettings;
$('toggle').onclick=play;
$('restart').onclick=()=>{pause();seek(0)};
$('seek').oninput=e=>seek(+e.target.value);$('audio').onchange=audio;$('speed').onchange=speed;
document.querySelectorAll('.screen').forEach(el=>el.onclick=play);
$('fullscreen').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await $('deck').requestFullscreen();}catch{notify('Full screen is unavailable in this browser. Open the preview in its own tab.',null,true);}};
$('about').onclick=()=>{$('guide').showModal();pause();};
$('frame').onclick=()=>{pause();$('big').src=$('mini').src;$('viewer').showModal();};
document.querySelectorAll('.close').forEach(x=>x.onclick=()=>x.closest('dialog').close());
document.addEventListener('keydown',e=>{
  if(e.code==='Escape'&&filmShown&&!document.querySelector('dialog[open]')){hideFilm();return;}
  if(document.querySelector('dialog[open]')||/INPUT|SELECT|BUTTON/.test(e.target.tagName)||!ready||busy)return;
  if(e.code==='Space'){e.preventDefault();play();}
  if(e.code==='ArrowLeft'||e.code==='ArrowRight'){e.preventDefault();seek(+ $('seek').value+(e.code==='ArrowLeft'?-1:1));}
});
document.addEventListener('dragover',e=>{e.preventDefault();if(!busy&&!document.querySelector('dialog[open]'))$('drop').hidden=false;});
document.addEventListener('dragleave',e=>{if(!e.relatedTarget)$('drop').hidden=true;});
document.addEventListener('drop',e=>{e.preventDefault();$('drop').hidden=true;const file=e.dataTransfer.files[0];if(file&&!busy&&!document.querySelector('dialog[open]'))source(file);});
window.addEventListener('beforeunload',e=>{if(busy||api.state?.attempted){e.preventDefault();e.returnValue='';}});
// Keep the comparison, its in-memory keys and the current job in this tab.
const adminPanel=$('adminPanel'),adminFrame=$('adminFrame');
$('openAdmin').onclick=()=>{
  if(!api.config?.admin||adminPanel.open)return;
  pause();
  $('adminEscape').hidden=false;
  adminFrame.src='/admin';
  adminPanel.showModal();
};
window.addEventListener('message',event=>{
  if(!adminPanel.open||event.origin!==location.origin||event.source!==adminFrame.contentWindow)return;
  if(event.data==='odrm-admin-ready')$('adminEscape').hidden=true;
  if(event.data==='odrm-close-admin')adminPanel.close();
});
adminPanel.onclose=async()=>{
  adminFrame.removeAttribute('src');
  $('openAdmin').focus();
  try{
    await api.init();displayConnection();updateButtons();showRetry();
  }catch{notify('Could not refresh the connection. Reopen Settings to check it.',null,true);}
};
let exampleStats;
async function init(){
  updateButtons();
  try{
    const cfg=await api.init();
    carrier=cfg.gridAvailable?'grid':'classic';
    setupSettings();Share.setup();Vault.setup();displayConnection();
    exampleStats=await(await fetch('/example.json')).json();
    await source(null);
  }catch(e){notify('The comparison app could not load. Open the owner preview and refresh.',null,true);}
}
init();
