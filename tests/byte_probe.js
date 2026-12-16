// Only copied into the temporary synthetic test site. Never built into Watch.
'use strict'
;(async()=>{
  const node=id=>document.getElementById(id)
  const delay=n=>new Promise(resolve=>setTimeout(resolve,n))
  const wait=async(test,ms=35000)=>{
    const end=performance.now()+ms
    while(!test()){if(performance.now()>end)throw Error('timeout');await delay(40)}
  }
  const data=await (await fetch('/case')).json()
  if(!data.action)return
  const video=node('movie'),status=node('status')
  const send=async(stage,extra={})=>{
    await fetch('/measure',{method:'POST',body:JSON.stringify({stage,run:data.run,...extra})})
  }
  const info=()=>({worker:!!navigator.serviceWorker?.controller,
    decoded:video.readyState,progressMs:Math.round(video.currentTime*1000),width:video.videoWidth,
    tracks:video.textTracks.length,hashRemoved:location.hash==='',overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth+1,
    layoutWidth:document.documentElement.clientWidth,contentWidth:document.documentElement.scrollWidth,
    scale:Math.round(100*(window.visualViewport?.scale||1)),
    virtual:video.currentSrc.includes('/_odrm_media/'),secure:window.isSecureContext})
  const submit=(id,form,value)=>{
    node(id).value=value
    node(form).requestSubmit()
  }
  function category(){
    const s=status.textContent
    if(/declined|expired/i.test(s))return 'denied'
    if(/authenticat|key does not match/i.test(s))return 'integrity'
    if(/range/i.test(s))return 'range'
    if(/unavailable/i.test(s))return 'missing'
    if(/CORS/i.test(s))return 'network'
    if(/play this format/i.test(s))return 'codec'
    if(/unapproved/i.test(s))return 'origin'
    return 'other'
  }
  try{
    const interrupted=()=>status.textContent!==''
    if(data.action==='recipient'){
      await wait(()=>!node('unlock').hidden||interrupted())
      submit('viewKey','keyForm',data.wrong)
      await wait(interrupted)
      if(category()!=='integrity'||!video.hidden)throw Error('wrong-key')
      await send('wrong-key',info())
      submit('viewKey','keyForm',data.right)
    }
    if(data.action==='negative'){
      await wait(interrupted)
      await send('rejected',{...info(),reason:category(),hidden:video.hidden})
      return
    }
    if(data.pressure){
      for(const name of ['localStorage','sessionStorage','indexedDB'])Object.defineProperty(window,name,{
        configurable:true,get(){throw new DOMException('Synthetic storage pressure','QuotaExceededError')}
      })
    }
    const start=data.action==='recipient'?performance.now():0
    await wait(()=>!video.hidden||interrupted())
    if(interrupted())throw Error('open')
    await send('first',{...info(),ms:Math.round(performance.now()-start)})
    // Muted playback is compatible with a clean mobile Safari recipient.
    await video.play().catch(()=>{})
    await wait(()=>video.currentTime>0.25||interrupted(),10000)
    if(interrupted())throw Error('playing')
    if(video.textTracks[0])video.textTracks[0].mode='showing'
    const cue=()=>video.textTracks[0]?.activeCues?.[0]?.text
    await wait(()=>cue()==='First caption',3500)
    const audio=()=>({
      audioTracks:video.audioTracks?.length??-1,audioEnabled:video.audioTracks?.[0]?.enabled??false,
      audioBytes:video.webkitAudioDecodedByteCount??-1,
      frames:video.getVideoPlaybackQuality?.().totalVideoFrames??video.webkitDecodedFrameCount??-1
    })
    await send('playing',{...info(),...audio(),firstCue:true})
    const seek=performance.now()
    video.currentTime=data.seek
    await wait(()=>!video.seeking&&video.readyState>=2&&video.currentTime>=data.seek||interrupted())
    if(data.late){
      await wait(interrupted,10000)
      await send('rejected',{...info(),reason:category(),hidden:video.hidden})
      return
    }
    if(interrupted())throw Error('seek')
    const seekMs=Math.round(performance.now()-seek)
    await wait(()=>cue()==='Seek caption',3000)
    await wait(()=>video.currentTime>=data.seek+0.4,7000)
    await send('seek',{...info(),...audio(),seekMs,secondCue:true})
    video.pause()
    node('another').click()
    await send('complete',{...info(),...audio()})
  }catch(e){
    const stage=['timeout','wrong-key','open','playing','seek'].includes(e.message)?e.message:'exception'
    await send('failed',{...info(),stageReason:stage,reason:category()})
  }
})()
