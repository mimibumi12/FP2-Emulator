"""Default USB device role. Verify EP0 arm and disconnect with no host attached."""
from contextlib import closing
from pathlib import Path
import tempfile
import time

from native_playback import Session,live,wait


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder, closing(Session(Path(folder))) as vm:
        vm.start()
        wait(vm,'STILL',live,45)
        monitor=vm.screen.with_name('monitor.log')
        # The idle controller no longer reports VBUS by default. Simulate
        # a powered cable without data lines: let the PD controller see
        # the plug, then leave only the host end of the virtual link open.
        # The last word of FP2Wire (wire.inc) is outside both guest RAMs.
        assert not vm.display()[0]['usbReader']
        assert 'DWC3 EP0 waiting for SETUP' not in monitor.read_text(errors='replace')
        with vm.screen.with_name('wires').open('r+b',buffering=0) as wires:
            vm.usb_contact(2,True)
            deadline=time.monotonic()+2
            while True:
                wires.seek(24*4)
                if wires.read(4)==b'\x01\0\0\0':
                    break
                assert time.monotonic()<deadline
                time.sleep(.001)
            wires.seek(24*4)
            wires.write(bytes(4))
        disconnected=False
        deadline=time.monotonic()+35
        while time.monotonic()<deadline:
            info,frame=vm.display()
            assert info['state']=='running' and not info.get('warning'),info
            assert not info['usbReader']
            log=monitor.read_text(errors='replace')
            # Without a host, 1.01 can keep waiting while VBUS is high.
            if not disconnected and 'DWC3 EP0 waiting for SETUP' in log:
                vm.usb_contact(2,False)
                disconnected=True
            if 'DWC3 EP0 stopped before SETUP' in log and live(info,frame):
                break
            time.sleep(.08)
        assert 'DWC3 EP0 waiting for SETUP' in log
        assert 'DWC3 EP0 stopped before SETUP' in log.split('DWC3 EP0 waiting for SETUP',1)[1]
        assert 'FP2_POLL dwc3' not in log and live(info,frame)
