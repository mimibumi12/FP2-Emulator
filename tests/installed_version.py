"""Exercise the Studio eMMC reader on private sparse disks, without flashing hardware."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
NATIVE=ROOT/'hardware/native'
sys.path.insert(0,str(NATIVE))
import coldchain
import update_media as disk

IMAGES=ROOT.parent/'FP2-Analysis/output/FP2_V101_完整提取/images'
QEMU=NATIVE/'.build/cold-qemu-system-aarch64'


def program(build,*,reader=64,record=288):
    """Relocated version record and two independent FP2 1.01 readouts."""
    raw=bytearray(512)
    struct.pack_into('<IIII',raw,reader,0xb40000a0,0xd2800182,0x90000001,
                     0xf9400021|(((reader+32)//8)<<10))
    struct.pack_into('<Q',raw,reader+32,disk.DRAM[1]+record)
    struct.pack_into('<II',raw,reader+80,0x52800000|(build<<5),0xd65f03c0)
    struct.pack_into('<BBBxII',raw,record,1,1,0,build,1)
    return raw


def image(folder,parts,packed):
    """Write six components using the stock and updater variants of the eMMC table."""
    table=disk._table()
    cursor=disk.LBAS[1]
    path=folder/'emmc.img'
    with path.open('xb') as f:
        f.truncate(disk.USER+disk.USER_SIZE)
        f.write(struct.pack('<IIIII4s',0x10001,0x8200000,0x8200000,len(parts[0]),disk.BOOT_LBA*512,b'PC8'))
        f.seek(64)
        f.write(struct.pack('<I',disk.TABLE_LBA))
        f.seek(disk.BOOT_LBA*512)
        f.write(parts[0])
        for i,part in enumerate(parts[1:],1):
            count=0 if packed else disk.CAPACITY[i]
            struct.pack_into('<III',table,disk.RECORD*i+16,len(part),count,cursor)
            f.seek(disk.USER+cursor*512)
            f.write(part)
            cursor+=count or (len(part)+511)//512
        f.seek(disk.USER+disk.TABLE_LBA*512)
        f.write(table)
    return path


class Version(unittest.TestCase):
    def test_relocated_and_conflicting_readouts(self):
        for n in (0x3288,0x3289,0x3290,0x3291,0x3292,0x34af):
            data=program(n,reader=104,record=360)
            self.assertEqual(disk.main_version(data),f'1.01.{n:04X}')
            data[364]^=1
            self.assertEqual(disk.main_version(data),'unknown')
        self.assertEqual(disk.main_version(b''),'unknown')
        self.assertEqual(disk.main_version(program(1)[:256]),'unknown')
        self.assertEqual(disk.main_version(program(2)[:128]),'unknown')

    @unittest.skipUnless(IMAGES.exists(),'local FP2 images required')
    def test_both_original_readers_and_interrupted_copy(self):
        old=(IMAGES/'1002/01_main.bin').read_bytes()
        new=(IMAGES/'0002/01_main.bin').read_bytes()
        self.assertEqual(disk.main_version(old),'1.01.3288')
        self.assertEqual(disk.main_version(new),'1.01.3289')
        self.assertEqual(disk.main_version(new[:4<<20]+old[4<<20:]),'unknown')


@unittest.skipUnless((IMAGES/'1002').exists(),'local FP2 images required')
class Installed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts=[p.read_bytes() for p in sorted((IMAGES/'1002').glob('0*'))]
        assert tuple(map(len,cls.parts))==disk.SIZES

    def test_new_build_and_layout_bounds(self):
        for packed in (True,False):
            with self.subTest(packed=packed),tempfile.TemporaryDirectory() as d:
                base=Path(d)
                path=image(base,[self.parts[0],program(0x3292),*self.parts[2:]],packed)
                self.assertEqual(disk.installed_build(base),'1.01.3292')
                with path.open('r+b') as f:
                    f.seek(disk.USER+disk.TABLE_LBA*512+disk.RECORD+16)
                    limit=(disk.DRAM[2]-disk.DRAM[1]) if packed else disk.CAPACITY[1]*512
                    f.write(struct.pack('<I',limit+1))
                with self.assertRaises(ValueError):disk.inspect_image(base)

    def test_tightly_packed_slots_are_not_limited_to_factory_allocation(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            data=self.parts[5].ljust(disk.CAPACITY[5]*512+512,b'\0')
            image(base,[*self.parts[:5],data],True)
            self.assertEqual(disk.inspect_image(base)[5],data)

    def test_packed_slot_overrun_and_boot_ram_bounds(self):
        for i,length in ((0,0x100001),(2,disk.DRAM[4]-disk.DRAM[2]+1),
                         (4,disk.DRAM[3]-disk.DRAM[4]+1),(5,0xffffffff)):
            with self.subTest(slot=i),tempfile.TemporaryDirectory() as d:
                base=Path(d)
                path=image(base,self.parts,True)
                with path.open('r+b') as f:
                    f.seek(disk.USER+disk.TABLE_LBA*512+i*disk.RECORD+16 if i else 12)
                    f.write(struct.pack('<I',length))
                with self.assertRaises(ValueError):disk.inspect_image(base)

    def test_reject_bad_ddr_and_bad_target(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            path=image(folder,self.parts,True)
            def short(tmp,*args,**kwargs):
                (tmp/'ram1').write_bytes(self.parts[1][:-1])
            with patch.object(coldchain,'_run',short),self.assertRaisesRegex(ValueError,'DDR|readback'):
                disk.boot_image(folder,QEMU)
            with path.open('r+b') as f:
                f.seek(disk.USER+disk.TABLE_LBA*512+disk.RECORD+32)
                f.write(struct.pack('<Q',disk.DRAM[2]))
            with self.assertRaises(ValueError):disk.inspect_image(folder)

    @unittest.skipUnless(QEMU.is_file(),'cold-boot QEMU required')
    def test_actual_cold_loader_reads_all_extra_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            main=self.parts[1]+b'FP2-TEST'*64
            parts=[self.parts[0],main,*self.parts[2:]]
            image(base,parts,True)
            self.assertEqual(disk.boot_image(base,QEMU),parts)
            self.assertEqual(disk.inspect_image(base),parts)


if __name__=='__main__':unittest.main()
