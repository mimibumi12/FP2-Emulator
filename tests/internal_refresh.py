"""Compare a fixed eMMC replacement with a cold boot. Disposable media only.

This diagnostic does not inject keys into the application, change firmware
state, or alter any profile outside its own TemporaryDirectory.
"""
from contextlib import closing
from pathlib import Path
import ctypes
import os
import sys
import tempfile
import time

from native_playback import Session, digest, live, press, same_photo, wait
import studio_image
from studio_card import VirtualCard

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'hardware/native'))
import diagnose
from media import _populate
from settings import CameraSettings


def select_internal(profile):
    with closing(Session(profile)) as vm:
        vm.start()
        wait(vm,'initial viewfinder',live,45)
        for keys,expected in [('mlddoouro','1b1a38c505'),('muullllddo','7c4df8c5fb')]:
            press(vm,keys)
            wait(vm,'SYSTEM',lambda i,p: digest(p)==expected)
        press(vm,'uo')
        wait(vm,'record on eMMC',lambda i,p: i['storage']=='internal')
        press(vm,'m')
        wait(vm,'viewfinder',lambda i,p: i['live'] and i['storage']=='internal')


def run(profile,source,expected):
    class Viewer:
        studio=virtual_sd=True
        card_root=profile/'SD'
        result=None
        def __init__(self,temp):
            self.folder=temp
            self.settings=CameraSettings(temp,profile)
            (temp/'studio.ack').write_bytes(bytes(4))
            # Fail on non-APFS volumes rather than allocating a 64 GiB copy.
            replacement=temp/'replacement.img'
            clonefile=ctypes.CDLL(None,use_errno=True).clonefile
            if clonefile(os.fsencode(temp/'internal.img'),os.fsencode(replacement),0):
                err=ctypes.get_errno()
                raise OSError(err,os.strerror(err))
            _populate(replacement,source)
            self.deadline=time.monotonic()+45
            self.phase='boot'
        def save(self):
            pass
        def poll(self):
            time.sleep(.016)
            if Viewer.result or time.monotonic()>=self.deadline:
                return 0
        def sync_clocks(self,arm,rx):
            try:
                state=(self.folder/'scene.state').read_bytes()
                frame=(self.folder/'panel.bgra').read_bytes()
            except FileNotFoundError:
                return
            if len(frame)!=1024*682*4 or len(state)<4 or state[2]!=2:return
            now=time.monotonic()
            if self.phase=='boot' and state[1]:
                self.phase='ready'
                self.when=now+1
            elif self.phase=='ready' and now>=self.when:
                arm.stdin.write(b'eject -f internal\ninfo block\n')
                arm.stdin.flush()
                self.phase='empty'
            elif self.phase=='empty' and b'internal: [not inserted]' in (self.folder/'monitor.log').read_bytes():
                self.phase='reload'
                self.when=now+.6
            elif self.phase=='reload' and now>=self.when:
                arm.stdin.write(b'change internal replacement.img raw\ninfo block\n')
                arm.stdin.flush()
                self.phase='verify'
                self.when=now+2
            elif self.phase=='verify' and now>=self.when:
                assert b': replacement.img (raw)' in (self.folder/'monitor.log').read_bytes()
                with (self.folder/'input').open('ab') as fp:fp.write(b'p')
                self.phase='play'
                self.when=now+2
            elif self.phase=='play' and state[3] and now>=self.when:
                if same_photo(frame,expected):
                    Viewer.result='photo'
                elif digest(frame)=='251c219333':
                    Viewer.result='no photo'
    result=diagnose.check('1002','app','menu',live=Viewer)
    assert result['stop']=='timed sample' and Viewer.result,result['stop']
    print('After hot replacement:',Viewer.result,flush=True)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as directory:
        profile=Path(directory)
        select_internal(profile)
        with closing(VirtualCard(profile/'Fixture')) as fixture:
            image=profile/'chart.png'
            image.write_bytes(studio_image.prepare())
            source=fixture.file(fixture.photo(image)['id'])
            original=source.read_bytes()
            expected=studio_image.prepare(original,preview=True)
            run(profile,fixture.sd_root,expected)
            with closing(Session(profile)) as vm:
                vm.card.select('internal')
                vm.card.photo(image)
                vm.start()
                wait(vm,'cold boot',lambda i,p: i['live'] and i['storage']=='internal',45)
                press(vm,'p')
                wait(vm,'cold boot photo',lambda i,p: i['playback'] and same_photo(p,expected))
            assert source.read_bytes()==original
