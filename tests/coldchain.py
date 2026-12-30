"""Boot raw guest 00_boot in a disposable machine and verify DDR and failure paths."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

NATIVE=Path(__file__).resolve().parents[1]/'hardware/native'
sys.path.insert(0,str(NATIVE))
import coldchain as cold
import firmware


class ColdBoot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original=firmware.parts('1002')

    def setUp(self):
        temp=TemporaryDirectory(prefix='cold-case-')
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.user=self.root/'internal.img'
        for f,size in ((self.user,64<<30),(self.root/'boot1.img',4<<20)):
            with f.open('xb') as stream:
                stream.truncate(size)
        cold.provision(self.root,self.original)

    def test_power_cycle(self):
        expected=self.original
        self.assertEqual(cold.read_parts(self.root),expected)
        for i in range(2):
            log=self.root/f'boot-{i}.log'
            data=cold.boot_parts(self.root,log=log)
            self.assertEqual(data,expected)
            text=log.read_text()
            self.assertIn('Initialize eMMC...OK',text)
            self.assertIn('DDRPHY training success.',text)
            self.assertIn('Loading RTOS...OK',text)
            self.assertIn('EL3 to AArch64 EL1 PC 0x4d3000000',text)
            self.assertIn('CMD17 ARG[0x00000000]',text)
            for sector in (cold.TABLE_LBA,*cold.LBAS[1:]):
                self.assertIn(f'CMD18 ARG[{sector:#010x}]',text)
            print('boot',i+1,text.splitlines()[1],flush=True)
        # Guest's CMD25 must land in the disposable snapshot only.
        with self.user.open('rb') as stream:
            stream.seek((cold.TABLE_LBA+0x100)*cold.SECTOR)
            self.assertEqual(stream.read(19*512),bytes(19*512))

    def test_incomplete_install(self):
        with self.assertRaises(ValueError):
            cold.provision(self.root,self.original)
        with self.user.open('r+b') as stream:
            stream.seek(cold.TABLE_LBA*cold.SECTOR)
            stream.write(bytes(cold.TABLE_BYTES))
        with self.assertRaisesRegex(ValueError,'partition table'):
            cold.boot_parts(self.root)

    def test_loader_rejects_missing_training_group(self):
        # Isolate the original loader's error path without involving the
        # host's separate partition-table validator. No code bytes change.
        report=[]
        with (self.root/'emmc').open('xb') as disk:
            disk.truncate((64<<30)+(8<<20))
            disk.write((self.root/'boot1.img').read_bytes())
            disk.seek((8<<20)+cold.TABLE_LBA*cold.SECTOR)
            table=cold.table()
            struct.pack_into('<I',table,cold.RECORD*5+0x1c,2)
            disk.write(table)
        (self.root/'boot').write_bytes(self.original[0])
        with self.assertRaisesRegex(ValueError,'stopped before'):
            cold._run(self.root,NATIVE/'.build/cold-qemu-system-aarch64',45,report)
        text='\n'.join(report)
        self.assertIn('Not found Full-Training Reg data.',text)
        self.assertIn('DDRPHY training failed, abort.',text)
        self.assertNotIn('Loading RTOS',text)
        print(text.split('sdhci_send_command')[0],flush=True)


if __name__=='__main__':
    unittest.main()
