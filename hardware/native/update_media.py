"""Isolated 1.01 update disk, QEMU boot1 + boot2 + user. Never writes installed files."""
from pathlib import Path
import errno
import os
import stat
import struct
import tempfile

from coldchain import DRAM, RECORD, SECTOR, SIZES, TABLE_BYTES
from media import make_image
from system_disk import ICON_AT, inspect

USER = 8 << 20
USER_SIZE = 64 << 30
TABLE_LBA = 0x7d00000
DATA_LBA = TABLE_LBA + 0x300
BOOT_LBA = 4
GROUPS = (0, 1, 2, 2, 2, 4)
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


def inspect_image(folder):
    """Read the boot block and five components from addresses in the disk.
    Layout checks are separate from the caller's component digest checks.
    """
    path=Path(folder)/'emmc.img'
    meta=path.lstat()
    if not stat.S_ISREG(meta.st_mode) or meta.st_nlink!=1 or meta.st_size!=USER+USER_SIZE:
        raise ValueError('Invalid eMMC backing')
    with path.open('rb') as f:
        header=f.read(2*SECTOR)
        size,offset=struct.unpack_from('<II',header,12)
        table,=struct.unpack_from('<I',header,64)
        if (size,offset,table)!=(SIZES[0],BOOT_LBA*SECTOR,TABLE_LBA):
            raise ValueError('Invalid boot1 geometry')
        f.seek(offset)
        parts=[f.read(size)]
        f.seek(USER+table*SECTOR)
        data=f.read(TABLE_BYTES)
        if struct.unpack_from('<I',data)[0]!=0x30000:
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
            if (i==0 and n!=TRAINING_SECTORS*SECTOR) or n>CAPACITY[i]*SECTOR or (i and n!=SIZES[i] and (i!=1 or n!=17400448)):
                raise ValueError(f'Unexpected slot {i} size')
            cursor += allocation or (n+SECTOR-1)//SECTOR
            if cursor>0x7d64000:
                raise ValueError('System slots exceed the reserved space')
            if i:
                f.seek(USER+start*SECTOR)
                parts.append(f.read(n))
                if len(parts[-1])!=n:
                    raise EOFError('Truncated component')
        return parts


# Accepted offline fixtures, independent of the official update catalogue.
STOCK_MAIN = '995c84fd1c16c612fdc83061a91d39798fb7a19e18f66c00a10edd23da9cfe34'
LAB_MAIN = '962a9b1a93bd0bbd6dbbd4189b4802e118363104a408c7699bb075ad391bc06d'
NATIVE_MAIN = '408d2cc56c8b50ef5a4f16e8f22bd1a8b3ebc85f0f88eeed9128b69323002493'
STOCK_0002 = '08e524899c95c53b9241b448732f8f597ec36306d9c66a146a8f266de8a5637e'
DIGESTS = (
    ('fad6be59c3877093426aa75280856604a1bfef21d2151f5b1ebd61b5f87ba741',),
    (STOCK_MAIN, LAB_MAIN, NATIVE_MAIN, STOCK_0002),
    ('98ec7173a1dcb0786b7eaccc869af9ea48c902b1c7306ce84ef1f2a22eb58b94',),
    ('54192396e595eb03d08d36c4328ba9c62a151260bba789a71e435d02ba3fb27c',),
    ('e322079e7bbac9a437f08ae3c3b15d6a1a35fd85dc10d50759050b74822aada1',),
    ('27a3a9857dc2d65e34d6f008e244ae147594c23b127bc6f6cc4d192b6281f33e',),
)


def boot_image(folder, qemu, log=None, *, timeout=45):
    """Cold-start the combined eMMC under QEMU's private snapshot.
    Group 1 is RTOS only. Group 2 payloads are read by the host from the
    same validated disk for Studio's separate Linux/application phase.
    """
    import coldchain
    import hashlib
    folder=Path(folder)
    report=['FP2 1.01 combined eMMC, boot1 LBA 4, group 1 RTOS']
    try:
        parts=inspect_image(folder)
        for i,part in enumerate(parts):
            digest=hashlib.sha256(part).hexdigest()
            report.append(f'eMMC {i} size={len(part)} sha256={digest}')
            if digest not in DIGESTS[i]:
                raise ValueError(f'Unrecognized eMMC component {i}')
        with tempfile.TemporaryDirectory(prefix='fp2-boot-') as temp:
            tmp=Path(temp)
            (tmp/'boot').write_bytes(parts[0])
            (tmp/'emmc').symlink_to((folder/'emmc.img').resolve())
            coldchain._run(tmp,Path(qemu).resolve(),timeout,report)
            ram=(tmp/'ram1').read_bytes()[:len(parts[1])]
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
    import hashlib
    main = inspect_image(folder)[1]
    digest = hashlib.sha256(main).hexdigest()
    names = {STOCK_MAIN:'1.01.3288', STOCK_0002:'1.01.3289', LAB_MAIN:'1.01.3290', NATIVE_MAIN:'1.01.3290 · 9:8'}
    if digest not in names:
        raise ValueError('Unrecognized RTOS image on the test disk')
    return names[digest]
