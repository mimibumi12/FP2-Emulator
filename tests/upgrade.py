"""Check 1.1 -> 1.2 in a temporary HOME using the two unpacked applications."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

@contextmanager
def run(app,home):
    root=Path(app).resolve()/'Contents'
    runtime=root/'Resources/Runtime'
    proc=subprocess.Popen([root/'MacOS/studio-python','-Bu',runtime/'launcher.py'],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=runtime,
                          env=dict(os.environ,HOME=str(home)))
    try:
        line=proc.stdout.readline()
        assert line.startswith(b'FP2_PORT='),line
        origin='http://127.0.0.1:'+line.split(b'=')[1].decode().strip()
        def api(path,data=None):
            req=Request(origin+'/api/'+path,data,{'Origin':origin,'Content-Type':'text/plain'})
            with urlopen(req,timeout=30) as r:
                body=r.read()
                if path.startswith(('frame','media/')):return body
                if body:return json.loads(body)
        def wait(target):
            deadline=time.monotonic()+35
            last=0
            while time.monotonic()<deadline:
                info=api('state?after='+str(last))
                assert info['state'] in ('starting','running') and 'warning' not in info,info
                if info['state']=='running' and info['frame']!=last:
                    last=info['frame']
                    if not target or hashlib.sha256(api('frame')).hexdigest().startswith(target):return
            raise AssertionError(target)
        wait(None)
        yield proc,api,wait
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=20)==0

with tempfile.TemporaryDirectory(prefix='studio-upgrade-') as folder:
    home=Path(folder)
    with run(sys.argv[1],home) as (proc,api,wait):
        path=Path(__file__).resolve().parents[1]/'.local/原厂资料/FP2_V101.BIN'
        proc.stdin.write(json.dumps({'import':str(path)}).encode()+b'\n')
        proc.stdin.flush()
        assert proc.stdout.readline().startswith(b'FP2_IMPORT=')
        library=api('firmware')['items']
        assert len(library)==2
        photo=api('photo',b'')['item']['id']
        data=api('media/'+photo)
        assert data.startswith(b'\xff\xd8')
        api('key',b'mlddoouro')
        wait('1b1a38c505')
        print('1.1 set Chinese, imported 1.01, captured a virtual photo',flush=True)
    app=Path(sys.argv[2]).resolve()/'Contents'
    subprocess.run([app/'MacOS/studio-python',app/'Resources/Runtime/launcher.py','--prepare',path],
                   env=dict(os.environ,HOME=folder),check=True)
    with run(sys.argv[2],home) as (_,api,wait):
        assert api('firmware')['items']==library
        assert api('card')['items'][0]['id']==photo
        assert api('media/'+photo)==data
        api('key',b'm')
        wait('bdbab4f34c')
        print('1.2 recovered Chinese guest menu, firmware list and byte-identical JPEG')
