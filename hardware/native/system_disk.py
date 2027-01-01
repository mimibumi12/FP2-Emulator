"""Offline, isolated FP2 eMMC and RX flash.

Provisioning initializes a NEW simulated machine. It is a host operation,
separate from the guest's SYSTEM -> Firmware Update menu.
"""
from contextlib import contextmanager
import ctypes
import fcntl
import hashlib
import os
from pathlib import Path
import stat
import struct
import tempfile

import coldchain
from firmware_bin import BASE, read_region, verify_bin
from media import decode_icons, icon_table, make_image

ICON_AT = 0x7d87454 * 512
ICON_SHA = '468b8e9ad32d2c45de732ab73aecce890a2f140cfe1c1e3a4bb09ac356143f48'
FILES = {'internal.img':64<<30, 'boot1.img':4<<20, 'rx.img':131072}
MARK = b'FP2 Studio eMMC lab v1\n'


def initialize(folder, package, *, combined=False, internal_root=None):
    # A power cut before the rename leaves no partially published machine.
    with tempfile.TemporaryDirectory(dir=folder.parent,prefix='.create-') as tmp:
        stage=Path(tmp)/'new'
        provision(stage,package)
        if combined:
            from update_media import initialize as make_combined
            make_combined(stage,package=package,internal_root=internal_root)
        if folder.exists():
            raise FileExistsError(folder)
        stage.rename(folder)


def provision(folder, package):
    """Create a new factory fixture, never modify an installed system."""
    folder = Path(folder)
    verify_bin(package)
    raw = read_region(package,'1002')
    from firmware import split_image
    parts = split_image(raw)
    icons = decode_icons(read_region(package,'3004')).translate(icon_table(parts[1]))
    sub = read_region(package,'2000')
    folder.mkdir(mode=0o700)
    make_image(folder)
    with (folder/'boot1.img').open('xb') as f:
        f.truncate(FILES['boot1.img'])
    with (folder/'rx-data.img').open('xb') as f:
        f.write(b'\xff'*8192)
        f.flush()
        os.fsync(f.fileno())
    with (folder/'rx.img').open('xb') as f:
        f.write(sub)
        os.fsync(f.fileno())
    with (folder/'internal.img').open('r+b') as f:
        f.seek(ICON_AT)
        f.write(icons)
    coldchain.provision(folder,parts)
    inspect(folder)
    with (folder/'machine').open('xb') as f:
        f.write(MARK)
        os.fsync(f.fileno())


def check_parts(parts):
    digest = hashlib.sha256()
    for index,(kind,chunk) in enumerate(zip((0,1,2,2,2,4),parts,strict=True)):
        digest.update(struct.pack('<8sHHI',b'MILBEAUT',kind,index,len(chunk)))
        digest.update(chunk)
    if digest.hexdigest()!=BASE.stock['1002']:
        raise ValueError('虚拟系统分段不完整，启动已停止。')


def _combined(folder):
    path=folder/'emmc.img'
    # A dangling link is a broken active disk, never a reason to load a mirror.
    return path.exists() or path.is_symlink()


def _read_rx(folder,combined):
    for name,size in FILES.items():
        if name=='rx.img':
            continue
        path=folder/name
        if combined and not (path.exists() or path.is_symlink()):
            continue  # legacy split files may accompany an upgraded Studio disk
        meta=path.lstat()
        if not stat.S_ISREG(meta.st_mode) or meta.st_size!=size or meta.st_nlink!=1:
            raise ValueError('虚拟磁盘文件不正确。')
    data=folder/'rx-data.img'
    if data.exists() or data.is_symlink():
        meta=data.lstat()
        if not stat.S_ISREG(meta.st_mode) or meta.st_size!=8192 or meta.st_nlink!=1:
            raise ValueError('副控数据存储文件不正确。')
    with os.fdopen(os.open(folder/'rx.img',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        meta=os.fstat(f.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink!=1 or meta.st_size!=FILES['rx.img']:
            raise ValueError('副控映像不完整。')
        rx=f.read(FILES['rx.img'])
    if len(rx)!=FILES['rx.img']:
        raise ValueError('副控映像不完整。')
    if combined:
        # rx-flash.inc maps the writable 128 KiB flash at 0xfffe0000.
        # rx-clock.inc fetches the little-endian reset PC from its last word.
        vector=struct.unpack_from('<I',rx,len(rx)-4)[0]
        if not 0xfffe0000<=vector<0xfffffffc:
            raise ValueError('副控复位地址超出虚拟闪存范围。')
    elif hashlib.sha256(rx).hexdigest()!=BASE.stock['2000']:
        raise ValueError('副控映像不完整。')
    return rx


def inspect(folder):
    combined=_combined(folder)
    rx=_read_rx(folder,combined)
    if combined:
        from update_media import inspect_image
        return inspect_image(folder),rx
    parts=coldchain.read_parts(folder)
    check_parts(parts)
    with (folder/'internal.img').open('rb') as f:
        f.seek(ICON_AT)
        if hashlib.sha256(f.read(0x2880000)).hexdigest()!=ICON_SHA:
            raise ValueError('图标存储不完整。')
    return parts,rx


@contextmanager
def locked(folder):
    folder=Path(folder)
    with (folder/'machine').open('rb') as f:
        if f.read(len(MARK)+1)!=MARK:
            raise ValueError('不是 FP2 Studio 实验盘。')
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield folder


def snapshot(folder, destination):
    """Offline APFS copy-on-write clone. Restores always use a NEW directory."""
    clone=ctypes.CDLL(None,use_errno=True).clonefile
    clone.argtypes=(ctypes.c_char_p,ctypes.c_char_p,ctypes.c_int)
    clone.restype=ctypes.c_int
    destination=Path(destination)
    with locked(folder) as source:
        inspect(source)
        destination.mkdir(mode=0o700)
        names=[name for name in FILES if (source/name).exists()]
        names.append('machine')
        if (source/'rx-data.img').is_file():
            names.append('rx-data.img')
        if _combined(source):
            names.insert(0,'emmc.img')
        for name in names:
            if clone(os.fsencode(source/name),os.fsencode(destination/name),0):
                raise OSError(ctypes.get_errno(),'无法创建本地写时复制快照',name)
        inspect(destination)


def boot(folder):
    """Run 00_boot on the active disk. boot_image checks its own eMMC readback."""
    combined=_combined(folder)
    if combined:
        rx=_read_rx(folder,True)
    else:
        reference,rx = inspect(folder)
    native = Path(__file__).resolve().parent
    qemu = native/'.build'/'cold-qemu-system-aarch64'
    if not qemu.is_file() and native.parents[2].name=='Resources':
        qemu = native.parents[3]/'MacOS'/'cold-qemu-system-aarch64'
    with tempfile.TemporaryDirectory(dir=folder,prefix='.startup-') as tmp:
        log = Path(tmp)/'boot.log'
        if combined:
            from update_media import boot_image
            loaded = boot_image(folder,qemu=qemu,log=log)
            log.replace(folder/'boot.log')
            return loaded,rx
        loaded = coldchain.boot_parts(folder,qemu=qemu,log=log)
        if loaded!=reference:
            raise ValueError('冷启动载入的数据与虚拟系统盘不符。')
        log.replace(folder/'boot.log')
    return loaded,rx
