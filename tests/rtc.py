"""Drive the 1.01 SYSTEM clock with keys, close Studio and read it back.

Use a disposable profile. Older builds either display dashes in the date
row or return to the date prompt after power is removed.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[1]


def is_local(app):
    return app==ROOT/'FP2 Studio.app' and not (app/'Contents/MacOS/studio-python').exists()


@contextmanager
def studio(app,home):
    local=is_local(app)
    runtime=ROOT/'src' if local else app/'Contents/Resources/Runtime'
    python=ROOT/'hardware/native/.venv/bin/python' if local else app/'Contents/MacOS/studio-python'
    cmd=[python,'-Bu',runtime/'launcher.py']
    env=dict(os.environ,HOME=str(home))
    subprocess.run(cmd+['--prepare',ROOT/'.local/原厂资料/FP2_V101.BIN'],env=env,check=True)
    if local:cmd.append('--local-studio')
    process=subprocess.Popen(cmd,cwd=runtime,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        origin='http://127.0.0.1:'+str(int(process.stdout.readline().split(b'=')[1]))
        def api(path,data=None):
            req=Request(origin+'/api/'+path,data,{'Origin':origin,'Content-Type':'text/plain'})
            with urlopen(req,timeout=25) as reply:
                raw=reply.read()
            return raw if path=='frame' or not raw else json.loads(raw)
        yield api
    finally:
        process.stdin.close()
        assert process.wait(timeout=20)==0


def live(api):
    limit=time.monotonic()+45
    while time.monotonic()<limit:
        state=api('state')
        if state.get('live') and state['state']=='running':
            time.sleep(.65)
            return
        assert state['state']!='error',state
        time.sleep(.1)
    raise AssertionError('Did not reach live view without a clock prompt')


def keys(api,sequence):
    api('key',sequence.encode())
    time.sleep(.7+.28*len(sequence))


def read_date(api):
    keys(api,'mldo')
    assert not api('state')['live']
    return api('frame')


def region(frame,x0,x1):
    assert len(frame)==1024*682*4
    return b''.join(frame[4*(y*1024+x0):4*(y*1024+x1)] for y in range(155,201))


def test(app,home):
    offset=home/'Library/Application Support/FP2 Studio/1002/fp2-rtc.offset'
    with studio(app,home) as api:
        live(api)
        original=read_date(api)
        keys(api,'o')
        keys(api,'u')
        keys(api,'o')
        edited=api('frame')
        assert region(edited,177,304)!=region(original,177,304)
        delta=int(offset.read_text())
        assert 364*86400 < delta < 367*86400,delta
        print('PASS stock clock advanced one year')
    if is_local(app):
        card=offset.parent/'Native3290/NativeSD256.img'
        inode=card.stat().st_ino
    with studio(app,home) as api:
        live(api)
        now=read_date(api)
        assert region(edited,177,304)==region(now,177,304)
        assert int(offset.read_text())==delta
        time.sleep(2.1)
        assert region(now,766,812)!=region(api('frame'),766,812)
        api('battery',b'01')
        api('battery',b'11')
        live(api)
        again=read_date(api)
        assert region(edited,177,304)==region(again,177,304)
        print('PASS clock survives process exit and battery removal, seconds keep ticking')
        if is_local(app):
            assert card.stat().st_ino==inode
            api('sd-contact',b'0')
            entries=api('sd')['entries']
            assert any(e['name']=='FP2_V101.BIN' and e.get('version')=='1.01.3288' for e in entries),entries
            print('PASS local SD retained the imported stock firmware across restarts')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-rtc-') as home:
        test(Path(sys.argv[1]).resolve(),Path(home))
