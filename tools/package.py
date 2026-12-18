#!/usr/bin/env python3
"""Validate and package only the Firefox extension. No signing or upload."""
import argparse, hashlib, io, json, re, shutil, stat, subprocess, tempfile, zipfile
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
OK_PERMS = {'activeTab', 'storage'}
TEXT = {'.html', '.css', '.js', '.mjs', '.json', '.svg', '.txt'}
ALLOWED = TEXT | {'.png'}

def check(ok, reason):
    if not ok: raise ValueError(reason)

def unique(pairs):
    obj = {}
    for k, v in pairs:
        check(k not in obj, 'duplicate JSON key: '+k); obj[k] = v
    return obj

def local(ref, parent, files):
    u = urlsplit(ref)
    check(not u.scheme and not u.netloc and not ref.startswith('//') and '\\' not in ref, 'external or invalid resource: '+ref)
    if not u.path: return
    import posixpath
    p = posixpath.normpath(posixpath.join('' if u.path.startswith('/') else str(parent), unquote(u.path).lstrip('/')))
    check(p in files, 'missing or out-of-bounds resource: '+p)

class Markup(HTMLParser):
    def __init__(self, parent, files):
        super().__init__(); self.parent=parent; self.files=files; self.script=False
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        check(not any(k.startswith('on') for k in a), 'inline event handler')
        check(tag not in {'iframe','object','embed','base','foreignobject'}, 'embedded content: '+tag)
        if tag=='meta': check(a.get('http-equiv','').lower()!='refresh','meta refresh')
        if tag=='script':
            check(bool(a.get('src')), 'inline script'); self.script=True
        for k,v in attrs:
            if v and (k in {'src','xlink:href','action'} or (k=='href' and tag!='a')): local(v,self.parent,self.files)
            if k=='href' and v: check(not re.match(r'\s*(?:javascript|data):',v,re.I),'active link')
            check(k not in ('srcdoc','srcset'), 'unreviewed embedded source')
    def handle_endtag(self, tag):
        if tag=='script': self.script=False
    def handle_data(self,data):
        if self.script: check(not data.strip(),'inline script body')

def validate(files, expected_id):
    check('manifest.json' in files,'no root manifest.json')
    m = json.loads(files['manifest.json'], object_pairs_hook=unique)
    check(m['manifest_version']==3,'expected MV3')
    perms = m.get('permissions',[])
    check(isinstance(perms,list) and len(perms)==len(set(perms)) and set(perms)==OK_PERMS,'unexpected or missing permissions: '+repr(perms))
    for field in ('host_permissions','optional_host_permissions','optional_permissions','content_scripts','web_accessible_resources','externally_connectable','update_url','devtools_page','user_scripts','sandbox'):
        check(not m.get(field), 'disallowed manifest field: '+field)
    g=m['browser_specific_settings']['gecko']; ident=g['id']
    check(re.fullmatch(r'(?:[\w.+-]+@[\w.-]+|\{[\da-fA-F-]{36}\})',ident), 'invalid Firefox ID')
    if expected_id: check(ident==expected_id,'Firefox ID changed')
    check(g.get('strict_min_version')=='126.0','minimum Firefox must be 126.0')
    check(g.get('data_collection_permissions')=={'required':['none']} and 'update_url' not in g,'expected required none and no remote updates')
    csp=m.get('content_security_policy',{})
    if csp:
        check(isinstance(csp,dict) and set(csp)=={'extension_pages'}, 'unexpected CSP')
        directives={}
        for directive in csp['extension_pages'].split(';'):
            words=directive.split()
            if words:
                check(words[0] not in directives,'duplicate CSP directive'); directives[words[0]]=words[1:]
        check(directives.get('script-src')==["'self'"] and directives.get('object-src') in (["'self'"],["'none'"]), 'unsafe extension CSP')
        check(all(v in ("'self'","'none'",'data:','blob:',"'unsafe-inline'") for vs in directives.values() for v in vs),'non-local CSP')
        check(not {'script-src-elem','script-src-attr'} & directives.keys(),'script CSP override')
    refs=list(m.get('icons',{}).values()); bg=m.get('background',{}); refs+=bg.get('scripts',[])
    for key in ('page','service_worker'):
        if key in bg: refs.append(bg[key])
    act=m.get('action',{}); icons=act.get('default_icon',{}); refs+=list(icons.values()) if isinstance(icons,dict) else [icons]
    if 'default_popup' in act: refs.append(act['default_popup'])
    if 'options_ui' in m: refs.append(m['options_ui']['page'])
    for ref in refs: local(ref,PurePosixPath('.'),files)
    for name,b in files.items():
        suffix=Path(name).suffix.lower()
        if suffix=='.png':
            check(b.startswith(b'\x89PNG\r\n\x1a\n') and b.endswith(b'IEND\xaeB`\x82'),'invalid PNG: '+name); continue
        t=b.decode('utf8'); parent=PurePosixPath(name).parent
        check(not re.search(r'-----BEGIN [^-\n]*PRIVATE KEY|["\']?(?:privateKey|secretKey|d)["\']?\s*:\s*["\'][\w+/=-]{32,}|(?:sk_live_|AKIA)[A-Za-z0-9]{12,}',t,re.I),'possible private material in '+name)
        if suffix in ('.js','.mjs'):
            check(not re.search(r'''(?:\.src\s*=|\bfrom\s*)\s*[`"']\s*(?:https?:|data:|//)''',t,re.I),'remote executable source in '+name)
            check(not re.search(r'\b(?:eval|Function|importScripts|WebSocket|XMLHttpRequest|EventSource|sendBeacon|Worker|SharedWorker)\s*\(|\bimport\s*\(|\bsubtle\s*\.\s*(?:sign|generateKey)\s*\(',t),'dynamic code, signing, or network API in '+name)
            check(not re.search(r'\bfetch\s*\(',t),'fetch needs manual review in '+name)
            for ref in re.findall(r'''(?:\bfrom\s*|\bimport\s*)["']([^"']+)["']''',t): local(ref,parent,files)
        if suffix in ('.html','.svg'): p=Markup(parent,files); p.feed(t); p.close()
        if suffix=='.css':
            check('@import' not in t.lower(),'CSS import in '+name)
            for ref in re.findall(r'''url\(\s*['"]?([^)'"\s]+)''',t,re.I): local(ref,parent,files)
    version=m['version']; check(re.fullmatch(r'[0-9]+(?:\.[0-9]+){0,3}',version),'bad version')
    return version,ident

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--src',type=Path,default=ROOT/'extension'); p.add_argument('--out',type=Path,default=ROOT/'dist'); p.add_argument('--id',default='slimshot-pdf@verkieverkie-prog.github.io',help='require this exact release ID'); p.add_argument('--lint',action='store_true',help='require Mozilla web-ext lint on extracted archive'); a=p.parse_args()
    src=a.src.resolve(strict=True); check(not a.out.resolve().is_relative_to(src),'output is inside extension source'); files={}
    for path in sorted(src.rglob('*')):
        name=path.relative_to(src).as_posix(); check(not path.is_symlink(),'symlink: '+name)
        check(all(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9._-]*',s) for s in path.relative_to(src).parts),'unsafe/hidden path: '+name)
        if path.is_dir(): continue
        check(path.is_file() and path.suffix.lower() in ALLOWED,'unexpected package input: '+name); files[name]=path.read_bytes()
    v,ident=validate(files,a.id)
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name,b in files.items():
            zi=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0)); zi.create_system=3; zi.external_attr=(stat.S_IFREG|0o644)<<16; z.writestr(zi,b) # STORE: independent of zlib version
    blob=out.getvalue(); digest=hashlib.sha256(blob).hexdigest()
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        check(z.testzip() is None and {n:z.read(n) for n in z.namelist()}==files,'zip round-trip failure')
        if a.lint:
            exe=shutil.which('web-ext'); check(exe,'web-ext is not on PATH')
            with tempfile.TemporaryDirectory() as d:
                z.extractall(d); subprocess.run([exe,'lint','--source-dir',d,'--no-input','--no-config-discovery'],cwd=d,check=True)
    a.out.mkdir(parents=True,exist_ok=True); dest=a.out/f'slimshot-pdf-{v}.zip'
    dest.write_bytes(blob); dest.with_suffix('.zip.sha256').write_text(f'{digest}  {dest.name}\n'); print(f'{ident}\n{digest}  {dest}')
if __name__=='__main__':
    try: main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as e: raise SystemExit('package failed: '+str(e))
