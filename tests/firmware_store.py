"""Firmware import and worker validation. Uses fresh temporary stores only."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'hardware/native'))
from firmware import DEFAULT, STOCK, image, parts, segment
from firmware_store import install, versions, verify
from media import icon_pixels

STOCK_BIN = ROOT/'.local/原厂资料/FP2_V101.BIN'
DEMO = b'FP2 STUDIO DEMO'


class FirmwareStore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name)/'Firmware'
        self.src = Path(tmp.name)/'开发版'/'segments'
        self.src.mkdir(parents=True)
        for key in STOCK:
            name = key+'.bin'
            shutil.copyfile(DEFAULT/'segments'/name, self.src/name)

    def edit(self, key, offset, data):
        with (self.src/(key+'.bin')).open('r+b') as f:
            f.seek(offset)
            f.write(data)

    def test_bin_and_directory_match_one_snapshot(self):
        with patch('firmware_store.DEFAULT', self.store/'missing'):
            original = install(self.store, STOCK_BIN)
        package = self.store/original['id']
        self.assertFalse((package/'segments').exists())
        self.assertTrue((package/'FP2_V101.BIN').is_file())
        self.assertFalse(original['custom'])
        self.assertEqual(original['changed'], [])
        self.assertEqual(original, install(self.store, self.src))
        self.assertEqual(original, install(self.store, self.src.parent))
        self.assertEqual([original], versions(self.store))
        with patch.dict(os.environ, FP2_STUDIO_PACKAGE=str(self.store/original['id'])):
            for key in STOCK:
                self.assertEqual(segment(key), (self.src/(key+'.bin')).read_bytes())

    def test_custom_resources_and_isolation(self):
        self.edit('1002', 0xf493b8, DEMO)
        # Flip a literal bit without changing the icon stream's code lengths.
        self.edit('3004', 513, b'\x06')
        custom = install(self.store, self.src)
        self.assertEqual(custom['name'], '开发版')
        self.assertEqual(custom['changed'], ['1002', '3004'])
        self.assertTrue(custom['custom'])
        self.edit('1002', 0xf493b8, b'edited later')
        self.assertEqual(verify(self.store, custom['id']), custom)
        root = self.store/custom['id']
        with patch.dict(os.environ, FP2_STUDIO_PACKAGE=str(root)):
            program = parts('1002')[1]
            self.assertIn(DEMO, program)
            self.assertEqual(icon_pixels(program)[4], 13)
        self.assertNotIn(DEMO, image('1002'))
        self.assertNotIn(DEMO, (self.src/'1002.bin').read_bytes())

    def test_standalone_main_matches_complete_snapshot(self):
        program = self.src.parent/'01_main.bin'
        program.write_bytes(parts('1002')[1])
        original = install(self.store, STOCK_BIN)
        self.assertEqual(install(self.store, program), original)
        with program.open('r+b') as f:
            f.seek(0xf493b8 - 90144)
            f.write(DEMO)
        custom = install(self.store, program)
        self.assertEqual(custom['changed'], ['1002'])
        self.edit('1002', 0xf493b8, DEMO)
        self.assertEqual(install(self.store, self.src), custom)
        program.write_bytes(b'edited later')
        with patch.dict(os.environ, FP2_STUDIO_PACKAGE=str(self.store/custom['id'])):
            for key in STOCK:
                self.assertEqual(segment(key), (self.src/(key+'.bin')).read_bytes())

    def test_standalone_main_requires_matching_layout_and_stock_base(self):
        program = self.src.parent/'01_main.bin'
        app = parts('1002')[1]
        for bad in [app[:17400448], bytes([app[0]^1]) + app[1:],
                    app[:65536] + bytes(len(app)-65536)]:
            program.write_bytes(bad)
            with self.assertRaises(ValueError):
                install(self.store, program)
        program.write_bytes(app)
        self.edit('1002', 0xf493b8, DEMO)
        with patch('firmware_store.DEFAULT', self.src.parent):
            with self.assertRaises(ValueError):
                install(self.store, program)
        self.assertEqual(versions(self.store), [])

    def test_sd_exchange_checked_only_for_verified_custom_program(self):
        original = install(self.store, self.src)
        self.edit('1002', 0xf493b8, DEMO)
        custom = install(self.store, self.src)
        self.assertNotIn('sd_exchange', custom)
        self.assertTrue(verify(self.store, original['id'], check_sd=True)['sd_exchange'])
        self.assertTrue(verify(self.store, custom['id'], check_sd=True)['sd_exchange'])
        self.edit('1002', 0x50000, DEMO)
        code = install(self.store, self.src)
        self.assertFalse(verify(self.store, code['id'], check_sd=True)['sd_exchange'])

    def icon_folder(self):
        # Offsets from the 1.01 full extraction's resources/3004 manifest.
        folder = self.src.parent/'图标开发版'
        folder.mkdir()
        raw = (self.src/'3004.bin').read_bytes()
        (folder/'header.bin').write_bytes(raw[:512])
        (folder/'part_1.bin').write_bytes(raw[512:4625920])
        (folder/'part_2.bin').write_bytes(raw[4625920:9206240])
        (folder/'part_3.bin').write_bytes(raw[9206240:])
        return folder

    def test_icon_folder_matches_complete_snapshot(self):
        folder = self.icon_folder()
        self.assertEqual(install(self.store, folder), install(self.store, STOCK_BIN))
        with (folder/'part_1.bin').open('r+b') as f:
            f.seek(1)
            f.write(b'\x06')
        custom = install(self.store, folder)
        self.assertEqual(custom['name'], folder.name)
        self.assertEqual(custom['changed'], ['3004'])
        self.edit('3004', 513, b'\x06')
        self.assertEqual(custom, install(self.store, self.src))
        (folder/'part_1.bin').write_bytes(b'edited later')
        self.assertTrue(verify(self.store, custom['id'], check_sd=True)['sd_exchange'])
        with patch.dict(os.environ, FP2_STUDIO_PACKAGE=str(self.store/custom['id'])):
            self.assertEqual(icon_pixels(parts('1002')[1])[4], 13)

    def test_icon_folder_requires_intact_parts_and_header(self):
        folder = self.icon_folder()
        for name in ('header.bin', 'part_1.bin', 'part_2.bin', 'part_3.bin'):
            path = folder/name
            data = path.read_bytes()
            with self.subTest(name=name):
                path.write_bytes(data[:-1])
                with self.assertRaises(ValueError):
                    install(self.store, folder)
                path.write_bytes(data)
        # Changing an otherwise unused header byte must still fail.
        with (folder/'header.bin').open('r+b') as f:
            f.seek(511)
            f.write(b'\x01')
        with self.assertRaises(ValueError):
            install(self.store, folder)
        (folder/'header.bin').write_bytes((self.src/'3004.bin').read_bytes()[:512])
        part = folder/'part_1.bin'
        real = part.rename(folder.parent/'real.bin')
        with self.assertRaises(ValueError):
            install(self.store, folder)
        part.symlink_to(real)
        with self.assertRaises(ValueError):
            install(self.store, folder)
        part.unlink()
        part.write_bytes(bytes(real.stat().st_size))
        with self.assertRaises(ValueError):
            install(self.store, folder)
        self.assertEqual(versions(self.store), [])

    def test_icon_folder_rejects_mixed_sources_and_damaged_base(self):
        folder = self.icon_folder()
        self.edit('2000', 0, b'bad')
        with patch('firmware_store.DEFAULT', self.src.parent):
            with self.assertRaises(ValueError):
                install(self.store, folder)
        (folder/'1002.bin').touch()
        with self.assertRaises(ValueError):
            install(self.store, folder)
        (folder/'segments').mkdir()
        (folder/'1002.bin').rename(folder/'segments/1002.bin')
        with self.assertRaises(ValueError):
            install(self.store, folder)
        self.assertEqual(versions(self.store), [])

    def test_mismatch_and_incompatible_imports_are_not_published(self):
        with self.assertRaises(ValueError):
            install(self.store, self.src/'1002.bin')
        unknown = self.src/'FP2_V101.BIN'
        with unknown.open('xb') as f:
            f.truncate(STOCK_BIN.stat().st_size)
        with self.assertRaises(ValueError):
            install(self.store, unknown)
        for key, offset in [('1002', 0), ('1002', 90144), ('1002', 17532048),
                            ('2000', 0), ('3004', 0)]:
            with self.subTest(key=key, offset=offset):
                path = self.src/(key+'.bin')
                with path.open('rb') as f:
                    f.seek(offset)
                    original = f.read(1)
                self.edit(key, offset, bytes([original[0]^1]))
                with self.assertRaises(ValueError):
                    install(self.store, self.src)
                self.edit(key, offset, original)
        (self.src/'2000.bin').rename(self.src/'real.bin')
        with self.assertRaises(ValueError):
            install(self.store, self.src)
        (self.src/'2000.bin').symlink_to(self.src/'real.bin')
        with self.assertRaises(ValueError):
            install(self.store, self.src)
        self.assertEqual(versions(self.store), [])
        self.assertEqual(list(self.store.iterdir()), [])

    def test_worker_rechecks_bytes_and_manifest(self):
        row = install(self.store, self.src)
        root = self.store/row['id']
        target = root/'segments/1002.bin'
        self.assertEqual(target.stat().st_mode & 0o777, 0o400)
        target.chmod(0o600)
        with target.open('r+b') as f:
            f.seek(0xf493b8)
            f.write(DEMO)
        with self.assertRaises(ValueError):
            verify(self.store, row['id'])
        with patch.dict(os.environ, FP2_STUDIO_PACKAGE=str(root)):
            with self.assertRaises(ValueError):
                image('1002')
        with self.assertRaises(ValueError):
            install(self.store, self.src)
        self.assertIn(DEMO, target.read_bytes())
        manifest = root/'manifest.json'
        data = json.loads(manifest.read_text())
        data['sha256']['1002'] = '0'*64
        manifest.chmod(0o600)
        manifest.write_text(json.dumps(data))
        self.assertEqual(versions(self.store), [])
        for bad in [row['id'], '../'+row['id'], str(root), '', None]:
            with self.assertRaises(ValueError):
                verify(self.store, bad)


if __name__ == '__main__':
    unittest.main()
