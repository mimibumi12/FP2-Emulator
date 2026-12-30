"""Physical writes only touch new sparse images underneath the temporary directory."""
from contextlib import closing
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import time

from native_playback import Session,live,wait,press,digest
from media_persistence import expect
import system_disk as disk
from coldchain import LBAS

ROOT=Path(__file__).resolve().parents[1]
BIN=ROOT/'.local/原厂资料/FP2_V101.BIN'


def partition(path):
    with (path/'internal.img').open('rb') as f:
        f.seek(454)
        return struct.unpack('<2I',f.read(8))


def check(folder):
    original=folder/'fresh'
    disk.provision(original,BIN)
    frozen=folder/'checkpoint'
    disk.snapshot(original,frozen)
    before=partition(original)
    print('new MBR',before)
    assert before==(0x800,0x7d60000-0x800)
    with closing(Session(folder/'work',system_disk=original)) as vm:
        vm.start()
        wait(vm,'power on',live,45)
        try:
            disk.snapshot(original,folder/'busy')
        except BlockingIOError:
            print('live system snapshot rejected')
        else:
            raise AssertionError('disk was not locked')
        # A real stock SYSTEM operation with a durable, observable MBR write.
        expect(vm,'mlddoouro','1b1a38c505')
        expect(vm,'muulllldo','d3e0866157')
        expect(vm,'o','147fe08fdc')
        expect(vm,'ro','40f8b59d70')
        after=partition(original)
        print('guest format MBR',after)
        assert after==(0x8000,0x7d00000-0x8000)
        assert partition(frozen)==before
        vm.control('restart')
        wait(vm,'restarted after format',lambda i,p:i['live'],45)
        assert partition(original)==after
        press(vm,'m')
        wait(vm,'Chinese menu',lambda i,p:digest(p)=='bdbab4f34c')
    # Simulate interrupted provisioning on a *separate disposable clone*.
    # Destroy the first block, sync, then terminate the test writer before
    # the original block can be restored. No guest update claim is made.
    interrupted=folder/'interrupted'
    disk.snapshot(original,interrupted)
    script="""import os,sys,time
with open(sys.argv[1],'r+b',buffering=0) as f:
    f.seek(int(sys.argv[2]))
    block=f.read(4096)
    assert any(block)
    f.seek(-len(block),1)
    f.write(bytes(len(block)))
    os.fsync(f.fileno())
    print('erased',flush=True)
    time.sleep(30)
    f.seek(-len(block),1)
    f.write(block)
"""
    with subprocess.Popen([sys.executable,'-Ic',script,interrupted/'internal.img',str(LBAS[1]*512)],
                          stdout=subprocess.PIPE) as writer:
        assert writer.stdout.readline()==b'erased\n'
        writer.kill()
        assert writer.wait()==-signal.SIGKILL
    try:
        disk.inspect(interrupted)
    except ValueError as e:
        print('interrupted host writer, startup rejected:',e)
    else:
        raise AssertionError('incomplete system accepted')
    recovered=folder/'recovered'
    disk.snapshot(frozen,recovered)
    assert partition(recovered)==before and partition(original)==after
    with closing(Session(folder/'recovery',system_disk=recovered)) as vm:
        vm.start()
        wait(vm,'restored boot',live,45)
        press(vm,'m')
        wait(vm,'restored menu',lambda i,p:digest(p)=='07575be14c')
    print('PASS · persistent MBR, cold restart, isolated writer interruption, snapshot recovery')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-recovery-') as d:
        check(Path(d))
