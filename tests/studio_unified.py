"""Isolated 1.3 upgrade, single-camera startup and 9:8 disk compatibility."""
import fcntl, hashlib, json, os, subprocess as sp, sys, tempfile, time
from pathlib import Path
from urllib.request import Request, urlopen
from contextlib import contextmanager

ROOT=Path(__file__).resolve().parents[1]
BIN=ROOT/'.local/原厂资料/FP2_V101.BIN'
old,app=[Path(a).resolve()/'Contents' for a in sys.argv[1:3]]

class Client:
    def __init__(self,proc):
        self.proc=proc
        line=proc.stdout.readline()
        assert line.startswith(b'FP2_PORT='),line
        self.port=int(line.split(b'=')[1])
    def api(self,key,data=None):
        origin='http://127.0.0.1:'+str(self.port)
        with urlopen(Request(origin+'/api/'+key,data,{'Origin':origin,'Content-Type':'text/plain'}),timeout=25) as r:
            body=r.read()
        if key=='frame' or key.startswith(('media/','sd/photo?file=')):return body
        return json.loads(body) if body else None
    def command(self,cmd):
        self.proc.stdin.write(json.dumps(cmd).encode()+b'\n')
        self.proc.stdin.flush()
        kind,body=self.proc.stdout.readline().split(b'=',1)
        assert kind==b'FP2_IMPORT'
        return json.loads(body)
    def wait(self,predicate):
        end=time.monotonic()+45
        while time.monotonic()<end:
            state=self.api('state')
            assert state['state'] in ('running','starting') and not state.get('warning'),state
            if state['state']=='running' and predicate(state):return state
            time.sleep(.1)
        raise AssertionError(state)
    def live(self):
        return self.wait(lambda s:s['live'])
    def menu(self,keys,target):
        self.api('key',keys.encode())
        self.wait(lambda s:hashlib.sha256(self.api('frame')).hexdigest().startswith(target))

@contextmanager
def run(bundle,home):
    proc=sp.Popen([bundle/'MacOS/studio-python','-Bu',bundle/'Resources/Runtime/launcher.py'],
                  env=dict(os.environ,HOME=str(home)),stdin=sp.PIPE,stdout=sp.PIPE)
    try:yield Client(proc)
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=25)==0

def test(home):
    base=home/'Library/Application Support/FP2 Studio/1002'
    lab=base/'Native3290'
    sp.run([old/'MacOS/studio-python',old/'Resources/Runtime/launcher.py','--prepare',BIN],
           env=dict(os.environ,HOME=str(home)),check=True)
    with run(old,home) as c:
        c.live()
        assert 'item' in c.command({'import':str(BIN)})
        library=c.api('firmware')['items']
        assert len(library)==2
        photo=c.api('photo',b'')['item']['id']
        raw=c.api('media/'+photo)
        assert raw.startswith(b'\xff\xd8')
        c.menu('mlddoouro','1b1a38c505')
        print('1.3.0 photo, library, Chinese settings ready')
    assert not lab.exists()
    def library_files():
        return {p.relative_to(base):hashlib.sha256(p.read_bytes()).digest()
                for p in (base/'Firmware').rglob('*') if p.is_file()}
    baseline=library_files()
    imported=Path('Firmware')/library[1]['id']
    assert set(baseline)=={imported/'manifest.json', imported/BIN.name},list(baseline)
    assert baseline[imported/BIN.name]==hashlib.sha256(BIN.read_bytes()).digest()
    expected=[dict(item,version='1.01',image='1002') for item in library]
    with run(app,home) as c:
        state=c.live()
        assert state['nativeStill'] and state['firmwareVersion']=='1.01.3288',state
        assert 'studioMode' not in state
        info=c.api('firmware')
        assert info['writable'] and info['active']=='builtin'
        expected[0].update(name='FP2 1.01.3288',version='1.01.3288',installed=True)
        assert info['items']==expected,info
        assert library_files()==baseline
        assert c.api('media/'+photo)==raw
        time.sleep(1.7)
        c.menu('m','bdbab4f34c')
        c.api('key',b'h')
        c.live()
        time.sleep(.8)
        c.api('key',b'p')
        c.wait(lambda s:s.get('playback'))
        time.sleep(1)
        h=hashlib.sha256(c.api('frame')).hexdigest()[:10]
        print('1.3 photo playback',h)
        assert h=='d61b18c968',h
        c.api('key',b'h')
        c.live()
        print('PASS original photo, firmware library, Chinese menu and in-camera playback')
        assert c.api('record',b'')['recording']
        time.sleep(1.2)
        movie=c.api('finish',b'')['item']['id']
        moviebytes=c.api('media/'+movie)
        assert b'ftyp' in moviebytes[:32]
        ids=[(lab/n).stat().st_ino for n in ('NativeSD256.img','System/emmc.img','Before3290/emmc.img')]
    with run(app,home) as c:
        c.live()
        assert c.api('media/'+movie)==moviebytes and c.api('media/'+photo)==raw
        assert ids==[(lab/n).stat().st_ino for n in ('NativeSD256.img','System/emmc.img','Before3290/emmc.img')]
        assert library_files()==baseline
        print('PASS restart retained eMMC, SD, JPEG, MOV, library and pre-update snapshot')


def existing(home):
    base=home/'Library/Application Support/FP2 Studio/1002'
    lab=base/'Native3290'
    sp.run([app/'MacOS/studio-python',app/'Resources/Runtime/launcher.py','--prepare',BIN],
           env=dict(os.environ,HOME=str(home)),check=True)
    prior=Path(sys.argv[3]).resolve()
    assert prior.is_relative_to(ROOT/'.local/checks') and prior.name=='Native3290'
    sp.run(['cp','-cR',prior,lab],check=True)
    media=[lab/'NativeSD.img',lab/'System/emmc.img',lab/'Before3290/emmc.img']
    ids=[p.stat().st_ino for p in media]
    original_time=media[0].stat().st_mtime_ns
    files=list((lab/'SD').rglob('*.JPG'))
    assert files
    saved=files[0].read_bytes()
    assert b'Sigma FP2 Ver1.01.3290' in saved
    # Studio exports to 1002/SD, unlike the older standalone 9:8 lab.
    # Use the exported MPF as the seed for the new physical card.
    target=base/'SD'/files[0].relative_to(lab/'SD')
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(saved)
    with (lab/'session.lock').open('ab') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with run(app,home) as c:
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                if c.api('state')['state']=='error':break
                time.sleep(.1)
            assert '9x8' in c.api('state')['error']
    with run(app,home) as c:
        state=c.wait(lambda s:s.get('nativeStill') and s['firmwareVersion'].startswith('1.01.3290'))
        assert 'studioMode' not in state and c.api('firmware')['writable']
        assert [p.stat().st_ino for p in media]==ids
        assert media[0].stat().st_mtime_ns==original_time
        assert (lab/'NativeSD256.img').stat().st_size==256<<30
        c.api('sd-contact',b'0')
        assert c.api('sd/photo?file='+target.relative_to(base/'SD').as_posix())==saved
        c.wait(lambda s:len(c.api('card')['items'])>0)
        assert any(c.api('media/'+i['id'])==saved for i in c.api('card')['items'])
        print('PASS existing 9:8 system, SD, original MPF bytes, profile lock and firmware import')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    for check in (test,existing):
        with tempfile.TemporaryDirectory(prefix='studio14-',dir='/private/tmp') as d:
            check(Path(d))
