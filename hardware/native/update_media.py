"""Isolated 1.01 update disk, QEMU boot1 + boot2 + user. Never writes installed files."""
from pathlib import Path
from contextlib import contextmanager
import errno
import os
import stat
import struct
import tempfile

from coldchain import DRAM, RECORD, SECTOR, SIZES, TABLE_BYTES
from media import make_image
from sd_package import format_version
from system_disk import ICON_AT, inspect

USER = 8 << 20
USER_SIZE = 64 << 30
TABLE_LBA = 0x7d00000
DATA_LBA = TABLE_LBA + 0x300
BOOT_LBA = 4
GROUPS = (0, 1, 2, 2, 2, 4)
# fp2-board.c maps 1 MiB for boot. peripherals.inc starts IPCU RAM at
# 0x4ff000000. Stop each loaded slot at the next physical destination.
BOOT_RAM = 1 << 20
DDR_END = (0, DRAM[2], DRAM[4], 0x4ff000000, DRAM[3], 0)
SYSTEM_END_LBA = 0x7d64000  # factory settings begin here (diagnose.py)
# Guest updater retains the existing sector allocation at +0x14. Slot 0
# is the DDR scratch area. Boundaries are lab conventions, not device LBAs.
TRAINING_SECTORS = 52  # CMD25 and 52 x 512 B writes during cold boot
CAPACITY = (TRAINING_SECTORS, 0xa000, 0x6000, 0x10000, 0x100, 0x800)
LBAS = tuple(DATA_LBA + sum(CAPACITY[:i]) for i in range(len(CAPACITY)))


def _table():
    data = bytearray(TABLE_BYTES)
    struct.pack_into('<II',data,0,0x30000,0x3288)
    for idx in range(16):
        pos = idx*RECORD
        if idx:
            data[pos+48:pos+RECORD] = b'\xff'*(RECORD-48)
        if idx<len(CAPACITY):
            struct.pack_into('<IIIIQQ',data,pos+16,SIZES[idx] if idx else TRAINING_SECTORS*SECTOR,
                             CAPACITY[idx],LBAS[idx],GROUPS[idx],DRAM[idx],
                             DRAM[idx] if idx in (1,2) else 0)
    return data


def _copy_volume(src,dst):
    """Copy only allocated extents of a freshly formatted 64 GiB exFAT image."""
    start = 0
    while start<USER_SIZE:
        try:
            start=os.lseek(src.fileno(),start,os.SEEK_DATA)
        except OSError as exc:
            if exc.errno==errno.ENXIO:
                break
            raise
        end = os.lseek(src.fileno(), start, os.SEEK_HOLE)
        if end<=start or end>TABLE_LBA*SECTOR:
            raise ValueError('Unexpected exFAT extent')
        dst.seek(USER+start)
        while start<end:
            piece=os.pread(src.fileno(),min(1<<20,end-start),start)
            if not piece:
                raise EOFError('Short exFAT read')
            dst.write(piece)
            start+=len(piece)


# Destinations of supplemental stock 1.01 payloads observed during the
# 1002 updater's CMD25 writes. Only used when creating fresh virtual disks.
FACTORY_LBAS = {
    '2003':0x07d7e120, '2005':0x07d7e520, '2006':0x07d7e6d4, '2007':0x07d7e800,
    '2008':0x07d7f23b, '2009':0x07d7f283, '200A':0x07d7f2cb, '200B':0x07d7f3eb,
}


def _factory_regions(package):
    from firmware_bin import NAME, ORIGINAL, verify_bin, read_region
    if package is None:
        # Source-checkout invocation without an explicit package.
        local=Path(__file__).resolve().parents[2]/'.local/原厂资料'/NAME
        package=local if local.is_file() else ORIGINAL/NAME
    package=Path(package)
    verify_bin(package)
    for key,lba in FACTORY_LBAS.items():
        yield USER+lba*SECTOR,read_region(package,key)


def initialize(folder, *, package=None, internal_root=None):
    """Create emmc.img beside an existing verified stock machine, once."""
    folder = Path(folder)
    path = folder/'emmc.img'
    if path.exists():
        raise FileExistsError(path)
    parts,_ = inspect(folder)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        volume = make_image(tmp,end=TABLE_LBA)
        if internal_root is not None:
            from media import _populate
            _populate(volume,internal_root)
        image = Path(tmp)/'emmc.img'
        with image.open('xb') as out, volume.open('rb') as src:
            out.truncate(USER+USER_SIZE)
            _copy_volume(src,out)
            header=bytearray(2*SECTOR)
            struct.pack_into('<IIIII4s',header,0,0x10001,0x8200000,0x8200000,
                             len(parts[0]),BOOT_LBA*SECTOR,b'PC8')
            struct.pack_into('<I',header,0x40,TABLE_LBA)
            out.seek(0)
            out.write(header)
            out.seek(BOOT_LBA*SECTOR)
            out.write(parts[0])
            out.seek(USER+TABLE_LBA*SECTOR)
            out.write(_table())
            for idx in range(1,len(parts)):
                out.seek(USER+LBAS[idx]*SECTOR)
                out.write(parts[idx])
            resources=list(_factory_regions(package))
            for pos,raw in resources:
                out.seek(pos)
                out.write(raw)
            with (folder/'internal.img').open('rb') as icons:
                icons.seek(ICON_AT)
                out.seek(USER+ICON_AT)
                out.write(icons.read(0x2880000))
            out.flush()
            os.fsync(out.fileno())
        with image.open('rb') as f:
            for pos,raw in resources:
                f.seek(pos)
                if f.read(len(raw))!=raw:
                    raise ValueError('Fresh supplemental region readback failed')
        if inspect_image(tmp)!=parts:
            raise ValueError('Fresh disk readback failed')
        os.link(image,path)
    return path


@contextmanager
def _image(folder):
    """Open a regular backing and check the complete table before reading any slot."""
    path=Path(folder)/'emmc.img'
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        meta=os.fstat(f.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink!=1 or meta.st_size!=USER+USER_SIZE:
            raise ValueError('Invalid eMMC backing')
        header=f.read(2*SECTOR)
        if len(header)!=2*SECTOR:
            raise ValueError('Truncated boot1 header')
        _,load,entry,size,offset=struct.unpack_from('<IIIII',header)
        table,=struct.unpack_from('<I',header,64)
        if (load,entry,offset,table)!=(0x8200000,0x8200000,BOOT_LBA*SECTOR,TABLE_LBA) or not 0<size<=BOOT_RAM:
            raise ValueError('Invalid boot1 geometry')
        spans=[(offset,size)]
        f.seek(USER+table*SECTOR)
        data=f.read(TABLE_BYTES)
        if len(data)!=TABLE_BYTES or struct.unpack_from('<I',data)[0]!=0x30000:
            raise ValueError('Invalid user table')
        # The 1.01 updater preserves slot 0 but packs the new segments
        # back-to-back and clears the allocation field of slots 1..5.
        cursor=DATA_LBA
        packed=struct.unpack_from('<I',data,RECORD+20)[0]==0
        for i in range(len(CAPACITY)):
            n,allocation,start,group,addr,entry=struct.unpack_from('<IIIIQQ',data,i*RECORD+16)
            reserved = 0 if packed and i else CAPACITY[i]
            if (allocation,start,group,addr,entry)!=(reserved,cursor,GROUPS[i],DRAM[i],DRAM[i] if i in (1,2) else 0):
                raise ValueError(f'Unexpected slot {i} position, capacity, group or target')
            if not n or (i==0 and n!=TRAINING_SECTORS*SECTOR) or (allocation and n>allocation*SECTOR):
                raise ValueError(f'Unexpected slot {i} size')
            if DDR_END[i] and addr+n>DDR_END[i]:
                raise ValueError(f'Slot {i} exceeds its DDR region')
            cursor += allocation or (n+SECTOR-1)//SECTOR
            if cursor>SYSTEM_END_LBA:
                raise ValueError('System slots exceed the reserved space')
            if i:
                spans.append((USER+start*SECTOR,n))
        yield f,spans


def _read(f,offset,n):
    f.seek(offset)
    part=f.read(n)
    if len(part)!=n:
        raise ValueError('Truncated eMMC component')
    return part


def inspect_image(folder):
    """Read installed components using the virtual board's actual slot table."""
    with _image(folder) as (f,spans):
        return [_read(f,*span) for span in spans]


def main_version(main):
    """Read the FP2 version record without executing the installed program.

    The 0002 and 1002 applications expose two separate build getters. Locate
    the 12-byte copy routine and follow its literal pointer, then cross-check
    the build returned by MOV W0,#build / RET. A partially flashed application
    can contain the start of one build and the record of another. The table's
    +4 word can lag one generation even after a successful upgrade.
    """
    prefix=struct.pack('<II',0xb40000a0,0xd2800182)  # CBZ X0; MOV X2,#12
    found=None
    pos=main.find(prefix)
    while 0<=pos<=len(main)-88:
        page,load=struct.unpack_from('<II',main,pos+8)
        if (pos%4==0 and page&0x9f00001f==0x90000001 and load&0xffc003ff==0xf9400021):
            # ADRP X1 / LDR X1,[X1,#offset] address the record pointer.
            delta=((page>>29)&3)|(((page>>5)&0x7ffff)<<2)
            if delta&0x100000:
                delta-=0x200000
            literal=((pos+8)&~4095)+(delta<<12)+((load>>10)&4095)*8
            mov,ret=struct.unpack_from('<II',main,pos+80)
            if (0<=literal<=len(main)-8 and mov&0xffe0001f==0x52800000 and ret==0xd65f03c0):
                record=struct.unpack_from('<Q',main,literal)[0]-DRAM[1]
                if not 0<=record<=len(main)-12:
                    return 'unknown'
                major,minor,extra,build,flag=struct.unpack_from('<BBBxII',main,record)
                if major>15 or extra>15 or flag!=1 or build!=((mov>>5)&65535):
                    return 'unknown'
                version=format_version(major,minor,extra,build)
                if found and found!=version:
                    return 'unknown'
                found=version
        pos=main.find(prefix,pos+4)
    return found or 'unknown'


def boot_image(folder, qemu, log=None, *, timeout=45):
    """Cold-start the combined eMMC under QEMU's private snapshot.
    Group 1 is RTOS only. Group 2 payloads are read by the host from the
    same validated disk for Studio's separate Linux/application phase.
    """
    import coldchain
    import hashlib
    folder=Path(folder)
    report=['FP2 combined eMMC, boot1 LBA 4, group 1 RTOS']
    try:
        parts=inspect_image(folder)
        for i,part in enumerate(parts):
            digest=hashlib.sha256(part).hexdigest()
            report.append(f'eMMC {i} size={len(part)} sha256={digest}')
        with tempfile.TemporaryDirectory(prefix='fp2-boot-') as temp:
            tmp=Path(temp)
            (tmp/'boot').write_bytes(parts[0])
            (tmp/'emmc').symlink_to((folder/'emmc.img').resolve())
            coldchain._run(tmp,Path(qemu).resolve(),timeout,report,main_size=len(parts[1]))
            ram=(tmp/'ram1').read_bytes()
            if ram!=parts[1]:
                raise ValueError('RTOS readback differs from the installed image')
            parts[1]=ram
            report.append(f'DDR {DRAM[1]:#x} {len(ram)} sha256={hashlib.sha256(ram).hexdigest()}')
            report.append('Linux, initrd and DTB: host read from eMMC group 2 for application handoff.')
        return parts
    finally:
        if log is not None:
            Path(log).write_text('\n'.join(report)+'\n',encoding='utf-8')


def installed_build(folder):
    """Report what the on-disk RTOS advertises, independently of boot success."""
    with _image(folder) as (f,spans):
        return main_version(_read(f,*spans[1]))
