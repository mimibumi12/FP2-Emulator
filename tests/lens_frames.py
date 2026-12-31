"""Check FP2 1.01.3288 DISP focus marks on a disposable 1002 Studio panel."""
import argparse
import struct
import tempfile
import time
from pathlib import Path

from lens_meter import camera


def outlines(pixels):
    """Find the sampled 18 x 18 hollow borders with 2 px outer strokes.

    A colour count alone matches the chart, battery and exposure text.
    The camera chooses the locations and how many areas to indicate.
    """
    stride = 1024*4
    green, black = bytes.fromhex('66dd66ff'), bytes.fromhex('000000ff')
    edge = black*2 + green*18 + black*2
    row, column = black*22, black*2 + green*2
    cursor = 2*stride
    found = []
    while (start := pixels.find(edge, cursor, 680*stride)) >= 0:
        cursor = start + 4
        y, x = divmod(start//4, 1024)
        if start % 4 or x > 1002 or y > 662:
            continue
        if not all(pixels.startswith(row, start+i*stride) for i in (-2, -1, 18, 19)):
            continue
        if not all(pixels.startswith(edge, start+i*stride) for i in (1, 16, 17)):
            continue
        if all(pixels.startswith(column, start+i*stride) and
               pixels.startswith(green*2+black*2, start+i*stride+72) for i in range(2, 16)):
            found.append((x+2, y))
    return found


def run(home):
    with camera(home) as (api, wait, _):
        wait(lambda s: s['live'] and max(api('frame')[320*4096+450*4:320*4096+450*4+3]) > 60)
        for index, focal in ((0, 180), (236, 400)):
            api('lens/zoom', str(index).encode())
            wait(lambda s: s['zoomIndex'] == index and s['focal10'] == focal)
            time.sleep(2)
            assert not outlines(api('frame'))
            api('shutter', b'1')
            try:
                wait(lambda s: outlines(api('frame')), 30)
                marks = outlines(api('frame'))
                assert marks
                print('AF-S', focal/10, 'mm, guest focus areas', marks, flush=True)
                time.sleep(.3)
                assert outlines(api('frame')), 'indication disappeared while holding'
            finally:
                api('shutter', b'0')
            wait(lambda s: not outlines(api('frame')), 8)
        api('lens/af', b'0')
        wait(lambda s: not s['lensAF'])
        time.sleep(1)
        api('shutter', b'1')
        try:
            for _ in range(12):
                assert not outlines(api('frame')), 'spurious AF-S mark in MF'
                time.sleep(.1)
        finally:
            api('shutter', b'0')
        print('PASS release and manual focus')


def single(home):
    """Use the real Focus Area menu and touch panel to move the single point."""
    white = bytes.fromhex('ffffffff')
    green = bytes.fromhex('66dd66ff')
    red = bytes.fromhex('6666ffff')

    def border(pixels, x, y, colour):
        # Measured 50 x 50 frame around the even-aligned LCD coordinates.
        start = 4096*((y-26) & ~1) + 4*((x-26) & ~1)
        return (all(pixels.startswith(colour*50, start+i*4096)
                    for i in (0, 1, 2, 3, 46, 47, 48, 49))
                and all(pixels.startswith(colour*4, start+i*4096+j)
                        for i in range(4, 46) for j in (0, 46*4)))

    with camera(home) as (api, wait, _):
        wait(lambda s: s['live'] and max(api('frame')[320*4096+450*4:320*4096+450*4+3]) > 60)
        time.sleep(1.4)
        for key in 'mrrrdoddoLLLLLLL':
            api('key', key.encode())
            time.sleep(.6)
        for x, y in ((730, 483), (380, 341)):
            api('touch', struct.pack('<HH', x, y))
            time.sleep(.16)
            api('touch', b'\xff'*4)
            time.sleep(.45)
            api('key', b'o')
            time.sleep(.6)
            api('key', b'h')
            time.sleep(1.2)
            wait(lambda s: s['live'] and border(api('frame'), x, y, white), 10)
            print('Single point', x, y, 'white', flush=True)
            api('shutter', b'1')
            try:
                result = None

                def resolved(_):
                    nonlocal result
                    frame = api('frame')
                    result = next((c for c in (green, red) if border(frame, x, y, c)), None)
                    return result is not None

                wait(resolved, 30)
                if result == red:
                    wait(lambda s: not border(api('frame'), x, y, red), 3)
                    wait(lambda s: border(api('frame'), x, y, red), 3)
                print('AF-S', x, y, 'blinking red' if result == red else 'green', flush=True)
            finally:
                api('shutter', b'0')
            wait(lambda s: border(api('frame'), x, y, white), 6)
            time.sleep(.8)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--single', action='store_true', help='Exercise off-centre single-point output')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='fp2-box-') as folder:
        (single if args.single else run)(Path(folder))
