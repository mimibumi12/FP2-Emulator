"""Offline SD replacement, failed readback and preservation of unrelated files."""
import io
from pathlib import Path
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
import studio_sd as sd
from media import make_image, seed_update

class Card(unittest.TestCase):
    def test_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=make_image(tmp,filename='sd.img',end=0x8000000)
            stock=ROOT/'.local/原厂资料'/sd.BASE.filename
            seed_update(p,stock)
            with sd.volume(p,'r+b') as root:
                h=root.mkdir('DCIM').create('sample.JPG')
                h.write(b'keep')
                h.close()
            before=p.stat().st_ino
            self.assertEqual(sd.directory(p,'DCIM')[0]['name'],'sample.JPG')
            with self.assertRaises(ValueError):
                sd.directory(p,'../')
            with self.assertRaises(ValueError):
                sd.receive(io.BytesIO(b'short'),Path(tmp)/'short',True)
            with self.assertRaises(OSError):
                sd.write_update(p,stock,'incorrect')
            self.assertEqual(before,p.stat().st_ino)
            sd.write_update(p,stock,sd.BASE.digest)
            self.assertNotEqual(before,p.stat().st_ino)
            self.assertEqual([e['name'] for e in sd.directory(p,'')],['DCIM',sd.BASE.filename])
            with sd.volume(p) as root:
                h=root.opendir('DCIM').open('sample.JPG')
                self.assertEqual(h.read(4),b'keep')
                h.close()

if __name__=='__main__':
    unittest.main()
