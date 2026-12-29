"""Verify all eight stock 1.01 ratios using the chart's top spectrum edge."""
from contextlib import closing
from pathlib import Path
import struct
import tempfile
import time

from native_playback import Session, press, wait, digest

RATIOS=(1,1.25,1.3,1.33,1.5,1.6,1.65,1.8,2)
STEPS=(0,0x5000,0x5333,0x551e,0x6000,0x6666,0x6999,0x7333,0x8000)


def edge(pixels):
    # 286/2560 of the 3:2 chart. Avoid the stock controls and corner marks.
    return next((y for y in range(48,250) if pixels[4096*y+146*4+2]>180),0)


def select(vm,k,cine):
    if not k:
        press(vm,'Xmrrrrdddo' if cine else 'mrrrrddddo')
    else:
        press(vm,'r')
    expected=341-(341-286*682/2560)/RATIOS[k]
    rows=(900,720,692,676,600,562,544,500,450)[k] if cine else (1064,676,676,676,676,666,646,592,534)[k]
    top=round((1064-rows)*682/2128)
    def matches(info,p):
        if info['live'] or info['playback'] or abs(edge(p)-expected)>1.5:return False
        if top>60 and p[(top-4)*4096+75*4+2]!=0:return False
        return p[(top+4)*4096+75*4+2]>4
    wait(vm,('CINE' if cine else 'STILL')+' '+str(RATIOS[k]),matches)
    time.sleep(.22)


def check(tmp,cine):
    with closing(Session(tmp,chart=True)) as vm:
        vm.start()
        wait(vm,'boot',lambda i,p: i['live'] and edge(p)==77,45)
        for k in range(9):select(vm,k,cine)
        press(vm,'oh')
        def doubled(i,p):return i['live'] and abs(edge(p)-209)<=1 and vm.photo_step==(0 if cine else STEPS[8])
        wait(vm,'2x live',doubled)
        time.sleep(.55)
        if cine:return
        raw=vm.card.file(vm.capture('photo')['item']['id']).read_bytes()
        body=22+int.from_bytes(raw[22:24],'big')
        assert struct.unpack_from('>HH',raw,body+5)==(1620,3840)
        press(vm,'p')
        wait(vm,'2x guest JPEG',lambda i,p:i['playback'] and abs(edge(p)-208)<=2)
        time.sleep(.5)
        press(vm,'h')
        wait(vm,'2x return',doubled,1)
        until=time.monotonic()+1.6
        while time.monotonic()<until:
            info,p=vm.display()
            assert abs(edge(p)-209)<=1,(edge(p),digest(p))
            time.sleep(.012)
        vm.control('restart')
        wait(vm,'2x cold boot',doubled,45)
        press(vm,'m')
        wait(vm,'SHOOT 1',lambda i,p: digest(p)=='07575be14c')
        time.sleep(.45)
        press(vm,'rrrrddddo'+'l'*8+'oh')
        wait(vm,'OFF',lambda i,p:i['live'] and not vm.photo_step and edge(p)==77)
        raw=vm.card.file(vm.capture('photo')['item']['id']).read_bytes()
        body=22+int.from_bytes(raw[22:24],'big')
        assert struct.unpack_from('>HH',raw,body+5)==(2560,3840)


if __name__=='__main__':
    for cine in (False,True):
        with tempfile.TemporaryDirectory() as folder:check(Path(folder),cine)
