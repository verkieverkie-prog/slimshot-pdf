"""Exercise the core from the installed ZIP; this does not activate Pro."""
import argparse,base64,json,subprocess,tempfile,uuid,zipfile
from pathlib import Path
from firefox_smoke import session

def check(archive):
    with zipfile.ZipFile(archive) as z: ident=json.loads(z.read('manifest.json'))['browser_specific_settings']['gecko']['id']
    uid=str(uuid.uuid4())
    with session({'extensions.webextensions.uuids':json.dumps({ident:uid})}) as (req,version),tempfile.TemporaryDirectory() as td:
        req('POST','/moz/addon/install',{'temporary':True,'path':str(archive.resolve())}); req('POST','/url',{'url':f'moz-extension://{uid}/workspace.html'})
        data=req('POST','/execute/async',{'script':'''const done=arguments[arguments.length-1]; (async()=>{const {flatten,encodePage,buildPDF}=await import(browser.runtime.getURL('core.mjs'));const src=document.createElement('canvas');src.width=256;src.height=128;const g=src.getContext('2d'),img=g.createImageData(256,128);let n=876;for(let i=0;i<img.data.length;i+=4){n=(Math.imul(n,1664525)+1013904223)>>>0;img.data.set([n>>>24,n>>>16&255,n>>>8&255,255],i);}g.putImageData(img,0,0);const page=flatten(src,[],'Step one'); const sizes=[];let packet;for(const q of [.95,.35]){const p=await encodePage(page,q,256);packet=buildPDF([p,p]);sizes.push(packet.length);}return {sizes,pdf:await new Promise(r=>{const f=new FileReader();f.onload=()=>r(f.result.split(',')[1]);f.readAsDataURL(new Blob([packet]));})};})().then(done,e=>done({error:String(e)}));''','args':[]})
        assert 'error' not in data,data
        pdf=base64.b64decode(data['pdf']); hi,lo=data['sizes'];assert hi>lo==len(pdf) and pdf.startswith(b'%PDF-1.4') and pdf.rstrip().endswith(b'%%EOF') and b'moz-extension:' not in pdf
        dest=Path(td)/'qa.pdf';dest.write_bytes(pdf);info=subprocess.check_output(['pdfinfo',str(dest)],text=True);assert next(l for l in info.splitlines() if l.startswith('Pages:')).split()[-1]=='2'
        print(f'PASS Firefox {version}: independent reader found two pages; matched {lo} bytes at lower quality versus {hi} at higher quality.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('zip',type=Path);check(p.parse_args().zip)
