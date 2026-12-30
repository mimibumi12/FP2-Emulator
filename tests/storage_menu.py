"""Run stock SYSTEM and playback storage selection with two isolated drives."""
from contextlib import closing
import hashlib
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from bridge import Session
from studio_card import CardError
import studio_image
from native_playback import same_photo, fixture


def check(vm):
    def wait(keys='',*,digest='',live=None,storage=None,photo=None,timeout=9):
        if photo:
            jpeg=photo.read_bytes()
            expected=studio_image.prepare(jpeg,preview=True)
        # The live flag can precede replacement of the SYSTEM menu frame.
        old_frame=vm.display()[0]['frame'] if keys and live else None
        if keys:
            assert vm.key(keys.encode())==204
        end=time.monotonic()+timeout
        seen=''
        while time.monotonic()<end:
            state,pixels=vm.display()
            assert state['state'] in ('starting','running') and not state.get('warning'),state
            if pixels and state['frame']!=old_frame:
                seen=hashlib.sha256(pixels).hexdigest()[:12]
                matches=not photo or (state['playback'] and same_photo(pixels,expected))
                if (matches and seen.startswith(digest) and (live is None or state['live']==live)
                        and (not storage or state['storage']==storage)):
                    if photo:
                        time.sleep(.5)
                        assert same_photo(vm.display()[1],expected)
                    print(keys or 'boot',state['storage'],seen,flush=True)
                    return
            time.sleep(.02)
        raise TimeoutError((keys,state,seen))

    def photograph(expected):
        item=vm.capture('photo')['item']
        path=vm.card.file(item['id'])
        assert path.is_file() and path.is_relative_to(expected),item
        return path

    vm.start()
    wait(live=True,storage='sd',timeout=45)
    photograph(vm.card.sd_root)
    vm.set_scene('image',fixture())
    sd=photograph(vm.card.sd_root)
    vm.set_scene('black')
    wait('mlddoouro',digest='1b1a38c505c4')  # Simplified Chinese
    wait('muullllddo',digest='7c4df8c5fb53')  # SYSTEM 1, 记录存储
    wait('do',storage='usb')
    wait('m',storage='usb',live=True)
    try:
        vm.capture('photo')
    except CardError as exc:
        assert 'USB' in str(exc),exc
    else:
        raise AssertionError('Unexpected capture to a missing USB device')
    wait('mouuo',digest='9ffe9e3ce998',storage='internal')
    wait('m',digest='1cb14b71b1ad',live=True,storage='internal')
    vm.set_scene('chart')
    internal=photograph(vm.card.internal_root)
    assert sd.name=='FP_00002.JPG' and internal.name=='FP_00003.JPG'
    vm.set_scene('black')
    vm.control('restart')  # boot from both libraries and the saved camera setting
    wait(live=True,storage='internal',timeout=45)
    wait('p',photo=internal)
    wait('LLL',digest='db0d56ebaa84',storage='internal')  # 内部存储, 1
    wait('D',digest='101dd2004028',storage='internal')  # SD卡, 2
    wait('RRR',photo=sd)
    wait('p',digest='1cb14b71b1ad',live=True,storage='internal')
    photograph(vm.card.internal_root)  # playback selection did not redirect recording
    assert len(vm.card.state()['items'])==2


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder, closing(Session(Path(folder))) as session:
        check(session)
