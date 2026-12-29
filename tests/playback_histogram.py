"""Compare the stock 1002 detail graphs on two different decoded photographs."""
from contextlib import closing
from pathlib import Path
import tempfile
import time

from native_playback import Session, live, press, wait, seed


def graphs(pixels):
    # Ignore the border, EXIF and all labels. The graph area is in OSD6/7.
    return [b''.join(pixels[y*4096+824*4:y*4096+1000*4]
                     for y in range(top,top+102)) for top in (117,245,373,501)]


def check(vm,folder):
    seed(vm,folder)
    vm.start()
    wait(vm,'cold boot',live,45)
    press(vm,'p')
    wait(vm,'single',lambda i,p: i['playback'] and p[341*4096+720*4+1]>230)
    time.sleep(.6)
    press(vm,'i')
    wait(vm,'file info',lambda i,p: p[:42*4096:4].count(255)>80)
    time.sleep(.6)
    press(vm,'i')
    def detail(info,p):
        return (info['playback'] and p[113*4096+821*4:113*4096+822*4]==b'\xff'*4 and
                all(max(g[0::4]+g[1::4]+g[2::4])>170 for g in graphs(p)))
    wait(vm,'detail',detail)
    time.sleep(.65)
    first=graphs(vm.display()[1])
    press(vm,'l')
    wait(vm,'different luminance and RGB',lambda i,p: detail(i,p) and
         all(a!=b for a,b in zip(first,graphs(p))))
    time.sleep(.65)
    second=graphs(vm.display()[1])
    assert all(a!=b for a,b in zip(first,second))
    press(vm,'r')
    wait(vm,'restored graphs',lambda i,p: detail(i,p) and graphs(p)==first)
    press(vm,'p')
    wait(vm,'back to camera',live)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp, closing(Session(Path(tmp))) as vm:
        check(vm,Path(tmp))
