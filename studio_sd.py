"""Browse the guest's exFAT card and replace an update on an offline clone."""
from contextlib import contextmanager
import ctypes
import hashlib
import os
from pathlib import Path
import stat
import struct
import tempfile

from studio_card import STILL
from firmware_bin import BASE
from media import NATIVE_3290_SHA, STUDIO_SD_SIZE


@contextmanager
def volume(path, mode='rb'):
    from FATtools import Volume, disk
    # Accept only a Studio SD image, never a device, link or system disk.
    with os.fdopen(os.open(path, os.O_NOFOLLOW | (os.O_RDWR if mode=='r+b' else os.O_RDONLY)),mode) as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size not in (64<<30,STUDIO_SD_SIZE) or info.st_nlink!=1:
            raise ValueError('虚拟 SD 卡映像不完整。')
        f.seek(454)
        start,count=struct.unpack('<II',f.read(8))
        if start not in (2048,32768) or not count or (start+count)*512>info.st_size:
            raise ValueError('无法识别虚拟 SD 卡分区。')
        part=disk.partition(f,start*512,count*512)
        part.mbr=None
        part.mode=mode  # FATtools expects r+b, Python returns rb+.
        if part.read(11)[3:]!=b'EXFAT   ':
            raise ValueError('无法识别虚拟 SD 卡文件系统。')
        root=Volume.openvolume(part)
        try:
            yield root
        finally:
            root.close()
        if mode=='r+b':
            f.flush()
            os.fsync(f.fileno())


def update_digest(root):
    handle=root.open(BASE.filename)
    digest=hashlib.sha256()
    try:
        if handle.Entry.u64ValidDataLength!=BASE.size or handle.Entry.u64DataLength!=BASE.size:
            return None
        while block:=handle.read(1<<20):
            digest.update(block)
    finally:
        handle.close()
    return digest.hexdigest()


def directory(path, folder):
    if folder and (len(folder)>1024 or '\\' in folder or '\0' in folder or
                   any(p in ('','.','..') for p in folder.split('/'))):
        raise ValueError('目录无效。')
    with volume(path) as root:
        current=root.opendir(folder) if folder else root
        if not current:
            raise ValueError('目录已变更，请返回上一级。')
        entries=[dict(name=e.Name(),folder=bool(e.IsDir()),size=e.u64DataLength)
                 for e in current.iterator() if e.type==5]
        for entry in entries:
            name=folder+'/'+entry['name']
            if not entry['folder'] and STILL.fullmatch(name) and 0<entry['size']<=48<<20:
                entry['photo']=name
        if not folder:
            for entry in entries:
                if not entry['folder'] and entry['name'].upper()==BASE.filename:
                    entry['version']={BASE.digest:'1.01.3288',NATIVE_3290_SHA:'1.01.3290'}.get(update_digest(root))
    return sorted(entries,key=lambda e:(not e['folder'],e['name'].casefold()))


def photo(path, name):
    # Use the actual card entry. A same-named Mac export can be an older shot.
    if not STILL.fullmatch(name):
        return
    with volume(path) as root:
        folder,filename=name.rsplit('/',1)
        current=root.opendir(folder)
        entry=current and current.find(filename)
        if not entry or entry.IsDir() or not 0<entry.u64DataLength<=48<<20:
            return
        if entry.u64DataLength!=entry.u64ValidDataLength:
            return
        handle=current.open(filename)
        try:
            data=handle.read(entry.u64DataLength)
        finally:
            handle.close()
        if len(data)==entry.u64DataLength and data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9'):
            return data


def receive(stream, target, native):
    digest=hashlib.sha256()
    remaining=BASE.size
    with target.open('xb') as dest:
        while remaining:
            block=stream.read(min(1<<20,remaining))
            if not block:
                raise ValueError('文件传输中断，请重新拖入。')
            digest.update(block)
            dest.write(block)
            remaining-=len(block)
    value=digest.hexdigest()
    if value!=BASE.digest and not (native and value==NATIVE_3290_SHA):
        raise ValueError('校验失败，请使用原厂 1.01 完整包或兼容的 3290 模拟器镜像。')
    return value


def write_update(path, source, expected):
    # The SD backing is sparse. clonefile shares unchanged APFS extents
    # and fails without falling back to a full-size copy on other volumes.
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        new=Path(folder)/'sd.img'
        clone=ctypes.CDLL(None,use_errno=True).clonefile
        if clone(os.fsencode(path),os.fsencode(new),0):
            raise OSError(ctypes.get_errno(),'Cannot clone SD image')
        with volume(new,'r+b') as root:
            existing=root.find(BASE.filename)
            if existing and existing.IsDir():
                raise ValueError('卡中已有同名目录，未写入固件。')
            handle=root.create(BASE.filename)
            try:
                with source.open('rb') as f:
                    while block:=f.read(1<<20):
                        handle.write(block)
            finally:
                handle.close()
        # Reopen and follow the exFAT cluster chain, which can be fragmented.
        with volume(new) as root:
            if update_digest(root)!=expected:
                raise OSError('Readback failed')
        new.replace(path)
