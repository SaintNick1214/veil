'use strict';
// Source edits use the loopback helper. Hosted analysis stays in the browser.
const perBlock=96892
const requestMode=()=>{
  const method=LocalMedia.method()
  if(method==='resolution')return LocalMedia.id()
  if(method!=='target')return method
  return +$('target').value===100?(LocalMedia.exact(LocalMedia.id())?'exact':LocalMedia.id()):$('target').value
}
const pendingPlan=()=>requestMode()!==mode||LocalMedia.combined(mode)&&analysis?.recipe!==LocalMedia.id()
function describeChange(bytes){
  const original=sourceBytes()
  if(!bytes||!original)return ''
  const ratio=bytes/original,delta=bytes-original
  return (delta>=0?'+':'−')+size(Math.abs(delta))+' ('+(delta>=0?'+':'−')+Math.abs(delta*100/original).toFixed(1)+'% · '+ratio.toFixed(2)+'× original)'
}
const cap=()=>api.config?.singleLimit||36000
let mode='compact',analysis=null,scan=null,previewing=false,sampleFile=null
const whole=()=>mode!=='compact'
const sourceBytes=()=>selected?.size||exampleStats?.source||0
const profile=(m=mode)=>LocalMedia.native(m)?LocalMedia.current(m):
  analysis?.recipe===LocalMedia.id()?analysis?.profiles[m]:null
const payload=(m=mode)=>m==='exact'||LocalMedia.exact(m)?sourceBytes():profile(m)?.blob?.size||0
const seconds=bytes=>Math.ceil(bytes/perBlock)
let carrier='classic',repairFrames=2
const carrierSpan=(n,repair=repairFrames)=>n*(24+repair)/30
const spanLabel=n=>Number(n.toFixed(2)).toLocaleString()+' s'
const maxCarrierGroups=()=>Math.min(36000,Math.floor(30*cap()/(24+repairFrames)))
const repairControl=document.getElementById('repairFrames')
repairControl.onchange=()=>{
  const value=repairControl.value
  if(busy||checking||!/^(?:[0-9]|10)$/.test(value)){repairControl.value=String(repairFrames);return}
  repairFrames=Number(value)
  updateButtons()
}
const carrierName=value=>value==='grid'?'Grid':'Classic'
const resultCarrier=()=>example?'classic':api.state?.encoder
const carrierMatches=()=>resultCarrier()===carrier&&(example||(api.state?.repairFrames??enc?.repair)===repairFrames)
function forecast(bytes,n=seconds(bytes),kind=carrier){
  if(!bytes||!n)return 0
  if(kind==='classic')return Math.round(bytes*5439014/1634741*(24+repairFrames)/30)
  // seal() pads each group to 24 equal rows. Grid trims complete unused
  // macroblock rows (60 packet bytes each), including on long clear audio.
  const width=Math.ceil((Math.ceil(bytes/n)+20)/24)
  const rows=Math.ceil((width+12)/60)
  // Measured H.264 picture and container costs, one IDR every 120 pictures.
  const inter=rows===68?4860:103+70.2*rows
  const idr=555+2.37*width
  const frames=n*(24+repairFrames)
  return Math.round(890+frames*(inter+4)+Math.ceil(frames/120)*(idr-inter+4))
}
function chooseCarrier(kind){
  if(busy||checking||kind===carrier||kind==='grid'&&!api.config?.gridAvailable)return
  carrier=kind
  updateButtons()
}
document.getElementById('gridMode').onclick=()=>chooseCarrier('grid')
document.getElementById('classicMode').onclick=()=>chooseCarrier('classic')
function resetPlan(){
  mode='compact';analysis=null;previewing=false
  LocalMedia.reset();$('target').value='95'
}
async function getOriginal(){
  if(selected)return selected
  if(!sampleFile)sampleFile=await(await fetch('/orbit.mp4')).blob()
  return sampleFile
}
async function plannedFile(){
  if(mode==='compact'||mode==='exact')return getOriginal()
  const file=profile()?.blob
  if(!file)throw Error('Choose an available quality to prepare this movie.')
  return file
}
function compactRange(n,relative=false){
  const [low,high]=carrier==='grid'?[.10,.28]:[.30,.45]
  const part=rate=>relative?(n*rate*1e6/sourceBytes()).toFixed(2):(n*rate).toFixed(2)
  return part(low)+'–'+part(high)+(relative?'× original':' MB')
}
function renderPlan(){
  const next=requestMode(),active=!pendingPlan(),full=next!=='compact',slider=LocalMedia.method()==='target'
  const native=LocalMedia.native(next),p=profile(next),bytes=payload(next),n=LocalMedia.secondsFor(next,seconds(bytes))
  const excess=full?LocalMedia.over(next):Math.ceil((+$('length').value||8)-.00001)>maxCarrierGroups()
  const available=!!api.config?.gridAvailable
  $('gridMode').disabled=busy||checking||!available
  $('classicMode').disabled=busy||checking
  repairControl.disabled=busy||checking
  $('gridMode').setAttribute('aria-pressed',String(carrier==='grid'))
  $('classicMode').setAttribute('aria-pressed',String(carrier==='classic'))
  const measured=active&&paired&&!previewing&&carrierMatches()&&(example?exampleStats?.bytes:enc&&api.state?.bytes)
  const clearBytes=LocalMedia.split(next)?.size||0
  const expected=full&&bytes?forecast(bytes,n)+clearBytes:0
  const span=carrierSpan(full?n:Math.ceil((+$('length').value||8)-.00001))
  const other=carrier==='grid'?'classic':'grid'
  let note=''
  if(!available&&api.config)note='Classic only. Install the complete app or build Grid from source.'
  else if(ready&&paired&&!previewing&&!example&&enc&&!carrierMatches())
    note='Showing the '+carrierName(resultCarrier())+' result. Run a new test for '+carrierName(carrier)+' with '+repairFrames+' repair frames.'
  else if(ready&&expected&&!excess)
    note=carrierName(other)+' estimate · '+size(forecast(bytes,n,other)+clearBytes)
  $('carrierNote').textContent=note
  $('carrierNote').hidden=!note
  $('priceLabel').textContent=measured?'Measured upload':'Estimated upload'
  $('price').textContent=!ready?'—':measured?size(measured):expected?'≈ '+size(expected):full?(scan?'Analyzing…':p?.unavailable?'Unavailable':'Preview for size'):compactRange(span)
  $('price').title=measured?measured.toLocaleString()+' bytes':expected?'Estimated from a prior local encode. Small differences may be within estimation error.':''
  $('carrierTime').textContent=ready&&span?spanLabel(span)+' carrier':''
  $('sizeChange').textContent=!ready?'':!full&&!measured?
    compactRange(span,true):
    describeChange(measured||expected)
  $('targetNumber').textContent=$('target').value
  $('target').style.setProperty('--played',((+$('target').value-5)*100/95)+'%')
  $('target').setAttribute('aria-valuetext',next==='exact'?'100, exact file':'VMAF '+$('target').value)
  $('slideBox').hidden=!slider
  LocalMedia.render(next)
  $('previewPlan').hidden=!full
  $('target').disabled=busy||!ready
  $('previewPlan').disabled=busy||!ready||!!(full&&!native&&p?.unavailable)
  if(!active||full&&!previewing&&!paired&&!enc)$('local').disabled=true
  if(!active){$('checkStatus').disabled=true;$('rendition').disabled=true}
  for(const id of ['start','length','res'])$(id).disabled=full||busy||!ready
  $('clipFields').hidden=full
  $('wholeFile').hidden=!full||!bytes
  $('wholeFile').textContent=bytes?size(bytes)+' to encrypt'+(LocalMedia.split(next)?' + '+size(LocalMedia.split(next).size)+' clear audio':''):''
  $('cancelAnalysis').hidden=!scan
  $('inspectHold').hidden=busy||!active||!paired||!Number.isFinite(p?.minAt)
  let msg='',details=''
  if(excess||full&&!bytes)$('local').disabled=true
  if(native){
    msg=LocalMedia.exact(next)?'Original preserves every byte, including metadata.':
      $('resolution').value==='original'?'Keep the original picture and edit tracks in MP4.':'Scale down on this device. The smaller picture is encoded as H.264.'
    if(!LocalMedia.local())msg+=' Track edits and smaller sizes are available in the local app.'
    if(p&&p.audio!==undefined)details=p.audio+' audio · '+p.subs+' subtitle tracks'+(p.clear?' · '+size(p.clear.size)+' clear audio':'')
    if(excess)msg+=' This selection needs '+spanLabel(carrierSpan(n))+' of carrier time. Stream allows '+cap().toLocaleString()+' s per direct upload. Choose a smaller output or encrypt to file.'
    else if(!p)msg+=bytes?' Ready for local testing or private upload.':' Preview to calculate size.'
    if(p?.clear&&!excess)details+=' · Upload estimate includes audio. Longer audio may increase carrier size.'
  }else if(!full){
    msg=excess?'Shorten the selection or use fewer repair frames; the carrier exceeds the upload duration limit.':'Includes a 144p fallback. Uses the first audio track in mono and omits subtitles. Size is compared with the full source.'
  }else if(excess){
    msg='This video needs '+spanLabel(carrierSpan(n))+' of carrier time. Stream allows '+cap().toLocaleString()+' s per direct upload. Reduce resolution or encrypt to file.'
  }else if(next==='exact'){
    msg='100 keeps the entire original file unchanged.'
  }else if(p?.unavailable){
    msg='Even unchanged frames score below this target in one or more windows. Choose All frames to preserve the original pictures.'
  }else if(!p){
    msg=scan?'Checking the whole video in this tab. Keep it open while the analysis runs.':next==='all'?'Repack without dropping frames. Confirmed silent audio and metadata may be removed.':'Target VMAF '+next+' · '+(+next<90?'Try a smaller H.264 encode.':'Keep the original picture detail with occasional frame holds.')+' Preview measures quality and upload size on this device.'
  }else{
    const audio=LocalMedia.split(next)?'Audio kept clear':analysis.muted?'Silent track omitted':analysis.hasAudio?'Audio encrypted':'No audio track'
    if(next==='all'){
      msg='Repacked all '+analysis.frameCount+' frames at their existing timestamps. Metadata can change. '+audio+'.'
    }else{
      msg=(p.fallbackReason?p.fallbackReason+' ':'')+'VMAF '+next+' targets the average in each ~1 s window. '+(p.crf?'Re-encoded at CRF '+p.crf+'.':p.held?p.held+' of '+analysis.frameCount+' frames use the previous picture, which can cause stutter.':'All frames retained.')+' '+audio+'.'
      const kept=payload('all')
      if(!measured&&p.held&&kept>bytes&&kept/bytes<1.02)
        msg+=' All frames keeps every picture for '+(kept/bytes<1.001?'under 0.1':(100*(kept/bytes-1)).toFixed(1))+'% more by estimate.'
      details='VMAF average '+p.mean.toFixed(2)+'  ·  Lowest window '+p.low.toFixed(2)+'  ·  Lowest frame '+p.worst.toFixed(2)+'  ·  High rendition required'
    }
  }
  if(slider&&analysis?.meter&&p&&next!=='exact')
    msg+=' VMAF compares both pictures at '+analysis.meter+'. This only changes the measurement.'
  if(measured&&full)details+=(details?'  ·  ':'')+'Estimated '+size(expected)
  if(!active&&full&&paired&&!example)details+=(details?' · ':'')+'The player still shows the previous selection.'
  $('planText').textContent=msg
  $('planStats').textContent=details
  $('planStats').hidden=!details
}
function analyzeFile(file,goal){
  return new Promise((resolve,reject)=>{
    const worker=new Worker('/analyze.js')
    const end=(err,data)=>{
      if(scan?.worker!==worker)return
      worker.terminate();scan=null
      if(err)reject(Error(err));else resolve(data)
    }
    scan={worker,cancel:()=>end(null,null)}
    updateButtons()
    worker.onerror=()=>end('Analysis stopped in this browser. Use Exact file or try desktop Chrome.')
    worker.onmessage=({data})=>{
      if(data.done)end(data.error,data)
      else{
        notify(data.text,data.pct)
        $('waitInfo').textContent=data.text+' · '+Math.round(data.pct)+'%'
      }
    }
    worker.postMessage({file,goal,cached:analysis?.holdScores})
  })
}
async function selectMode(next){
  if(!ready||busy)return
  if(!pendingPlan()&&next===mode&&paired){
    pause();seek(0);updateButtons();return
  }
  if(api.state?.attempted&&!window.confirm('Replace the active result? Save the encrypted movie first if you need to reopen it later. The private Stream upload stays in your account.')){
    resetPicker();return
  }
  hold(true);notify('');clearOutput()
  await clearJob()
  mode=next;example=false
  try{
    if(!whole()){
      start=Number($('start').value);duration=Number($('length').value)
      seek(0);markContext('Compact clip · Ready for a local test.')
      return
    }
    start=0;duration=left.duration;seek(0)
    markContext('Whole video · No upload yet.')
    updateButtons()
    if(LocalMedia.native(mode)){
      clearOutput('Preparing your preview','Working on this device.')
      notify(LocalMedia.exact(mode)?'Opening the original':'Editing tracks with local FFmpeg')
      await LocalMedia.plan(mode,await getOriginal())
      notify('')
    }else if(mode!=='exact'&&!profile()){
      const recipe=LocalMedia.id()
      if(analysis?.recipe!==recipe)analysis=null
      const original=await getOriginal()
      if(!LocalMedia.exact(recipe)){
        notify('Preparing picture and tracks on this device')
        await LocalMedia.plan(recipe,original)
      }
      const input=LocalMedia.exact(recipe)?original:LocalMedia.current(recipe).blob
      clearOutput('Preparing your preview','Full-video analysis may take a few minutes.')
      notify('Opening the source in this browser',0)
      const result=await analyzeFile(input,mode==='all'?'all':+mode)
      notify('')
      if(!result){
        mode='compact';start=0;duration=left.duration
        clearOutput();seek(0);markContext('Analysis canceled · No upload.');return
      }
      const profiles={...analysis?.profiles,...result.profiles}
      const extras=Object.keys(profiles).filter(k=>!['90','95','98','all',mode].includes(k))
      while(extras.length>2)delete profiles[extras.shift()]
      analysis={...result,recipe,profiles,holdScores:result.holdScores||analysis?.holdScores}
    }
    if(LocalMedia.combined(mode)&&!LocalMedia.exact(LocalMedia.id())&&!LocalMedia.current(LocalMedia.id())){
      await LocalMedia.plan(LocalMedia.id(),await getOriginal())
    }
    if(!payload()){
      clearOutput('Choose another quality',profile()?.unavailable?'Choose All frames to keep every picture.':'This movie exceeds the carrier limit.');return
    }
    const file=LocalMedia.current(mode)?.preview||await LocalMedia.join(await plannedFile(),LocalMedia.split(mode))
    urlB=await LocalMedia.load(right,file,urlB)
    if(!LocalMedia.native(mode)&&mode!=='exact'&&Math.abs(right.duration-left.duration)>Math.max(.12,2/analysis.fps))throw Error('The preview duration changed. Choose Exact file.')
    LocalMedia.attach(right,$('cc'),file)
    previewing=true;paired=true
    $('rightTitle').textContent='Preview';$('preflightTag').hidden=false;$('placeholder').hidden=true
    $('dimB').textContent=dim(right)
    if(LocalMedia.over(mode))markContext('Preview only · Use a saved key to encrypt this file locally.')
    else markContext('Preview before encryption · Run a local test to verify recovery and measure the upload size.')
    audio();speed();seek(0)
  }catch(e){
    if(analysis?.profiles[mode])delete analysis.profiles[mode]
    clearOutput('Preview unavailable','Try Original with size reduction off, or select a compact clip.')
    notify(e.message,null,true)
  }finally{hold(false)}
}
function resetPicker(){
  LocalMedia.choose(LocalMedia.native(mode)?'resolution':['all','compact'].includes(mode)?mode:'target')
  if(LocalMedia.native(mode)){
    const [,choice,audio,subs]=mode.split('/')
    $('resolution').value=choice;$('audioPolicy').value=audio;$('subPolicy').value=subs
  }
  if(LocalMedia.method()==='target')$('target').value=mode==='exact'?'100':mode
  updateButtons()
}
document.getElementById('target').oninput=()=>{pause();notify('');updateButtons()}
for(const name of ['full','compact','resolution','target','all']){
  document.getElementById(name+'Mode').onclick=()=>{
    pause();notify('')
    LocalMedia.choose(name)
    if(name==='compact')selectMode('compact')
    else updateButtons()
  }
}
document.getElementById('previewPlan').onclick=()=>selectMode(requestMode())
document.getElementById('cancelAnalysis').onclick=()=>scan?.cancel()
document.getElementById('inspectHold').onclick=()=>{
  if(!paired||!Number.isFinite(profile()?.minAt))return
  pause();seek(profile().minAt+.45/analysis.fps)
}
