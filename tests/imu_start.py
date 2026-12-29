"""Check stock 1.01's SPI3 and TL4 startup sequence in a temporary VM."""
from contextlib import closing
from pathlib import Path
import tempfile

from native_playback import Session,live,wait


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder, closing(Session(Path(folder))) as vm:
        vm.start()
        wait(vm,'STILL',live,45)
        log=vm.screen.with_name('monitor.log').read_text(errors='replace')
        assert 'BANK spi3 W dd00028 4 1ff' in log
        # The default zero-filled controller used to report an already-running
        # core, skipping upload and the subsequent release sequence.
        for record in ('R df80004 4 1','W df80014 4 1','W df80004 4 0',
                       'W df80030 4 0','W df80014 4 0'):
            token='BANK tl4-control '+record
            assert token in log,record
            log=log.split(token,1)[1]
