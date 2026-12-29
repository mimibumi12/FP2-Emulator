"""Build a new, temporary MBR + exFAT medium for isolated camera tests."""
import struct
from pathlib import Path

SECTOR=512
START=2048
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
        fp.truncate(64*1024**3)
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

def make_card(directory, card_root):
    """Provide a disposable raw exFAT SDXC image to the guest. Host media
    is only read here. A guest format cannot alter the user's library."""
    from FATtools import Volume, disk
    from unittest.mock import patch
    target=make_image(directory,filename='sd.img',end=0x8000000)
    if not card_root:
        return
    from studio_card import media_paths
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
                    while chunk:=src.read(1024*1024):
                        handle.write(chunk)
                finally:
                    handle.close()
    finally:
        root.close()
        root.boot.stream.disk.close()


if __name__=='__main__':
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        print(make_image(td).stat().st_size)
