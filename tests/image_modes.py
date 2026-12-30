"""Exercise all 13 stock COLOR selections in an isolated 1.01 VM."""
from contextlib import closing
from pathlib import Path
import hashlib
import struct
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
from bridge import Session
from settings import NAME,decode
import studio_image


# Hashes of the CC1 + gamma + active CC0 snapshots measured at 0x16380000 in a clean
# 1002 boot. COLOR state can update before the matching hardware writes.
PROFILES=('6cd770a03c','68b7a3e54b','cf74776b1e','fcfc0a2cf7','9a29cf9b78',
          '8e23f87cbb','969b059c85','90bdda0b4d','4c776081bd','168519b695',
          'a3b1bd5841','e7ed552b3f','e259d03a54')


# SHOOT 3 / Filter Effect. Profile digests include the selected CC0 row
# and channel ceilings. Gray values sample the chart's red, green and blue.
FILTERS=(
    ('OFF',PROFILES[12], (172,106,152)),
    ('R',  '9a2c909c7f',(255,0,132)),
    ('OR', '7dc703956e',(255,0,0)),
    ('YE', '7cbe46b23c',(203,181,0)),
    ('G',  '763314de29',(113,255,0)),
    ('B',  'd37995f2e6',(3,158,199)),
)


def patches(pixels):
    return tuple(pixels[340*4096+x*4] for x in (146,421,697))


def check(vm,profile):
    def wait(mode,live,timeout=10):
        expected=None
        start=time.monotonic()
        while time.monotonic()-start<timeout:
            info,pixels=vm.display()
            assert info['state'] in ('running','starting') and not info.get('warning'),info
            data=studio_image.profile(vm.screen)
            digest=hashlib.sha256(data).hexdigest()[:10] if data else None
            time.sleep(.02)
            if not pixels or info['mode']!=mode or info['live']!=live or digest!=PROFILES[mode]:
                continue
            if expected is None:
                expected=studio_image.prepare(profile=data,preview=True)
                if mode==12:
                    assert struct.unpack('<9H',data[:18])==(77,150,29)*3
                    assert struct.unpack_from('<6H',data,410)==(467,189,369,16383,16383,16383)
                    assert expected[0::4]==expected[1::4]==expected[2::4]
            # Compare only the unobscured target. The firmware draws a
            # scrollbar at the right edge and captions below the target.
            if all(pixels[i:i+4000]==expected[i:i+4000] for i in range(76*4096,525*4096,4096)):
                time.sleep(.28)
                if mode:
                    assert decode((profile/NAME).read_bytes())[0x2c4c]==mode
                print(mode,info['look'],digest,hashlib.sha256(pixels).hexdigest()[:10],flush=True)
                return
        raise TimeoutError((mode,info,digest))

    vm.start()
    wait(0,True,40)
    for mode in studio_image.MODES:
        assert vm.key(b'u' if mode else b'c')==204
        wait(mode,False)
    assert vm.key(b'o')==204
    wait(12,True)
    for name,target,values in FILTERS:
        assert vm.key(b'mrrdddo' if name=='OFF' else b'r')==204
        start=time.monotonic()
        while time.monotonic()-start<10:
            time.sleep(.02)
            info,pixels=vm.display()
            data=studio_image.profile(vm.screen)
            if not pixels or info['live'] or not data:
                continue
            if hashlib.sha256(data).hexdigest()[:10]!=target or patches(pixels)!=values:
                continue
            if name=='OFF' and hashlib.sha256(pixels).hexdigest()[:10]!='8d3da7ec20':
                continue
            print(name,target,values,flush=True)
            time.sleep(.2)
            break
        else:
            raise TimeoutError((name,info,patches(pixels) if pixels else None))
    assert vm.key(b'oh')==204
    start=time.monotonic()
    while time.monotonic()-start<10:
        time.sleep(.02)
        info,pixels=vm.display()
        if pixels and info['live'] and patches(pixels)==values:
            break
    else:
        raise TimeoutError(('blue filter live',info))
    shot=vm.card.file(vm.capture('photo')['item']['id'])
    decoded=studio_image.prepare(shot.read_bytes(),preview=True)
    assert decoded[0::4]==decoded[1::4]==decoded[2::4]
    assert all(abs(a-b)<=2 for a,b in zip(patches(decoded),values))


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder, closing(Session(Path(folder),chart=True)) as vm:
        check(vm,Path(folder))
