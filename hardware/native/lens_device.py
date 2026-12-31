"""A persistent S-R1840 application CPU connected to the camera's virtual PMC."""
from contextlib import contextmanager
from pathlib import Path
import os
import socket
import struct
import subprocess
import sys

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
        self.clocked=False
        self.last=None
        self.sample=None
        self.controls=Path('lens.controls')
        self.state=Path('lens.state')

        self.trace=os.getenv('LENS_TRACE') not in (None, '', '0')
        self._controls(baseline=True)

    def _controls(self, baseline=False):
        zoom,af,stowed,mounted,ring=struct.unpack('>BBBBq',self.controls.read_bytes())
        setting=(zoom,af,stowed,mounted)
        changed=setting!=self.sample
        if changed:
            self.cpu.set_zoom(zoom)
            self.cpu.set_switch(af)
            self.cpu.set_retracted(stowed)
        # Edges accumulated while unpowered must not be replayed as motion.
        if baseline or not mounted or not self.sample or not self.sample[3]:
            self.ring=ring
        self.sample=setting
        return changed,ring

    def update(self, cycles):
        changed,ring=self._controls()
        if changed and not self.clocked:
            cycles=max(cycles,3)
        self.sample_cycles=cycles
        # Offer at most one signed increment per sampling interval. A large
        # wheel burst can span multiple packets, without blocking the bus.
        while cycles and ring!=self.ring:
            delta=max(-127,min(127,ring-self.ring))
            self.cpu.turn_focus(delta)
            self.ring+=delta
            self.cpu.tick()
            cycles-=1
        self.cpu.tick(cycles)
        reg=self.cpu.registers
        status=bytes([self.sample[0],1-(reg[0x21e]&1)])+reg[0x208:0x20a]
        status+=struct.pack('>H',self.cpu.focus_position)+reg[0x20a:0x20e]
        if self.last!=status:
            tmp=self.state.with_suffix('.tmp')
            tmp.write_bytes(status)
            tmp.replace(self.state)
            self.last=status
        return reg

    def sync_frame(self, slots):
        """Advance the 240 Hz drive from SG1, independently of LC traffic."""
        if slots not in (0,2,8):
            raise ValueError('Unknown frame clock')
        self.clocked=bool(slots and self.cpu.initialized)
        if self.clocked:
            self.update(slots)

    def transfer(self, frame, send=None):
        header=frame[:16]
        cmd=header[6]
        data_len=frame[16]
        tx=frame[17:17+data_len]
        if cmd==2:
            self._controls(baseline=True)
        flags,busy,data=self.cpu.exchange(header,tx)
        old=self.pending
        self.pending=data if cmd==4 else b''
        result=b''
        stream=cmd==9 and self.cpu.initialized
        if self.cpu.initialized and not stream:
            if cmd==2:
                self.cpu.home()
                self.cpu.tick(4)
            self.update(1)
            flags,busy=self.cpu.status
        if cmd==0 and old:
            result=old
            flags=self.flags
        self.flags=flags
        if stream and data_len:
            # V020 0x1e2fa: six encoder samples and 38 register bytes.
            # A rate change affects the next interval, never the history.
            result=self.cpu.frame_samples(self.sample_cycles)+self.cpu.registers[0x204:0x22a]
        position=self.cpu.focus_position
        reference=self.cpu.plane_reference
        reply=struct.pack('>HHBHH',flags,busy,len(result),position,reference)+result
        if send is not None:
            send(reply)
        if self.trace:
            # Extended 09 uses bytes 0..1. Ordinary focus and iris moves
            # use the two bytes immediately after their subcommand.
            target=None
            if cmd==9 and len(tx)>=3:
                if header[11]&7==2:
                    target=int.from_bytes(tx[:2],'big')
                elif header[7]&1 and tx[0]==2:
                    target=int.from_bytes(tx[1:3],'big')
            elif cmd in (6,7) and header[7]==2:
                target=int.from_bytes(header[8:10],'big')
            registers=self.cpu.registers
            focal=int.from_bytes(registers[0x208:0x20a],'big')
            print('LM',header.hex(),tx.hex(),f'cmd={cmd:02x} target={target} position={position} '
                  f'reference={reference} busy={busy:#x} focal10={focal} flags={flags:#x} '
                  f'mode={registers[0]} ring={self.ring}',file=sys.stderr,flush=True)
        if stream and not self.clocked:
            # IRQ 4 can mark the motor busy before the first drive IRQ.
            # Release the camera bus, then run all 2/4/8 slots in order
            # before accepting the next packet. Host time is not lens time.
            self.update(self.cpu.slots_per_frame)
        return reply


def serve(sock, path):
    trace=Path('af.lens').open('x',buffering=1) if os.getenv('FP2_AF_TRACE')=='1' else None
    serial=0
    lens=Lens(path)
    sock.sendall(b'R')
    while True:
        frame=sock.recv(81,socket.MSG_WAITALL)
        if len(frame)!=81:
            return
        if frame[16]==0xfe:
            lens.sync_frame(frame[0])
            if trace and lens.clocked and frame[0]==2:
                print("drive",serial,lens.sample_cycles,lens.cpu.focus_position,file=trace)
            continue
        if frame[16]==0xff:
            # Electrical disconnect, not a protocol command. No reply.
            lens=Lens(path)
            if lens.state.exists():
                lens.state.write_bytes(b'')
            continue
        lens.transfer(frame,sock.sendall)
        if trace and frame[6]==9:
            serial+=1
            if lens.cpu.initialized:
                print(serial,lens.cpu.registers[0],lens.sample_cycles,file=trace)


if __name__=='__main__':
    with socket.socket(fileno=int(sys.argv[1])) as stream:
        try:
            serve(stream,sys.argv[2])
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception:
            Path('storage.warning').write_text('松下镜头通信已停止，请重新启动模拟器。')
            raise
