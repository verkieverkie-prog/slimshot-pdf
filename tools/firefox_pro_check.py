"""Fresh Firefox UI QA. Test with an ephemeral issuer; never sign with the business key."""
import argparse, hashlib, json, re, subprocess, tempfile, uuid, zipfile
from pathlib import Path
from firefox_smoke import session
from firefox_export_check import until


def run(package, temp):
    with zipfile.ZipFile(package) as z:
        ident=json.loads(z.read('manifest.json'))['browser_specific_settings']['gecko']['id']
        src=z.read('license.mjs').decode()
    uid=str(uuid.uuid4()); origin='moz-extension://'+uid
    prefs={'extensions.webextensions.uuids':json.dumps({ident:uid}), 'browser.download.folderList':2,'browser.download.dir':str(temp),'browser.download.useDownloadDir':True,'browser.helperApps.neverAsk.saveToDisk':'application/pdf','pdfjs.disabled':True}
    def open_workspace(req, archive):
        assert req('POST','/moz/addon/install',{'temporary':True,'path':str(archive.resolve())})==ident
        req('POST','/url',{'url':origin+'/workspace.html'})
    def call(req, script, *args, asynchronous=False):
        return req('POST','/execute/'+('async' if asynchronous else 'sync'),{'script':script,'args':list(args)})
    activate="document.querySelector('#token').value=arguments[0];document.querySelector('#activate').click()"
    with session(prefs.copy()) as (req,version):
        open_workspace(req,package)
        # Public key and synthetic signature can leave the page. Private key is not extractable.
        data=call(req,'''const done=arguments[arguments.length-1]; (async()=>{const b64=u=>btoa(String.fromCharCode(...new Uint8Array(u))).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');const pair=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},false,['sign','verify']);const payload=new TextEncoder().encode(JSON.stringify({version:1,product:'slimshot-pdf',tier:'pro',id:'fixture123'}));const sig=await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},pair.privateKey,payload);return [await crypto.subtle.exportKey('jwk',pair.publicKey),b64(payload)+'.'+b64(sig)];})().then(done,e=>done(String(e)))''',asynchronous=True)
        pub,token=data; assert 'd' not in pub
        call(req,activate,token)
        until(lambda:call(req,"return document.querySelector('#licenseStatus').textContent.startsWith('Invalid')"));assert call(req,"return document.querySelector('#tier').textContent")== 'Free'
    sample=temp/'qa-only.zip'
    replacement,n=re.subn(r'const issuer = [^;]+;', 'const issuer = '+json.dumps(pub)+';',src);assert n==1
    with zipfile.ZipFile(package) as release, zipfile.ZipFile(sample,'w') as qa:
        for info in release.infolist(): qa.writestr(info,replacement.encode() if info.filename=='license.mjs' else release.read(info))
    with session(prefs.copy()) as (req,version):
        open_workspace(req,sample)
        js=lambda s,*args:call(req,s,*args)
        call(req,activate,token);until(lambda:js("return document.querySelector('#tier').textContent==='Pro'"))
        req('POST','/refresh',{});until(lambda:js("return document.querySelector('#tier').textContent==='Pro'"));ws=req('GET','/window')
        popup=req('POST','/window/new',{'type':'tab'})['handle'];switch=lambda h:req('POST','/window',{'handle':h});switch(popup);req('POST','/url',{'url':origin+'/popup.html'})
        def send(color):
            return call(req,'''const done=arguments[arguments.length-1],color=arguments[0];(async()=>{const c=document.createElement('canvas');c.width=240;c.height=96;const ctx=c.getContext('2d');ctx.fillStyle=color;ctx.fillRect(0,0,240,96);const tab=await browser.tabs.getCurrent(),dest=await browser.runtime.sendMessage({kind:'probe',windowId:tab.windowId});return browser.runtime.sendMessage({kind:'capture',tabId:dest.id,image:c.toDataURL()});})().then(done,e=>done(String(e)))''',color,asynchronous=True)
        for color in ('red','blue'):
            switch(popup);assert send(color)['ok'];switch(ws);js("let e=document.querySelector('#caption');e.value=arguments[0];e.dispatchEvent(new Event('input'))",color)
        js("document.querySelector('#up').click()");assert js("return Array.from(document.querySelectorAll('#pages button'),b=>b.textContent)")==['1. blue','2. red']
        for target in ['1000000','2000000','5000000']:
            js("let e=document.querySelector('#target');e.value=arguments[0];e.dispatchEvent(new Event('change'))",target)
            until(lambda:js("return !document.querySelector('#pdf').disabled && document.querySelector('#size').textContent.includes('Within target.') && document.querySelector('#preview').naturalHeight===140"))
        size=int(re.search(r'\(([\d,]+) bytes\)',js("return document.querySelector('#size').textContent")).group(1).replace(',',''));js("document.querySelector('#pdf').click()"); pdf=until(lambda:next((p for p in temp.glob('*.pdf') if p.stat().st_size==size),None));subprocess.run(['pdfimages','-j',str(pdf),str(temp/'page')],check=True)
        for i,color in enumerate(['blue','red']):
            rgb=subprocess.check_output(['convert',str(temp/f'page-{i:03}.jpg'),'-depth','8','rgb:-']); assert len(rgb)==240*140*3;assert (rgb[2]>235 and rgb[0]<15) if color=='blue' else (rgb[0]>235 and rgb[2]<15);assert min(rgb[3*240*98:3*240*139])<100,'caption area blank'
        switch(popup)
        for _ in range(18): assert send('green')['ok']
        last=send('black');assert not last['ok'] and '20 pages' in last['reason'];switch(ws);js("document.querySelector('#remove').click()");assert js("return document.querySelector('#count').textContent")== '19 / 20'
        js("document.querySelector('#forget').click()");req('POST','/alert/accept',{});until(lambda:js("return document.querySelector('#tier').textContent==='Free' && document.querySelector('#pdf').disabled"))
        print(f'PASS Firefox {version}: release {hashlib.sha256(package.read_bytes()).hexdigest()} rejected QA license. QA-only copy unlocked, persisted, captioned, reordered, previewed all three targets, exported {size} bytes as displayed, accepted 20 pages and rejected page 21; forgetting the license relocked packet export.')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('zip',type=Path);args=p.parse_args()
    with tempfile.TemporaryDirectory() as temp: run(args.zip,Path(temp))
