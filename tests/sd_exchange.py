"""A PLAY request after a capture must reach SDMONIT and the stock JPEG task."""
from contextlib import closing
from pathlib import Path
import tempfile
import time

from native_playback import Session, live, picture, press, same_photo, wait
import studio_image
from image_source import fixture


def capture(vm):
    item=vm.capture('photo')['item']
    path=vm.card.file(item['id'])
    raw=path.read_bytes()
    return item['name'],studio_image.prepare(raw,preview=True)


def playback(vm,keys,ref,overlay=False):
    directory=vm.screen.parent
    inode=(directory/'sd.img').stat().st_ino
    press(vm,keys)
    picture(vm,ref,overlay)
    assert (directory/'sd.state').read_bytes()==b'\x03'
    assert (directory/'sd.img').stat().st_ino!=inode
    assert (directory/'sd-cow.img').stat().st_size>0
    press(vm,'p')
    wait(vm,'return to live view',live)


def failed_copy(vm,previous):
    # Simulate failure before eject without editing a mounted disk.
    folder=vm.screen.parent
    inode=(folder/'sd.img').stat().st_ino
    (folder/'incoming'/'sd.img').touch(exist_ok=False)
    capture(vm)
    press(vm,'p')
    until=time.monotonic()+10
    while time.monotonic()<until:
        info,pixels=vm.display()
        if info.get('playback') and same_photo(pixels,previous[1]):
            assert 'SD' in info.get('warning',''),info
            assert (folder/'sd.img').stat().st_ino==inode
            assert len(vm.card.state()['items'])==4
            print('Copy failed before eject. Previous photo readable.',flush=True)
            return
        time.sleep(.02)
    raise TimeoutError(info)


def check(vm):
    vm.start()
    worker=vm.worker
    wait(vm,'cold boot',live,45)
    screen=vm.screen
    first=capture(vm)
    vm.set_scene('chart')
    second=capture(vm)
    assert first[1]!=second[1]
    vm.set_scene('black')
    playback(vm,'p',second)
    vm.set_scene('image',fixture())
    third=capture(vm)
    vm.set_scene('black')
    playback(vm,'pi',third,True)
    assert vm.screen==screen and vm.worker is worker and worker.poll() is None
    assert len(vm.card.state()['items'])==3
    assert screen.with_name('input').read_bytes()==b'pppip'
    failed_copy(vm,third)
    assert vm.worker is worker and worker.poll() is None


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder, closing(Session(Path(folder))) as vm:
        check(vm)
