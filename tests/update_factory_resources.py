"""Verify 1.01 factory resources, with no connection to a live system or SD fixture."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'hardware/native'))
import firmware_bin as fw
import system_disk as system
import update_media as disk

BIN=ROOT/'.local/原厂资料'/fw.BASE.filename
SOURCE=ROOT.parent/'FP2-Analysis/output/FP2_V101_完整提取'
# Stock 1002 guest CMD25 destinations, independent of the constructor.
LOCATIONS={'2003':0x7d7e120,'2005':0x7d7e520,'2006':0x7d7e6d4,'2007':0x7d7e800,
           '2008':0x7d7f23b,'2009':0x7d7f283,'200A':0x7d7f2cb,'200B':0x7d7f3eb}


class Factory(unittest.TestCase):
    def verify(self,folder):
        manifest=json.loads((SOURCE/'manifest.json').read_bytes())
        self.assertEqual(manifest['source_sha256'],fw.BASE.digest)
        rows={item['kind'][2:]:item for item in manifest['segments']}
        with (folder/'emmc.img').open('rb') as f:
            for key,lba in LOCATIONS.items():
                entry=rows[key]
                ref=(SOURCE/entry['path']).read_bytes()
                self.assertEqual(sha256(ref).hexdigest(),entry['sha256'])
                f.seek(disk.USER+lba*512)
                data=f.read(len(ref))
                print(key,hex(lba),len(ref),sha256(data).hexdigest(),'matches original',data==ref)
                self.assertEqual(sha256(data).hexdigest(),entry['sha256'])
            f.seek(disk.USER+system.ICON_AT)
            self.assertEqual(sha256(f.read(0x2880000)).hexdigest(),system.ICON_SHA)
        self.assertEqual(disk.inspect_image(folder),system.inspect(folder)[0])

    def test_original_call_and_existing_disk(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)/'factory'
            system.provision(d,BIN)
            disk.initialize(d)
            self.verify(d)
            before=(d/'emmc.img').stat()
            with self.assertRaises(FileExistsError):
                disk.initialize(d)
            after=(d/'emmc.img').stat()
            self.assertEqual((before.st_ino,before.st_mtime_ns),(after.st_ino,after.st_mtime_ns))

    def test_explicit_original_no_external_tree(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)/'factory'
            acquire=Path.open
            def local(path,*args,**kwargs):
                if path.resolve().is_relative_to(SOURCE):
                    raise AssertionError('runtime accessed extraction')
                return acquire(path,*args,**kwargs)
            with patch.object(Path,'open',local):
                system.initialize(d,BIN,combined=True)
            self.verify(d)

    def test_pinned_regions_and_release_metadata(self):
        self.assertEqual(set(fw.BASE.stock),{'1002','2000','3004'})
        meta=json.loads((SOURCE/'manifest.json').read_bytes())
        self.assertEqual(tuple((r['kind'][2:],r['offset'],r['size'],r['sha256'])
                         for r in meta['segments'] if r['kind'][2:] in LOCATIONS),
                         fw.FACTORY_REGIONS)
        with self.assertRaises(ValueError):
            fw.read_region(BIN,'2004')
        with tempfile.TemporaryDirectory() as tmp:
            bad=Path(tmp)/'bad.bin'
            with bad.open('xb') as f:
                f.truncate(fw.BASE.size)
            with self.assertRaisesRegex(ValueError,'2005'):
                fw.read_region(bad,'2005')

    def test_wrong_package_refused(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)/'factory'
            system.provision(d,BIN)
            wrong=Path(t)/'wrong.bin'
            with wrong.open('xb') as f:
                f.truncate(fw.BASE.size)
            with self.assertRaises(ValueError):
                disk.initialize(d,package=wrong)
            self.assertFalse((d/'emmc.img').exists())


if __name__=='__main__':
    unittest.main()
