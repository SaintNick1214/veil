'use strict';
// The source is sent to the on-device editor only for an explicit edit, remux
// or caption request. A hosted comparator must never receive a clear source.
const LocalMedia=(()=>{
  const el=id=>document.getElementById(id)
  const local=()=>api.config?.hosted===false && ['localhost','127.0.0.1'].includes(location.hostname)
    && location.protocol==='http:'
  let strategy='resolution',compact=false
  const method=()=>compact?'compact':strategy
  function choose(value){
    compact=value==='compact'
    if(!compact&&value!=='full')strategy=value
  }
  const native=m=>m?.startsWith('media/')
  let subtitle=null,revision=0,prepared=null
  const id=()=>['media',el('resolution').value,el('audioPolicy').value,el('subPolicy').value,revision].join('/')
  const exact=m=>native(m)&&m.split('/').slice(1,4).join('/')==='original/encrypt/encrypt'&&m.endsWith('/0')
  const current=m=>prepared?.id===m?prepared:null
  const combined=m=>!native(m)&&m!=='compact'&&m!=='exact'
  const split=m=>current(combined(m)?id():m)?.clear||null
  const secondsFor=(m,n)=>Math.max(n,split(m)?Math.ceil(left.duration*30/(24+repairFrames)):0)
  const over=m=>secondsFor(m,seconds(payload(m)))>maxCarrierGroups()
  function dimensions(width,height){
    const short=Math.min(width,height)
    const even=x=>Math.max(2,Math.round(x/2)*2)
    const sizes=new Set([4320,3240,2880,2160,1440,1080,900,720,540,480,360,240,144])
    // Also cover unusual sizes, portrait clips and sources larger than 8K.
    for(const r of [.75,.5,.25])sizes.add(even(short*r))
    return [...sizes].filter(h=>h<short&&h>=2).sort((a,b)=>b-a)
      .map(h=>[even(width*h/short),even(height*h/short)])
      .filter(([w,h])=>w<=width&&h<=height)
  }
  function reset(){
    prepared=null;subtitle=null;revision=0
    el('resolution').replaceChildren(new Option('Original','original'))
    el('audioPolicy').value='encrypt';el('subPolicy').value='encrypt'
    el('sidecar').value=''
    choose('resolution')
  }
  function populate(){
    const [w,h]=picture(left)
    const options=dimensions(w,h).map(([x,y])=>new Option(x+' × '+y,x+'x'+y))
    el('resolution').replaceChildren(new Option('Original · '+w+' × '+h,'original'),...options)
    el('resolution').value='original'
  }
  function render(next){
    const use=!compact
    for(const name of ['full','compact','resolution','target','all']){
      const button=el(name+'Mode')
      button.disabled=busy||!ready
      button.setAttribute('aria-pressed',String(name==='full'?use:name===method()))
    }
    for(const name of ['audioPolicy','subPolicy']){
      const group=el(name)
      for(const button of group.querySelectorAll('button')){
        button.disabled=busy||!ready||!local()
        button.setAttribute('aria-pressed',String(button.dataset.value===(group.value||'encrypt')))
      }
    }
    el('mediaOptions').hidden=!use
    for(const item of ['resolution','addText','sidecar','attached'])
      el(item).disabled=busy||!ready||!local()
    el('addText').disabled||=el('subPolicy').value==='remove'
    el('addText').textContent=subtitle?'Replace':'+ SRT / VTT'
    el('attached').hidden=!subtitle
    el('attached').textContent=subtitle?'×  '+subtitle.name:''
    el('attached').title=subtitle?'Remove '+subtitle.name:''
    el('addText').title=subtitle?.name||'Attach a subtitle file'
    el('clearNotice').hidden=!use||el('audioPolicy').value!=='clear'
    el('exportLocal').hidden=!use
    el('exportLocal').textContent=Vault.key?'Encrypt to file':'Set up movie key'
    el('exportLocal').disabled=busy||!ready||!!Vault.key&&(pendingPlan()||!payload(next)||!paired)
    el('exportLocal').title=!Vault.key?'Create or unlock a saved movie key':next!==mode?'Preview this selection first':'Encrypt locally without a Stream carrier'
  }
  async function request(source,params,extra=null){
    if(!local())throw Error('Open the desktop app on this computer to edit tracks or resolution.')
    const body=extra?new Blob([source,extra]):source
    const r=await fetch('/api/media',{method:'POST',headers:{'Content-Type':'application/octet-stream',
      'X-ODRM':api.config.csrf,'X-Media':JSON.stringify({...params,size:source.size})},body,cache:'no-store'})
    if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'The local editor could not read this file.')
    if(params.action==='playback')return r.json()
    const blob=await r.blob()
    return {blob,bytes:Number(r.headers.get('X-Movie-Bytes')),audio:Number(r.headers.get('X-Audio-Tracks')),
      subs:Number(r.headers.get('X-Subtitle-Tracks')),tracks:Number(r.headers.get('X-Tracks'))}
  }
  async function join(movie,clear){
    if(!clear)return movie
    const {blob}=await request(movie,{action:'join'},clear)
    return blob.slice(0,blob.size,'video/mp4')
  }
  async function plan(m,file){
    if(current(m))return
    if(exact(m)){prepared={id:m,blob:file,preview:file};return}
    const [,choice,audio,subs]=m.split('/')
    const dims=choice==='original'?null:choice.split('x').map(Number)
    const format=subtitle?.name.toLowerCase().endsWith('.srt')?'srt':'webvtt'
    const r=await request(file,{action:'edit',audio,subs,dims,format},subtitle)
    if(!(r.bytes>0&&r.bytes<=r.blob.size))throw Error('Incomplete local edit.')
    const blob=r.blob.slice(0,r.bytes,'video/mp4')
    const clear=r.bytes<r.blob.size?r.blob.slice(r.bytes,r.blob.size,'audio/mp4'):null
    if(clear&&audio!=='clear')throw Error('Unexpected separate audio.')
    prepared={id:m,blob,clear,preview:await join(blob,clear),audio:r.audio,subs:r.subs}
  }
  // A compatibility copy is only a display resource. Never replace the File
  // used by the planner, the encryption worker, the size estimate or export.
  const displays=new Map()
  // AVFoundation reads time-addressed HLS from loopback. FFmpeg's private
  // reader asks for slices of this File. A range is at most 1 MiB and no
  // absolute filename, arbitrary URL or other File is accepted from the server.
  async function watch(file){
    const headers={'X-ODRM':api.config.csrf}
    const send=async(url,h={},body=null)=>{
      const r=await fetch(url,{method:'POST',headers:{...headers,...h},body,cache:'no-store'})
      if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'Local playback interrupted.')
      return r.json()
    }
    const {id}=await send('/api/watch',{'X-Size':String(file.size)})
    if(!/^[a-f0-9]{48}$/.test(id))throw Error('Invalid local session.')
    const record={file,id,url:'/api/watch/'+id+'/',watch:true,closed:false}
    const serve=async()=>{
      let h={},body=null
      while(!record.closed){
        const part=await send(record.url+'range',h,body)
        if(part.closed||record.closed)return
        h={};body=null
        if(!part.name)continue
        const {start,end}=part
        if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<0||end>file.size||
            end<=start||end-start>1048576||!/^[0-9a-f]{20}$/.test(part.name))throw Error('Invalid local range.')
        h={'X-Request':part.name}
        body=file.slice(start,end)
      }
    }
    serve().catch(()=>{if(!record.closed)notify('Playback interrupted. Reopen the file to resume.',null,true)})
    try{return Object.assign(record,await send(record.url+'inspect'))}
    catch(err){record.closed=true;send(record.url+'close').catch(()=>{});throw err}
  }
  function canWatch(video,file){
    return local()&&file.size>128*1024*1024&&video.canPlayType('application/vnd.apple.mpegurl')
  }
  async function watchCues(video,state,active,index){
    let last=-1
    const update=async()=>{
      const i=Math.floor(video.currentTime/6)
      if(i===last)return
      last=i
      const times=[i-1,i,i+1].filter(n=>n>=0&&n*6<active.duration)
      // Leave browser connections available for the file-range relay.
      // Both players can ask for the same section at once.
      const text=[]
      for(const n of times){
        const part=n+'-'+index+'.vtt'
        const cache=active.cueCache??=new Map()
        if(!cache.has(part)){
          const pending=fetch(active.url+part).then(async r=>{
            if(!r.ok)throw Error('Unable to load captions.')
            return (await r.text()).replace(/\r\n?/g,'\n').split(/\n[ \t]*\n+/)
              .map(cue=>cue.trim()).filter(cue=>cue.includes(' --> '))
          })
          cache.set(part,pending)
          if(cache.size>12)cache.delete(cache.keys().next().value)
        }
        try{text.push(await cache.get(part))}
        catch(e){cache.delete(part);throw e}
        if(last!==i||captions.get(video)!==state||state.refresh!==refresh)return
      }
      if(last!==i||captions.get(video)!==state||state.refresh!==refresh)return
      // Adjacent seeks can return the same cue. The server preserves absolute
      // movie timestamps, so one copy covers a cue across any segment boundary.
      const cues=[...new Set(text.flat().filter(Boolean))]
      const blob=new Blob(['WEBVTT\n\n',cues.join('\n\n'),'\n\n'],{type:'text/vtt'})
      state.url=replaceURL(state.url,blob)
      state.track.src=state.url
      state.track.track.mode='showing'
    }
    const refresh=()=>update().catch(()=>{last=-1})
    state.refresh=refresh
    video.addEventListener('timeupdate',refresh)
    await update()
  }
  function endCues(video,state){
    if(state?.refresh)video.removeEventListener('timeupdate',state.refresh)
    if(state)state.refresh=null
  }
  function release(video){
    const record=displays.get(video)
    displays.delete(video)
    if(!record||[...displays.values()].includes(record))return
    record.closed=true
    fetch(record.url+'close',{method:'POST',keepalive:true,
      headers:{'X-ODRM':api.config.csrf}}).catch(()=>{})
  }
  window.addEventListener('pagehide',event=>{if(!event.persisted)for(const v of displays.keys())release(v)})
  function picture(video){
    const x=displays.get(video)
    return [x?.width||video.videoWidth,x?.height||video.videoHeight]
  }
  function note(video){
    const info=displays.get(video)
    if(!info)return ''
    if(info.watch)return ' · '+video.videoHeight+'p local preview'
    return info.copied?' · MP4 playback copy, video unchanged':' · '+video.videoHeight+'p playback copy'
  }
  async function load(video,file,old=null){
    release(video)
    const shared=[...displays.values()].find(x=>x.file===file)
    const preferLocal=local()&&(/\.(mkv|avi|wmv|asf|mts|m2ts|ts|flv|mxf|mpg|mpeg)$/i.test(file.name||'')||
      /matroska|msvideo|ms-wmv/i.test(file.type))
    const direct=replaceURL(old,!shared&&!preferLocal?file:null)
    if(direct){
      try{
        await loadVideo(video,direct)
        if(video.videoWidth&&Number.isFinite(video.duration)&&video.duration>0)return direct
      }catch{}
      URL.revokeObjectURL(direct)
    }
    if(!local())throw Error('This format needs local playback conversion. Open the desktop app on this computer.')
    const mkv=canWatch(video,file)&&new DataView(await file.slice(0,4).arrayBuffer()).getUint32(0)===0x1a45dfa3
    if(shared?.watch||mkv){
      if(video!==el('savedPlayback'))notify('Opening the MKV locally in sections…')
      const record=shared||await watch(file)
      displays.set(video,record)
      try{
        await loadVideo(video,record.url+'play.m3u8')
        if(video!==el('savedPlayback'))notify('')
        return null
      }catch(e){
        release(video)
        throw Error('The local MKV preview could not start. '+e.message)
      }
    }
    for(const force of [false,true]){
      let record=!force&&shared
      if(!record){
        const msg=force?'Preparing H.264 playback on this computer…':'Preparing a compatible playback copy on this computer…'
        if(video===el('savedPlayback'))el('keyStatus').textContent=msg
        else notify(msg)
        const info=await request(file,{action:'playback',force})
        if(!/^[a-f0-9]{48}$/.test(info.id))throw Error('Restart the local app to enable playback conversion.')
        record={...info,file,url:'/api/playback/'+info.id+'/'}
      }
      displays.set(video,record)
      try{
        await loadVideo(video,record.url+'play.mp4')
        if(!video.videoWidth||!Number.isFinite(video.duration))throw Error()
        if(video!==el('savedPlayback'))notify('')
        return null
      }catch{
        release(video)
        if(force||!record.copied)break
      }
    }
    throw Error('This browser could not decode the local MP4 playback copy. Try a different browser or verify the source.')
  }
  const captions=new WeakMap()
  function detach(video,button){
    const state=captions.get(video)
    endCues(video,state)
    if(state?.url)URL.revokeObjectURL(state.url)
    video.querySelectorAll('track[data-odrm]').forEach(t=>t.remove())
    for(const track of video.textTracks)track.mode='disabled'
    captions.delete(video)
    button.hidden=true;button.textContent='CC';button.onclick=null
  }
  function attach(video,button,movie){
    detach(video,button)
    if(!movie||!local())return
    let index=0
    const state={movie};captions.set(video,state)
    button.hidden=false;button.disabled=false
    button.title='Cycle embedded text subtitles'
    button.onclick=async(event)=>{
      if(button.disabled)return
      // The two panes share a track choice for an unchanged preview.
      // Edited outputs can have a different set of subtitles.
      const peer=video===left?right:video===right?left:null
      if(event&&peer&&captions.get(peer)?.movie===movie){
        const other=peer===left?el('sourceCC'):el('cc')
        if(other.textContent===button.textContent)other.onclick?.()
      }
      button.disabled=true
      try{
        if(state.track){
          endCues(video,state);state.track.track.mode='disabled';state.track.remove();state.track=null;URL.revokeObjectURL(state.url);state.url=null
          if(index>=state.count){index=0;button.textContent='CC';return}
        }
        button.textContent='CC…'
        const active=displays.get(video)
        let blob,tracks
        if(active&&!active.tracks)throw Error('No supported subtitle tracks.')
        if(active?.watch){
          const track=document.createElement('track')
          track.dataset.odrm='1';track.kind='subtitles';track.label='Subtitle '+(index+1)
          state.track=track;state.count=active.tracks
          video.appendChild(track)
          await watchCues(video,state,active,index)
          index++
          button.textContent='CC '+index+'/'+active.tracks
          return
        }else if(active?.tracks){
          tracks=active.tracks
          const r=await fetch(active.url+index+'.vtt',{cache:'no-store'})
          if(!r.ok)throw Error('This subtitle track is unavailable.')
          blob=await r.blob()
        }else ({blob,tracks}=await request(movie,{action:'cc',index}))
        if(captions.get(video)!==state)return
        const track=document.createElement('track')
        track.dataset.odrm='1';track.kind='subtitles';track.label='Subtitle '+(index+1)
        state.url=URL.createObjectURL(blob.slice(0,blob.size,'text/vtt'))
        state.track=track;state.count=tracks;track.src=state.url
        video.appendChild(track);track.track.mode='showing';index++
        button.textContent='CC '+index+'/'+tracks
        button.title='Next subtitle track or off'
      }catch(e){
        if(captions.get(video)===state){button.textContent='No CC';button.title=e.message;index=0}
      }finally{if(captions.get(video)===state)button.disabled=false}
    }
    if(video===right&&captions.get(left)?.movie===movie&&el('sourceCC').textContent.startsWith('CC 1/'))button.onclick()
  }
  function change(){pause();notify('');updateButtons()}
  for(const name of ['audioPolicy','subPolicy']){
    const group=el(name)
    for(const button of group.querySelectorAll('button'))button.onclick=()=>{
      group.value=button.dataset.value
      group.onchange()
    }
  }
  for(const item of ['resolution','audioPolicy','subPolicy'])el(item).onchange=()=>{
    if(el('subPolicy').value==='remove'){subtitle=null;revision=0}
    change()
  }
  el('addText').onclick=()=>el('sidecar').click()
  el('attached').onclick=()=>{subtitle=null;revision=0;change()}
  let counter=0
  el('sidecar').onchange=e=>{
    const f=e.target.files[0];e.target.value=''
    if(!f)return
    if(!/\.(srt|vtt)$/i.test(f.name)||!f.size){
      notify('Choose a nonempty SRT or VTT file.',null,true);return
    }
    subtitle=f;revision=++counter;change()
  }
  el('exportLocal').onclick=async()=>{
    if(!Vault.key){el('keyButton').click();return}
    if(busy||pendingPlan()||!paired||!payload())return
    const blob=await plannedFile(),clear=split(mode)
    if(clear&&!confirm('Anyone with this file can extract the unencrypted audio. Save it with clear audio?'))return
    hold(true)
    try{
      await Vault.exportLocal(blob,clear,p=>notify('Encrypting on this device',p))
      notify('Encrypted file created. Back up your movie key separately.'+(clear?' The audio remains readable without a key.':''))
    }catch(e){notify(e.message,null,true)}
    finally{hold(false)}
  }
  return {load,release,picture,note,id,exact,reset,populate,method,choose,combined,native,render,plan,current,split,secondsFor,over,join,attach,detach,local,dimensions}
})()
