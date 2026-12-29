"""Exercise the 1002 TOUCHOB task with single-panel contacts in an isolated VM."""
from contextlib import closing
from pathlib import Path
import struct
import tempfile
import time

from native_playback import Session, digest, picture, press, seed, wait


def finger(vm,x=65535,y=65535):
    assert vm.touch(struct.pack('<HH',x,y))==204


def chart(info,pixels):
    return info['live'] and digest(pixels) in ('861fc6e418','8dc23a6917')


def focus(vm):
    # The tap and lift can arrive within a single TOUCHOB polling interval.
    finger(vm,250,342)
    finger(vm)
    def check_frame(target):
        return lambda i,p: not i['live'] and digest(p)==target
    wait(vm,'touch AF area (250,342)',check_frame('21896c9ab9'))
    time.sleep(.25)
    finger(vm,740,428)
    time.sleep(.11)
    finger(vm,620,180)
    wait(vm,'drag AF area (620,180)',check_frame('c06f96b7db'))
    finger(vm,430,218)
    wait(vm,'drag AF area (430,218)',check_frame('bcc43d5756'))
    finger(vm)
    time.sleep(.35)
    press(vm,'h')
    wait(vm,'half shutter',chart)
    time.sleep(.5)


def disabled(vm):
    # SYSTEM 2 > Touch Operation. Send the identical contact and let
    # the stock firmware decide whether to respond.
    for keys,target in [('mlddoouro','1b1a38c505'),('muulll','4b58c8758f'),
                        ('ddddo','19546443ad'),('do','10faf1104d')]:
        press(vm,keys)
        wait(vm,keys,lambda i,p: digest(p)==target)
    press(vm,'h')
    wait(vm,'touch operation disabled',chart)
    time.sleep(.5)
    finger(vm,250,342)
    finger(vm)
    end=time.monotonic()+1.25
    while time.monotonic()<end:
        info,pixels=vm.display()
        assert chart(info,pixels),(info,digest(pixels))
        time.sleep(.025)


def swipe(vm,refs):
    first,second=refs
    press(vm,'p')
    picture(vm,second)
    for steps,target in [((230,344,472,640,773),first),((810,680,400,210),second)]:
        for x in steps:
            finger(vm,x,326)
            time.sleep(.05)
        finger(vm)
        picture(vm,target)
    assert vm.screen.with_name('input').read_bytes()==b'p', 'gesture emitted a fake key'


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp, closing(Session(Path(tmp),chart=True)) as vm:
        vm.start()
        wait(vm,'boot',chart,45)
        worker=vm.worker
        focus(vm)
        disabled(vm)
        assert vm.worker is worker and worker.poll() is None
    with tempfile.TemporaryDirectory() as tmp, closing(Session(Path(tmp))) as vm:
        refs=seed(vm,Path(tmp))
        vm.start()
        wait(vm,'playback boot',lambda i,p:i['live'],45)
        swipe(vm,refs)
