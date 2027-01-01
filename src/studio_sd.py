"""Browse the guest's exFAT card and stage writes on an offline clone."""
from contextlib import contextmanager
import ctypes
import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import tempfile

from studio_card import STILL
from firmware_bin import BASE
from media import STUDIO_SD_SIZE
from sd_package import inspect_package, read_stream_header, MIN_SIZE, MAX_SIZE

CONFIG_LIMIT=64
CONFIG_NAME='SET.TXT'
CONFIG_DIR='DCIM/LAB'


def valid_config(data):
    # Same bounded two-line grammar as the RTOS probe, including its legacy preset.
    if not 0<len(data)<=CONFIG_LIMIT:
        return False
    text=data.replace(b'\r\n',b'\n').removesuffix(b'\n')
    return text==b'FP2PHOTO1 0 1000 X 0 0 0' or bool(
        re.fullmatch(rb'mimiMod=on\nfirst=(?:ratio|color|quality|live)',text))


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


def update_digest(root, filename=BASE.filename):
    entry=root.find(filename)
    if not entry or entry.IsDir() or entry.u64ValidDataLength!=entry.u64DataLength:
        return None
    remaining=entry.u64DataLength
    if not MIN_SIZE<=remaining<=MAX_SIZE:
        return None
    handle=root.open(filename)
    digest=hashlib.sha256()
    try:
        while remaining:
            block=handle.read(min(remaining,1<<20))
            if not block:
                return None
            digest.update(block)
            remaining-=len(block)
    finally:
        handle.close()
    return digest.hexdigest()


def _card_version(root, filename):
    # Report what the SD header advertises. Only the installed RTOS can
    # identify the camera build. Never scan the entire file just to browse.
    entry=root.find(filename)
    if entry.u64ValidDataLength!=entry.u64DataLength:
        return None
    f=root.open(filename)
    try:
        return read_stream_header(f,entry.u64DataLength).version
    except ValueError:
        return None
    finally:
        f.close()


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
                if not entry['folder'] and re.fullmatch(r'FP2_V[0-9]{3}\.BIN',entry['name'],re.I):
                    entry['version']=_card_version(root,entry['name'])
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


def receive(stream, target, size):
    # Finish the bounded HTTP upload before reporting a bad header or
    # component, so the browser receives the error instead of a broken pipe.
    if not MIN_SIZE<=size<=MAX_SIZE:
        raise ValueError('FP2 升级包长度无效。')
    with target.open('x+b') as dest:
        remaining=size
        while remaining:
            block=stream.read(min(remaining,1<<20))
            if not block:
                raise ValueError('文件传输中断，请重新拖入。')
            dest.write(block)
            remaining-=len(block)
        dest.seek(0)
        return inspect_package(dest,size).digest


@contextmanager
def _staged_card(path):
    # The SD backing is sparse. clonefile shares unchanged APFS extents
    # and fails without falling back to a full-size copy on other volumes.
    before=path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:
        raise ValueError('虚拟 SD 卡映像不完整。')
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        new=Path(folder)/'sd.img'
        clone=ctypes.CDLL(None,use_errno=True).clonefile
        if clone(os.fsencode(path),os.fsencode(new),0):
            raise OSError(ctypes.get_errno(),'Cannot clone SD image')
        yield new
        after=path.lstat()
        if not os.path.samestat(before,after) or before.st_mtime_ns!=after.st_mtime_ns:
            raise ValueError('虚拟卡状态已变化，请重新取卡。')
        new.replace(path)


def _config_bytes(folder):
    entry=folder.find(CONFIG_NAME)
    if not entry:
        return None
    if (not entry.IsDir() and 0<entry.u64DataLength<=CONFIG_LIMIT and
            entry.u64ValidDataLength==entry.u64DataLength):
        handle=folder.open(CONFIG_NAME)
        try:
            data=bytes(handle.read(entry.u64DataLength))
            if len(data)==entry.u64DataLength and valid_config(data):
                return data
        finally:
            handle.close()
    raise ValueError('已保留卡上无法识别的同名 SET.TXT。')


def write_config(path, data):
    if not valid_config(data):
        raise ValueError('SET.TXT 内容无效，请检查 mimiMod 开关和首选项。')
    with _staged_card(path) as new:
        with volume(new,'r+b') as root:
            folder=root
            for name in CONFIG_DIR.split('/'):
                entry=folder.find(name)
                if entry and not entry.IsDir():
                    raise ValueError('DCIM/LAB 路径有同名文件，未写入配置。')
                folder=folder.opendir(name) if entry else folder.mkdir(name)
                if not folder:
                    raise ValueError('无法打开虚拟卡的 DCIM/LAB 目录。')
            if _config_bytes(folder)!=data:
                handle=folder.create(CONFIG_NAME)
                try:
                    handle.write(data)
                finally:
                    handle.close()
        with volume(new) as root:
            folder=root.opendir(CONFIG_DIR)
            if not folder or _config_bytes(folder)!=data:
                raise OSError('SET.TXT readback failed')


def write_update(path, source, expected):
    with source.open('rb') as f:
        filename=read_stream_header(f,os.fstat(f.fileno()).st_size).filename
    with _staged_card(path) as new:
        with volume(new,'r+b') as root:
            existing=root.find(filename)
            if existing and existing.IsDir():
                raise ValueError('卡中已有同名目录，未写入固件。')
            if existing and not _card_version(root,filename):
                raise ValueError('已保留卡上无法识别的同名 BIN 文件。')
            handle=root.create(filename)
            try:
                with source.open('rb') as f:
                    while block:=f.read(1<<20):
                        handle.write(block)
            finally:
                handle.close()
        # Reopen and follow the exFAT cluster chain, which can be fragmented.
        with volume(new) as root:
            if update_digest(root,filename)!=expected:
                raise OSError('Readback failed')
