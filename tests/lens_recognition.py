"""Run the local or packaged launcher on a disposable 1.01 disk. No .plf on the SD card."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile
import tempfile
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'hardware/native'
SOURCE = ROOT/'.local/原厂资料'


def import_lens(home, command, env):
    target=home/'Library/Application Support/FP2 Studio/1002/Lens/4016V020.plf'
    source=SOURCE/'S-R1840V020.zip'
    with zipfile.ZipFile(source) as z:
        data=z.read('4016V020.plf')
    proc=subprocess.Popen(command,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        assert proc.stdout.readline().startswith(b'FP2_PORT=')
        def send(path):
            proc.stdin.write(json.dumps({'import':str(path)}).encode()+b'\n')
            proc.stdin.flush()
            result=proc.stdout.readline()
            assert result.startswith(b'FP2_IMPORT='),result
            return json.loads(result.split(b'=',1)[1])
        bad=home/'bad.zip'
        bad.write_bytes(b'bad')
        assert 'error' in send(bad) and not target.exists()
        assert send(source)=={'lens':'S-R1840'} and target.read_bytes()==data
        copy=home/'4016V020.plf'
        copy.write_bytes(data[:-1]+bytes([data[-1]^1]))
        assert 'error' in send(copy) and target.read_bytes()==data
        copy.write_bytes(data)
        assert send(copy)=={'lens':'S-R1840'} and target.read_bytes()==data
        print('PASS ZIP, PLF, invalid files and preservation of the verified import',flush=True)
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=30)==0


def test(home,app=None):
    original = home/'Library/Application Support/FP2 Studio/1002/Original'
    original.mkdir(parents=True)
    shutil.copyfile(SOURCE/'FP2_V101.BIN', original/'FP2_V101.BIN')
    env = dict(os.environ, HOME=str(home), TMPDIR=str(home), FP2_UPDATE_LAB='0')
    command=[NATIVE/'.venv/bin/python','-Bu',ROOT/'src/launcher.py','--local-studio']
    if app:
        contents=app.resolve()/'Contents'
        command=[contents/'MacOS/studio-python','-Bu',contents/'Resources/Runtime/launcher.py']
        import_lens(home,command,env)
    proc = subprocess.Popen(command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        line = proc.stdout.readline()
        assert line.startswith(b'FP2_PORT='), line
        host = 'http://127.0.0.1:' + str(int(line.split(b'=')[1]))

        def request(route, body=None):
            headers = {'Origin':host, 'Content-Type':'text/plain'}
            with urlopen(Request(host+route, body, headers), timeout=30) as response:
                return response.read()

        def wait(target, timeout=8):
            end = time.monotonic()+timeout
            frame = digest = None
            while time.monotonic()<end:
                state = json.loads(request('/api/state'))
                assert state['state'] in ('starting','running') and not state.get('warning'), state
                if state['state']=='running' and state['frame']!=frame:
                    frame = state['frame']
                    assert state['lens']=='S-R1840' and state['firmwareVersion']=='1.01.3288'
                    if target=='live' and state['live']:
                        return
                    digest = hashlib.sha256(request('/api/frame')).hexdigest()
                    if digest.startswith(target):
                        return
                time.sleep(.05)
            raise AssertionError((target, digest, state))

        assert request('/lens/S-R1840.glb')==(ROOT/'lens/S-R1840.glb').read_bytes()
        wait('live', 45)
        # Hash the actual camera LCD, independently of the Studio lens metadata.
        # Fresh Japanese profile -> Chinese -> SYSTEM 5 -> Firmware Update -> Lens.
        for keys, expected in [
            ('ml','e7a3d5cf70'), ('dd','1c6d4fb467'), ('o','839037a07f'),
            ('o','35a1e2af5d'), ('u','93d9a6b2aa'), ('r','999886c536'),
            ('o','1b1a38c505'), ('mdd','6f13f1ba0a'), ('o','8a88f3c0c1'),
            ('d','118c0d529c'), ('o','32e9ed6285b64919')
        ]:
            time.sleep(.55)
            request('/api/key',keys.encode())
            wait(expected)
        request('/api/restart', b'')
        wait('live', 45)
        print('PASS restarted with lens')
        print('PASS camera LCD: LUMIX S 18-40/F4.5-6.3, 2.0', flush=True)
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=30)==0


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-lens-') as home:
        test(Path(home),Path(sys.argv[2]) if sys.argv[1:2]==['--app'] else None)
