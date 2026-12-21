"""Optional public UI readiness checks only. No media, account, IDs, or uploads."""
import argparse
import http.server
from pathlib import Path
import tempfile
import time

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from browsers import browser
from smoke import running

# Use the documented public API only. Leave videoId unset. No page or
# extension secrets exist in this fresh profile or on the blank test host.
EMBED = b"""<!doctype html><meta charset="utf-8"><title>Empty player test</title>
<div id="player"></div><output id="result">pending</output>
<script>
function onYouTubeIframeAPIReady(){
 document.querySelector('#result').textContent='api';
 window.player=new YT.Player('player',{width:640,height:360,
   playerVars:{origin:location.origin,autoplay:0},
   events:{
     onReady:()=>document.querySelector('#result').textContent='ready',
     onError:e=>document.querySelector('#result').textContent='error '+e.data
   }
 });
}
</script><script src="https://www.youtube.com/iframe_api"></script>"""


class Wrapper(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(EMBED)))
        self.end_headers()
        self.wfile.write(EMBED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packages", required=True, type=Path)
    parser.add_argument("--chromium", type=Path)
    parser.add_argument("--firefox", type=Path)
    args = parser.parse_args()
    with running(http.server.ThreadingHTTPServer(("127.0.0.1",0), Wrapper)) as site:
        for name, binary in [('chrome',args.chromium),('firefox',args.firefox)]:
            if not binary:
                continue
            with tempfile.TemporaryDirectory(prefix='veil-blank-') as temp:
                with browser(name,binary.resolve(),args.packages.resolve(),Path(temp)) as (d,_):
                    # Dedicated tab, no privileged UI driver, no signed-in account.
                    time.sleep(1)
                    d.switch_to.new_window('tab')
                    try:
                        d.get('https://app.plex.tv/desktop/')
                        WebDriverWait(d,60).until(lambda _: any(el.is_displayed() for el in d.find_elements(
                            By.XPATH, "//*[normalize-space(.)='Sign In' or normalize-space(.)='Sign in']")))
                        print(name,'Plex Web displayed Sign In. No session or test library.',flush=True)
                    except Exception as exc:
                        print(name,'Plex sign-in boundary unverified:',type(exc).__name__,flush=True)
                    try:
                        d.get(site + '/')
                        result = d.find_element(By.ID,'result')
                        WebDriverWait(d,18).until(lambda _: result.text not in ('api','pending'))
                        print(name,'YouTube empty IFrame API:',result.text,'No video requested.',flush=True)
                    except Exception as exc:
                        print(name,'YouTube empty IFrame readiness unverified:',type(exc).__name__,flush=True)


if __name__ == '__main__':
    main()
