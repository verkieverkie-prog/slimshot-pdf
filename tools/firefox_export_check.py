#!/usr/bin/env python3
"""Test the free export UI in the actual ZIP. Deliver synthetic captures from its own popup, no test hooks or modified modules."""
import argparse, hashlib, json, re, subprocess, tempfile, time, uuid, zipfile
from pathlib import Path
from firefox_smoke import session


def until(fn):
    for _ in range(120):
        result = fn()
        if result: return result
        time.sleep(.12)
    raise RuntimeError('Timed out: '+repr(fn))


def test(package, directory):
    with zipfile.ZipFile(package) as z:
        ident=json.loads(z.read('manifest.json'))['browser_specific_settings']['gecko']['id']
    uid=str(uuid.uuid4()); origin='moz-extension://'+uid
    prefs={'extensions.webextensions.uuids':json.dumps({ident:uid}), 'browser.download.folderList':2,'browser.download.dir':str(directory),'browser.download.useDownloadDir':True,'browser.helperApps.neverAsk.saveToDisk':'image/png,application/pdf','pdfjs.disabled':True}
    with session(prefs) as (req,version):
        def js(script,*args): return req('POST','/execute/sync',{'script':script,'args':list(args)})
        def switch(handle): req('POST','/window',{'handle':handle})
        def go(page): req('POST','/url',{'url':origin+'/'+page})
        assert req('POST','/moz/addon/install',{'path':str(package.resolve()),'temporary':True})==ident
        ws=req('GET','/window'); go('workspace.html'); until(lambda:js("return document.querySelector('#licenseStatus').textContent.includes('Free mode')"))
        popup=req('POST','/window/new',{'type':'tab'})['handle']; switch(popup); go('popup.html')
        send='''const done=arguments[arguments.length-1], color=arguments[0]; (async()=>{const c=document.createElement('canvas'); c.width=320;c.height=200;const x=c.getContext('2d');x.fillStyle='white';x.fillRect(0,0,320,200);x.fillStyle='navy';x.fillRect(260,0,60,200);x.fillStyle=color;x.fillRect(64,64,32,32);const tab=await browser.tabs.getCurrent(); const dest=await browser.runtime.sendMessage({kind:'probe',windowId:tab.windowId}); return browser.runtime.sendMessage({kind:'capture',tabId:dest.id,image:c.toDataURL()});})().then(done,e=>done({error:String(e)}));'''
        downloaded=[]
        for color in ['red','lime']:
            switch(popup); result=req('POST','/execute/async',{'script':send,'args':[color]}); assert result.get('ok'),result
            again=req('POST','/execute/async',{'script':send,'args':[color]}); assert again.get('ok') is False and 'one page' in again.get('reason',''),again
            switch(ws); until(lambda:js("return document.querySelector('#overlay').dataset.ready==='yes'"))
            coords=js("const el=document.querySelector('#overlay');Object.assign(el.parentElement.style,{position:'fixed',top:'16px',left:'16px',width:'320px',height:'200px',margin:'0',border:'0',zIndex:'10'});const r=el.getBoundingClientRect();return [48.5,111.5].map((n)=>({x:Math.round(r.left+r.width*n/320),y:Math.round(r.top+r.height*n/200)}));")
            req('POST','/actions',{'actions':[{'type':'pointer','id':'mouse','parameters':{'pointerType':'mouse'},'actions':[{'type':'pointerMove','duration':0,**coords[0]},{'type':'pointerDown','button':0},{'type':'pointerMove','duration':80,**coords[1]},{'type':'pointerUp','button':0}]}]})
            until(lambda:js("return !document.querySelector('#undo').disabled && !document.querySelector('#pdf').disabled"))
            assert js("return document.querySelector('#size').textContent.includes('bytes') && document.querySelector('#quality').disabled && document.querySelector('#width').disabled")
            pair=[]
            for fmt in ['png','pdf']:
                js(f"document.getElementById('{fmt}').click()")
                path=until(lambda:next((f for f in directory.glob('*.'+fmt) if f not in downloaded and f.stat().st_size>0),None)); pair.append(path); downloaded.append(path)
            pdf=pair[1].read_bytes(); assert pdf.startswith(b'%PDF-1.4') and pdf.rstrip().endswith(b'%%EOF') and origin.encode() not in pdf
            displayed=int(re.search(r'\(([\d,]+) bytes\)',js("return document.querySelector('#size').textContent")).group(1).replace(',','')); assert displayed==len(pdf)
            # Inspect the embedded JPEG itself, not just the visible PDF page.
            prefix=directory/(color+'-embedded');subprocess.run(['pdfimages','-j',str(pair[1]),str(prefix)],check=True)
            jpeg=Path(str(prefix)+'-000.jpg'); assert jpeg.is_file()
            for f in [pair[0],jpeg]:
                pixels=subprocess.check_output(['convert',str(f),'-depth','8','rgb:-']); at=lambda x,y:pixels[3*(y*320+x):3*(y*320+x+1)]
                assert max(at(80,80))<8 and min(at(10,10))>245 and at(300,100)[2]>90, (f, at(80,80))
            js("document.querySelector('#remove').click()")
        assert downloaded[0].read_bytes()==downloaded[2].read_bytes(), 'PNG contains differing hidden input'
        assert downloaded[1].read_bytes()==downloaded[3].read_bytes(), 'PDF contains differing hidden input'
        print('Firefox',version,'ZIP',hashlib.sha256(package.read_bytes()).hexdigest(),': PASS. Two different hidden pixel patches produced byte-identical PNG and PDF downloads. Extracted JPEG and PNG retained black redaction, white background and navy control; preview matched actual file bytes; Free rejected second capture.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('package',type=Path); args=parser.parse_args()
    with tempfile.TemporaryDirectory() as temp: test(args.package,Path(temp))
