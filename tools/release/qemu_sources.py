"""Supply the matching locally-built QEMU sources for the new Studio package."""
from pathlib import Path
import tarfile,io,subprocess,sys

root=Path(__file__).resolve().parents[2]
source=root/'.local/checks/fieldpack/qemu-10.2.0-fp2.tar.xz'
native=root/'hardware/native'
files=['hw/core/fp2-board.c','hw/core/phase.inc','hw/core/beep.inc','hw/core/af_trace.inc','hw/core/display.inc','hw/core/sensor.inc','hw/core/m20v-timer.inc','hw/core/usb.inc','hw/core/mailbox.inc','hw/core/lens.inc',
       'hw/core/dce.inc','hw/core/r2y.inc','hw/core/rsz.inc',
       'hw/core/rtc.inc','hw/core/peripherals.inc','hw/core/wire.inc',
       'hw/rx/wire.inc','hw/rx/rx-ports.inc','hw/rx/rx-clock.inc','hw/rx/rx-flash.inc',
       'target/rx/disas.c','target/rx/translate.c','util/qemu-timer.c']
target=Path(sys.argv[1])
# update-build.py --native applies the live polling change only on relink.
# Ship the clean timer source and the exact helper needed to reproduce it.
updates={'qemu-10.2.0/util/fp2-poll.inc':(native/'fp2-poll.inc').read_bytes()}
for file in files:
    name='qemu-10.2.0/'+file
    data=(native/'.build'/name).read_bytes()
    if file.endswith('.inc') and (native/Path(file).name).read_bytes()!=data:
        raise ValueError('Rebuild before packaging '+file)
    updates[name]=data

with target.open('xb') as dst, subprocess.Popen(['xz','-3','-T2','-c'],stdin=subprocess.PIPE,stdout=dst) as xz:
    with tarfile.open(source,'r|xz') as old, tarfile.open(fileobj=xz.stdin,mode='w|') as new:
        for entry in old:
            if entry.name in updates:
                data=updates.pop(entry.name)
                entry.size=len(data)
                entry.pax_headers.pop('size',None)
                new.addfile(entry,io.BytesIO(data))
            else:
                new.addfile(entry,old.extractfile(entry) if entry.isfile() else None)
        for name,data in updates.items():
            if not name.endswith(('rx-flash.inc','rtc.inc','usb.inc','lens.inc','phase.inc','beep.inc','af_trace.inc','fp2-poll.inc','m20v-timer.inc')):raise ValueError('missing '+name)
            entry=tarfile.TarInfo(name)
            entry.size=len(data)
            new.addfile(entry,io.BytesIO(data))
    xz.stdin.close()
    if xz.wait():raise RuntimeError('failed to compress sources')
