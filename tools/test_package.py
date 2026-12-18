#!/usr/bin/env python3
"""Package guard regression tests. All fixtures live inside temporary folders."""
import hashlib, json, os, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
from package import validate

MANIFEST={'manifest_version':3,'name':'QA fixture','description':'Synthetic local packaging fixture. Not the product.','version':'0.0.1','action':{'default_popup':'test.html'},'permissions':['activeTab','storage'],'browser_specific_settings':{'gecko':{'id':'fixture@example.invalid','strict_min_version':'126.0','data_collection_permissions':{'required':['none']}}}}
HERE=Path(__file__).resolve().parent
class Tests(unittest.TestCase):
    def files(self,**edits): return {'manifest.json':json.dumps({**MANIFEST,**edits}).encode(),'test.html':b'<!doctype html><html><head><meta charset="utf-8"><title>fixture</title></head><body>Fixture</body></html>'}
    def test_reject(self):
        for edits in [{'permissions':['activeTab','storage','downloads']},{'permissions':['activeTab']},{'permissions':['activeTab','tabs']},{'host_permissions':['<all_urls>']},{'optional_host_permissions':['https://example.invalid/*']},{'content_scripts':[{}]},{'browser_specific_settings':{'gecko':{**MANIFEST['browser_specific_settings']['gecko'],'strict_min_version':'125.0'}}}]:
            with self.subTest(edits=edits), self.assertRaises(ValueError): validate(self.files(**edits),None)
        for name,b in [('app.js',b'const x=eval("42");'),('test.html',b'<script src="https://example.invalid/s.js"></script>'),('app.js',b'{"d":"' + b'A'*43 +b'"}'),('app.js',b'-----BEGIN PRIVATE KEY-----'),('test.html',b'<button onclick="doSomething()">')]:
            with self.subTest(name=name), self.assertRaises(ValueError): validate({**self.files(),name:b},None)
        with self.assertRaises(ValueError): validate(self.files(),'wrong@example.invalid')
    def test_deterministic(self):
        with tempfile.TemporaryDirectory() as t:
            td=Path(t); src=td/'ext'; src.mkdir(); dest=td/'out'
            for n,b in self.files().items(): (src/n).write_bytes(b)
            cmd=[sys.executable,str(HERE/'package.py'),'--src',str(src),'--out',str(dest),'--id','fixture@example.invalid']; subprocess.run(cmd,check=True,capture_output=True)
            archive=next(dest.glob('*.zip')); first=archive.read_bytes(); (src/'test.html').touch(); os.chmod(src/'test.html',0o600); subprocess.run(cmd,check=True,capture_output=True); self.assertEqual(first,archive.read_bytes()); self.assertEqual(archive.with_suffix('.zip.sha256').read_text(),hashlib.sha256(first).hexdigest()+'  '+archive.name+'\n');
            with zipfile.ZipFile(archive) as z: self.assertEqual(sorted(z.namelist()),sorted(self.files()))
            (src/'ignored.key').touch(); self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0); (src/'ignored.key').unlink(); (src/'alias.js').symlink_to(src/'test.html'); self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            (src/"alias.js").unlink()
            if os.environ.get('SLIMSHOT_QA_TEST_FIXTURE')=='1':
                subprocess.run(cmd+['--lint'],check=True); subprocess.run([sys.executable,str(HERE/'firefox_smoke.py'),str(archive)],check=True)
if __name__=='__main__': unittest.main()
