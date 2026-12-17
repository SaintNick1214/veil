// Exercise the installed macOS WebKit with an isolated cookie and storage container.
// Usage: swiftc tests/playback_webkit.swift -o ... && ... PORT FILE [baseline]
import Foundation
import AppKit
import WebKit

let args = CommandLine.arguments
let hostPort = Int(args[1])!
let clip = URL(fileURLWithPath: args[2])
let baseline = args.count > 3 && args[3] == "baseline"

final class Browser: NSObject, WKUIDelegate, WKNavigationDelegate {
    var stage = 0
    var lastLog = -5
    var waiting = false
    var started = Date()
    var prompted = false
    let view: WKWebView
    override init() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.mediaTypesRequiringUserActionForPlayback = []
        view = WKWebView(frame: NSRect(x: 0, y: 0, width: 1340, height: 900), configuration: config)
        super.init()
        view.uiDelegate = self
        view.navigationDelegate = self
    }
    func webView(_ v: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        guard !prompted, frame.isMainFrame, frame.securityOrigin.host == "127.0.0.1",
              frame.securityOrigin.port == hostPort, stage == 1 else {completionHandler(nil);return}
        prompted = true
        completionHandler([clip])
    }
    func start() {
        let url = URL(string:"http://127.0.0.1:\(hostPort)/")!
        view.load(URLRequest(url:url))
        Timer.scheduledTimer(withTimeInterval:0.35,repeats:true) { [weak self] _ in self?.tick() }
    }
    func tick() {
        let elapsed = Int(Date().timeIntervalSince(started))
        if elapsed > 400 || (stage == 1 && !prompted && elapsed > 12) {
            print("Timeout at stage", stage, "file chooser", prompted); exit(1)
        }
        if waiting {return}
        if elapsed-lastLog>=5 {
            lastLog=elapsed
            view.evaluateJavaScript("JSON.stringify([document.readyState,typeof ready,typeof busy,document.querySelector('#status')?.textContent,document.querySelector('#left')?.readyState,typeof left==='undefined'?null:[playing,left.currentTime,right.currentTime,left.paused,right.paused,left.seeking,right.seeking,left.ended,document.visibilityState,left.error?.code,right.error?.code,left.buffered.length?left.buffered.end(left.buffered.length-1):0,right.readyState,$('cc').textContent,$('sourceCC').textContent,[left,right].map(v=>Array.from(v.textTracks,t=>[t.mode,t.cues?.length,t.activeCues?.length]))]])"){[self] v,e in print("stage",stage,v ?? e?.localizedDescription ?? "-");fflush(stdout)}
        }
        if elapsed>18 && stage==0 {exit(1)}
        let checks = [
          "typeof ready!=='undefined'&&ready&&!busy&&example",
          "!!selected&&!busy",
          "!!selected&&!busy",
          "paired&&!busy",
          "!left.seeking&&!right.seeking&&Math.abs(left.currentTime-duration*0.65)<0.4&&Math.abs(right.currentTime-left.currentTime)<0.4",
          "[left,right].every(v=>Array.from(v.textTracks).some(t=>t.mode==='showing'&&t.cues?.length>0))||$('cc').textContent==='No CC'",
          "left.currentTime>duration*.65+Math.min(12,duration*.15) && Math.abs(left.currentTime-right.currentTime)<.35",
          "!left.seeking&&!right.seeking&&Math.abs(left.currentTime-duration*.97)<.45&&Math.abs(right.currentTime-left.currentTime)<.45",
          "left.currentTime>duration*.97+Math.min(1,duration*.01)&&Math.abs(left.currentTime-right.currentTime)<.35",
          "true"
        ]
        waiting = true
        view.evaluateJavaScript(checks[stage]) { [self] result, error in
            if error != nil || (result as? Bool) != true { waiting = false;return }
            stage += 1
            let steps = [
                "$('file').click();'file requested'",
                "JSON.stringify({ready,sourceBytes:selected.size,width:left.videoWidth,height:left.videoHeight,seconds:left.duration,info:$('fileinfo').textContent,error:$('status').textContent})",
                "if(!ready)throw Error('Source failed');$('previewPlan').click();'preview requested'",
                "if(payload()!==selected.size||!LocalMedia.exact(mode))throw Error('Unexpected payload');seek(duration*.65);'payload matches original size, seeking to 65%'",
                "$('cc').click();'seek aligned, requesting CC'",
                "if($('cc').textContent==='No CC')throw Error('Missing captions');(()=>{const lines=v=>Array.from(v.textTracks).filter(t=>t.mode==='showing').flatMap(t=>Array.from(t.cues||[],c=>[c.startTime,c.endTime,c.text].join('|'))); const a=lines(left),b=lines(right); if(!a.length||new Set(a).size!==a.length||JSON.stringify(a)!==JSON.stringify(b))throw Error('Mismatched or repeated captions');return a.length})();$('toggle').click();'matching unique subtitle cues loaded in both players'",
                "pause();seek(duration*.97);'synchronized playback passed, seeking to 97%'",
                "$('toggle').click();'seek near end passed'",
                "pause();LocalMedia.release(left);LocalMedia.release(right);'near-end playback passed'",
                "'finished'"
            ]
            view.evaluateJavaScript(steps[stage-1]) { [self] value, err in
                if let e = err {
                    print("Stage failed",stage,e.localizedDescription)
                    exit(1)
                }
                print(elapsed,"s",value ?? "-");fflush(stdout)
                if stage==2 && baseline {exit(0)}
                if stage==steps.count {exit(0)}
                waiting = false
            }
        }
    }
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let test = Browser()
let win = NSWindow(contentRect:NSRect(x:-3000,y:-3000,width:1340,height:900),styleMask:.borderless,backing:.buffered,defer:false)
win.contentView = test.view
win.alphaValue=0.01
win.orderBack(nil)
test.start()
app.run()
