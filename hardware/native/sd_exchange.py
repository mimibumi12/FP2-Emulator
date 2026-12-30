"""Exchange a private Studio SD image using the board's card-detect interrupt."""
from concurrent.futures import ThreadPoolExecutor
import time
import os

from media import make_card
from media_journal import MediaJournal


class SDExchange:
    def __init__(self,temp,root):
        self.temp=temp
        self.root=root
        self.incoming=temp/'incoming'
        self.sd=MediaJournal(temp,root,'sd')
        self.internal=MediaJournal(temp,root.with_name('Internal'),'internal')
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.job=None
        self.phase=None
        self.keys=b''
        self.dirty=False
        self.present=os.getenv('FP2_SD_ABSENT')!='1'
        self.contact=None
        self.native=os.getenv('FP2_NATIVE_SD')=='1'

    def sync(self):
        try:
            self.sd.sync()
            self.internal.sync()
        except OSError:
            (self.temp/'storage.warning').write_text('未能保存虚拟存储变更。重启后部分影像可能重新出现。')

    def close(self):
        self.pool.shutdown()

    @property
    def pending(self):
        return bool(self.keys) or self.contact is not None

    def queue(self,data):
        # A private host marker, excluded from the key count and ACKs.
        if b'@' in data:
            self.dirty=True
        for byte in data:
            if byte in b'<>':
                self.contact=byte==ord('>')
                self.contact_deadline=time.monotonic()+8
        self.keys+=data.translate(None,b'@<>')

    def take(self,count):
        data,self.keys=self.keys[:count],self.keys[count:]
        return data

    def prepare(self):
        # Never open the mounted image or either private camera partition.
        if not self.root.is_dir() or self.root.is_symlink():
            raise OSError('SD directory unavailable')
        self.incoming.mkdir(exist_ok=True)
        make_card(self.incoming,self.root,update_bin=os.getenv('FP2_SD_UPDATE'))

    def command(self,arm,data,phase):
        arm.stdin.write(data)
        arm.stdin.flush()
        self.phase=phase
        self.deadline=time.monotonic()+12

    def contact_poll(self,arm):
        # A physical contact is separate from the disposable-card refresh
        # used on PLAY. Only SDMONIT acknowledges a successful transition.
        target=self.contact
        try:
            state=(self.temp/'sd.state').read_bytes()
        except FileNotFoundError:
            state=None
        if self.phase!='contact':
            if state==(b'\x01' if target else b'\x03'):
                if target:
                    change=b'change sdcard sd.img raw\n'
                    if not self.native:
                        (self.temp/'sd-cow.img').unlink(missing_ok=True)
                        change+=b'snapshot_blkdev sdcard sd-cow.img qcow2\n'
                    self.command(arm,change,'contact')
                else:
                    self.sd.sync()
                    self.command(arm,b'eject sdcard\n','contact')
        elif state==(b'\x03' if target else b'\x01'):
            self.present=target
            os.environ['FP2_SD_ABSENT']='0' if target else '1'
            self.phase=self.contact=None
            (self.temp/'sd-contact.ack').write_bytes(b'1' if target else b'0')
            return
        if time.monotonic()>self.contact_deadline:
            self.phase=self.contact=None
            (self.temp/'sd-contact.ack').write_bytes(b'!')

    def poll(self,arm,settled):
        if self.contact is not None and self.phase in (None,'contact','play'):
            self.contact_poll(arm)
            return b''
        if not self.keys:
            return b''
        try:
            if self.phase=='play':
                # SDMONIT can finish before the JPEG task installs its keys.
                # Apply the viewer's normal ACK/settle interval after PLAY.
                if not settled:
                    return b''
                self.phase=None
            if not self.phase:
                if not self.present or not self.dirty or b'p' not in self.keys:
                    return self.take(len(self.keys))
                if not self.keys.startswith(b'p'):
                    return self.take(self.keys.index(b'p'))
                if not settled:
                    return b''
                self.dirty=False
                self.job=self.pool.submit(self.prepare)
                self.phase='copy'
            if self.phase=='copy':
                if not self.job.done():
                    return b''
                if self.job.exception() is not None:
                    raise OSError('SD copy failed') from self.job.exception()
                self.phase='ready'
                self.deadline=time.monotonic()+12
            if time.monotonic()>self.deadline:
                raise TimeoutError
            try:
                state=(self.temp/'sd.state').read_bytes()
            except FileNotFoundError:
                # The first visible frame may precede the initial card scan.
                return b''
            if self.phase=='ready' and state==b'\x03':
                self.command(arm,b'eject sdcard\n','remove')
            elif self.phase=='remove' and state==b'\x01':
                # EXS IRQ acknowledged and SDMONIT observed removal. Only now
                # retire the previous disposable image and QEMU write overlay.
                self.sd.sync()
                self.sd.mount(self.incoming/'sd.entries')
                (self.incoming/'sd.img').replace(self.temp/'sd.img')
                (self.temp/'sd-cow.img').unlink(missing_ok=True)
                self.command(arm,b'change sdcard sd.img raw\nsnapshot_blkdev sdcard sd-cow.img qcow2\n','insert')
            elif self.phase=='insert' and state==b'\x03':
                self.phase=None
                if not self.dirty:
                    self.phase='play'
                    return self.take(1)
            return b''
        except OSError:
            # The host already has the capture. Keep the original key order.
            self.phase=None
            self.dirty=False
            (self.temp/'storage.warning').write_text('模拟 SD 卡重新载入失败。照片已保存，请重启模拟器后回放。')
            return self.take(len(self.keys))
