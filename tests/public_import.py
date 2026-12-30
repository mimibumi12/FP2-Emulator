"""Run the packaged app backend twice in a fresh HOME with just one official BIN."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

app = Path(sys.argv[1]).resolve()/'Contents'
runtime = app/'Resources/Runtime'
python = app/'MacOS/studio-python'
source = Path(sys.argv[2]).resolve()
assert not any(p.suffix.lower() == '.bin' for p in app.rglob('*'))


def prepare(*args, ok):
    result = subprocess.run([python, runtime/'launcher.py', '--prepare', *args],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
                            cwd=runtime, env=env)
    assert result.returncode == (0 if ok else 1), result
    assert (result.stdout.strip() == b'OK') == ok, result
    assert not result.stderr, result.stderr


def boot_menu():
    proc = subprocess.Popen([python, '-Bu', runtime/'launcher.py'], cwd=runtime,
                            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        line = proc.stdout.readline()
        assert line.startswith(b'FP2_PORT='), line
        url = 'http://127.0.0.1:' + str(int(line.split(b'=')[1]))

        def call(path, body=None):
            req = Request(url+'/api/'+path, body, {'Origin': url, 'Content-Type': 'text/plain'})
            return urlopen(req, timeout=15)

        serial = 0
        sent = False
        deadline = time.monotonic()+40
        while time.monotonic() < deadline:
            with call('display?after='+str(serial)) as reply:
                pixels = reply.read()
                header = reply.headers.get('X-FP2-State')
                state = json.loads(header or pixels)
            assert state['state'] in ('running', 'starting') and 'warning' not in state, state
            if header:
                serial = state['frame']
                digest = hashlib.sha256(pixels).hexdigest()[:10]
                if sent and digest == '07575be14c':
                    print('Original FP2 menu', digest, flush=True)
                    return
                # The SD upgrade package changes only the remaining-shot
                # counter (x=902..950, y=9..42). Pin both full scanouts.
                chart=(('7572bfafb8','4b8c059eb4') if state.get('nativeStill')
                       else ('861fc6e418','8dc23a6917'))
                if not sent and digest in chart:
                    with call('key', b'm') as result:
                        assert result.status == 204
                    sent = True
        raise AssertionError('No stock FP2 menu')
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=20) == 0


with tempfile.TemporaryDirectory(prefix='fp2-bin-') as tmp:
    home = Path(tmp)
    env = dict(os.environ, HOME=tmp)
    base = home/'Library/Application Support/FP2 Studio/1002/Original'
    saved = base/'FP2_V101.BIN'
    prepare(ok=False)
    prepare(home, ok=False)
    bad = home/'损坏.bin'
    bad.write_bytes(b'bad')
    prepare(bad, ok=False)
    with bad.open('wb') as f:
        f.truncate(source.stat().st_size)
    prepare(bad, ok=False)
    assert not saved.exists()
    copy = home/'原厂 固件.bin'
    shutil.copyfile(source, copy)
    link = home/'link.bin'
    link.symlink_to(copy)
    prepare(link, ok=False)
    prepare(copy, ok=True)
    moved = copy.rename(home/'moved')
    assert list(base.iterdir()) == [saved] and saved.stat().st_mode & 0o777 == 0o400
    with source.open('rb') as a, saved.open('rb') as b:
        assert hashlib.file_digest(a, 'sha256').digest() == hashlib.file_digest(b, 'sha256').digest()
    boot_menu()
    prepare(bad, ok=False)
    prepare(ok=True)
    boot_menu()
    assert not list(home.rglob('segments'))
    saved.chmod(0o600)
    with saved.open('r+b') as f:
        f.seek(60000000)
        byte = f.read(1)[0]
        f.seek(-1, 1)
        f.write(bytes([byte ^ 1]))
    prepare(ok=False)
    prepare(source, ok=True)
    prepare(ok=True)
    assert list(base.iterdir()) == [saved]
    print('BIN only, two cold boots, bad inputs, independent restart and repair passed.')
