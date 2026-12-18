"""Firefox canvas integration plus independent Poppler/JPEG/PNG inspection."""
import base64
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
from firefox_smoke import session


def source(variant, url):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))
    rng = random.Random(738)
    scan = bytearray()
    for y in range(128):
        scan.append(0)
        for x in range(256):
            pixel = rng.randbytes(3)
            if x < 16 and y < 16:
                pixel = b'\xff\xff\xff'
            if 48 <= x < 112 and 32 <= y < 96:
                bit = ((x ^ y) % (3 if variant == 'A' else 5)) == 0
                pixel = bytes((255 * bit, 0, 255 * (not bit)))
            scan.extend(pixel)
    head = struct.pack('>IIBBBBB', 256, 128, 8, 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', head) + chunk(b'tEXt', b'Source\0' + url.encode())
            + chunk(b'IDAT', zlib.compress(scan)) + chunk(b'IEND', b''))


def pixels(path, width, height, scale, tolerance):
    raw = subprocess.check_output(['convert', str(path), '-depth', '8', 'rgb:-'])
    assert len(raw) == width * height * 3
    def at(x, y):
        i = 3 * (width * y + x)
        return raw[i:i+3]
    # All covered pixels in PNG, the interior (away from ringing) in the lossy JPEGs.
    pad = 8 if tolerance else 0
    for y in range((32+pad)//scale, (96-pad)//scale):
        for x in range((48+pad)//scale, (112-pad)//scale):
            assert max(at(x, y)) <= tolerance, (path.name, x, y, at(x, y))
    assert min(at(5//scale, 5//scale)) >= 245


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copy(HERE.parent / 'extension/core.mjs', root)
        shutil.copy(HERE / 'export.mjs', root)
        (root / 'index.html').write_text('<title>Local export test</title>')
        handler = functools.partial(SimpleHTTPRequestHandler, directory=tmp)
        with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
            origin = f'http://127.0.0.1:{server.server_port}'
            for v in 'AB':
                name = f'private-source-marker-{v}.png'
                (root / name).write_bytes(source(v, f'{origin}/{name}'))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with session({}) as (req, version):
                    req('POST', '/url', {'url': origin})
                    result = req('POST', '/execute/async', {'args': [], 'script':
                        "const done=arguments[0];import('./export.mjs').then(m=>m.run()).then(done,e=>done(String(e)))"})
            finally:
                server.shutdown()
        assert isinstance(result, list) and len(result) == 2, result if isinstance(result, str) else 'missing pair'
        a, b = result
        assert a == b, 'Hidden source patterns changed exported bytes'
        assert a['lo'] < a['hi']
        for ext in ('pdf', 'png'):
            data = base64.b64decode(a[ext], validate=True)
            assert all(s not in data for s in [origin.encode(), b'private-source-marker'])
            (root / ('out.' + ext)).write_bytes(data)
        pdf = (root / 'out.pdf').read_bytes()
        assert pdf.startswith(b'%PDF-1.4')
        start = int(re.search(rb'startxref\n(\d+)\n%%EOF\s*$', pdf).group(1))
        lines = pdf[start:].splitlines()
        assert lines[:3] == [b'xref', b'0 9', b'0000000000 65535 f ']
        for num, line in enumerate(lines[3:11], 1):
            assert pdf[int(line[:10]):].startswith(f'{num} 0 obj\n'.encode())
        info = subprocess.check_output(['pdfinfo', str(root/'out.pdf')])
        assert re.search(rb'^Pages:\s+2$', info, re.M)
        subprocess.run(['pdfimages', '-j', str(root/'out.pdf'), str(root/'im')], check=True)
        assert len(list(root.glob('im-*'))) == 2
        pixels(root/'out.png', 256, 172, 1, 0)
        pixels(root/'im-000.jpg', 256, 172, 1, 8)
        pixels(root/'im-001.jpg', 128, 86, 2, 12)
        print(f"PASS Firefox {version}: hidden-pattern PNG/PDF pairs byte-identical; decoded PNG and both extracted JPEGs passed; two pages and all xrefs valid; no source URL. JPEG {a['hi']} vs {a['lo']} bytes at lower quality.")


if __name__ == '__main__':
    main()
