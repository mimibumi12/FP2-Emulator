"""Exercise 1002's own playback, file selection and PLAY menu in a private VM."""
from contextlib import closing
import hashlib
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from bridge import Session
import studio_image
from image_source import fixture


def digest(pixels):
    return hashlib.sha256(pixels).hexdigest()[:10]


def wait(vm, label, expected, timeout=10):
    start=time.monotonic()
    last=None
    while time.monotonic()-start<timeout:
        info,pixels=vm.display()
        assert info['state'] in ('starting','running') and not info.get('warning'),info
        if pixels and last!=(info['frame'],info['playback'],info['live']):
            last=info['frame'],info['playback'],info['live']
            if expected(info,pixels):
                print(label,digest(pixels),round(time.monotonic()-start,2),'s',flush=True)
                return pixels
        time.sleep(.018)
    raise AssertionError((label,info,digest(pixels) if pixels else None))


def press(vm,key):
    assert vm.key(key.encode())==204


def live(info,pixels):
    return info['live'] and not info['playback'] and digest(pixels) in (
        'd9a7ea3a96','e1f7d38f19')


def menu(vm):
    # Reference BGRA digests of the guest's Japanese PLAY tab and first row.
    press(vm,'m')
    wait(vm,'PLAY',lambda i,p: not i['playback'] and digest(p)=='c1a59ce2ab')
    press(vm,'d')
    wait(vm,'PLAY first row',lambda i,p: digest(p)=='ecaa2158a1')
    press(vm,'m')


def no_media(vm):
    def empty(info,pixels):
        return info['playback'] and digest(pixels)=='caf83bdab0'
    press(vm,'p')
    wait(vm,'empty',empty)
    menu(vm)
    wait(vm,'back to empty',empty)
    press(vm,'p')
    wait(vm,'return to camera',live)


def seed(vm,folder):
    vm.card.photo()  # legacy JPEG without the 1.01 EXIF layout
    reference=[]
    for index,data in enumerate((None,fixture())):
        png=folder/f'scene-{index}.png'
        png.write_bytes(studio_image.prepare(data))
        item=vm.card.photo(png)
        jpeg=vm.card.file(item['id']).read_bytes()
        reference.append((item['name'],studio_image.prepare(jpeg,preview=True)))
    return reference


def same_photo(pixels,lcd):
    # Test the decoded picture after both rounds of chroma subsampling,
    # firmware-directed scaling and the LCD crop. Avoid edges and metadata.
    for y in (152,228,340,420):
        for x in (168,300,448,580,724,855):
            pos=4*(y*1024+x)
            if any(abs(a-b)>10 for a,b in zip(pixels[pos:pos+3],lcd[pos:pos+3])):
                return False
    return True


def picture(vm,ref,overlay=False,expected_frame=None):
    name,lcd=ref
    def matches(info,pixels):
        if not info['playback'] or not same_photo(pixels,lcd):return False
        # The resolution and filename are drawn in white along the top.
        if (pixels[:42*4096:4].count(255)>80)!=overlay:return False
        return not expected_frame or pixels==expected_frame
    wait(vm,name+(' DISPLAY' if overlay else ''),matches)
    # The first frame can be the embedded preview. Wait for the main pass
    # before sending the next key or comparing a restored frame.
    time.sleep(.5)
    return wait(vm,'full image',matches)


def two_photos(vm,ref):
    first,second=ref
    press(vm,'p')
    picture(vm,second)
    press(vm,'i')
    overlay=picture(vm,second,True)
    press(vm,'l')
    picture(vm,first,True)
    press(vm,'l')
    # A file rejected before a JPEG request must not retain the last photo.
    wait(vm,'unsupported file',lambda i,p: i['playback'] and digest(p)=='c1db782412')
    press(vm,'r')
    picture(vm,first,True)
    press(vm,'r')
    picture(vm,second,True,overlay)
    menu(vm)
    picture(vm,second,True,overlay)
    press(vm,'p')
    wait(vm,'return after menu',live)
    # Repeated exits use different high-DDR destinations on channel 0.
    for _ in range(2):
        press(vm,'p')
        picture(vm,second,True,overlay)
        press(vm,'p')
        wait(vm,'return again',live)


if __name__=='__main__':
    for populated in (False,True):
        with tempfile.TemporaryDirectory(prefix='fp2-native-play-') as tmp:
            folder=Path(tmp)
            with closing(Session(folder)) as vm:
                if populated:reference=seed(vm,folder)
                vm.start()
                worker=vm.worker
                wait(vm,'cold boot',live,45)
                if populated:two_photos(vm,reference)
                else:no_media(vm)
                assert vm.worker is worker and worker.poll() is None
