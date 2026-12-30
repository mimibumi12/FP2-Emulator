"""Measure Studio input-to-scanout latency with a temporary FP2 1.01 profile.

Run hardware/native/.venv/bin/python -B tests/latency.py from the project root.
Times include the worker pipe, QEMU input queue and original guest processing.
They exclude HTTP and the rendering of the 3D model.
"""
import hashlib
from pathlib import Path
from statistics import median
import sys
import tempfile
from time import monotonic as now, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from bridge import Session


STILL = ('d9a7ea3a96', 'e1f7d38f19')
MENU = ('07575be14c',)
DOWN = ('af5214c824',)
RIGHT = ('804f537b2e',)


def measure(session):
    start = now()
    session.start()
    while now() - start < 35:
        state = session.state()
        if state['state'] != 'starting':
            break
        sleep(.02)
    assert state['state'] == 'running' and 'warning' not in state, state
    print('cold ms', round((now()-start)*1000), flush=True)
    screen = session.screen
    ack = screen.with_name('studio.ack')

    def key(code, targets):
        # The board publishes complete frames by atomic rename. Look only
        # at fresh frames and require a pixel match, even on the return trip.
        previous = screen.stat().st_ino
        start = now()
        assert session.key(code.encode()) == 204
        taken = None
        digest = None
        while now() - start < 5:
            if taken is None and int.from_bytes(ack.read_bytes(), 'little') >= session.submitted:
                taken = now()
            current = screen.stat().st_ino
            if current != previous:
                frame = now()
                previous = current
                digest = hashlib.sha256(session.frame()[1]).hexdigest()[:10]
                if digest in targets and taken is not None:
                    return tuple(round(1000*t) for t in (taken-start, frame-taken, frame-start))
            sleep(.002)
        raise AssertionError((code, targets, digest, session.state()))

    print('first MENU ms', key('m', MENU), flush=True)
    print('medians in ms: queue, accepted to scanout, total', flush=True)
    for pair, target, interval in [('du', DOWN, .45), ('du', DOWN, 0),
                                   ('DU', DOWN, 0), ('RL', RIGHT, 0),
                                   ('mm', STILL, 0)]:
        sleep(.7)
        samples = []
        for i in range(8):
            if i and interval:
                sleep(interval)
            samples.append(key(pair[i%2], MENU if i%2 else target))
        # First event of each series has no previous input to queue behind.
        print(pair, 'spaced' if interval else 'continuous',
              list(map(median, zip(*samples[1:]))), flush=True)
    for pair, target in [('du', DOWN), ('DU', DOWN), ('RL', RIGHT)]:
        # Queue all commands before the first scanout. A matching final
        # screen alone cannot detect two lost events in opposite directions.
        sleep(.7)
        serial, _ = session.frame()
        assert session.key((pair*4).encode()) == 204
        expected = [target, MENU] * 4
        seen = []
        end = now()+6
        while now()<end and len(seen)<len(expected):
            current, data = session.frame()
            if current != serial:
                serial = current
                digest = hashlib.sha256(data).hexdigest()[:10]
                if digest in expected[len(seen)]:
                    seen.append(digest)
            sleep(.004)
        assert len(seen)==len(expected), (pair, seen)
        assert int.from_bytes(ack.read_bytes(), 'little') == session.submitted
        print(pair, len(seen), 'queued frames OK', flush=True)
    print('queued language change ms', key('lddoouro', ('1b1a38c505',)), flush=True)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-latency-') as folder:
        studio = Session(Path(folder))
        try:
            measure(studio)
        finally:
            studio.close()
