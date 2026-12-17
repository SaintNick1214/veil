"""Run the real browser and local transcode path to prepare the built-in example."""
import os,json,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
directory=Path(__file__).resolve().parent.parent/'static'
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,executable_path=shutil.which('chromium'))
    page=browser.new_page()
    page.on('console',lambda m:print(m.type,m.text[:120],flush=True) if m.type!='debug' else None)
    page.on('pageerror',lambda e:print('Browser issue',e.name,flush=True))
    page.goto('http://127.0.0.1:'+os.getenv('PORT','3000')+'/')
    # A separate harness prevents any production upload.
    result=page.evaluate("""async ()=>{
      const api=new Service();await api.init();
      if(api.config.enabled)throw Error('Use a server without a Cloudflare binding for sample production.');
      const file=await(await fetch('/orbit.mp4')).blob();
      let prev='';
      const enc=await encodeFile({file,start:0,duration:8,resolution:360},(s,k)=>{if(s!=prev){console.log(s);prev=s}});
      console.log('Prepared encrypted packet',enc.packet.length);
      const state=await api.run('prepare',enc.packet,{},r=>{if(prev!==r.stage){console.log(r.stage);prev=r.stage}});
      const bytes=await api.call('data'),layer=state.report.layers.main;
      const blob=await recoverMovie(bytes.subarray(0,layer.length),enc.main,enc.n);
      const image=await api.call('photo');
      const film=await api.call('film');
      if(film.size!==state.received)throw Error('Wrong rendition size');
      const str=b=>new Promise(r=>{const rd=new FileReader();rd.onload=()=>r(rd.result.split(',')[1]);rd.readAsDataURL(b)});
      bytes[0]^=1;
      let rejected=false;
      try{await recoverMovie(bytes.subarray(0,layer.length),enc.main,enc.n)}catch{rejected=true}
      if(!rejected)throw Error('Tamper accepted');
      await api.call('forget');
      return {video:await str(blob),image:await str(image),film:await str(film),facts:{height:state.height,bytes:state.bytes,received:state.received,report:state.report,main:enc.main.length,base:enc.base.length,n:enc.n,source:file.size}};
    }""")
    import base64
    (directory/'example-carrier.mp4').write_bytes(base64.b64decode(result['film']))
    (directory/'restored.mp4').write_bytes(base64.b64decode(result['video']))
    (directory/'example.png').write_bytes(base64.b64decode(result['image']))
    (directory/'example.json').write_text(json.dumps(result['facts'],indent=2)+'\n')
    print(result['facts'])
    browser.close()
