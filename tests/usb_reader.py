"""Stock 1.01 USB-C reader, both media, with the electronic lens fitted."""
from contextlib import closing
from pathlib import Path
import tempfile
import time

from native_playback import Session, digest, press, wait
from studio_card import CardError


def denied(camera):
    assert not camera.display()[0]['usbReader']
    try:
        camera.sd_directory('')
    except CardError:
        return
    raise AssertionError('SD was exposed without a confirmed reader')


def lcd(camera, label, expected):
    wait(camera, label, lambda i,p: digest(p)==expected, 12)
    time.sleep(.45)


def test(profile):
    with closing(Session(profile,chart=True)) as camera:
        camera.lens_package=Path(__file__).resolve().parents[1]/'.local/原厂资料/S-R1840V020.zip'
        camera.start()
        wait(camera,'live',lambda i,p:i['live'],45)
        assert camera.lens=='S-R1840'
        time.sleep(.8)
        camera.usb_contact(1,True)
        time.sleep(.65)
        assert camera.display()[0]['live']
        denied(camera)
        camera.usb_contact(2,True)
        lcd(camera,'USB selection, SD','38b3d3738c')
        denied(camera)
        press(camera,'o')
        lcd(camera,'SD mass storage','36b202fff7')
        # The LCD can precede Linux configuration, with no extra frame.
        deadline=time.monotonic()+10
        while not camera.display()[0]['usbReader']:
            assert time.monotonic()<deadline,'No SD reader acknowledgement'
            time.sleep(.06)
        info=camera.sd_directory('')
        assert not info['writable'] and not info['exports']
        camera.usb_contact(2,False)
        denied(camera)
        wait(camera,'back to live',lambda i,p:i['live'] and digest(p)!='36b202fff7',12)
        time.sleep(.8)
        camera.usb_contact(2,True)
        lcd(camera,'replug','38b3d3738c')
        press(camera,'l')
        lcd(camera,'USB selection, internal','84bbacb0e1')
        press(camera,'o')
        lcd(camera,'internal mass storage','12d891bc1c')
        time.sleep(1)
        denied(camera)
        camera.usb_contact(2,False)
        camera.usb_contact(1,False)
        wait(camera,'both unplugged',lambda i,p:i['live'] and digest(p)!='12d891bc1c',12)
        denied(camera)


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-reader-') as folder:
        test(Path(folder))
