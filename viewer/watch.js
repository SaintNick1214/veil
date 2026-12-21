'use strict'
const $=id=>document.getElementById(id)
let current=null,playingURL=null
function pattern(){
  const c=$('pattern'),ctx=c.getContext('2d')
  c.width=1440;c.height=810
  let seed=67498
  for(let y=0;y<c.height;y+=12)for(let x=0;x<c.width;x+=12){
    seed=(seed*16807)%2147483647
    const i=x/c.width,j=y/c.height
    const edge=Math.pow(Math.abs(i-.5)*2,2)
    const band=Math.exp(-Math.pow((j-.52-.23*Math.sin(i*7.5+.54))/.23,2))
    const opacity=edge*(.12+.58*band)*(seed/2147483647)**2
    ctx.fillStyle='rgba(255,151,88,'+opacity+')'
    ctx.fillRect(x,y,10,10)
  }
}
let awaitingKey=null
function reset(){
  current?.abort();current=null;awaitingKey=null
  const movie=$('movie')
  movie.pause();movie.removeAttribute('src');movie.load()
  if(playingURL)URL.revokeObjectURL(playingURL)
  playingURL=null
  $('entry').hidden=$('pattern').hidden=$('form').hidden=false
  $('another').hidden=$('progressArea').hidden=$('unlock').hidden=movie.hidden=true
  $('title').textContent='Open a watch link'
  $('hint').textContent='Paste the complete link you received from VEIL.'
  $('caption').textContent='Keep watch links private. Anyone with both the link and key can keep the movie.'
  $('link').value=$('viewKey').value=$('viewFile').value=$('status').textContent=''
}
function promptKey(link,message=''){
  reset()
  awaitingKey=link
  $('form').hidden=true;$('unlock').hidden=false
  $('title').textContent='Enter your viewing key'
  $('hint').textContent='Use the key the sender shared separately. It stays in this tab.'
  $('status').textContent=message
  if(!matchMedia('(pointer: coarse)').matches)$('viewKey').focus()
}
function display(video,src,signal){
  return new Promise((ok,no)=>{
    const finish=success=>{
      clearTimeout(timer);video.onloadeddata=video.onresize=video.oncanplay=video.onerror=null
      signal.removeEventListener('abort',cancel)
      if(success)ok()
      else no(Error('The browser could not play this format. Ask the sender for a compatible MP4 copy.'))
    }
    const cancel=()=>finish(false)
    const timer=setTimeout(cancel,30000)
    signal.addEventListener('abort',cancel,{once:true})
    video.onloadeddata=video.onresize=video.oncanplay=()=>{
      if(video.readyState>=2&&video.videoWidth&&video.videoHeight)finish(true)
    }
    video.onerror=cancel
    video.muted=true
    video.src=src;video.load()
  })
}
async function watch(input,separateKey,device=false){
  reset()
  const control=current=new AbortController(),signal=control.signal
  $('form').hidden=true;$('progressArea').hidden=false
  $('title').textContent='Opening movie'
  function progress(text,pct){
    if(signal.aborted)return
    $('hint').textContent=text+' · '+pct+'%'
    $('progressArea').firstElementChild.value=pct
  }
  progress('Checking this watch link',0)
  const fail=e=>{
    if(signal.aborted)return
    reset()
    $('status').textContent=e.message
  }
  let link
  try{
    const video=$('movie')
    let message,src
    if(input===null){
      progress('Authorizing this device',5)
      const resolved=await DeviceAccess.shared(signal)
      if(signal.aborted)return
      input=resolved.link
      separateKey=resolved.key
    }
    if(typeof input==='object'||input.includes('#odrm=')){
      link=typeof input==='object'?input:ByteWatch.parse(input)
      input=''
      if(device){
        progress('Authorizing this device',5)
        try {separateKey=await DeviceAccess.issue(link.id,signal)}
        catch(error){if(!signal.aborted)promptKey(link,error.message);return}
      }
      if(!link.key&&!separateKey)return promptKey(link)
      const opening=ByteWatch.start(link,separateKey||link.key,video,signal,fail,progress)
      separateKey=''
      const result=await opening
      if(signal.aborted)return
      src=result.src
      message=(result.streaming?'Authenticated playback':'Verified file')+' · '+(result.original?'Original':'Playback copy')
    }else{
      const view=await Viewer.fromLink(input)
      input=''
      const blob=await Viewer.receive(view,view.url,progress,signal)
      if(signal.aborted)return
      playingURL=src=URL.createObjectURL(blob)
      message='Verified movie'+(view.clear?' · Separate audio omitted':'')
    }
    progress('Opening the player',95)
    await display(video,src,signal)
    if(signal.aborted)return
    $('entry').hidden=$('pattern').hidden=true
    video.hidden=$('another').hidden=false
    $('caption').textContent=message+' · '+video.videoWidth+' × '+video.videoHeight
    video.addEventListener('error',()=>fail(Error('Playback was interrupted. Reopen the link or ask the sender for a fresh copy.')),{signal})
    await video.play().catch(()=>{})
  }catch(e){
    if(signal.aborted)return
    if(link&&/key|authentication/i.test(e.message)){
      delete link.key;promptKey(link,e.message)
    }else fail(e)
  }
}
$('devicePlay').onclick=()=>{if(awaitingKey)watch(awaitingKey,null,true)}
$('deviceShared').onclick=()=>watch(null)
void DeviceAccess.mount()
$('form').onsubmit=e=>{e.preventDefault();watch($('link').value.trim())}
$('keyForm').onsubmit=e=>{e.preventDefault();if(awaitingKey)watch(awaitingKey,$('viewKey').value.trim())}
$('viewFile').onchange=async e=>{
  const file=e.target.files[0],link=awaitingKey
  e.target.value=''
  if(!file||!link)return
  try{
    if(file.size>256)throw Error()
    const key=(await file.text()).trim()
    if(link===awaitingKey)watch(link,key)
  }catch{$('status').textContent='Choose an ODRK2 viewing key file.'}
}
$('cancel').onclick=$('another').onclick=$('back').onclick=reset
window.addEventListener('pagehide',reset)
window.addEventListener('hashchange',()=>{
  const link=location.href
  history.replaceState(null,'',location.pathname)
  if(/#(?:watch|odrm)=/.test(link))watch(link)
})
pattern()
if(pendingWatch){watch(pendingWatch);pendingWatch=''}
