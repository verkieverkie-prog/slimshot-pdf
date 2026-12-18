"""Drive the installed action in a fresh Firefox with an ordinary local HTTP page."""
import argparse, os, subprocess, sys, json, threading, uuid, zipfile
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from firefox_smoke import session
from firefox_export_check import until

class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(b'<html><title>Local QA</title><body style="margin:0;background:rgb(37,112,175);height:400vh"><div style="position:absolute;top:140vh;background:red">Outside viewport</div></body></html>')
    def log_message(self,*args): pass

def run(package):
    uid=str(uuid.uuid4())
    with zipfile.ZipFile(package) as z: ident=json.loads(z.read('manifest.json'))['browser_specific_settings']['gecko']['id']
    with ThreadingHTTPServer(('127.0.0.1',0),Page) as server,session({'extensions.webextensions.uuids':json.dumps({ident:uid}),'layout.css.devPixelsPerPx':'1.0'}, headless=False) as (req,version):
        threading.Thread(target=server.serve_forever,daemon=True).start()
        req('POST','/moz/addon/install',{'path':str(package.resolve()),'temporary':True});req('POST','/url',{'url':f'moz-extension://{uid}/popup.html'});js=lambda s:req('POST','/execute/sync',{'script':s,'args':[]});offset=js("const r=document.querySelector('#capture').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]");req('POST','/url',{'url':f'http://127.0.0.1:{server.server_port}/fixture'});req('POST','/moz/context',{'context':'chrome'})
        widget=js("const CustomizableUI=window.CustomizableUI;const id='slimshot-pdf_verkieverkie-prog_github_io-browser-action';CustomizableUI.addWidgetToArea(id,'nav-bar');return document.getElementById(id)?.id");assert widget, 'toolbar action not found'
        def native(x,y): subprocess.run(['xdotool','mousemove',str(round(x)),str(round(y)),'click','1'],check=True)
        rect=js("const b=document.querySelector('#"+widget+" .unified-extensions-item-action-button');return [b.screenX+b.clientWidth/2,b.screenY+b.clientHeight/2]")
        subprocess.run(['xdotool','search','--onlyvisible','--class','firefox','windowfocus'],check=True);native(*rect)
        xy=until(lambda:js("const b=document.querySelector('browser.webextension-popup-browser');return b?.currentURI?.spec.endsWith('/popup.html') && b.clientHeight>150 && [b.screenX,b.screenY]"));native(xy[0]+offset[0],xy[1]+offset[1])
        req('POST','/moz/context',{'context':'content'});handles=until(lambda: req('GET','/window/handles') if len(req('GET','/window/handles'))==2 else None);req('POST','/window',{'handle':handles[-1]});until(lambda:js("return document.querySelector('#count')?.textContent==='1 / 1' && document.querySelector('#overlay').dataset.ready==='yes'"));assert js("return location.pathname==='/workspace.html' && document.querySelector('#editor').getContext('2d').getImageData(20,20,1,1).data.toString()==='37,112,175,255'")
        w,h=js("return [document.querySelector('#editor').width, document.querySelector('#editor').height]");req('POST','/window',{'handle':handles[0]});assert js('return [innerWidth,innerHeight]')==[w,h] and js('return document.body.scrollHeight')>h
        print(f'PASS Firefox {version}: toolbar capture of ordinary loopback page delivered {w} x {h} visible pixels to workspace, matching actual viewport dimensions and color; no synthetic image injection.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('zip',type=Path);pkg=p.parse_args().zip
    # Always allocate a fresh QA-only display. It exits after the final test client disconnects.
    rd,wr=os.pipe()
    subprocess.Popen(['Xvfb','-displayfd',str(wr),'-terminate','-screen','0','1280x900x24','-nolisten','tcp'],pass_fds=(wr,),stderr=subprocess.DEVNULL)
    os.close(wr)
    with os.fdopen(rd) as stream: num=stream.readline().strip()
    assert num.isdecimal();os.environ['DISPLAY']=':'+num;run(pkg)
