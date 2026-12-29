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
sys.path.insert(0, str(ROOT/'FP2-VM/native'))
from firmware import DEFAULT, STOCK, image, parts, segment
from firmware_store import install, versions, verify
from media import icon_pixels

STOCK_BIN = ROOT/'原厂资料/FP2_V101.BIN'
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
        original = install(self.store, STOCK_BIN)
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
