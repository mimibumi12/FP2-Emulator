"""Relink the isolated 1002 boot board. Run board.sh first. Requires macOS."""
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import tempfile

base=Path(__file__).resolve().parent
src=base/'.build/qemu-10.2.0'
build=base/'.build/qbuild'
output=base/'.build/cold-qemu-system-aarch64'
units=('hw/core/fp2-board.c','hw/sd/sdhci.c','hw/sd/sd.c')
commands=subprocess.check_output(['ninja','-t','commands','qemu-system-aarch64'],
                                  cwd=build,text=True).splitlines()
with tempfile.TemporaryDirectory(prefix='cold-build-',dir=base/'.build') as folder:
    tmp=Path(folder)
    for item in (*units,'hw/core/peripherals.inc'):
        f=tmp/item
        f.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(src/item,f)
    subprocess.run(['patch','-p1','-i',base/'cold-qemu.patch'],cwd=tmp,check=True)
    objects={'libsystem.a.p/'+item.replace('/','_')+'.o':str(tmp/(Path(item).name+'.o')) for item in units}
    for raw in commands:
        if not any(obj in raw for obj in objects):
            continue
        cmd=shlex.split(raw)
        for i,arg in enumerate(cmd):
            for obj,target in objects.items():
                arg=arg.replace(obj,target)
            for item in units:
                if arg.endswith('/'+item):
                    arg=str(tmp/item)
            if arg=='qemu-system-aarch64-unsigned':
                arg=str(tmp/'cold')
            cmd[i]=arg
        if '-c' in cmd:
            cmd.append('-I'+str(src/('hw/core' if any('fp2-board.c' in arg for arg in cmd) else 'hw/sd')))
        else:
            cmd.extend(['-framework','CoreGraphics','-framework','ImageIO'])
        subprocess.run(cmd,cwd=build,check=True)
    subprocess.run(['codesign','-s','-',tmp/'cold'],check=True)
    os.replace(tmp/'cold',output)
print(output)
