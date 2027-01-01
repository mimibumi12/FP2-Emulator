"""Offline SD replacement, failed readback and preservation of unrelated files."""
import io
import hashlib
import struct
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
import studio_sd as sd
from media import make_image, seed_update
from bridge import Session, CardError

class Card(unittest.TestCase):
    def test_config_syntax_matches_camera(self):
        for first in (b'ratio',b'color',b'quality',b'live'):
            for newline in (b'\n',b'\r\n'):
                data=b'mimiMod=on'+newline+b'first='+first
                self.assertTrue(sd.valid_config(data))
                self.assertTrue(sd.valid_config(data+newline))
        self.assertTrue(sd.valid_config(b'FP2PHOTO1 0 1000 X 0 0 0\n'))
        for bad in (b'',b'X'*65,b'mimiMod=off\nfirst=live',b'mimiMod=on\nfirst=bad',
                    b'mimiMod=on\nfirst=ratio\n\n',b'mimiMod=on\nfirst=live\0',
                    b'mimiMod=on\nfirst=live\nnext=anything'):
            self.assertFalse(sd.valid_config(bad))

    def test_config_create_replace_readback_and_preserve(self):
        with tempfile.TemporaryDirectory() as tmp:
            card=make_image(tmp,filename='sd.img',end=0x8000000)
            first=b'mimiMod=on\r\nfirst=quality\r\n'
            sd.write_config(card,first)
            with sd.volume(card,'r+b') as v:
                self.assertEqual(sd._config_bytes(v.opendir('DCIM/LAB')),first)
                for folder,name in [(v,'sample.BIN'),(v.opendir('DCIM'),'photo.JPG'),(v.opendir('DCIM/LAB'),'other.txt')]:
                    f=folder.create(name);f.write(b'keep');f.close()
            second=b'mimiMod=on\nfirst=live'
            original=card.stat().st_ino
            with patch.object(sd,'_config_bytes',side_effect=[first,None]),self.assertRaises(OSError):
                sd.write_config(card,second)
            self.assertEqual(card.stat().st_ino,original)
            sd.write_config(card,second)
            with sd.volume(card) as v:
                self.assertEqual(sd._config_bytes(v.opendir('DCIM/LAB')),second)
                for folder,name in [(v,'sample.BIN'),(v.opendir('DCIM'),'photo.JPG'),(v.opendir('DCIM/LAB'),'other.txt')]:
                    f=folder.open(name)
                    self.assertEqual(bytes(f.read()),b'keep')
                    f.close()

    def test_config_conflicts_never_replace_card(self):
        for path in ('DCIM','DCIM/LAB','DCIM/LAB/SET.TXT','DCIM/LAB/SET.TXT/'):
            with self.subTest(path=path),tempfile.TemporaryDirectory() as tmp:
                card=make_image(tmp,filename='sd.img',end=0x8000000)
                with sd.volume(card,'r+b') as v:
                    folder=v
                    *parts,name=path.split('/')
                    for part in parts:folder=folder.mkdir(part)
                    if name:
                        f=folder.create(name);f.write(b'foreign');f.close()
                before=card.stat()
                with self.assertRaises(ValueError):
                    sd.write_config(card,b'mimiMod=on\nfirst=color\n')
                self.assertEqual(card.stat().st_ino,before.st_ino)
                self.assertEqual(card.stat().st_mtime_ns,before.st_mtime_ns)

    def test_config_detached_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            card=make_image(base,filename='NativeSD.img',end=0x8000000)
            session=Session(base/'profile',native_sd=True,system_disk=base/'System')
            self.addCleanup(session.close)
            data=b'mimiMod=on\nfirst=color\n'
            with self.assertRaises(CardError):
                session.load_sd(io.BytesIO(data),len(data),config=True)
            session.sd_contact(False)
            old=card.stat().st_ino
            with self.assertRaises(ValueError):
                session.load_sd(io.BytesIO(data),len(data)+1,config=True)
            with self.assertRaises(ValueError):
                session.load_sd(io.BytesIO(b'bad'),3,config=True)
            self.assertEqual(card.stat().st_ino,old)
            session.load_sd(io.BytesIO(data),len(data),config=True)
            with sd.volume(card) as v:
                self.assertEqual(sd._config_bytes(v.opendir('DCIM/LAB')),data)
            self.assertIsNone(session.worker)

    def test_firmware_does_not_replace_unrelated_bin(self):
        with tempfile.TemporaryDirectory() as tmp:
            card=make_image(tmp,filename='sd.img',end=0x8000000)
            with sd.volume(card,'r+b') as v:
                f=v.create(sd.BASE.filename)
                f.write(b'not an update')
                f.close()
            original=card.stat().st_ino
            stock=ROOT/'.local/原厂资料'/sd.BASE.filename
            with self.assertRaises(ValueError):
                sd.write_update(card,stock,sd.BASE.digest)
            self.assertEqual(card.stat().st_ino,original)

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
