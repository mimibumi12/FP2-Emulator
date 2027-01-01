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
still=base.parents[1]/'tools/native_still'
jpeg=Path('/opt/homebrew/opt/jpeg-turbo')
units=('hw/core/fp2-board.c','hw/sd/sd.c','hw/sd/sdhci.c')
commands=subprocess.check_output(['ninja','-t','commands','qemu-system-aarch64'],
                                  cwd=build,text=True).splitlines()

def native_timer(tmp):
    # Build one private object ahead of the static archive. Never rewrite the
    # QEMU checkout, libqemuutil.a or its dependency files in the Ninja tree.
    unit='util/qemu-timer.c'
    obj='libqemuutil.a.p/util_qemu-timer.c.o'
    rule,=(raw for raw in commands if obj in raw and ' -c ' in raw and raw.endswith('/'+unit))
    text=(src/unit).read_text()
    entry='int qemu_poll_ns('
    fallback='return g_poll(fds, nfds, qemu_timeout_ns_to_ms(timeout));'
    if text.count(entry)!=1 or text.count(fallback)!=1:
        raise ValueError('Unexpected QEMU polling implementation')
    helper=base/'fp2-poll.inc'
    # Distributed source archives carry the helper next to qemu-timer.c.
    shutil.copyfile(helper if helper.is_file() else src/'util/fp2-poll.inc',tmp/helper.name)
    text=text.replace(entry,'#ifndef CONFIG_PPOLL\n#include "fp2-poll.inc"\n#endif\n\n'+entry)
    clock='return cpus_get_virtual_clock();'
    if text.count(clock)!=1:
        raise ValueError('Unexpected QEMU virtual clock implementation')
    text=text.replace(clock,'#ifndef CONFIG_PPOLL\n        return fp2_virtual_clock();\n#else\n        '+clock+'\n#endif')
    (tmp/'timer.c').write_text(text.replace(fallback,'return fp2_poll_ns(fds, nfds, timeout);'))
    target=str(tmp/'timer.o')
    cmd=[str(tmp/'timer.c') if arg.endswith('/'+unit) else arg.replace(obj,target)
         for arg in shlex.split(rule)]
    subprocess.run([*cmd,'-I'+str(src/'util')],cwd=build,check=True)
    return target

with tempfile.TemporaryDirectory(prefix='update-build-',dir=base/'.build') as folder:
    tmp=Path(folder)
    for item in (*units,'hw/core/peripherals.inc','hw/core/settings.inc'):
        f=tmp/item
        f.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(src/item,f)
    shutil.copyfile(base/'im_raw.inc',tmp/'hw/core/im_raw.inc')
    subprocess.run(['patch','-p1','-i',base/'update-qemu.patch'],cwd=tmp,check=True)
    timer=native_timer(tmp) if native and sys.platform=='darwin' else None
    if native:
        core=tmp/'hw/core'
        for name in ('idmac.inc','sensor.inc','rsz.inc','r2y.inc','jpeg.inc','display.inc'):
            shutil.copyfile(base/name if (base/name).is_file() else src/'hw/core'/name,core/name)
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
            if timer:cmd.append('-DFP2_NATIVE_PACING')
            if native:cmd.append('-I'+str(jpeg/'include'))
            cmd.append('-I'+str(src/('hw/core' if any('fp2-board.c' in arg for arg in cmd) else 'hw/sd')))
        else:
            if timer:cmd.insert(cmd.index('libqemuutil.a'),timer)
            if native:cmd.append(str(jpeg/'lib/libturbojpeg.a'))
            cmd.extend(['-framework','CoreGraphics','-framework','ImageIO'])
        subprocess.run(cmd,cwd=build,check=True)
    subprocess.run(['codesign','-s','-',tmp/'update'],check=True)
    os.replace(tmp/'update',output)
print(output)
