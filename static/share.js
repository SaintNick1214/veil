'use strict'
const Share=(()=>{
  const viewerURL='https://odrm-watch.cortexmemory-7763.chatgpt.site/#watch='
  let receiving=null,issuing=false,job=null
  const status=(id,text,bad=false)=>{
    $(id).textContent=text
    $(id).classList.toggle('warn',bad)
  }
  function refresh(){
    $('openStream').disabled=busy||!api.config
    $('shareStream').hidden=!!(busy||!paired||previewing||!enc?.verifiedLayer||
      api.state?.mode!=='stream'||api.state.phase!=='ready'||!LocalMedia.local())
    const v=Vault.viewer
    $('viewKeyInfo').textContent=v?'Viewing key '+v.link.slice(0,6)+'… unlocked':'For a separate Stream URL, import its viewing key in Settings.'
    $('manageViewer').textContent=v?'Change key':'Import key'
  }
  let shareMode='watch'
  function clearLinks(){
    $('shareOutput').hidden=true
    $('issuedLink').value=$('issuedHls').value=''
    $('shareExpiry').textContent=''
    $('hlsOutput').open=false
    $('hlsOutput').hidden=true
  }
  function format(next){
    shareMode=next
    for(const kind of ['watch','key','encrypted'])
      $(kind+'Mode').setAttribute('aria-pressed',String(kind===next))
    $('viewerPassFields').hidden=next!=='key'
    $('shareNote').textContent={
      watch:'Anyone with this link can watch for one hour. It includes a key for this movie only. The browser player needs no account or installation.',
      key:'Send the Stream URL and viewing key separately. The recipient needs VEIL and the viewing key passphrase.',
      encrypted:'Share the moving blocks in Cloudflare’s player for one hour. The link contains no decryption key. Anyone with it can view or save the encrypted video.'
    }[next]
    $('shareClear').textContent=next==='encrypted'?
      'This video includes unencrypted audio. Anyone with the link can hear it.':
      'The shared player omits the separate audio. Anyone with Stream access may still hear the clear track.'
    $('sharePass').value=$('shareAgain').value=''
    $('issueLink').textContent={watch:'Create watch link',key:'Create link & save key',encrypted:'Create signed Cloudflare URL'}[next]
    clearLinks()
    status('shareStatus','')
  }
  async function copy(id){
    const input=$(id)
    if(!input.value||!job||job.expires<=Date.now()/1000){
      clearLinks()
      status('shareStatus','This link has expired. Create a fresh link.',true)
      return
    }
    try{await navigator.clipboard.writeText(input.value);status('shareStatus','Copied to clipboard.')}
    catch{input.select();status('shareStatus','Link selected. Use Copy to put it on the clipboard.')}
  }
  function setup(){
    $('shareStream').onclick=()=>{
      pause();format('watch')
      $('shareClear').hidden=!enc.clear
      $('shareCard').showModal()
    }
    for(const kind of ['watch','key','encrypted'])$(kind+'Mode').onclick=()=>format(kind)
    $('shareCard').addEventListener('cancel',e=>{if(issuing)e.preventDefault()})
    $('shareCard').addEventListener('close',()=>{job=null;format('watch')})
    $('shareForm').onsubmit=async e=>{
      e.preventDefault()
      if(issuing||!enc?.verifiedLayer||!paired||api.state?.mode!=='stream'||api.state.phase!=='ready')return
      const separate=shareMode==='key', encrypted=shareMode==='encrypted'
      const pass=separate?$('sharePass').value:null
      if(separate&&(pass.trim().length<12||pass!==$('shareAgain').value)){
        status('shareStatus','Enter the same passphrase twice, at least 12 characters long.',true);return
      }
      // The carrier-only path never needs to access, derive or export a movie key.
      const root=encrypted?null:enc.temporary||(Vault.id===enc.keyId&&Vault.key)
      if(!encrypted&&!root){status('shareStatus','Unlock the original movie key in Settings first.',true);return}
      const controls=$('shareCard').querySelectorAll('button,input')
      issuing=true;controls.forEach(n=>n.disabled=true)
      clearLinks()
      try{
        status('shareStatus','Requesting a private, signed Stream link…')
        if(!job||job.id!==api.id||job.expires<Date.now()/1000+30){
          const response=await fetch('/api/share',{method:'POST',headers:{
            'X-ODRM':api.config.csrf,'X-Test':api.id,'X-Connection':api.config.revision,'X-Confirm':'share-stream'},cache:'no-store'})
          const data=await response.json()
          if(!response.ok){status('shareStatus',data.error||'Unable to create the link.',true);return}
          await Viewer.fingerprint(data.url) // Only the allowlisted signed HLS master form.
          if(!Number.isSafeInteger(data.expires)||data.expires<=Date.now()/1000)throw Error()
          job={id:api.id,url:data.url,expires:data.expires}
        }
        const {url,expires}=job
        if(encrypted){
          // Stream accepts the same scoped playback token in place of the video ID.
          $('issuedLink').value=url.slice(0,-'/manifest/video.m3u8'.length)+'/iframe'
          $('issuedHls').value=url
          $('hlsOutput').hidden=false
          $('copyLink').textContent='Copy Cloudflare URL'
          status('shareStatus','Encrypted video link ready. No key included.')
        }else{
          const header={expires,a:enc.main.width,b:enc.base?.width||0,height:api.state.height,
            mime:/^video\/[\w.+-]{1,60}$/.test(enc.mime)?enc.mime:'video/mp4',clear:!!enc.clear}
          const out=await MovieCrypto.issueView(root,enc[enc.verifiedLayer],header,url,pass)
          if(separate)Vault.save(new Blob([JSON.stringify(out)],{type:'application/octet-stream'}),'view-'+out.id+'.odrmkey')
          $('issuedLink').value=separate?url:viewerURL+out
          $('copyLink').textContent=separate?'Copy Stream URL':'Copy watch link'
          status('shareStatus',separate?'Viewing key ready. Send the passphrase separately.':'Watch link ready.')
        }
        $('shareOutput').hidden=false
        $('shareExpiry').textContent='Expires '+new Date(expires*1000).toLocaleString()
      }catch{status('shareStatus','Could not create a signed link. Check the Stream connection.',true)}
      finally{
        issuing=false;controls.forEach(n=>n.disabled=false)
        $('sharePass').value=$('shareAgain').value=''
      }
    }
    $('copyLink').onclick=()=>copy('issuedLink')
    $('copyHls').onclick=()=>copy('issuedHls')
    $('openStream').onclick=()=>{
      pause();refresh();status('openStatus','');$('openLink').showModal()
    }
    $('manageViewer').onclick=()=>{$('keyButton').click()}
    $('openLink').addEventListener('close',()=>{
      receiving?.abort();$('linkInput').value='';status('openStatus','')
    })
    $('receiveForm').onsubmit=async e=>{
      e.preventDefault()
      if(receiving)return
      const control=receiving=new AbortController()
      const locked=[$('readStream'),$('linkInput'),$('manageViewer')]
      locked.forEach(item=>item.disabled=true)
      const update=(label,pct)=>{if(!control.signal.aborted)status('openStatus',label+' · '+pct+'%')}
      try{
        const input=$('linkInput').value.trim(),all=input.includes('#watch=')
        const view=all?await Viewer.fromLink(input):Vault.viewer
        const movie=await Viewer.receive(view,all?view.url:input,update,control.signal)
        if(control.signal.aborted)return
        status('openStatus','Verified. Preparing playback…')
        await Vault.playShared(movie,view,control.signal)
      }catch(err){if(!control.signal.aborted)status('openStatus',err.message,true)}
      finally{receiving=null;locked.forEach(item=>item.disabled=false)}
    }
  }
  return {setup,refresh}
})()
