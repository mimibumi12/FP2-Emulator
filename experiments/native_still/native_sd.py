"""A guest-owned exFAT SD. The Mac reads finalized files only, never chooses a shot."""
from pathlib import Path
import hashlib
import os
import stat
import tempfile
import time
import struct
from unittest.mock import patch
from FATtools import Volume, disk
from studio_card import STILL


def attach(temp, root, update=None):
    from media import make_image,SECTOR,STUDIO_SD_NAME,sd_size
    if root is None or root.is_symlink():
        raise ValueError('需要独立的虚拟 SD 卡目录。')
    unified=os.getenv('FP2_STUDIO_CAMERA')=='1'
    disk_home=Path(os.environ['FP2_SYSTEM_DISK']).parent if unified else root.parent
    # The new Studio SD is a separate physical medium. Never resize,
    # replace or write the backing used by previous 64 GiB releases.
    size=sd_size()
    card = disk_home/(STUDIO_SD_NAME if size==256<<30 else 'NativeSD.img')
    if not card.exists():
        with tempfile.TemporaryDirectory(dir=root.parent) as folder:
            blank = make_image(folder, filename='blank.img', end=size//SECTOR)
            if update is not None:
                from media import seed_update
                seed_update(blank,update)
            if unified:
                from media import _populate
                _populate(blank,root)
            blank.chmod(0o600)
            os.link(blank,card)
    info = card.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size!=size or info.st_nlink!=1:
        raise ValueError('虚拟 SD 卡映像不完整。')
    (temp/'sd.img').symlink_to(card)
    for name in ('sd.entries','internal.entries'):
        (temp/name).write_text('[]')


def complete(data):
    # The last auxiliary image must have reached the medium, even when
    # the exFAT directory entry has already appeared.
    if not data.startswith(b'\xff\xd8\xff\xe1') or not data.endswith(b'\xff\xd9'):
        return False
    idx=data.find(b'MPF\x00',0,65536)
    if idx<0 or idx+102>len(data):
        return False
    mp=idx+4
    if struct.unpack_from('<I',data,mp+30)[0]!=3:
        return False
    end=0
    for i in range(3):
        n,offset=struct.unpack_from('<II',data,mp+54+i*16)
        start=mp+offset if i else 0
        if start<end or n<4 or start+n>len(data):
            return False
        end=start+n
        if data[start:start+2]!=b'\xff\xd8' or data[end-2:end]!=b'\xff\xd9':
            return False
    return end==len(data)


def photos(path,internal=False):
    with patch.object(disk,'get_size',lambda name:Path(name).stat().st_size):
        if internal:
            # emmc.img contains boot1/boot2 before the user area. Only read
            # the filesystem partition, never system or firmware sectors.
            from update_media import USER, TABLE_LBA
            with path.open('rb') as f:
                f.seek(USER+454)
                first,count=struct.unpack('<II',f.read(8))
            if first not in (2048,32768) or not count or first+count>TABLE_LBA:
                return
            store=disk.disk(str(path),'rb')
            try:
                part=disk.partition(store,USER+first*512,count*512)
                part.mbr=None  # partition chosen above, outside the boot regions
                volume=Volume.openvolume(part)
                if isinstance(volume,str):
                    store.close()
                    return
            except Exception:
                store.close()
                raise
        else:
            volume=Volume.vopen(str(path),'rb')
    try:
        dcim=volume.opendir('DCIM')
        if not dcim:
            return
        for name in dcim.listdir():
            if not STILL.fullmatch('DCIM/'+name+'/FP_00001.JPG'):
                continue
            directory=dcim.opendir(name)
            if not directory:
                continue
            for shot in directory.listdir():
                relative='DCIM/'+name+'/'+shot
                if not STILL.fullmatch(relative):
                    continue
                entry=directory.find(shot)
                size=entry.u64DataLength
                if size!=entry.u64ValidDataLength or not 0<size<=48<<20:
                    continue
                yield relative,directory,shot,size
    finally:
        volume.close()
        volume.boot.stream.disk.close()


class Observer:
    def __init__(self,temp,root,internal=False):
        self.internal=internal
        self.path=temp/('internal.img' if internal else 'sd.img')
        self.root=root
        self.retry=0
        self.stamp=0
        self.done=0
        self.known=set()

    def poll(self,force=False):
        now=time.monotonic()
        if not force and now<self.retry:
            return
        self.retry=now+.25
        stamp=self.path.stat().st_mtime_ns
        if stamp==self.done:
            return
        if stamp!=self.stamp and not force:
            self.stamp=stamp
            return
        # This is a read-only mirror. Never copy files back onto the card.
        try:
            for relative,directory,shot,size in photos(self.path,self.internal):
                target=self.root/relative
                if relative in self.known or target.is_symlink():
                    continue
                handle=directory.open(shot)
                try:
                    data=bytes(handle.read(size))
                finally:
                    handle.close()
                if self.path.stat().st_mtime_ns!=stamp:
                    return
                if not complete(data):
                    # An existing 1.3 JPEG is already in the export folder.
                    if target.exists():
                        continue
                    return
                if any(p.is_symlink() for p in (self.root,target.parent.parent,target.parent)):
                    raise OSError('Unsafe export folder')
                target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                # Colliding names from pre-1.4 libraries must not hide a shot
                # or replace an existing file. Use a free export name only.
                if target.exists():
                    for i in range(100000):
                        if not target.exists():
                            break
                        if target.is_symlink() or not target.is_file():
                            raise OSError('Unsafe export path')
                        if target.stat().st_size==size and target.read_bytes()==data:
                            self.known.add(relative)
                            break
                        target=target.with_name(f'{shot[:3]}{99999-i:05d}.JPG')
                    if relative in self.known:
                        continue
                    if target.exists():
                        raise OSError('No free export name')
                with tempfile.NamedTemporaryFile(dir=target.parent) as f:
                    f.write(data)
                    f.flush()
                    os.link(f.name,target)
                self.known.add(relative)
                print('SD export',relative,len(data),hashlib.sha256(data).hexdigest(),flush=True)
            self.done=stamp
        except Exception as exc:
            # An in-flight directory update can fail a read. Retry without
            # touching the mounted volume or terminating the guest.
            self.retry=now+1
            if force:
                print('SD export pending',type(exc).__name__,flush=True)
