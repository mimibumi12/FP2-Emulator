"""A persistent S-R1840 application CPU connected to the camera's virtual PMC."""
from contextlib import contextmanager
from pathlib import Path
import socket
import struct
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
if __name__=='__main__':
    sys.path.insert(0,str(HERE))


@contextmanager
def connected(temp, env, package):
    # All files belong to this boot's private TemporaryDirectory. The FD
    # connects just these two processes. There is no listening port.
    host, peer=socket.socketpair()
    with host, peer:
        proc=subprocess.Popen([sys.executable,'-IB',__file__,str(peer.fileno()),str(package)],
                              pass_fds=(peer.fileno(),),cwd=temp,stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL,stderr=sys.stderr)
        peer.close()
        try:
            host.settimeout(8)
            try:
                ready=host.recv(1)==b'R'
            except OSError:
                ready=False
            if not ready:
                (temp/'storage.warning').write_text('松下 18–40 初始化失败，本次未挂载镜头。')
                yield ()
                return
            host.setblocking(True)
            (temp/'lens.active').touch()
            env['FP2_LENS_FD']=str(host.fileno())
            yield (host.fileno(),)
        finally:
            host.close()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=3)


class Lens:
    def __init__(self, path):
        from sr1840_runtime import LensMCU
        self.cpu=LensMCU(path)
        self.pending=b''
        self.flags=0
        self.last=None
        self.last_position=None
        self.last_time=None
        self.sample=None
        self.controls=Path('lens.controls')
        self.state=Path('lens.state')

    def update(self, cycles):
        setting=self.controls.read_bytes()
        if self.sample!=setting:
            self.cpu.set_zoom(setting[0])
            self.cpu.set_switch(setting[1])
            self.sample=setting
            self.cpu.tick(max(cycles,3))
        else:
            self.cpu.tick(cycles)
        reg=self.cpu.registers
        status=bytes([setting[0],1-(reg[0x21e]&1)])+reg[0x208:0x20a]
        if self.last!=status:
            tmp=self.state.with_suffix('.tmp')
            tmp.write_bytes(status)
            tmp.replace(self.state)
            self.last=status
        return reg

    def transfer(self, frame):
        header=frame[:16]
        cmd=header[6]
        data_len=frame[16]
        tx=frame[17:17+data_len]
        flags,busy,data=self.cpu.exchange(header,tx)
        old=self.pending
        self.pending=data if cmd==4 else b''
        result=b''
        if self.cpu.initialized:
            if cmd==2:
                self.cpu.set_switch(self.controls.read_bytes()[1])
                self.cpu.home()
                self.cpu.tick(4)
            now=time.monotonic()
            # Do not replay a large backlog over a pause. The lens task
            # normally gets 240 drive clocks/s. The emulated body can be
            # slower than its requested 30/60/120 Hz frame cadence.
            cycles=1
            if cmd==9:
                slots=self.cpu.slots_per_frame
                elapsed=round((now-self.last_time)*240) if self.last_time else slots
                cycles=min(8,max(slots,elapsed))
            self.last_time=now
            reg=self.update(cycles)
            flags,busy=self.cpu.status
        if cmd==0 and old:
            result=old
            flags=self.flags
        self.flags=flags
        if cmd==9 and data_len:
            # 0x1e2fa in the PLF: six motor position samples followed by
            # 38 bytes beginning at register 204.
            result=self.cpu.focus_samples+reg[0x204:0x22a]
            self.last_position=self.cpu.focus_position
        return struct.pack('>HHBHH',flags,busy,len(result),self.last_position or 0,self.cpu.focus_reference)+result


def serve(sock, path):
    lens=Lens(path)
    sock.sendall(b'R')
    while True:
        frame=sock.recv(81,socket.MSG_WAITALL)
        if len(frame)!=81:
            return
        sock.sendall(lens.transfer(frame))


if __name__=='__main__':
    with socket.socket(fileno=int(sys.argv[1])) as stream:
        try:
            serve(stream,sys.argv[2])
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception:
            Path('storage.warning').write_text('松下镜头通信已停止，请重新启动模拟器。')
            raise
