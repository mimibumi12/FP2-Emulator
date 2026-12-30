"""Version selection and old-profile compatibility. No access to user state."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'hardware/native')]
from bridge import Session
from firmware import DEFAULT, STOCK, parts
import firmware_bin as package
import firmware_store as store


BIN = ROOT/'.local/原厂资料/FP2_V101.BIN'
LEGACY_ID = '87d808cbbd3b844cd5a3bd13ca86a1985e5925e8e9723a13c133706719bd7d32'


class Versions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.library = self.home/'Firmware'

    def test_actual_manifest_and_two_images(self):
        version = package.verify_bin(BIN)
        manifest = json.loads((DEFAULT/'manifest.json').read_text())
        self.assertEqual(version.digest, manifest['source_sha256'])
        segments = {p['path']:p for p in manifest['segments']}
        for key, offset, size, digest in version.regions:
            item = segments[f'segments/{key}.bin']
            self.assertEqual((offset,size,digest), (item['offset'],item['size'],item['sha256']))
        a, b = parts('0002'), parts('1002')
        self.assertEqual([i for i,(x,y) in enumerate(zip(a,b)) if x!=y], [1])
        self.assertEqual(len(b[1])-len(a[1]), 41456)
        self.assertEqual(store.supported_versions(), [
            {'version':'1.01','image':'1002','filename':BIN.name}])
        self.assertEqual(store.builtin_entry()['version'], version.version)

    def test_legacy_id_and_manifest(self):
        renamed = self.home/'FP2_V222.BIN'
        shutil.copyfile(BIN,renamed)
        entry = store.install(self.library, renamed)
        self.assertEqual((entry['id'],entry['version'],entry['image']), (LEGACY_ID,'1.01','1002'))
        manifest = self.library/LEGACY_ID/'manifest.json'
        manifest.chmod(0o600)
        old = json.loads(manifest.read_text())
        del old['image']
        manifest.write_text(json.dumps(old))
        self.assertEqual(store.verify(self.library,LEGACY_ID), entry)
        for changes in [{'image':'0002'}, {'format':'FP2-2.22'}, {'image':None}]:
            manifest.write_text(json.dumps({**old,**changes}))
            self.assertEqual(store.versions(self.library), [])
            with self.assertRaises(ValueError):
                store.verify(self.library,LEGACY_ID)
            with self.assertRaises(ValueError):
                store.read_segment(manifest.parent,'1002')

    def test_unverified_file_cannot_replace_original(self):
        target = self.home/'Original'
        package.import_bin(BIN,target)
        before = (target/BIN.name).stat()
        wrong = self.home/BIN.name
        with wrong.open('xb') as f:
            f.truncate(BIN.stat().st_size)
        with self.assertRaisesRegex(ValueError,'校验失败'):
            package.import_bin(wrong,target)
        self.assertEqual(before.st_ino,(target/BIN.name).stat().st_ino)
        self.assertEqual(package.verify_bin(target/BIN.name),package.BASE)
        self.assertEqual(list(target.iterdir()), [target/BIN.name])

    def test_unsupported_inputs_leave_active_session_alone(self):
        vm = Session(self.home)
        self.addCleanup(vm.close)
        current = vm.import_firmware(BIN)
        vm.firmware = current['id']
        with patch.object(vm,'_stop') as stop, patch.object(vm,'start') as start:
            with self.assertRaisesRegex(ValueError,'0002'):
                vm.import_firmware(DEFAULT/'images/0002/01_main.bin')
            with self.assertRaisesRegex(ValueError,'ZIP'):
                vm.import_firmware(self.home/'FP2_Open_Source_Software_v1.00.zip')
            bad = self.home/'FP2_V222.BIN'
            bad.write_bytes(b'not a supported update')
            with self.assertRaisesRegex(ValueError,'大小不匹配'):
                vm.import_firmware(bad)
            with self.assertRaises((ValueError,OSError)):
                vm.switch_firmware('f'*64)
            stop.assert_not_called()
            start.assert_not_called()
            self.assertEqual(vm.firmware,current['id'])
            self.assertEqual(store.versions(self.library),[current])

    def test_size_collision_requires_exact_catalog_match(self):
        # Synthetic fixtures test routing only. They are never put in the
        # production registry, sent to the decoder, or booted.
        a,b = b'mock revision A', b'mock revision B'
        fixtures = tuple(replace(package.BASE,version=f'test-{i}',filename=f'test-{i}.BIN',
                                 size=len(data),digest=hashlib.sha256(data).hexdigest())
                         for i,data in enumerate((a,b)))
        source = self.home/'same-name.bin'
        with patch.object(package,'RELEASES',fixtures),patch.object(store,'RELEASES',fixtures):
            source.write_bytes(a)
            first = store.install(self.library,source)
            source.write_bytes(b)
            other = store.install(self.library,source)
            self.assertNotEqual(first['id'],other['id'])
            self.assertEqual(other['version'],'test-1')
            self.assertEqual(store.verify(self.library,first['id']),first)
            self.assertFalse(store.verify(self.library,other['id'],check_sd=True)['sd_exchange'])
            source.write_bytes(b'mock revision C')
            with self.assertRaises(ValueError):
                store.install(self.library,source)
            self.assertEqual(len(store.versions(self.library)),2)
        self.assertEqual(store.versions(self.library),[])
        self.assertEqual(store._id(STOCK),LEGACY_ID)


if __name__=='__main__':
    unittest.main()
