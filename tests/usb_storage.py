"""Isolated 1.01 USB host experiment, never attaches a physical device.

A stock SYSTEM setting selects USB before the second boot. Only the USB
fixture has a photo. Verify real playback, then report whether it survives
a prolonged session. Run with hardware/native/.venv/bin/python.
"""
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import time

from native_playback import Session, digest, live, press, same_photo, wait
import studio_image
from studio_card import VirtualCard

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'hardware/native'))
from diagnose import check
from settings import CameraSettings


def select_usb(profile):
    with closing(Session(profile)) as vm:
        vm.start()
        wait(vm,'initial viewfinder',live,45)
        for keys,expected in [('mlddoouro','1b1a38c505'),('muullllddo','7c4df8c5fb')]:
            press(vm,keys)
            wait(vm,'SYSTEM',lambda i,p: digest(p)==expected)
        press(vm,'do')
        wait(vm,'record on USB',lambda i,p: i['storage']=='usb')
        press(vm,'m')
        wait(vm,'USB with no disk',lambda i,p: i['live'] and i['storage']=='usb')


def run(profile,ssd,expected):
    class Viewer:
        studio=virtual_sd=True
        card_root=profile/'SD'
        ssd_root=ssd
        photo=False
        info=False
        disconnected=False
        def __init__(self,temp):
            self.folder=temp
            self.path=temp/'panel.bgra'
            self.settings=CameraSettings(temp,profile)
            (temp/'studio.ack').write_bytes(bytes(4))
            self.deadline=time.monotonic()+45
            self.stamp=None
            self.requested=False
            self.start=time.monotonic()
        def save(self):
            pass
        def poll(self):
            time.sleep(.016)
            if time.monotonic()>=self.deadline:
                return 0
            try:
                stamp=self.path.stat().st_mtime_ns
                if self.stamp==stamp:return
                frame=self.path.read_bytes()
                state=(self.folder/'scene.state').read_bytes()
            except FileNotFoundError:
                return
            if len(frame)!=1024*682*4 or len(state)<4:return
            self.stamp=stamp
            code=digest(frame)
            print(round(time.monotonic()-self.start,2),code,flush=True)
            if state[2]!=1:return
            if not self.requested and code in ('571e78c735','dd1d3d1946'):
                self.requested=True
                with (self.folder/'input').open('ab') as fp:fp.write(b'p')
            elif state[3] and same_photo(frame,expected):
                if not Viewer.photo:
                    Viewer.photo=True
                    self.deadline=time.monotonic()+60
                    with (self.folder/'input').open('ab') as fp:fp.write(b'i')
                if frame[:42*4096:4].count(255)>80:
                    Viewer.info=True
            elif self.requested and code=='c4cbc4f3d8':
                Viewer.disconnected=True
                return 0
    result=check('1002','app','menu',live=Viewer)
    assert result['stop']=='timed sample',result['stop']
    assert Viewer.photo and Viewer.info, 'USB JPEG or DISPLAY overlay missing'
    print('USB playback and DISPLAY passed.',
          'Stock firmware disconnected the USB drive.' if Viewer.disconnected else
          'No disconnect screen observed during 60 seconds.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as directory:
        profile=Path(directory)
        select_usb(profile)
        with closing(VirtualCard(profile/'Fixture')) as fixture:
            image=profile/'chart.png'
            image.write_bytes(studio_image.prepare())
            item=fixture.photo(image)
            original=fixture.file(item['id']).read_bytes()
            run(profile,fixture.sd_root,studio_image.prepare(original,preview=True))
            assert fixture.file(item['id']).read_bytes()==original
