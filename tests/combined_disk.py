"""Offline storage checks only. Never open an installed Studio profile or start QEMU."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'hardware/native'))
import system_disk as disk
import update_media
from firmware_bin import BASE


class CombinedDisk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.factory=Path(tmp.name)/'factory'
        disk.initialize(cls.factory,ROOT/'.local/原厂资料'/BASE.filename,combined=True)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)/'machine'
        disk.snapshot(self.factory,self.folder)

    def test_installed_images(self):
        # A different code byte exercises storage identity only. Never execute it.
        rx=self.folder/'rx.img'
        changed=bytearray(rx.read_bytes())
        changed[0]^=1
        rx.write_bytes(changed)
        self.assertEqual(disk.inspect(self.folder)[1],changed)
        # A stale factory mirror must not be mistaken for the active eMMC.
        with (self.folder/'boot1.img').open('r+b') as f:
            f.seek(64)
            f.write(bytes(4))
        archived=self.folder.with_name('snapshot')
        disk.snapshot(self.folder,archived)
        self.assertEqual(disk.inspect(archived)[1],changed)
        self.assertEqual((archived/'rx-data.img').read_bytes(),(self.folder/'rx-data.img').read_bytes())
        # Stand in only for the external QEMU process. This checks boot dispatch.
        def loader(folder,*,qemu,log):
            log.write_text('storage unit test')
            return update_media.inspect_image(folder)
        with patch.object(update_media,'boot_image',side_effect=loader) as run:
            parts,active=disk.boot(archived)
            run.assert_called_once()
        self.assertEqual(parts,update_media.inspect_image(self.factory))
        self.assertEqual(active,changed)

    def test_split_remains_strict(self):
        (self.folder/'emmc.img').rename(self.folder/'archived.img')
        rx=self.folder/'rx.img'
        raw=rx.read_bytes()
        rx.write_bytes(bytes([raw[0]^1])+raw[1:])
        with self.assertRaises(ValueError):
            disk.inspect(self.folder)
        rx.write_bytes(raw)
        with (self.folder/'boot1.img').open('r+b') as f:
            f.seek(64)
            f.write(bytes(4))
        with self.assertRaises(ValueError):
            disk.inspect(self.folder)

    def test_snapshot_without_split_mirrors(self):
        for name in ('boot1.img','internal.img'):
            (self.folder/name).rename(self.folder/(name+'.unused'))
        archived=self.folder.with_name('snapshot')
        disk.snapshot(self.folder,archived)
        self.assertEqual(disk.inspect(archived)[0],update_media.inspect_image(self.factory))
        self.assertFalse((archived/'internal.img').exists())

    def test_damaged_active_disk_is_not_replaced_by_split_copy(self):
        path=self.folder/'emmc.img'
        with path.open('r+b') as f:
            f.seek(64)
            f.write(bytes(4))
        with self.assertRaises(ValueError):
            disk.inspect(self.folder)
        path.rename(self.folder/'damaged')
        path.symlink_to('absent.img')
        with self.assertRaises((ValueError,OSError)):
            disk.inspect(self.folder)

    def test_invalid_rx(self):
        rx=self.folder/'rx.img'
        raw=rx.read_bytes()
        for damaged in (raw[:-1],raw[:-4]+bytes(4),b'\xff'*len(raw)):
            rx.write_bytes(damaged)
            with self.assertRaises(ValueError):
                disk.inspect(self.folder)
        rx.write_bytes(raw)
        with (self.folder/'rx-data.img').open('ab') as f:
            f.write(b'X')
        with self.assertRaises(ValueError):
            disk.inspect(self.folder)

    def test_link_safety(self):
        for name in ('emmc.img','rx.img','rx-data.img'):
            path=self.folder/name
            saved=path.with_suffix('.orig')
            path.rename(saved)
            path.symlink_to(saved)
            with self.assertRaises((ValueError,OSError)):
                disk.inspect(self.folder)
            path.unlink()
            os.link(saved,path)
            with self.assertRaises(ValueError):
                disk.inspect(self.folder)
            path.unlink()
            saved.rename(path)


if __name__=='__main__':unittest.main()
