#!/usr/bin/env python3
"""Open the packaged extension in a fresh, headless Firefox profile on loopback."""
import argparse, contextlib, json, os, socket, subprocess, tempfile, time, uuid, zipfile
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

QA=Path(os.environ.get('SLIMSHOT_QA','/tmp/slimshot-qa'))
http=build_opener(ProxyHandler({}))
def freeport():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); return s.getsockname()[1]

@contextlib.contextmanager
def session(prefs, *, headless=True):
    port=freeport(); base=f'http://127.0.0.1:{port}'; sid=''
    def req(method,path,data=None):
        r=Request(base+path,None if data is None else json.dumps(data).encode(),{'Content-Type':'application/json'},method=method)
        try:
            with http.open(r,timeout=65) as resp: return json.load(resp)['value']
        except HTTPError as e: raise RuntimeError(e.read().decode()[:800]) from e
    with tempfile.TemporaryDirectory(prefix='slimshot-ff-') as tmp:
        with open(Path(tmp)/'driver.log','w+') as log:
            proc=subprocess.Popen([str(QA/'geckodriver'),'--allow-system-access','--host','127.0.0.1','--port',str(port),'--profile-root',tmp],stdout=log,stderr=log)
            try:
                for _ in range(100):
                    try: req('GET','/status'); break
                    except OSError: time.sleep(.05)
                prefs.update({'app.update.auto':False,'datareporting.policy.dataSubmissionEnabled':False,'toolkit.telemetry.enabled':False,'extensions.update.enabled':False,'network.captive-portal-service.enabled':False,'network.connectivity-service.enabled':False,'network.proxy.type':1,'network.proxy.http':'127.0.0.1','network.proxy.http_port':9,'network.proxy.ssl':'127.0.0.1','network.proxy.ssl_port':9,'network.proxy.no_proxies_on':'localhost,127.0.0.1','browser.shell.checkDefaultBrowser':False})
                res=req('POST','/session',{'capabilities':{'alwaysMatch':{'browserName':'firefox','moz:firefoxOptions':{'binary':str(QA/'firefox/firefox'),'args':['-headless'] if headless else [],'prefs':prefs}}}}); sid='/session/'+res['sessionId']
                yield lambda method,path,data=None:req(method,sid+path,data), res['capabilities']['browserVersion']
            finally:
                if sid: req('DELETE',sid)
                proc.terminate(); proc.wait(timeout=10)

def run():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('zip',type=Path,nargs='?',help='unsigned release ZIP; omit only to verify the Firefox test environment'); a=ap.parse_args(); uid=str(uuid.uuid4()); prefs={}
    if a.zip:
        with zipfile.ZipFile(a.zip) as z:
            m=json.loads(z.read('manifest.json')); ident=m['browser_specific_settings']['gecko']['id']; prefs['extensions.webextensions.uuids']=json.dumps({ident:uid}); pages=[n for n in z.namelist() if n.endswith('.html')]
    with session(prefs) as (req,version):
        execute=lambda script:req('POST','/execute/sync',{'script':script,'args':[]})
        if not a.zip:
            req('POST','/url',{'url':'data:text/html,<title>slimshot-qa</title>'}); assert execute('return document.title')=='slimshot-qa'; print('Firefox',version,'fresh-profile environment OK (no extension tested)'); return
        installed=req('POST','/moz/addon/install',{'path':str(a.zip.resolve()),'temporary':True}); assert installed==ident
        for page in pages:
            req('POST','/url',{'url':f'moz-extension://{uid}/{page}'}); observed=execute('return [browser.runtime.id,browser.runtime.getManifest().version,document.readyState]'); assert observed==[ident,m['version'],'complete'],(page,observed)
        assert pages, 'no HTML pages to smoke-test'
        print('Firefox',version,'temporary install OK:',ident,m['version'],'; loaded',', '.join(pages))
if __name__=='__main__': run()
