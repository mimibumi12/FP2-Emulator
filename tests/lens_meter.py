"""FP2 1.01 P-mode metering with three synthetic gray plates and one virtual camera."""
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen
import zlib

from lens_recognition import NATIVE, ROOT, SOURCE


def plate(level):
    """sRGB PNG with alternating 16-pixel stripes, centered on level."""
    def chunk(tag, data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))

    row=b'\0'+(bytes([level-6])*48+bytes([level+6])*48)*32
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1024,682,8,2,0,0,0))
            +chunk(b'sRGB',b'\0')+chunk(b'IDAT',zlib.compress(row*682))+chunk(b'IEND',b''))


@contextmanager
def camera(home):
    base=home/'Library/Application Support/FP2 Studio/1002'
    (base/'Original').mkdir(parents=True)
    shutil.copyfile(SOURCE/'FP2_V101.BIN',base/'Original/FP2_V101.BIN')
    env=dict(os.environ,HOME=str(home),TMPDIR=str(home),FP2_UPDATE_LAB='0')
    proc=subprocess.Popen([NATIVE/'.venv/bin/python','-Bu',ROOT/'src/launcher.py','--local-studio'],
                          env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        line=proc.stdout.readline()
        assert line.startswith(b'FP2_PORT='),line
        url='http://127.0.0.1:'+str(int(line.split(b'=')[1]))

        def api(route,body=None):
            req=Request(url+'/api/'+route,body,{'Origin':url,'Content-Type':'text/plain'})
            with urlopen(req,timeout=30) as response:
                return response.read()

        def wait(predicate,timeout=45):
            deadline=time.monotonic()+timeout
            while time.monotonic()<deadline:
                state=json.loads(api('state'))
                assert state['state'] in ('starting','running') and not state.get('warning'),state
                if state['state']=='running' and predicate(state):
                    return state
                time.sleep(.1)
            raise AssertionError(('timeout',state))

        ready=wait(lambda s:s.get('live') and s.get('lensMounted') and s.get('focusPosition')
                   and s.get('focal10')==180 and s.get('lensAF') is True,60)
        assert ready['lens']=='S-R1840' and ready['firmwareVersion']=='1.01.3288'
        assert ready['nativeStill'] and not ready['lensRetracted']
        assert ready["halfContact"]
        print("READY",ready['lens'],ready['firmwareVersion'],ready['focusPosition'],flush=True)
        yield api,wait,base
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=30)==0


def run(home):
    with camera(home) as (api,wait,base):
        # Keep AF out of the three-plate metering comparison.
        api('lens/af',b'0')
        wait(lambda s:s.get('lensAF') is False)
        results=[]
        for level in (210,110,48):
            print('Plate',level,flush=True)
            old=set(base.rglob('*.JPG'))
            api('scene/image',plate(level))
            wait(lambda s:s.get('live') and s.get('source')=='image')
            time.sleep(3)
            # Match the Studio gesture: hold the half-contact until the
            # ordinary full press has been queued, then release in all cases.
            api("shutter",b"1")
            try:
                time.sleep(.5)
                api("photo",b"")
            finally:
                api("shutter",b"0")
            wait(lambda s:set(base.rglob('*.JPG'))-old,120)
            path,=set(base.rglob('*.JPG'))-old
            assert path.read_bytes().endswith(b'\xff\xd9')
            # Qualify ISO: Sigma MakerNotes also contain an ISO field
            # that can be zero while both standard ExifIFD values agree.
            tags=json.loads(subprocess.check_output(['exiftool','-j','-n','-LensType','-LensModel',
                '-FocusSetting','-FocalLength','-ImageWidth','-ImageHeight','-ExposureProgram',
                '-FNumber','-ExifIFD:ISO','-ExifIFD:RecommendedExposureIndex',
                '-ExposureTime','-BrightnessValue','-ExifIFD:ExposureCompensation',path]))[0]
            del tags['SourceFile']
            print(path.name,level,tags,flush=True)
            results.append(tags)
            wait(lambda s:s.get('live'))
            time.sleep(2)
        for tags in results:
            assert tags['ExposureProgram']==2 and tags['LensType']==0x4016
            assert tags['ISO']==tags['RecommendedExposureIndex'] and tags['ISO']>0
            assert tags['ExposureCompensation']==0
            assert tags['FocalLength']==18 and tags['FocusSetting']=='MF'
            assert (tags['ImageWidth'],tags['ImageHeight'])==(6016,4012)
        ev=[math.log2(t['FNumber']**2*100/(t['ExposureTime']*t['ISO'])) for t in results]
        bv=[t['BrightnessValue'] for t in results]
        assert ev[0]>ev[1]>ev[2] and bv[0]>bv[1]>bv[2],(ev,bv)
        print('PASS P-mode EV100',*[round(value,2) for value in ev],flush=True)


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-meter-') as folder:
        run(Path(folder))
