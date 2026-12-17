'use strict';
const Vault=(()=>{
  let active=null,record=null,db=null,pending=null,recovered=null,playingURL=null,working=false
  const show=(msg,bad=false)=>{
    $('keyStatus').textContent=msg;$('keyStatus').classList.toggle('warn',bad)
  }
  const short=id=>id.slice(0,6)+'…'+id.slice(-4)
  function clear(){ $('keyPass').value='';$('keyAgain').value='' }
  function refresh(){
    $('keyLabel').textContent=active?.key?'Key '+short(active.id):'Temporary key'
    $('keyButton').disabled=busy
    if(api.config)LocalMedia.render(requestMode())
    Share.refresh()
    $('saveMovie').hidden=busy||!active?.key||recovered?.id!==active.id||!paired||previewing
  }
  function draw(){
    const isNew=!record&&!pending, locked=!!record&&active?.id!==record.id
    $('keyInfo').textContent=active?.viewer?'Viewing key '+short(active.id)+' unlocked. New encodes use a temporary key.':active?'New tests use key '+short(active.id)+'.':'New tests use temporary keys. Unlock or generate a key first to keep your movie.'
    $('passLabel').hidden=!!record&&!locked&&!pending
    $('againLabel').hidden=!isNew
    $('generateKey').hidden=!isNew
    $('unlockKey').hidden=!locked&&!pending
    $('unlockKey').textContent=pending?'Unlock & import':'Unlock key'
    $('lockKey').hidden=!active
    $('exportKey').hidden=!record||!!pending
    $('openMovie').disabled=!active?.key
    $('openByKey').hidden=!active?.viewer||$('openLink').open
    $('exportKey').textContent=record?.format===MovieCrypto.viewFormat?'Back up viewing key':'Back up key'
    $('keyHelp').textContent=isNew?'A random 256-bit key will be saved in this browser, encrypted with your passphrase. Back it up to move devices. Lost passphrases cannot be recovered.':
      pending?'Enter the passphrase for this backup to save it in this browser.':
      'Backups contain an encrypted key. Locking stops its use for new tests. Already decoded pictures and active tests remain available until replaced or closed.'
    refresh()
  }
  async function database(){
    if(db)return db
    db=await new Promise((resolve,reject)=>{
      const req=indexedDB.open('odrm-keys',1)
      req.onupgradeneeded=()=>req.result.createObjectStore('keys',{keyPath:'id'})
      req.onerror=()=>reject(req.error);req.onsuccess=()=>resolve(req.result)
    })
    return db
  }
  async function store(value=null){
    const d=await database()
    return new Promise((resolve,reject)=>{
      const tx=d.transaction('keys',value?'readwrite':'readonly'),s=tx.objectStore('keys')
      const req=value?s.put(value):s.getAll()
      tx.oncomplete=()=>resolve(req.result);tx.onabort=()=>reject(tx.error)
    })
  }
  async function list(id){
    const items=await store()
    const select=$('savedKey')
    select.replaceChildren(new Option('Generate a new key',''),...items.map(r=>new Option((r.format===MovieCrypto.viewFormat?'Viewing key ':'Key ')+short(r.id),r.id)))
    select.value=id??active?.id??items[0]?.id??''
    record=items.find(r=>r.id===select.value)||null
    pending=null;clear();draw()
  }
  async function run(action){
    if(working)return
    working=true
    const nodes=$('keyPanel').querySelectorAll('input,button,select')
    nodes.forEach(n=>n.disabled=true)
    try{await action()}
    catch{show('Could not complete this step. Check the file and passphrase, and allow local browser storage.',true)}
    finally{working=false;nodes.forEach(n=>n.disabled=false);clear();draw()}
  }
  function save(blob,name){
    const a=document.createElement('a')
    a.href=URL.createObjectURL(blob);a.download=name;a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  }
  async function persist(item,key){
    // Only authenticated, password-encrypted data may be written to IndexedDB.
    const {format,id,salt,iv,sealed}=item
    await store({format,id,salt,iv,sealed})
    active=key;await list(id)
  }
  function switchTab(keys){
    $('connectionPanel').hidden=keys;$('keyPanel').hidden=!keys
    $('keysTab').setAttribute('aria-pressed',String(keys))
    $('streamTab').setAttribute('aria-pressed',String(!keys))
    clear();show('')
    for(const field of $('credentials').querySelectorAll('input[type=password]'))field.value=''
    if(keys)run(()=>list())
  }
  function setup(){
    $('keysTab').onclick=()=>switchTab(true)
    $('streamTab').onclick=()=>switchTab(false)
    $('keyButton').onclick=()=>{$('openSettings').click();switchTab(true)}
    $('preferences').addEventListener('close',()=>{clear();pending=null;record=null})
    $('savedKey').onchange=()=>{show('');run(()=>list($('savedKey').value))}
    $('generateKey').onclick=()=>run(async()=>{
      const pass=$('keyPass').value
      if(pass.length<12||pass.trim().length<12||pass!==$('keyAgain').value){
        show('Enter the same passphrase twice, at least 12 characters long.',true);return
      }
      const result=await MovieCrypto.generate(pass)
      await persist(result.record,result.active)
      show('Key generated and unlocked. Back it up before leaving this browser.')
    })
    $('lockKey').onclick=()=>{active=null;clear();show('Locked. New tests will use temporary keys.');draw()}
    $('unlockKey').onclick=()=>run(async()=>{
      const item=pending||record
      const key=await MovieCrypto.unlock(item,$('keyPass').value)
      if(pending)await persist(item,key)
      else active=key
      show(key.viewer?'Viewing key unlocked. Open the matching Stream link.':'Key unlocked. New tests will use this key.')
    })
    $('exportKey').onclick=()=>{
      if(!record)return
      save(new Blob([JSON.stringify(record)],{type:'application/octet-stream'}),'movie-key-'+record.id+'.odrmkey')
      show('Backup created. Keep the passphrase separately.')
    }
    $('importKey').onclick=()=>$('keyFile').click()
    $('keyFile').onchange=e=>{
      const file=e.target.files[0];e.target.value=''
      if(!file)return
      run(async()=>{
        if(file.size>4096)throw Error()
        const item=JSON.parse(await file.text())
        if(!['odrm-key-1',MovieCrypto.viewFormat].includes(item?.format)||!/^[0-9a-f]{24}$/.test(item.id))throw Error()
        pending=item;record=null;$('savedKey').value=''
        show(item.format===MovieCrypto.viewFormat?'Viewing key selected. Enter the sender’s passphrase.':'Backup selected. Enter its passphrase to import.')
      })
    }
    $('saveMovie').onclick=async()=>{
      if(!active||!recovered||recovered.id!==active.id)return
      try{
        if(recovered.clear&&!confirm('This copy includes unencrypted sound. Save it anyway?'))return
        const archive=recovered.clear?await MovieCrypto.packLocal(active,recovered.movie,recovered.clear):await MovieCrypto.pack(active,recovered)
        save(archive,'movie-'+recovered.id+'-'+Date.now()+'.odrm')
        markContext('Encrypted movie saved. Keep the key backup and passphrase to play it later.')
      }catch{notify('Unable to save the encrypted movie. Unlock its original key.',null,true)}
    }
    $('openByKey').onclick=()=>{$('preferences').close();$('openStream').click()}
    $('openMovie').onclick=()=>$('movieFile').click()
    $('movieFile').onchange=e=>{
      const file=e.target.files[0];e.target.value=''
      if(!file||!active?.key)return
      run(async()=>{
        show('Verifying encrypted movie…')
        let movie
        try{movie=await MovieCrypto.open(active,file)}
        catch{show('Authentication failed. Check the movie file and unlock the matching key.',true);return}
        try{playingURL=await LocalMedia.load($('savedPlayback'),movie,playingURL)}
        catch(e){show('Movie authenticated. '+e.message,true);return}
        LocalMedia.attach($('savedPlayback'),$('savedCC'),movie)
        $('savedDetails').textContent=dim($('savedPlayback'))+' · '+size(movie.size)+' · AES-GCM verified'+LocalMedia.note($('savedPlayback'))
        $('preferences').close();$('playSaved').showModal()
      })
    }
    $('playSaved').onclose=()=>{
      const video=$('savedPlayback')
      LocalMedia.detach(video,$('savedCC'));LocalMedia.release(video)
      video.pause();video.removeAttribute('src');video.load();playingURL=replaceURL(playingURL)
    }
    refresh()
  }
  async function exportLocal(movie,clear,progress){
    if(!active?.key)throw Error('Unlock a movie key first.')
    const archive=await MovieCrypto.packLocal(active,movie,clear,progress)
    save(archive,'movie-'+active.id+'-'+Date.now()+'.odrm')
  }
  function remember(id,detail,mime,cipher,movie,clear){
    recovered=id?{id,movie,clear,meta:detail.meta,hash:detail.hash,mime:mime||'video/mp4',cipher}:null
  }
  async function playShared(movie,view,signal){
    const video=$('savedPlayback')
    try{
      playingURL=await LocalMedia.load(video,movie,playingURL)
      if(signal.aborted){
        LocalMedia.release(video);video.removeAttribute('src');video.load();playingURL=replaceURL(playingURL);return
      }
      LocalMedia.attach(video,$('savedCC'),movie)
      $('savedDetails').textContent=dim(video)+' · '+size(movie.size)+' · Verified shared movie'+(view.clear?' · Separate clear audio omitted':'')
      $('openLink').close();$('playSaved').showModal()
      video.play().catch(()=>{})
    }catch{throw Error('The movie verified but this device could not play its format.')}
  }
  return {get key(){return active?.key||null},get id(){return active?.key?active.id:null},
    get viewer(){return active?.viewer||null},save,playShared,
    setup,switchTab,refresh,remember,exportLocal,forget:()=>{recovered=null}}
})()
