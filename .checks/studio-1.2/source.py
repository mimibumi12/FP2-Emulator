from pathlib import Path
import tarfile,io,subprocess
base=Path(__file__).resolve().parent
original=base.parent/'packed.zwcrqG/qemu-10.2.0-fp2.tar.xz'
native=base.parents[1]/'FP2-VM/native'
replace={'qemu-10.2.0/hw/core/'+key:(native/key).read_bytes() for key in ['display.inc','peripherals.inc','fp2-board.c','sensor.inc','settings.inc']}
with (base/original.name).open('xb') as file,subprocess.Popen(['xz','-3','-T2','-c'],stdin=subprocess.PIPE,stdout=file) as xz:
 with tarfile.open(original,'r|xz') as old,tarfile.open(fileobj=xz.stdin,mode='w|') as updated:
  for entry in old:
   if entry.name in replace:
    data=replace.pop(entry.name)
    assert data==(native/'.build'/entry.name).read_bytes()
    entry.size=len(data)
    entry.pax_headers.pop('size',None)
    updated.addfile(entry,io.BytesIO(data))
   else:
    updated.addfile(entry,old.extractfile(entry) if entry.isfile() else None)
 xz.stdin.close()
 assert not replace and xz.wait()==0
