"""Exercise the stock FP2 1.01 updater with real SD reads in a disposable VM."""
from contextlib import closing
import argparse
import hashlib
import os
import signal
from pathlib import Path
import re
import subprocess
import tempfile
import time
from unittest.mock import patch

from native_playback import Session, digest, wait, press
from firmware_bin import BASE
from media import SECTOR, START, make_card
from system_disk import inspect, provision, locked

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'.local/原厂资料'/BASE.filename


def image_entry(target,full):
    """Inspect only the original read-only backing file, never QEMU's write overlay."""
    from FATtools import Volume, disk
    with patch.object(disk,'get_size',lambda path:Path(path).stat().st_size):
        root=Volume.vopen(str(target),'rb')
    try:
        entry=root.find(BASE.filename)
        if not full:
            assert entry is None
            return
        assert entry and entry.u64DataLength==entry.u64ValidDataLength==BASE.size
        assert entry.IsContig()
        start=START*SECTOR+root.boot.cl2offset(entry.Start())
    finally:
        root.close()
        root.boot.stream.disk.close()
    with target.open('rb') as src:
        src.seek(start)
        checksum=hashlib.sha256()
        for n in range(0,BASE.size,1<<20):
            checksum.update(src.read(min(1<<20,BASE.size-n)))
        assert checksum.hexdigest()==BASE.digest
    print('SD',BASE.filename,BASE.size,'bytes',checksum.hexdigest(),'LBA',hex(start//SECTOR),flush=True)
    return start


def check_trace(text,start):
    """Match guest CMD18 and actual block reads, not just a filename lookup."""
    cmd=f'sdhci_send_command CMD18 ARG[{start//SECTOR:#010x}]'
    assert cmd in text, text[-1500:]
    assert not re.search(r'sdhci_send_command CMD(24|25) |blk_co_pwritev ',text),text[-1500:]
    reads=[]
    for addr,size in re.findall(r'blk_co_preadv .*?offset (\d+) bytes (\d+)',text):
        if start<=int(addr)<start+BASE.size:
            reads.append((int(addr)-start,int(size)))
    assert reads==[(n*SECTOR,SECTOR) for n in range(16)], reads[:24]
    print(cmd)
    print('BIN offsets and bytes',reads)
    print('0 update writes during check. Only 8192 bytes read from BIN.')


def screen(out,name,pixels):
    if out:
        subprocess.run(['ffmpeg','-loglevel','error','-f','rawvideo','-pixel_format','bgra',
                        '-video_size','1024x682','-i','pipe:0','-frames:v','1',out/(name+'.png')],
                       input=pixels,check=True)


def scenario(folder,full,out,system_disk,*,cut=False,restarted=False):
    with closing(Session(folder,update_bin=SOURCE if full else None,system_disk=system_disk)) as vm:
        # The group leader is created with start_new_session. Even in the
        # SIGKILL scenario, its private sparse disks remain under this test.
        with patch.dict(os.environ,{'TMPDIR':str(folder)}):
            vm.start()
        wait(vm,'Live',lambda info,p:info['live'],45)
        worker=vm.worker.pid
        work=vm.screen.parent
        start=image_entry(work/'sd.img',full)

        def go(keys,target):
            press(vm,keys)
            return wait(vm,keys,lambda info,p:digest(p)==target)

        go('m','07575be14c')  # Fresh profile starts in Japanese
        go('l','e7a3d5cf70')
        if restarted:
            # The original Japanese diagnostic explicitly says no NEW update.
            menu='694778cc5a'
            go('dddd',menu)
            camera=go('o','2e7aa98356')
            expected='940c85e63e'
        else:
            go('ddoouro','1b1a38c505')  # Simplified Chinese
            menu='6f13f1ba0a'
            go('mdd',menu)               # SYSTEM 5 > Firmware Update
            camera=go('o','8a88f3c0c1')  # Camera, not lens
            expected='2e370550a3' if full else 'baae88c782'
        if full:
            screen(out,'camera',camera)
        log=work/'run.log'
        boundary=log.stat().st_size
        result=go('o',expected)
        screen(out,'same-version' if full else 'empty',result)
        press(vm,'o')
        deadline=time.monotonic()+3
        while int.from_bytes((work/'studio.ack').read_bytes(),'little')<vm.submitted:
            assert time.monotonic()<deadline,'No acknowledgement of second OK'
            time.sleep(.03)
        time.sleep(.5)
        assert vm.display()[1]==result
        assert vm.worker.pid==worker
        if full:
            text=log.read_bytes()[boundary:].decode(errors='replace')
            check_trace(text,start)
            if out:
                lines=[re.sub(r'blk 0x[0-9a-f]+ bs 0x[0-9a-f]+ ','',line)
                       for line in text.splitlines() if line.startswith(('blk_co_p','sdhci_send_command'))]
                (out/'transfer.log').write_text('\n'.join(lines)+'\n')
        if cut:
            if (work.resolve().parent!=folder.resolve() or vm.worker.poll() is not None
                    or os.getpgid(worker)!=worker or os.getpgrp()==worker):
                raise RuntimeError('Refusing to signal anything outside the test session')
            os.killpg(worker,signal.SIGKILL)
            assert vm.worker.wait(timeout=8)==-signal.SIGKILL
            print('Power cut after refusal. Session worker and both guest CPUs killed.',flush=True)
            return
        go('m',menu)
        assert vm.worker.pid==worker
        print('OK unchanged. MENU returned to Firmware Update with same worker.',flush=True)


def negative(folder):
    # Host boundary test only. An incomplete input must never reach the guest.
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path=Path(tmp)/BASE.filename
        with SOURCE.open('rb') as f:
            path.write_bytes(f.read(8192))
        try:
            make_card(Path(tmp),None,update_bin=path)
        except ValueError as exc:
            print('Host rejected truncated BIN before guest startup.',exc,flush=True)
        else:
            raise AssertionError('Truncated BIN accepted')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,help='New evidence directory for unmodified guest frames')
    args=parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='fp2-sd-update-') as tmp:
        root=Path(tmp)
        negative(root)
        for full in (False,True):
            name='full' if full else 'empty'
            system=root/(name+'-disk')
            provision(system,SOURCE)
            scenario(root/name,full,args.output,system,cut=full)
            with locked(system):
                inspect(system)
            print('Verified all 1002 components, RX and icons.',flush=True)
            if full:
                print('Restart same eMMC with a fresh user profile and the same SD file.',flush=True)
                again=args.output/'restarted' if args.output else None
                if again:
                    again.mkdir()
                scenario(root/'restarted',True,again,system,restarted=True)
                with locked(system):
                    inspect(system)
                print('PASS. Repeated stock SD read and refusal after power cut.',flush=True)
