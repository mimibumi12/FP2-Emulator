"""Exercise the real Studio worker, loopback API and 1002/2000 display.
Run with hardware/native/.venv/bin/python -B tests/studio.py from the project.
Uses an isolated settings folder, never the app's user profile.
"""
import hashlib
import json
from pathlib import Path
import statistics
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'),str(ROOT/'hardware/native')]
from bridge import build_server, SCREEN_BYTES
from settings import NAME, decode


def test(profile):
    server = build_server(profile)
    url = f'http://127.0.0.1:{server.server_port}'
    def request(path, data=None, status=200):
        req = urllib.request.Request(url+'/api/'+path,data,{'Origin':url,'Content-Type':'text/plain'})
        try:
            with urllib.request.urlopen(req,timeout=15) as r:
                assert r.status==status
                return r.read()
        except urllib.error.HTTPError as exc:
            if status!=exc.code:
                raise
    def wait(targets, timeout=4):
        end=time.monotonic()+timeout
        serial=0
        h=None
        while time.monotonic()<end:
            info=json.loads(request(f'state?after={serial}'))
            assert info['state'] in ('starting','running') and 'warning' not in info, info
            if info['state']=='running' and info['frame']!=serial:
                serial=info['frame']
                raw=request('frame')
                assert len(raw)==SCREEN_BYTES
                h=hashlib.sha256(raw).hexdigest()[:10]
                if h in targets:
                    return h
        raise AssertionError((targets,h,info))
    def key(data,targets):
        t=time.monotonic()
        request('key',data.encode(),204)
        h=wait(targets)
        ms=round((time.monotonic()-t)*1000)
        print(data,h,ms,'ms',flush=True)
        return ms

    th=threading.Thread(target=server.serve_forever,args=(.05,),daemon=True)
    th.start()
    try:
        t=time.monotonic()
        server.session.start()
        request('key',b'm?',400)
        request('key',b'd'*25,400)
        still=('d9a7ea3a96','e1f7d38f19')
        cine=('b822a19e59','ccc1d6896a')
        menu='07575be14c'
        wait(still,35)
        print('cold',round(time.monotonic()-t,3),flush=True)
        key('m',menu)
        time.sleep(.38)
        ms=[]
        for c,h in [('d','af5214c824'),('u',menu),('D','af5214c824'),('U',menu),
                    ('R','804f537b2e'),('L',menu)]:
            ms.append(key(c,h))
            time.sleep(.25)
        print('median',statistics.median(ms),'ms',flush=True)
        assert json.loads(request('stop',b''))['state']=='stopped'
        request('key',b'm',409)
        request('frame',status=204)
        time.sleep(.4)
        t=time.monotonic()
        assert json.loads(request('start',b''))['state']=='running'
        wait(menu)
        print('resume',round((time.monotonic()-t)*1000),'ms',flush=True)
        for _ in range(2):
            key('m',still)
            key('m',menu)
        key('X',cine)
        key('m','189c5ba067')
        key('d','ca1451a193')
        if '--long' in sys.argv:
            # Missing live-view edges stopped the sensor after ~10s.
            # Repeated switches also exposed two independent queue stalls
            # on the 6th and 11th entry even with a running sensor.
            # Cycle the *same* VM; a fallback reboot is not a successful test.
            pid = server.session.worker.pid
            until=time.monotonic()+35
            cycles=0
            while cycles<18 or time.monotonic()<until:
                key('m',cine)
                time.sleep(.7)
                key('m','ca1451a193')
                key('u','189c5ba067')
                key('d','ca1451a193')
                assert server.session.worker.pid==pid
                cycles+=1
            print('CINE cycles',cycles)
        key('Y',still)
        key('m',menu)
        key('lddoouro','1b1a38c505')
        assert json.loads(request('restart',b''))['state']=='starting'
        assert decode((profile/NAME).read_bytes())[0x332c]==1
        wait(still,35)
        key('m','bdbab4f34c')
        key('d','f3da51e2c3')
        print('OK',flush=True)
    finally:
        server.shutdown()
        server.session.close()
        server.server_close()
        th.join()


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='studio-regression-') as folder:
        test(Path(folder))
