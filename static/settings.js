'use strict'
let approvedConnection=null
function displayConnection(){
  const cfg=api.config
  const detail=cfg.source==='session'?'Session':cfg.source==='environment'?'Environment':'No Stream connection'
  const fix=needsConnection()
  $('binding').textContent=fix?'Check Stream access':cfg.enabled?'Stream configured':'Local mode'
  $('dot').classList.toggle('on',cfg.enabled&&!fix)
  $('connectionInfo').textContent=detail+(cfg.enabled?' · Account ending in '+cfg.hint:'')
  $('resetConnection').hidden=cfg.source!=='session'
}

function setupSettings(){
  const dialog=$('preferences'),form=$('credentials')
  const storageKey='odrm-stream-connection-1'
  let saved=null,imported=null,unlock=false,working=false,done=false
  const reviewPending=()=>!!api.state?.deniedRevision&&!needsConnection()&&canReuseUpload()
  const status=(msg,error=false)=>{
    $('connectionStatus').textContent=msg
    $('connectionStatus').classList.toggle('warn',error)
  }
  // Only the encrypted record is kept locally. Never copy arbitrary extra
  // fields from an imported file into browser storage or a subsequent backup.
  function parse(raw){
    if(!raw||raw.length>4096)throw Error()
    const {format,salt,iv,sealed}=JSON.parse(raw)
    if(format!==MovieCrypto.connectionFormat||![salt,iv,sealed].every(v=>typeof v==='string')||
       !/^([a-f0-9]{2}){16}$/.test(salt)||
       !/^([a-f0-9]{2}){12}$/.test(iv)||!/^([a-f0-9]{2}){16,1536}$/.test(sealed))throw Error()
    return {format,salt,iv,sealed}
  }
  function readSaved(){
    if(!LocalMedia.local())return null
    try{return parse(localStorage.getItem(storageKey))}catch{return null}
  }
  function draw(){
    const local=LocalMedia.local(),store=local&&!unlock&&$('rememberConnection').checked
    $('saveLocally').hidden=$('connectionTools').hidden=!local
    $('manualConnection').hidden=done||unlock
    $('savedConnection').hidden=done||!unlock
    $('protectConnection').hidden=!store
    $('tokenPass').required=$('tokenAgain').required=store
    $('tokenUnlock').required=!done&&unlock
    $('accountId').required=$('streamToken').required=!done&&!unlock
    $('savedConnectionTitle').textContent=imported?'Imported Stream backup':'Saved Stream connection'
    $('switchConnection').hidden=!done&&!unlock&&!saved
    $('switchConnection').textContent=done?'Change token':unlock?'Enter another token':'Use saved token'
    $('backupConnection').hidden=$('forgetConnection').hidden=!saved||!!imported
    $('saveConnection').textContent=working?'Checking…':done?(reviewPending()?'Review upload':'Done'):
      imported?'Unlock, verify & save':unlock?'Unlock & verify':
      store?'Verify & save':'Verify & connect'
    $('connectionPrivacy').textContent=done?'All tabs on this app share the session until you disconnect or restart.':imported?
      'Verification connects this session and saves the encrypted backup in this browser.':
      unlock?'Your passphrase stays here. The app rechecks Stream access before connecting.':
      store?'The account ID and token are encrypted in this browser. Keep the passphrase separately to unlock them after restarting.':
      'This connection stays in memory on '+(local?'this computer':'the app server')+' until you disconnect or restart. All tabs share it.'
    for(const node of $('connectionPanel').querySelectorAll('input,button'))node.disabled=working
    $('keysTab').disabled=$('streamTab').disabled=working
    dialog.querySelector('.close').disabled=working
  }
  function reset(useSaved=false,item=null){
    form.reset()
    done=false
    $('connectionFile').value=''
    imported=item
    saved=readSaved()
    unlock=!!imported||!!(useSaved&&saved)
    draw()
  }
  $('openSettings').onclick=async()=>{
    if(busy||working)return
    pause();status('');displayConnection();Vault.switchTab(false)
    working=true;reset(!needsConnection());dialog.showModal()
    try{
      await api.init()
      displayConnection();updateButtons();showRetry()
      if(needsConnection())status('Verify a corrected token to continue this test.',true)
    }catch{status('Could not refresh the connection. Reopen Settings.',true)}
    finally{working=false;draw()}
  }
  dialog.addEventListener('cancel',e=>{if(working)e.preventDefault()})
  dialog.onclose=()=>{form.reset();imported=null;status('')}
  $('rememberConnection').onchange=()=>{
    $('tokenPass').value=$('tokenAgain').value=''
    draw()
  }
  $('switchConnection').onclick=()=>{reset(!done&&!unlock);status('')}
  $('backupConnection').onclick=()=>{
    if(!saved)return
    Vault.save(new Blob([JSON.stringify(saved)],{type:'application/octet-stream'}),'stream-connection.odrmstream')
    status('Encrypted backup created. Keep the passphrase separately.')
  }
  $('forgetConnection').onclick=()=>{
    if(!window.confirm('Remove the encrypted Stream token from this browser? This leaves the current connection and movie keys alone.'))return
    try{
      localStorage.removeItem(storageKey)
      reset();status('Saved token removed from this browser.')
    }catch{status('Could not remove the saved token. Check browser storage permissions.',true)}
  }
  $('importConnection').onclick=()=>$('connectionFile').click()
  $('connectionFile').onchange=async e=>{
    const file=e.target.files[0]
    e.target.value=''
    if(!file||!LocalMedia.local()||working)return
    try{
      if(file.size>4096)throw Error()
      const item=parse(await file.text())
      if(!dialog.open||working||$('connectionPanel').hidden)return
      reset(true,item);status('')
    }catch{status('Choose an encrypted .odrmstream backup.',true)}
  }
  async function save(disconnect){
    if(working)return
    const store=!disconnect&&LocalMedia.local()&&(!!imported||(!unlock&&$('rememberConnection').checked))
    if(store&&!unlock&&($('tokenPass').value.trim().length<12||$('tokenPass').value!==$('tokenAgain').value)){
      status('Enter the same passphrase twice, at least 12 characters long.',true)
      return
    }
    const prior=readSaved()
    if(store&&prior&&!window.confirm('Replace the saved Stream connection after the new one is verified?'))return
    working=true;draw()
    let candidate,record=null
    try{
      if(disconnect)candidate={reset:true}
      else if(unlock){
        status('Unlocking the saved token…')
        try{candidate=await MovieCrypto.openConnection(imported||saved,$('tokenUnlock').value)}
        catch{status('Could not unlock this token. Check the passphrase and backup.',true);return}
        if(store)record=imported
      }else{
        candidate={account:$('accountId').value.trim().toLowerCase(),token:$('streamToken').value.trim()}
        if(store){
          status('Encrypting the connection on this device…')
          try{record=await MovieCrypto.sealConnection(candidate.account,candidate.token,$('tokenPass').value)}
          catch{status('Could not encrypt the token. This connection was not saved.',true);return}
        }
      }
      status(disconnect?'Disconnecting…':'Checking Stream access with Cloudflare…')
      const r=await fetch('/api/settings',{method:'POST',cache:'no-store',body:JSON.stringify(candidate),
        headers:{'Content-Type':'application/json','X-ODRM':api.config.csrf,'X-Connection':api.config.revision}})
      const result=await r.json()
      if(!r.ok){
        status((result.error||'Review the connection details.')+' No changes were saved.',true)
        return
      }
      Object.assign(api.config,result)
      let failed=false
      if(record){
        try{
          if(JSON.stringify(readSaved())!==JSON.stringify(prior))throw Error()
          localStorage.setItem(storageKey,JSON.stringify(record))
        }catch{failed=true}
      }
      reset(!!record||unlock||disconnect)
      done=!disconnect
      displayConnection();updateButtons();showRetry()
      if(failed)status('Connected for this session. Could not save the encrypted copy. Check browser storage or changes in another tab.',true)
      else if(disconnect)status('Session token cleared.'+(saved?' The encrypted copy is still saved.':''))
      else{
        const next=reviewPending()?' Your prepared video is ready.':api.state?.deniedRevision?
          ' Close Settings and choose '+(api.state.reserved?$('checkStatus').textContent:'Retry upload')+'.':''
        status('Stream access verified.'+(record?' Encrypted copy saved.':'')+' Uploads require edit access.'+next)
      }
    }catch{status('Could not confirm the connection. Reopen Settings to check its status.',true)}
    finally{
      $('streamToken').value=$('tokenUnlock').value=$('tokenPass').value=$('tokenAgain').value=''
      working=false;draw()
    }
  }
  form.onsubmit=e=>{
    e.preventDefault()
    if(working)return
    if(!done){save(false);return}
    dialog.close()
    if(reviewPending())review()
  }
  $('resetConnection').onclick=()=>save(true)
}
