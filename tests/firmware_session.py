"""Exercise the Mac launcher's import pipe, the display protocol and real guest reboots."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parents[1]
BIN=ROOT/'.local/原厂资料/FP2_V101.BIN'
SOURCE=ROOT.parent/'FP2-Analysis/output/FP2_V101_完整提取/segments'


def check(home, runtime, executable):
    # A first 1002 scanout can precede publication of the scene. Require
    # the composited reference chart, with or without the blinking ISO.
    chart=('861fc6e418','8dc23a6917')
    # A Studio camera with the larger card saturates the guest's remaining
    # shot counter at 9999, both on native and disposable SD backings.
    camera_chart=('7572bfafb8','4b8c059eb4')
    if 'STUDIO_140 = True' in (runtime/'launcher.py').read_text():
        # Both 1.6.0 boards settle at ISO 500 on the reference chart.
        camera_chart=chart=('643cdd0045',)
    profile=home/'Library/Application Support/FP2 Studio/1002'
    source=home/'自定义测试版'/'segments'
    source.mkdir(parents=True)
    for name in ('1002.bin','2000.bin','3004.bin'):
        shutil.copyfile(SOURCE/name,source/name)
    with (source/'1002.bin').open('r+b') as f:
        f.seek(0xf493b8)
        assert f.read(15)=='撮影モード'.encode()
        f.seek(-15,1)
        f.write(b'FP2 STUDIO DEMO')
    proc=subprocess.Popen([executable,'-Bu',runtime/'launcher.py'],cwd=runtime,
                          env=dict(os.environ,HOME=str(home)),stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        line=proc.stdout.readline()
        assert line.startswith(b'FP2_PORT='),line
        url='http://127.0.0.1:'+str(int(line.split(b'=')[1]))
        def request(path,body=None,status=200):
            req=urllib.request.Request(url+'/api/'+path,body,{'Origin':url,'Content-Type':'text/plain'})
            try:
                with urllib.request.urlopen(req,timeout=20) as r:
                    assert r.status==status
                    meta=r.headers.get('X-FP2-State')
                    raw=r.read()
                    if meta:
                        assert len(raw)==1024*682*4
                        return json.loads(meta),raw
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                assert e.code==status,(e.code,e.read())
        def install(path):
            proc.stdin.write(json.dumps({'import':str(path)}).encode()+b'\n')
            proc.stdin.flush()
            line=proc.stdout.readline()
            assert line.startswith(b'FP2_IMPORT='),line
            return json.loads(line[11:])
        serial=0
        def wait(active,menu=None,icons=False):
            nonlocal serial
            end=time.monotonic()+40
            h=''
            while time.monotonic()<end:
                reply=request('display?after='+str(serial))
                info,pixels=reply if isinstance(reply,tuple) else (reply,None)
                assert info['firmware']==active and info['state'] in ('running','starting'),info
                assert 'warning' not in info,info
                if pixels:
                    serial=info['frame']
                    h=hashlib.sha256(pixels).hexdigest()[:10]
                    if icons:
                        if h=='2dd81af251':return h,pixels
                        continue
                    expected_chart=camera_chart if info.get('nativeStill') else chart
                    # The SD counter and blinking ISO also produce intermediate
                    # frames. Wait for the exact menu rather than any non-chart.
                    if menu and h!=menu:continue
                    if not menu and h not in expected_chart:continue
                    print(active[:8], 'MENU' if menu else 'boot',h,flush=True)
                    return h,pixels
            raise AssertionError((active,h))
        def exchange():
            nonlocal serial
            request('photo',b'')
            request('key',b'p',204)
            deadline=time.monotonic()+12
            while time.monotonic()<deadline:
                reply=request('display?after='+str(serial))
                info,pixels=reply if isinstance(reply,tuple) else (reply,None)
                assert not info.get('newPhotos') and not info.get('warning'),info
                if pixels:
                    serial=info['frame']
                    if info['playback'] and hashlib.sha256(pixels).hexdigest().startswith('d61b18c968'):
                        print('Verified import, SD exchange and original playback OK',flush=True)
                        break
            else:raise AssertionError('No updated picture from imported firmware')
        assert request('firmware')['active']=='builtin'
        assert 'error' in install(home)
        original=install(BIN)['item']
        assert not original['custom']
        # The standalone main from images/1002 is the second block payload.
        assert install(SOURCE.parent/'images/1002/01_main.bin')['item']==original
        split=SOURCE.parent/'resources/3004'
        assert install(split)['item']==original
        assert 'error' in install(SOURCE.parent/'images/0002/01_main.bin')
        main=source.parent/'01_main.bin'
        main.write_bytes((source/'1002.bin').read_bytes()[90144:17532048])
        demo=install(main)['item']
        assert install(source.parent)['item']==demo
        assert demo['changed']==['1002']
        assert len(request('firmware')['items'])==3
        expected_camera=camera_chart if request('state').get('nativeStill') else chart
        assert wait('builtin')[0] in expected_camera
        request('key',b'm',204)
        h,stock=wait('builtin','07575be14c')
        assert h=='07575be14c'
        if request('state').get('nativeStill'):
            # Return to live view before leaving the persistent camera.
            request('key',b'h',204)
            wait('builtin')
        request('firmware',b'../folder',400)
        request('firmware',b'f'*64,422)
        assert request('state')['firmware']=='builtin'
        target=demo['id']
        switched=request('firmware',target.encode())
        assert switched['state']=='starting' and switched['firmware']==target
        assert wait(target)[0] in chart
        request('key',b'm',204)
        h,changed=wait(target,'9372e83486')
        if '--capture' in sys.argv:
            import PIL.Image
            for label,frame in [('builtin',stock),('custom',changed)]:
                PIL.Image.frombytes('RGBA',(1024,682),frame,'raw','BGRA').save(ROOT/'.local/checks/studio-1.1'/(label+'.png'))
        assert changed!=stock, 'custom menu was not rendered'
        assert request('firmware')['active']==target
        request('key',b'h',204)
        wait(target)
        exchange()
        request('key',b'h',204)
        wait(target)
        request('key',b'm',204)
        assert wait(target,'9372e83486')[1]==changed
        request('key',b'lddoouro',204)
        wait(target,'1b1a38c505')
        # Flip a literal in a private copy of the first 3004 stream. The
        # change is visible only if 1002 reads the new eMMC icon bytes.
        icons=home/'3004'
        shutil.copytree(split,icons)
        with (icons/'part_1.bin').open('r+b') as f:
            f.seek(1)
            assert f.read(1)==b'\x86'
            f.seek(1)
            f.write(b'\x06')
        graphic=install(icons)['item']
        assert graphic['changed']==['3004']
        assert request('firmware',graphic['id'].encode())['state']=='starting'
        deadline=time.monotonic()+40
        while time.monotonic()<deadline:
            info=request('state')
            assert info['state'] in ('starting','running') and 'warning' not in info,info
            if info.get('live') and info['state']=='running':break
            time.sleep(.05)
        else:raise AssertionError('icon firmware failed to boot')
        request('key',b'm',204)
        assert wait(graphic['id'],icons=True)[1]!=stock
        print('Imported 3004 streams changed stock menu glyphs',flush=True)
        assert request('firmware',b'builtin')['state']=='starting'
        assert (profile/'Profiles'/target/'fp2-1002.settings').is_file()
        wait('builtin')
        request('key',b'm',204)
        assert wait('builtin','07575be14c')[1]==stock
        print('Custom menu, private settings and stock recovery OK',flush=True)
        if request('state').get('nativeStill'):
            request('key',b'h',204)
            wait('builtin')
        # A verified import of the stock BIN has the same SD monitor.
        assert request('firmware',original['id'].encode())['state']=='starting'
        wait(original['id'])
        exchange()
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=20)==0


if __name__=='__main__':
    runtime=ROOT/'src'
    executable=ROOT/'hardware/native/.venv/bin/python'
    if '--app' in sys.argv:
        app=Path(sys.argv[sys.argv.index('--app')+1]).resolve()/'Contents'
        runtime=app/'Resources/Runtime'
        executable=app/'MacOS/studio-python'
    with tempfile.TemporaryDirectory(prefix='fp2-firmware-') as d:
        subprocess.run([executable, runtime/'launcher.py', '--prepare', BIN],
                       cwd=runtime, env=dict(os.environ, HOME=d), check=True)
        check(Path(d),runtime,executable)
