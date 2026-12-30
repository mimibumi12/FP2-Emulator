"""Re-render archived guest planes and check navigation and the live BGRA output."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zlib
from firmware import parts

HERE=Path(__file__).resolve().parent
DIR=HERE/'results/menu'

def sha(b):
    return hashlib.sha256(b).hexdigest()

def read(name):
    return json.loads((DIR/(name+'.json')).read_text())

def window_hash(png):
    # buffer-view emits unfiltered RGB rows. Panel.swift accepts BGRA.
    pos=8
    compressed=b''
    while pos<len(png):
        n=int.from_bytes(png[pos:pos+4],'big')
        if png[pos+4:pos+8]==b'IDAT':
            compressed+=png[pos+8:pos+8+n]
        pos+=n+12
    data=zlib.decompress(compressed)
    assert len(data)==682*3073 and not any(data[::3073])
    rgb=b''.join(data[y+1:y+3073] for y in range(0,len(data),3073))
    bgra=bytearray([255])*(1024*682*4)
    for c in range(3):
        bgra[c::4]=rgb[2-c::3]
    return sha(bgra)

def verify():
    program=sha(parts('1002')[1])
    cases=read('samples')
    with tempfile.TemporaryDirectory(prefix='verify-fp2-') as tmp:
        for label,frames in cases.items():
            r=read(label)
            assert r['sha256']==program and r['icons_loaded']
            assert r['stop']=='timed sample'
            for f in r['frames']:
                digest=f['sha256']
                out=Path(tmp)/digest
                if not out.exists():
                    raw=gzip.decompress((DIR/'raw'/(digest+'.gz')).read_bytes())
                    assert len(raw)==1024*682*2 and sha(raw)==digest
                    out.write_bytes(raw)
            for photo,(fg,bg) in frames.items():
                assert r['frames'][fg]['name'].endswith('6.raw')
                cmd=['node',HERE/'buffer-view.cjs',Path(tmp)/r['frames'][fg]['sha256'],
                     Path(tmp)/'panel.png','--rgba','--black']
                if bg is not None:
                    assert r['frames'][bg]['name'].endswith('7.raw')
                    cmd+=['--under',Path(tmp)/r['frames'][bg]['sha256']]
                subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
                assert (DIR/(photo+'.png')).read_bytes()==(Path(tmp)/'panel.png').read_bytes(),photo
    for tag in ('panel','menu'):
        r=read(tag)
        assert r['key_state']==['0000 00000000','0004 00000040']
        assert r['ui']['stack'][2]==3 and r['ui']['pages'][24]==0xd347f2e0
    assert not read('control')['buttons'] and read('control')['ui']['stack'][2]==2
    assert window_hash((DIR/'page-01.png').read_bytes())==read('panel')['screen_hash']
    nav=read('window-nav')
    assert nav['key_state'][1::2]==['0004 00000040','0008 00000008','0100 00000001','0004 00000040']
    assert nav['screen_hash']==window_hash((DIR/'select.png').read_bytes())
    assert read('submenu')['frames'][8]['sha256']==read('submenu')['frames'][12]['sha256']
    for tag in ('pages','zh-pages'):
        assert len(cases[tag])==13
        assert len({read(tag)['frames'][a]['sha256'] for a,b in cases[tag].values()})==13
    print('PASS: 13 pages in each language, menu key, submenu return, original pixels and AppKit scanout')

if __name__=='__main__':
    verify()
