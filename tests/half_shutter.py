"""Time real 1002 scanouts, including the transition out of PLAY."""
from contextlib import closing
from pathlib import Path
import tempfile
import time

from native_playback import Session, digest, press, wait

# The two stock STILL viewfinder frames, with the standard test chart.
def view(info,pixels):
    return info['live'] and digest(pixels) in ('861fc6e418','8dc23a6917')


def half(vm, label, menu=False):
    start=time.monotonic()
    press(vm,'h')
    first=None
    while time.monotonic()-start<3:
        state,pixels=vm.display()
        elapsed=time.monotonic()-start
        assert state['state']=='running' and not state.get('warning'),state
        # The guest clears the empty-card notice over a black background.
        if first is not None or label!='empty':
            assert digest(pixels)!='4b0e133df2','black scanout'
        if state['live'] and pixels[(340*1024+146)*4+2]>198 and first is None:
            first=elapsed
        if view(state,pixels):
            print(label,'chart',round(first,3),'complete',round(elapsed,3),flush=True)
            assert first<.75 and elapsed<(1 if menu else 1.95)
            return
        time.sleep(.012)
    raise TimeoutError((label,state))


with tempfile.TemporaryDirectory() as tmp, closing(Session(Path(tmp),chart=True)) as vm:
    vm.start()
    worker=vm.worker
    wait(vm,'boot',view,45)
    press(vm,'m')
    wait(vm,'SHOOT',lambda i,p: digest(p)=='07575be14c')
    time.sleep(.3)
    half(vm,'MENU',True)
    for index in range(3):
        time.sleep(.4)  # allow the physical half-press and release gap to finish
        if index==1:
            vm.capture('photo')
        press(vm,'p')
        target='d61b18c968' if index else 'caf83bdab0'
        wait(vm,'PLAY',lambda i,p: i['playback'] and digest(p)==target)
        time.sleep(.55)
        half(vm,'photo' if index else 'empty')
        assert vm.worker is worker and worker.poll() is None
        assert len(vm.card.state()['items'])==int(index>0)
