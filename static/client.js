'use strict';
function encodeFile(options,onProgress=()=>{}){
  return new Promise((resolve,reject)=>{
    const worker=new Worker('/encode.js');
    const fail=message=>{worker.terminate();reject(Error(message));};
    worker.onerror=()=>fail('Your browser stopped the encoder. Try a shorter clip in desktop Chrome.');
    worker.onmessage=({data})=>{
      if(data.error)fail(data.error);
      else if(data.done){worker.terminate();resolve(data);}
      else onProgress(data.label,data.amount);
    };
    worker.postMessage(options);
  });
}
class Service{
  async init(){
    const r=await fetch('/api/config',{cache:'no-store'});
    if(!r.ok)throw Error('Open the app directly in the owner preview.');
    this.config=await r.json();
    return this.config;
  }
  async call(action,body=null,fields={}){
    const headers={'X-ODRM':this.config.csrf,...fields};
    if(action!=='prepare')headers['X-Test']=this.id;
    if(body)headers['Content-Type']='application/octet-stream';
    const r=await fetch('/api/'+action,{method:'POST',headers,body,cache:'no-store'});
    if(!r.ok){
      const msg=await r.json().catch(()=>({}));
      throw Error(msg.error||'The app returned HTTP '+r.status+'. Check the current test before retrying.');
    }
    if(action==='data')return r.blob();
    if(action==='photo'||action==='film')return r.blob();
    const state=await r.json();
    if(state.id){this.id=state.id;this.state=state;}
    if(action==='forget'){this.id=null;this.state=null;}
    return state;
  }
  async run(action,body,fields,update=()=>{}){
    let state=await this.call(action,body,fields);
    update(state);
    while(state.phase==='working'){
      await new Promise(r=>setTimeout(r,780));
      state=await this.call('status');update(state);
    }
    if(state.error)throw Error(state.error);
    return state;
  }
}
