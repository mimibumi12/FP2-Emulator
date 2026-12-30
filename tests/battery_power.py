"""Exercise power loss on an isolated Studio profile, never a user's camera."""
import os, sys, subprocess, tempfile, time, json
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError

root=Path(__file__).resolve().parents[1]
app=Path(sys.argv[1]).resolve()/'Contents' if len(sys.argv)>1 else None
runtime=app/'Resources/Runtime' if app else root/'src'
py=app/'MacOS/studio-python' if app else root/'hardware/native/.venv/bin/python'
with tempfile.TemporaryDirectory() as home:
    env=dict(os.environ,HOME=home)
    subprocess.run([py,runtime/'launcher.py','--prepare',root/'.local/原厂资料/FP2_V101.BIN'],env=env,check=True)
    proc=subprocess.Popen([py,'-Bu',runtime/'launcher.py'],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        origin='http://127.0.0.1:'+str(int(proc.stdout.readline().split(b'=')[1]))
        def api(path,data=None,expected=200):
            req=Request(origin+'/api/'+path,data,{'Origin':origin,'Content-Type':'text/plain'})
            try:
                response=urlopen(req,timeout=30)
            except HTTPError as e:
                response=e
            with response:
                raw=response.read()
                assert response.status==expected,(path,response.status,raw[:100])
                return json.loads(raw) if raw else {}
        def live():
            until=time.monotonic()+45
            while time.monotonic()<until:
                state=api('state')
                assert state['state'] in ('starting','running'),state
                if state.get('live') and state['state']=='running':return
                time.sleep(.1)
            raise AssertionError('No viewfinder')
        live()
        api('battery',b'1x',400)
        assert api('state')['state']=='running'
        for switch in (b'1',b'0'):
            if switch==b'0':assert api('stop',b'')['state']=='stopped'
            cut=api('battery',b'0'+switch)
            assert cut['state']=='stopped' and not cut['batteryPresent']
            assert cut['switchOn']==(switch==b'1')
            for op in ('start','restart'):api(op,b'',409)
            api('firmware',b'builtin',409)
            api('key',b'm',409)
            assert api('state')['state']=='stopped'
            boot=api('battery',b'1'+switch)
            if switch==b'0':
                assert boot['state']=='stopped'
                assert api('start',b'')['state']=='starting'
            else:assert boot['state']=='starting'
            live()
        print('PASS battery removal, blocked starts and cold boot for both switch positions')
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=30)==0
