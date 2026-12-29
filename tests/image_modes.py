"""Exercise all 13 stock COLOR selections in an isolated 1.01 VM."""
from contextlib import closing
from pathlib import Path
import hashlib
import struct
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'FP2-VM/native')]
from bridge import Session
from settings import NAME,decode
import studio_image


# Hashes of the CC1 + gamma snapshots measured at 0x16380000 in a clean
# 1002 boot. COLOR state can update before the matching hardware writes.
PROFILES=('6cd770a03c','68b7a3e54b','cf74776b1e','fcfc0a2cf7','9a29cf9b78',
          '8e23f87cbb','969b059c85','90bdda0b4d','4c776081bd','168519b695',
          'a3b1bd5841','e7ed552b3f','7035b5066d')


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
    shot=vm.card.file(vm.capture('photo')['item']['id'])
    decoded=studio_image.prepare(shot.read_bytes(),preview=True)
    assert decoded[0::4]==decoded[1::4]==decoded[2::4]


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder, closing(Session(Path(folder),chart=True)) as vm:
        check(vm,Path(folder))
