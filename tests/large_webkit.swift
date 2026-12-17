// swiftc tests/large_webkit.swift -o build/check-large && build/check-large PORT [--grid]
// Isolated macOS WebKit. Uses the bundled sample plus padding. No Stream connection.
import AppKit
import WebKit
let port = Int(CommandLine.arguments[1])!
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let config = WKWebViewConfiguration()
config.websiteDataStore = .nonPersistent()
config.mediaTypesRequiringUserActionForPlayback = []
// A hidden test window still needs WebKit's media and worker timers.
if #available(macOS 14.0, *) {config.preferences.inactiveSchedulingPolicy = .none}
let browser = WKWebView(frame: NSRect(x:0,y:0,width:1300,height:900),configuration:config)
final class Test: NSObject, WKNavigationDelegate {
    func webView(_ view: WKWebView, didFinish navigation: WKNavigation!) {
        guard view.url?.host=="127.0.0.1", view.url?.port==port else {exit(1)}
        print("Testing generated video on WebKit");fflush(stdout)
        let script = """
          for(let i=0;(typeof ready==='undefined'||!ready||busy)&&i<300;i++)
            await new Promise(r=>setTimeout(r,100))
          if(!ready||busy||api.config.enabled)throw Error('Use an isolated unconfigured local service.')
          if(testGrid){
            if(!api.config.gridAvailable||carrier!=='grid')throw Error('Missing Grid in package')
            const clip=await (await fetch('/restored.mp4')).blob()
            const input=new File([clip],'grid-test.mp4',{type:'video/mp4'})
            await source(input)
            await selectMode(requestMode())
            if(!previewing||!LocalMedia.exact(mode))throw Error('Original preview unavailable')
            $('audio').value='none';audio()
            const sizes=[]
            for(const kind of ['grid','classic']){
              document.title='Local '+kind+' round trip'
              $(kind+'Mode').click()
              const statusTimer=setInterval(()=>{document.title=kind+' '+$('status').textContent.slice(0,100)},1000)
              await prepare(false)
              clearInterval(statusTimer)
              document.title='Reading '+kind+' movie'
              if(busy||!paired||previewing||api.state?.encoder!==kind||api.state.mode!=='local'||api.state.attempted)
                throw Error('Local '+kind+' failed. '+$('status').textContent)
              const movie=await recoverMovie(await api.call('data'),enc.main,enc.n)
              const bytes=new Uint8Array(await movie.arrayBuffer()),ref=new Uint8Array(await input.arrayBuffer())
              if(bytes.length!==ref.length||bytes.some((v,i)=>v!==ref[i]))throw Error('Movie bytes changed')
              sizes.push(api.state.bytes)
              if(kind==='grid'){
                if(Math.abs(forecast(input.size)-sizes[0])>sizes[0]*.03)throw Error('Grid forecast mismatch')
                document.title='Checking encrypted playback'
                await showFilm()
                if(!filmShown||cipher.videoWidth!==1920||!cipher.muted)throw Error('Encrypted playback failed')
                pause();hideFilm()
              }
            }
            if(sizes[0]>=sizes[1])throw Error('Expected a smaller Grid upload')
            // Mock the signing endpoint and clipboard, never a user account or pasteboard.
            document.title='Checking encrypted-only sharing'
            const fetchLocal=window.fetch, copies=[]
            const signed='https://customer-test.cloudflarestream.com/fake.viewer.signature'
            const hls=signed+'/manifest/video.m3u8', player=signed+'/iframe'
            let requests=0
            window.fetch=async(path,options)=>{
              requests++
              if(path!=='/api/share'||options.method!=='POST'||options.headers['X-Confirm']!=='share-stream')
                throw Error('Unexpected request')
              return new Response(JSON.stringify({url:hls,expires:Math.floor(Date.now()/1000)+3600}))
            }
            Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async v=>copies.push(v)}})
            enc.temporary=null
            api.state.mode='stream'
            Share.refresh()
            if($('shareStream').hidden)throw Error('Share action unavailable')
            $('shareStream').click();$('encryptedMode').click()
            if(requests||!$('viewerPassFields').hidden)throw Error('Unexpected key or signing request')
            $('issueLink').click()
            for(let i=0;i<100&&$('issueLink').disabled;i++)await new Promise(r=>setTimeout(r,50))
            if(requests!==1||$('issuedLink').value!==player||$('issuedHls').value!==hls||
               $('shareOutput').hidden||!$('shareExpiry').textContent.startsWith('Expires '))
              throw Error('Expected a signed player link and an HLS link without keys')
            $('copyLink').click();$('hlsOutput').open=true;$('copyHls').click()
            if(copies.length!==2||copies[0]!==player||copies[1]!==hls)throw Error('Incorrect copy action')
            const closed=new Promise(resolve=>$('shareCard').addEventListener('close',resolve,{once:true}))
            $('shareCard').close();await closed
            if($('issuedLink').value||$('issuedHls').value)throw Error('Private links remained after close')
            window.fetch=fetchLocal
            delete navigator.clipboard
            api.state.mode='local'
            await clearJob()
            return 'WebKit verified both carriers, encrypted playback and mock signed sharing. Input '+input.size+', Grid '+sizes[0]+', Classic '+sizes[1]
          }
          const sample=await getOriginal()
          const file=new File([sample,new Uint8Array(104390000-sample.size)],'synthetic.mp4',{type:'video/mp4'})
          await source(file)
          if(!ready||$('upload').disabled||$('uploadLabel').textContent!=='Connect Stream')throw Error('Connection action unavailable')
          api.config.enabled=true;updateButtons()
          if($('upload').disabled||!LocalMedia.exact(requestMode())||seconds(payload(requestMode()))!==1078)
            throw Error('Original upload unavailable')
          api.config.enabled=false;updateButtons()
          document.title='Encrypting test file'
          const largeMovie=await encodeFile({file,single:true,master:await MovieCrypto.temporary()})
          document.title='Authenticating test file'
          const blob=await recoverMovie(largeMovie.packet.slice(10),largeMovie.main,largeMovie.n)
          const digest=async f=>Viewer.hex(new Uint8Array(await crypto.subtle.digest('SHA-256',await f.arrayBuffer())))
          if(blob.size!==file.size||await digest(blob)!==await digest(file))throw Error('Recovery mismatch')
          return 'WebKit Original, connection, upload button, AES-GCM, SHA-256 passed. Bytes '+file.size+', blocks '+largeMovie.n
        """
        view.callAsyncJavaScript(script,arguments:["testGrid":CommandLine.arguments.contains("--grid")],in:nil,in:.page) { result in
            switch result {
            case .success(let value):print(value);exit(0)
            case .failure(let error):
                print((error as NSError).userInfo["WKJavaScriptExceptionMessage"] ?? error.localizedDescription)
                exit(1)
            }
        }
    }
}
let window = NSWindow(contentRect:NSRect(x:-3000,y:-3000,width:1300,height:900),styleMask:.borderless,backing:.buffered,defer:false)
window.contentView = browser
window.alphaValue = 0.01
window.orderBack(nil)
let test = Test()
browser.navigationDelegate = test
browser.load(URLRequest(url:URL(string:"http://127.0.0.1:\(port)/")!))
Timer.scheduledTimer(withTimeInterval:10,repeats:true) { _ in print(browser.title ?? "Opening");fflush(stdout) }
Timer.scheduledTimer(withTimeInterval:240,repeats:false) { _ in print("WebKit timed out");exit(1) }
app.run()
