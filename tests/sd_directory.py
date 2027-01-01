"""Offline SD replacement, failed readback and preservation of unrelated files."""
import io
import hashlib
import struct
from pathlib import Path
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
import studio_sd as sd
from media import make_image, seed_update
from bridge import Session, CardError

class Card(unittest.TestCase):
    def test_ejected_card_with_camera_powered_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            card=make_image(base,filename='NativeSD.img',end=0x8000000)
            session=Session(base/'profile',native_sd=True,system_disk=base/'System')
            self.addCleanup(session.close)
            session.off=True
            session.battery_present=False
            # A structurally valid data-only package can be transported.
            # Uploading it must never start the VM or change the body version.
            data=bytearray(513)
            data[:12]=b'SIGMA FP II '
            struct.pack_into('<IH',data,20,0x10204247,1)
            struct.pack_into('<HHII3xB',data,256,0,1,512,1,0)
            old=session.firmware_version
            with self.assertRaises(CardError):
                session.load_sd(io.BytesIO(data),len(data))
            session.sd_contact(False)
            self.assertTrue(session.sd_directory('')['writable'])
            state=session.load_sd(io.BytesIO(data),len(data))
            self.assertEqual(state['state'],'stopped')
            self.assertEqual(session.firmware_version,old)
            self.assertIsNone(session.worker)
            self.assertEqual(sd.directory(card,'')[0]['version'],'1.02.4247')
            class Reinsert(io.BytesIO):
                def read(self,n):
                    session.sd_contact(True)
                    return super().read(n)
            stamp=card.stat().st_ino
            with self.assertRaises(CardError):
                session.load_sd(Reinsert(data),len(data))
            self.assertEqual(stamp,card.stat().st_ino)

    def test_variable_size_and_filename(self):
        # Non-executable data exercises the SD transport, not guest acceptance.
        with tempfile.TemporaryDirectory() as tmp:
            card=make_image(tmp,filename='sd.img',end=0x8000000)
            for n in (128000,262145,13):
                data=bytearray(512)
                data[:12]=b'SIGMA FP II '
                struct.pack_into('<IH',data,20,0x10A02ABC,1)
                payload=b'Z'*n
                struct.pack_into('<HHII3xB',data,256,0,0x1002,512,n,-sum(payload)&255)
                data.extend(payload)
                src=Path(tmp)/str(n)
                stream=io.BytesIO(data+b'next')
                digest=sd.receive(stream,src,len(data))
                self.assertEqual(stream.read(),b'next')
                self.assertEqual(digest,hashlib.sha256(data).hexdigest())
                sd.write_update(card,src,digest)
                entry,=sd.directory(card,'')
                self.assertEqual(entry['name'],'FP2_V110.BIN')
                self.assertEqual(entry['version'],'1.10.2ABC')
                self.assertEqual(entry['size'],len(data))
                with sd.volume(card) as v:
                    self.assertEqual(sd.update_digest(v,entry['name']),digest)
                    self.assertIsNone(sd.update_digest(v))

    def test_corrupt_upload_is_consumed_before_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            stream=io.BytesIO(bytes(2000000)+b'next')
            with self.assertRaises(ValueError):
                sd.receive(stream,Path(tmp)/'bad',2000000)
            self.assertEqual(stream.read(),b'next')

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
                sd.receive(io.BytesIO(b'short'),Path(tmp)/'short',sd.BASE.size)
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
