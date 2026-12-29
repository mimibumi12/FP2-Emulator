from pathlib import Path
import tarfile,io,subprocess
base=Path(__file__).resolve().parent
original=base.parent/'packed.zwcrqG/qemu-10.2.0-fp2.tar.xz'
native=base.parents[1]/'FP2-VM/native'
replace={'qemu-10.2.0/hw/core/'+key:(native/key).read_bytes() for key in ['display.inc','peripherals.inc','fp2-board.c','sensor.inc','settings.inc','idmac.inc','r2y.inc','rsz.inc']}
meson='qemu-10.2.0/hw/core/meson.build'
replace[meson]=(native/'.build'/meson).read_bytes()
sd='qemu-10.2.0/hw/sd/sd.c'
replace[sd]=(native/'.build'/sd).read_bytes()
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
  for key in ('jpeg.inc','vip.inc','touch.inc'):
   name='qemu-10.2.0/hw/core/'+key
   data=(native/key).read_bytes()
   assert data==(native/'.build'/name).read_bytes()
   entry=tarfile.TarInfo(name)
   entry.size=len(data)
   updated.addfile(entry,io.BytesIO(data))
 xz.stdin.close()
 assert not replace and xz.wait()==0
