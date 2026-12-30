"""Relink the isolated 1002 SD update board. Run board.sh first. Requires macOS."""
from pathlib import Path
import os
import shlex
import sys
import shutil
import subprocess
import tempfile

base=Path(__file__).resolve().parent
src=base/'.build/qemu-10.2.0'
build=base/'.build/qbuild'
native='--native' in sys.argv[1:]
output=base/'.build'/('native-update-qemu-system-aarch64' if native else 'update-qemu-system-aarch64')
still=base.parents[1]/'experiments/native_still'
jpeg=Path('/opt/homebrew/opt/jpeg-turbo')
units=('hw/core/fp2-board.c','hw/sd/sd.c','hw/sd/sdhci.c')
commands=subprocess.check_output(['ninja','-t','commands','qemu-system-aarch64'],
                                  cwd=build,text=True).splitlines()
with tempfile.TemporaryDirectory(prefix='update-build-',dir=base/'.build') as folder:
    tmp=Path(folder)
    for item in (*units,'hw/core/peripherals.inc','hw/core/settings.inc'):
        f=tmp/item
        f.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(src/item,f)
    shutil.copyfile(base/'im_raw.inc',tmp/'hw/core/im_raw.inc')
    subprocess.run(['patch','-p1','-i',base/'update-qemu.patch'],cwd=tmp,check=True)
    if native:
        core=tmp/'hw/core'
        for name in ('idmac.inc','sensor.inc','rsz.inc','r2y.inc','jpeg.inc','display.inc'):
            shutil.copyfile(src/'hw/core'/name,core/name)
        for inc in still.glob('*.inc'):
            shutil.copyfile(inc,core/inc.name)
        subprocess.run(['patch','-p1','-i',still/'board.patch'],cwd=core,check=True)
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
                arg=str(tmp/'update')
            cmd[i]=arg
        if '-c' in cmd:
            if native:cmd.append('-I'+str(jpeg/'include'))
            cmd.append('-I'+str(src/('hw/core' if any('fp2-board.c' in arg for arg in cmd) else 'hw/sd')))
        else:
            if native:cmd.append(str(jpeg/'lib/libturbojpeg.a'))
            cmd.extend(['-framework','CoreGraphics','-framework','ImageIO'])
        subprocess.run(cmd,cwd=build,check=True)
    subprocess.run(['codesign','-s','-',tmp/'update'],check=True)
    os.replace(tmp/'update',output)
print(output)
