"""Build a new, temporary MBR + exFAT medium for isolated camera tests."""
from functools import cache
import hashlib
import json
import os
import re
import struct
from pathlib import Path

SECTOR=512
START=2048
STUDIO_SD_SIZE=256<<30
STUDIO_SD_NAME='NativeSD256.img'

def sd_size():
    return STUDIO_SD_SIZE if os.getenv('FP2_STUDIO_256')=='1' else 64<<30

# The camera itself first accessed the last 0x2a0000 sectors for private data.
END=0x7d60000


def icon_table(program):
    codes=bytes.fromhex('008000080010002000400004000200018000')
    table=bytes([0,*range(241,256),*range(16,241),*range(1,16)])
    if codes not in program or table not in program:
        raise ValueError('1002 主程序缺少 FP2 1.01 图标解码表。')
    return table


def decode_icons(src):
    import subprocess
    tool=Path(__file__).resolve().parent/'.build/icon-decode'
    try:
        data=subprocess.run([tool],input=src,stdout=subprocess.PIPE,check=True,timeout=15).stdout
    except subprocess.SubprocessError as exc:
        raise ValueError('3004 图标无法按 FP2 1.01 格式完整解码。') from exc
    if len(data)!=0x2880000:
        raise ValueError('3004 图标数据不完整。')
    return data


def icon_pixels(program):
    from firmware import segment
    return decode_icons(segment('3004')).translate(icon_table(program))


def make_image(directory,program=None,*,filename="internal.img",end=END):
    from FATtools import disk, mkfat, Volume
    target=Path(directory)/filename
    with target.open('xb') as fp:
        fp.truncate(max(64<<30, end*SECTOR))
        fp.seek(446)
        fp.write(struct.pack('<B3sB3sII',0,b'\x20\x21\x00',7,b'\xfe\xff\xff',START,end-START))
        fp.seek(510)
        fp.write(b'\x55\xaa')
    store=target.open('r+b')
    try:
        part=disk.partition(store,START*SECTOR,(end-START)*SECTOR)
        if mkfat.exfat_mkfs(part,part.size,params={'wanted_cluster':131072}):
            raise RuntimeError("exFAT format failed")
        part.close()
    finally:
        store.close()
    # FATtools accepts a byte offset, but exFAT records partition offsets in sectors.
    with target.open('r+b') as fp:
        fp.seek(START*SECTOR)
        vbr=bytearray(fp.read(11*SECTOR))
        if vbr[3:11]!=b'EXFAT   ': raise ValueError('No VBR')
        struct.pack_into('<Q',vbr,64,START)
        checksum=mkfat.boot_exfat().GetChecksum(vbr)
        fp.seek(START*SECTOR)
        fp.write((vbr+struct.pack('<I',checksum)*(SECTOR//4))*2)
    # FATtools on macOS otherwise sizes regular files through a device ioctl.
    from unittest.mock import patch
    with patch.object(disk,"get_size",lambda name: Path(name).stat().st_size):
        root=Volume.vopen(str(target),'rb')
    try:
        names=root.listdir()
        if names: raise ValueError('Unexpected initial files')
    finally:
        root.close()
        root.boot.stream.disk.close()
    if program is not None:
        # Two contiguous reads performed by the camera at boot.
        data=icon_pixels(program)
        with target.open('r+b') as fp:
            fp.seek(0x7d87454*SECTOR)
            fp.write(data)
        return data
    return target


def make_card(directory, card_root, *, internal_root=None, update_bin=None):
    """Seed the two disposable guest volumes before QEMU opens either one.
    Only the exFAT partition is writable here, leaving private eMMC data intact.
    """
    target=make_image(directory,filename='sd.img',end=sd_size()//SECTOR)
    if card_root:
        _populate(target,card_root)
    if update_bin is not None:
        seed_update(target,update_bin)
    if internal_root:
        _populate(Path(directory)/'internal.img',internal_root)


# The standalone simulator fixture is only an input to the isolated SD
# peripheral. Keep it separate from the catalogue of official packages.
LAB_3290_SHA = 'd60e094ccc3d2852d8a69fa73f52e02b723396f93370393ebcf5d13b567800ec'


NATIVE_3290_SHA = '9f2010feadfed8c341b0202a6211d3c767423389c3b30ea9cc84463ce3a464fc'


def _stage_lab_3290(source,handle,expected_size):
    expected=NATIVE_3290_SHA if os.getenv('FP2_NATIVE_SD')=='1' else LAB_3290_SHA
    if not os.getenv('FP2_SYSTEM_DISK') or source.is_symlink() or not source.is_file():
        raise ValueError('实验镜像仅用于独立虚拟系统盘。')
    digest=hashlib.sha256()
    with source.open('rb') as stream:
        if os.fstat(stream.fileno()).st_size!=expected_size:
            raise ValueError('实验镜像大小不符。')
        for pos in range(0,expected_size,1<<20):
            data=stream.read(min(1<<20,expected_size-pos))
            digest.update(data)
            handle.write(data)
        if stream.read(1) or digest.hexdigest()!=expected:
            raise ValueError('实验镜像内容不符。')
    return expected


def seed_update(target,source):
    """Stage an exact, hash-pinned update in the private virtual SD."""
    from FATtools import Volume,disk
    from unittest.mock import patch
    from firmware_bin import BASE,verify_bin
    with patch.object(disk,'get_size',lambda path:Path(path).stat().st_size):
        root=Volume.vopen(str(target),'r+b')
    try:
        if root.find(BASE.filename):
            raise FileExistsError(BASE.filename)
        handle=root.create(BASE.filename)
        try:
            source=Path(source)
            if source.suffix=='.fp2sim':
                expected=_stage_lab_3290(source,handle,BASE.size)
            else:
                expected=verify_bin(source,output=handle).digest
            handle.seek(0)
            start=START*SECTOR+handle.File.realtell()
        finally:
            handle.close()
    finally:
        root.close()
        root.boot.stream.disk.close()
    # A new card has a single contiguous run. Verify actual bytes in the
    # backing file before allowing the VM to use it or logging a sector span.
    digest=hashlib.sha256()
    with target.open('rb') as f:
        f.seek(start)
        for offset in range(0,BASE.size,1<<20):
            digest.update(f.read(min(1<<20,BASE.size-offset)))
    if digest.hexdigest()!=expected:
        raise ValueError('虚拟 SD 卡中的完整固件与原始文件不一致。')
    return start//SECTOR


@cache
def _jpeg_template():
    # Empty EXIF directory from the built-in 1.01 program, including its
    # MakerNote layout. Do not take templates from imported firmware or photos.
    from firmware import ROOT, original_segment
    template=original_segment(ROOT,'1002')[0x1023820:0x1023820+0x2dc8]
    if hashlib.sha256(template).hexdigest()!='773ddd2a1bbdc91b6f5a3de6263fefd31cbd609b037ee08fe796698877889e6b':
        raise ValueError('原厂固件的照片模板不匹配。')
    return template


def _guest_header(src):
    """Adapt just Studio's known ImageIO JPEG sizes in the disposable image.
    Reuse the actual thumbnail and leave the compressed image body unchanged.
    Other JPEGs (including older black frames) pass through untouched.
    """
    raw=src.read(65536)
    src.seek(0)
    if not (raw.startswith(b'\xff\xd8\xff\xe0\x00\x10JFIF\0') and
            raw[20:22]==b'\xff\xe1' and raw[24:34]==b'Exif\0\0MM\0*'):
        return
    body=22+int.from_bytes(raw[22:24],'big')
    if len(raw)<body+10 or raw[body:body+5]!=b'\xff\xc0\x00\x11\x08':
        return
    height,width,channels=struct.unpack_from('>HHB',raw,body+5)
    if (width,height) not in ((3840,2560),(3840,1620),(2880,2560)) or channels!=3:
        return
    # The only strings preceding the thumbnail in our ImageIO output are
    # the software and capture dates. Do not copy other user metadata.
    start=raw.find(b'\xff\xd8',34,body)
    match=re.search(rb'FP2 Studio\0+([0-9]{4}:[0-9]{2}:[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}\0)',
                    raw[34:start])
    if start<0 or not match or raw[body-2:body]!=b'\xff\xd9':
        return
    thumb=raw[start:body]
    header=bytearray(_jpeg_template())
    if len(header)+len(thumb)-4>0xffff:
        return
    # Fixed offsets in the digest-pinned 1.01 APP1 directory. The stock
    # template contains no artist, copyright, camera ID or lens serial.
    header[0xda:0x11a]=b'FP2 Studio simulated capture'.ljust(64,b'\0')
    header[0x13c:0x157]=b'FP2 Studio'.ljust(27,b'\0')
    for offset in (0x158,0x4fa,0x50e,0x2db3):
        header[offset:offset+20]=match[1]
    struct.pack_into('<I',header,0x2d89,len(thumb))
    struct.pack_into('<I',header,0x39e,width)
    struct.pack_into('<I',header,0x3aa,height)
    header.extend(thumb)
    struct.pack_into('>H',header,4,len(header)-4)
    src.seek(body)
    return header


def _populate(target,card_root):
    from FATtools import Volume, disk
    from unittest.mock import patch
    from studio_card import media_paths,identity
    entries=[]
    with patch.object(disk,'get_size',lambda path:Path(path).stat().st_size):
        root=Volume.vopen(str(target),'r+b')
    try:
        for file in media_paths(card_root):
            parent=root
            for folder in file.relative_to(card_root).parts[:-1]:
                parent=parent.mkdir(folder)
            with file.open('rb') as src:
                handle=parent.create(file.name)
                try:
                    if file.suffix=='.JPG' and (header:=_guest_header(src)):
                        handle.write(header)
                    while chunk:=src.read(1024*1024):
                        handle.write(chunk)
                finally:
                    handle.close()
                parent.stream.seek(handle.Entry._pos)
                pos=START*SECTOR+parent.stream.realtell()
                entries.append((pos,file.relative_to(card_root).as_posix(),
                                identity(os.fstat(src.fileno())),len(handle.Entry._buf)//32))
    finally:
        root.close()
        root.boot.stream.disk.close()
    target.with_suffix('.entries').write_text(json.dumps(entries))


if __name__=='__main__':
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        print(make_image(td).stat().st_size)
