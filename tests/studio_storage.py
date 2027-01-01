"""Storage and startup checks that need no QEMU process or existing profile."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'),str(ROOT/'hardware/native')]
from bridge import Session
import diagnose
import firmware
from settings import CameraSettings, decode, SIZE, NAME


def sample(language):
    data = bytearray(SIZE)
    struct.pack_into('<I',data,0x2B50,0x20260014)
    struct.pack_into('<I',data,0x332C,language)
    for slot in range(6):
        struct.pack_into('<I',data,0x608*slot,slot+1)
    return bytes(data)


class StudioStorage(unittest.TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.profile = self.tmp/'profile'

    def camera(self, name):
        temp = self.tmp/name
        temp.mkdir()
        return CameraSettings(temp,self.profile)

    def test_atomic_save_and_corrupt_input(self):
        a = self.camera('one')
        a.output.write_bytes(sample(1))
        self.assertTrue(a.sync())
        path = self.profile/NAME
        self.assertEqual(decode(path.read_bytes()),sample(1))
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        bad = path.read_bytes()[:-1]
        path.write_bytes(bad)
        b = self.camera('two')
        self.assertIsNotNone(b.error)
        b.output.write_bytes(sample(9))
        self.assertFalse(b.sync())
        self.assertEqual(path.read_bytes(),bad)

    def test_lock_and_stale_write(self):
        first = Session(self.profile)
        self.addCleanup(first.close)
        second = Session(self.profile)
        self.addCleanup(second.close)
        self.assertIsNone(second.profile)
        self.assertIsNotNone(second.warning)
        a,b = self.camera('one'),self.camera('two')
        a.output.write_bytes(sample(1))
        self.assertTrue(a.sync())
        b.output.write_bytes(sample(2))
        self.assertFalse(b.sync())
        self.assertEqual(decode((self.profile/NAME).read_bytes()),sample(1))
        first.close()
        third = Session(self.profile)
        self.addCleanup(third.close)
        self.assertEqual(third.profile,self.profile)

    def test_guest_write_during_save(self):
        (self.tmp/'settings.in').touch()
        binary = self.tmp/'snapshot'
        subprocess.run(['cc', '-I', ROOT/'hardware/native',
                        ROOT/'tests/settings_snapshot.c', '-o', binary], check=True)
        subprocess.run([binary], cwd=self.tmp, check=True)

    def test_initramfs_identity(self):
        original = firmware.parts('1002')
        digest = hashlib.sha256(zlib.decompress(original[3],31)).digest()
        expected = firmware.dtb(original[4])
        chosen = expected['/chosen']
        with patch.object(diagnose,'ROOT',self.tmp):
            for path in (self.tmp,firmware.ROOT):
                diagnose.ROOT = path
                parts = list(original)
                diagnose.studio_initrd(parts)
                self.assertEqual(hashlib.sha256(parts[3]).digest(),digest)
                self.assertEqual(original[:3],parts[:3])
                chosen['linux,initrd-end'] = struct.pack('>Q',0x4e1010000+len(parts[3]))
                chosen['bootargs'] = chosen['bootargs'].replace(b'30121607',str(len(parts[3])).encode())
                self.assertEqual(firmware.dtb(parts[4]),expected)

    def test_updated_initramfs_uses_disk_bytes(self):
        import gzip
        original=firmware.parts('1002')
        data=b'070701'+bytes(120000)
        archive=gzip.compress(data,mtime=0)
        parts=list(original)
        parts[3]=archive+bytes(13)
        parts[4]=parts[4].replace(b'30121607',b'%08d'%len(archive))
        diagnose.studio_initrd(parts)
        self.assertEqual(parts[3],data)
        chosen=firmware.dtb(parts[4])['/chosen']
        self.assertEqual(chosen['linux,initrd-end'],struct.pack('>Q',0x4e1010000+len(data)))
        self.assertIn(b'initrd=0x4E1010000,120006 ',chosen['bootargs'])
        for payload in (b'070701raw',archive[:-10],archive+archive):
            parts=list(original)
            parts[3]=payload
            parts[4]=parts[4].replace(b'30121607',b'%08d'%len(payload))
            before=list(parts)
            diagnose.studio_initrd(parts)
            self.assertEqual(parts,before)


if __name__ == '__main__':
    unittest.main()
