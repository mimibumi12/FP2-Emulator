"""Exercise burst input against an isolated stock 1.01 guest.

Run hardware/native/.venv/bin/python -B tests/keys.py from the experiment.
The reference images come from the original 1.01 scanout at shift=3.
"""
from contextlib import closing
import hashlib
from pathlib import Path
import sys
import tempfile
from time import monotonic, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from bridge import Session

MENU = '07575be14c'
ROW = ['af5214c824', '474ac268e5', 'af5214c824', MENU]
PAGE = ['804f537b2e', 'ab095c3fcb', '804f537b2e', MENU]
MODE = [ROW[0], 'bdc4c98f73', ROW[0], MENU]
LANG = ['e7a3d5cf70', 'e602e7ffd0', '1c6d4fb467', '839037a07f',
        '35a1e2af5d', '93d9a6b2aa', '999886c536', '1b1a38c505']


def test(vm):
    vm.start()
    start = monotonic()
    while monotonic()-start < 40:
        info = vm.state()
        assert info['state'] in ('starting', 'running') and not info.get('warning'), info
        if info['state']=='running':
            break
        sleep(.02)
    assert info['state']=='running'
    ack = vm.screen.with_name('studio.ack')
    previous = vm.frame()[0]
    pid = vm.worker.pid

    def burst(keys, expected):
        nonlocal previous
        assert len(keys)==len(expected)
        start = monotonic()
        assert vm.key(keys.encode()) == 204
        observed = []
        times = []
        while monotonic()-start < max(4, len(keys)*.85):
            current, pixels = vm.frame()
            if previous != current:
                previous = current
                digest = hashlib.sha256(pixels).hexdigest()[:10]
                if digest == expected[len(times)]:
                    times.append(round(1000*(monotonic()-start)))
                observed.append(digest)
                if len(times) == len(expected):
                    break
            sleep(.002)
        accepted = int.from_bytes(ack.read_bytes(), 'little')
        assert vm.worker.pid == pid and accepted == vm.submitted, (keys, accepted, vm.submitted)
        assert len(times)==len(expected), (keys, expected, observed, times)
        print(keys, len(times), 'frames matched at ms', times, flush=True)

    burst('m', [MENU])
    burst('dduudduu', ROW*2)
    burst('DDUUDDUU', ROW*2)
    burst('RRLLRRLL', PAGE*2)
    burst('rrllrrll', PAGE*2)
    burst('domudomu', MODE*2)
    burst('lddoouro', LANG)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-keys-') as profile:
        with closing(Session(Path(profile))) as vm:
            test(vm)
