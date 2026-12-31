"""AudioSE regression on a disposable 1002 camera and the user's own BIN."""
from pathlib import Path
import hashlib
import json
import struct
import tempfile
import time

from lens_meter import camera


def run(home):
    with camera(home) as (api, wait, base):
        bank=api('speaker-bank')
        sizes=struct.unpack_from('<7H',bank,50)
        assert sizes==(6755,3650,3105,3600,6000,5232,5232)
        assert len(bank)==64+sum(sizes)*2
        assert struct.unpack_from('<H',bank,32)[0]==0x250
        assert hashlib.sha256(bank).hexdigest()=='9f337c8cde095e6056859c8b38638ba0534f3dcb84096605c37285a749432e9a'

        def speaker():
            return json.loads(api('state'))['speaker']

        wait(lambda s:s.get('speaker') and s['live'] and max(api('frame')[320*4096+450*4:320*4096+450*4+3])>60)
        initial=speaker()
        assert initial['serial']==0 and initial['rec']==16,initial
        time.sleep(2)
        api('shutter',b'1')
        try:
            # Wait for the actual DMA start, not the focus position or time.
            wait(lambda s:s.get('speaker',{}).get('serial',0)>0,65)
            af=speaker()
            print('AF',af,flush=True)
            assert af['events'][:2]==[5,16],af
            api('photo',b'')
        finally:
            api('shutter',b'0')
        wait(lambda s:list(base.rglob('*.JPG')),65)
        result=speaker()
        print('Capture',result,flush=True)
        ids=result['events'][:result['serial']*2:2]
        assert ids in ([5,0],[5,1,2]),ids
        assert speaker()['serial']==result['serial']


def settings(home):
    with camera(home) as (api,wait,_):
        def step(keys,digest):
            time.sleep(.65)
            api('key',keys.encode())
            return wait(lambda s:hashlib.sha256(api('frame')).hexdigest().startswith(digest),18)

        # Enter CINE and use only original controls. Verify changes against
        # the LCD, independently of the tiny DMA/volume status snapshot.
        time.sleep(1)
        api('key',b'X')
        time.sleep(3)
        step('mlll','e3d7e8a0b')
        start=step('ddo','9760e906e')
        assert start['recNotify'] and start['speaker']['rec']==16
        step('o','6c9a2250b')
        step('u','e553cb427')
        step('o','985bcdf3b')
        wait(lambda s:s.get('recNotify') is False and s['speaker']['rec']==16)
        step('o','e6ad49db7')
        step('d','8503deea6')
        step('o','9760e906e')
        wait(lambda s:s.get('recNotify') is True)
        step('m','81511cf3d')
        step('u','ba8ba1831')
        step('o','f75582ca1')
        step('o','7cd542dcc')
        step('ddd','6df56c2e7')
        step('o','73372c1c1')
        wait(lambda s:s.get('recNotify') is True and s['speaker']['rec']==0)
        print('PASS REC indicator on/off/on, independent volume mute')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-speaker-') as folder:
        run(Path(folder))
    with tempfile.TemporaryDirectory(prefix='fp2-tally-') as folder:
        settings(Path(folder))
