"""Default USB device role. Verify EP0 arm and timeout with no host attached."""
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
        deadline=time.monotonic()+35
        while time.monotonic()<deadline:
            info,frame=vm.display()
            assert info['state']=='running' and not info.get('warning'),info
            log=monitor.read_text(errors='replace')
            if 'DWC3 EP0 stopped before SETUP' in log:
                break
            time.sleep(.08)
        assert 'DWC3 EP0 waiting for SETUP' in log
        assert 'DWC3 EP0 stopped before SETUP' in log.split('DWC3 EP0 waiting for SETUP',1)[1]
        assert 'FP2_POLL dwc3' not in log and live(info,frame)
