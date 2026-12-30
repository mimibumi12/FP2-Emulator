"""Exercise the Studio removable card against stock 1.01 in an isolated HOME."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT=Path(__file__).resolve().parents[1]
BIN=ROOT/'.local/原厂资料/FP2_V101.BIN'


def check(app, home):
    contents=app/'Contents'
    python=contents/'MacOS/studio-python'
    launcher=contents/'Resources/Runtime/launcher.py'
    env=dict(os.environ,HOME=str(home))
    subprocess.run([python,launcher,'--prepare',BIN],env=env,check=True)
    folder=home/'Library/Application Support/FP2 Studio/1002/Native3290'
    folder.mkdir(mode=0o700)
    old=folder/'NativeSD.img'
    with old.open('xb') as f:
        f.truncate(64<<30)
        f.write(b'original SD')
    stamp=old.stat().st_mtime_ns
    card=folder/'NativeSD256.img'
    proc=subprocess.Popen([python,'-Bu',launcher],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        base='http://127.0.0.1:'+str(int(proc.stdout.readline().split(b'=')[1]))
        def api(path,data=None,code=200):
            request=Request(base+'/api/'+path,data,{'Origin':base,'Content-Type':'text/plain'})
            try:
                response=urlopen(request,timeout=25)
            except HTTPError as e:
                response=e
            with response:
                raw=response.read()
                assert response.status==code,(path,response.status,raw[:150])
                if path=='frame':
                    return raw
                return json.loads(raw) if raw else {}

        def live(present):
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                info=api('state')
                assert info['sdPresent']==present and info['state'] in ('running','starting'),info
                if info['state']=='running' and info.get('live'):
                    return
                time.sleep(.1)
            raise TimeoutError(info)

        def contact(present):
            result=api('sd-contact',b'1' if present else b'0')
            assert result['sdPresent']==present and api('state')['sdPresent']==present

        live(True)
        assert card.stat().st_size==256<<30
        inode=card.stat().st_ino
        with card.open('rb') as f:
            f.seek(454)
            start,sectors=struct.unpack('<II',f.read(8))
            assert (start+sectors)*512==256<<30
            f.seek(start*512)
            vbr=f.read(512)
            assert vbr[3:11]==b'EXFAT   ' and struct.unpack_from('<QQ',vbr,64)==(start,sectors)
        api('sd',None,409)
        api('sd/photo?file=DCIM/260101_0/FP_00001.JPG',None,409)
        contact(False)
        before=api('sd')['entries']
        contact(True)
        assert any(e['name']=='FP2_V101.BIN' and e['version'] for e in before)
        api('sd-contact',b'2',400)
        api('sd-contact',b'00',400)
        for _ in range(2):
            contact(False)
            contact(False)
            assert api('sd')['entries']==before
            api('record',b'',409)
            contact(True)
            api('sd',None,409)
        assert api('stop',b'')['state']=='stopped'
        contact(False)
        assert api('sd')['entries']==before
        contact(True)
        assert api('battery',b'00')['state']=='stopped'
        contact(False)
        assert api('sd')['entries']==before
        contact(True)
        contact(False)
        assert not api('battery',b'10')['sdPresent']
        assert not api('start',b'')['sdPresent']
        live(False)
        # The camera itself draws a red empty slot in the top-right corner.
        def red_indicator():
            image=api('frame')
            return sum(image[j+2]>180 and image[j+1]<115 and image[j]<115
                       for y in range(6,45) for j in range((1024*y+950)*4,(1024*y+1010)*4,4))>20
        def wait_indicator(red):
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                if red_indicator()==red:return
                time.sleep(.15)
            raise AssertionError('Guest did not change the SD indicator')
        wait_indicator(True)
        contact(True)
        wait_indicator(False)
        api('sd',None,409)
        assert card.stat().st_ino==inode
        assert old.stat().st_size==64<<30 and old.stat().st_mtime_ns==stamp
        with old.open('rb') as f:assert f.read(11)==b'original SD'
        print('PASS 256 GiB exFAT, 64 GiB untouched, live/off/battery contacts, absent boot and stock indicator')
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=25)==0


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-sd-contact-') as d:
        check(Path(sys.argv[1]).resolve(),Path(d))
