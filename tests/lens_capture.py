"""Local S-R1840 shutter and zoom regression. Requires the user's BIN, ZIP and ExifTool."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from lens_recognition import NATIVE, ROOT, SOURCE


def run(home, export):
    base=home/'Library/Application Support/FP2 Studio/1002'
    (base/'Original').mkdir(parents=True)
    shutil.copyfile(SOURCE/'FP2_V101.BIN',base/'Original/FP2_V101.BIN')
    proc=subprocess.Popen([NATIVE/'.venv/bin/python','-Bu',ROOT/'src/launcher.py','--local-studio'],
            env=dict(os.environ,HOME=str(home),TMPDIR=str(home),FP2_UPDATE_LAB='0'),
            stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        line=proc.stdout.readline()
        assert line.startswith(b'FP2_PORT='),line
        url='http://127.0.0.1:'+str(int(line.split(b'=')[1]))

        def api(route,body=None):
            req=Request(url+'/api/'+route,body,{'Origin':url,'Content-Type':'text/plain'})
            with urlopen(req,timeout=30) as response:
                return response.read()

        def wait(test, timeout=12):
            start=time.monotonic()
            while time.monotonic()-start<timeout:
                state=json.loads(api('state'))
                assert state['state'] in ('starting','running') and not state.get('warning'),state
                if state['state']=='running' and test(state):
                    return
                time.sleep(.065)
            raise AssertionError((state,hashlib.sha256(api('frame')).hexdigest()[:12]))

        wait(lambda s:s.get('live') and s.get('focal10')==180 and s.get('lensAF') is True,45)
        api('lens/af',b'0')
        wait(lambda s:s.get('lensAF') is False)
        for name,value in [('zoom',b'237'),('zoom',b'-1'),('zoom',b'1.0'),('af',b'2')]:
            try:
                api('lens/'+name,value)
            except HTTPError as e:
                assert e.code==400,e
            else:
                raise AssertionError('Invalid control accepted')
        # Hold the shutter time fixed at 1/15 s for the zoom and AF comparison.
        for key in 'mdollo':
            time.sleep(.8)
            previous=hashlib.sha256(api('frame')).digest()
            api('key',key.encode())
            wait(lambda s:hashlib.sha256(api('frame')).digest()!=previous)
        wait(lambda s:hashlib.sha256(api('frame')).hexdigest().startswith('5f093cb6f0'))
        time.sleep(.8)
        api('key',b'h')
        wait(lambda s:s.get('live'))
        photos=set()
        for index,focal,aperture,mode in [(0,18,4.5,'MF'),(236,40,6.3,'MF'),(0,18,4.5,'AF')]:
            api('lens/zoom',str(index).encode())
            wait(lambda s:s.get('zoomIndex')==index and s.get('focal10')==focal*10)
            if mode=='AF':
                api('lens/af',b'1')
                wait(lambda s:s.get('lensAF') is True)
            time.sleep(1)
            api('key',b'h')
            wait(lambda s:s.get('live'),25)
            time.sleep(1)
            api('photo',b'')
            try:
                wait(lambda s:set(base.rglob('*.JPG'))-photos,90 if mode=='AF' else 50)
            except AssertionError:
                if export:
                    for log in home.rglob('monitor.log'):
                        shutil.copyfile(log,export/'monitor.log')
                    (export/'timeout.bgra').write_bytes(api('frame'))
                raise
            path,=set(base.rglob('*.JPG'))-photos
            photos.add(path)
            tags=json.loads(subprocess.check_output(['exiftool','-j','-n','-LensType','-LensModel',
                '-FocusSetting','-AFMode','-FocalLength','-FNumber','-ImageWidth','-ImageHeight','-ExposureTime',path]))[0]
            del tags['SourceFile']
            print(path.name,tags,flush=True)
            assert tags['LensType']==0x4016 and tags['FocusSetting']==mode
            assert tags['LensModel'].strip()=='LUMIX S 18-40/F4.5-6.3'
            assert tags['FocalLength']==focal and abs(tags['FNumber']-aperture)<.1
            assert (tags['ImageWidth'],tags['ImageHeight'])==(6016,4012)
            assert path.read_bytes().endswith(b'\xff\xd9')
            if mode=='AF':
                assert subprocess.check_output(['exiftool','-s3','-AFMode',path]).strip()==b'AF-S'
            if export:
                suffix='-AFS' if mode=='AF' else ''
                with (export/f'S-R1840-{focal}mm{suffix}.JPG').open('xb') as out:
                    out.write(path.read_bytes())
            wait(lambda s:s.get('live'),30)
            time.sleep(2)
        assert len({hashlib.sha256(f.read_bytes()).digest() for f in photos})==3
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=25)==0


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--export',type=Path)
    args=parser.parse_args()
    if args.export:args.export.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='lens-capture-') as folder:
        run(Path(folder),args.export)
