"""Use throwaway host directories, raw exFAT media and synthetic sRGB pixels."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
from FATtools import disk,Volume
from media import make_card,make_image,SECTOR
from studio_card import VirtualCard,CardError


class DualMedia(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.profile=Path(td.name)
        self.card=VirtualCard(self.profile)
        self.addCleanup(self.card.close)

    def guest_file(self,image,relative):
        with patch.object(disk,'get_size',lambda path:Path(path).stat().st_size):
            volume=Volume.vopen(str(image),'rb')
        try:
            folder=volume
            for part in relative.parts[:-1]:
                folder=folder.opendir(part)
            f=folder.open(relative.name)
            try:
                return f.read()
            finally:
                f.close()
        finally:
            volume.close()
            volume.boot.stream.disk.close()

    def test_two_drives_same_filename(self):
        card=self.card
        self.assertEqual(card.state()['storage'],'sd')
        sd=card.photo()
        self.assertFalse(card.select('internal')['items'])
        internal=card.photo(reset=True)
        self.assertEqual('Internal/'+sd['id'],internal['id'])
        # Distinguish the content without depending on a specific encoder.
        with card.file(internal['id']).open('ab') as f:
            f.write(b'internal')
        card.close()
        other=VirtualCard(self.profile)
        self.addCleanup(other.close)
        self.assertEqual(other.state()['items'][0]['id'],sd['id'])
        self.assertEqual(other.select('internal')['items'][0]['id'],internal['id'])
        image=make_image(self.profile)
        icon_offset=0x7d87454*SECTOR
        with image.open('r+b') as f:
            f.seek(icon_offset)
            f.write(b'private-data')
        make_card(self.profile,other.sd_root,internal_root=other.internal_root)
        relative=Path(sd['id'])
        for image_name,item in [('sd.img',sd),('internal.img',internal)]:
            self.assertEqual(self.guest_file(self.profile/image_name,relative),
                             other.file(item['id']).read_bytes())
        with image.open('rb') as f:
            f.seek(icon_offset)
            self.assertEqual(f.read(12),b'private-data')

    def test_reject_invalid_paths_and_target_changes_while_recording(self):
        card=self.card
        with self.assertRaises(CardError):
            card.select('../SD')
        card.select('internal')
        card.begin()
        with self.assertRaises(CardError):
            card.select('sd')
        clip=card.finish()['item']
        self.assertTrue(clip['id'].startswith('Internal/CINEMA/'))
        self.assertFalse(card.select('sd')['items'])
        self.assertIsNone(card.file('Internal/../'+clip['id']))
        (card.sd_root/'CINEMA').symlink_to(card.internal_root/'CINEMA')
        self.assertIsNone(card.file(clip['id'].removeprefix('Internal/')))
        with self.assertRaises(CardError):
            card.begin()
        self.assertFalse(card.state()['items'])

    def test_guest_exif_preserves_thumbnail_and_compressed_pixels(self):
        from studio_image import prepare
        png=self.profile/'source.png'
        png.write_bytes(prepare())
        card=self.card
        item=card.photo(png)
        path=card.file(item['id'])
        original=path.read_bytes()
        make_card(self.profile,card.sd_root)
        guest=self.guest_file(self.profile/'sd.img',Path(item['id']))
        self.assertEqual(path.read_bytes(),original)
        self.assertIn(b'FP2 Studio simulated capture',guest[:1024])
        self.assertNotIn(b'simulated capture',original)
        body=22+int.from_bytes(original[22:24],'big')
        guest_body=4+int.from_bytes(guest[4:6],'big')
        self.assertEqual(guest[guest_body:],original[body:])
        size=struct.unpack_from('<I',guest,0x2d89)[0]
        self.assertGreater(size,256)
        self.assertEqual(guest[0x2dc8:guest_body],original[body-size:body])
        for start,count in [(0x16c,64),(0x204,64),(0x5da,37),(0x600,10),(0x6a2,9)]:
            self.assertFalse(guest[start:start+count].strip(b'\0 '))

    def test_same_source_still_and_movie(self):
        card=self.card
        png=self.profile/'source.png'
        subprocess.run([card.ffmpeg,'-v','error','-nostdin','-f','lavfi','-i',
                        'color=c=0x30C070:s=3840x2560','-frames:v','1',png],check=True)
        card.select('internal')
        still=card.photo(png)
        card.begin(png)
        self.assertFalse(card.state()['items'][0]['video'])
        time.sleep(.5)
        movie=card.finish()['item']
        for item in (still,movie):
            pixel=subprocess.check_output([card.ffmpeg,'-v','error','-nostdin','-i',
                card.file(item['id']),'-frames:v','1','-vf','scale=2:2',
                '-pix_fmt','rgb24','-f','rawvideo','pipe:1'])
            for actual,expected in zip(pixel[:3],(48,192,112),strict=True):
                self.assertAlmostEqual(actual,expected,delta=8)
        self.assertFalse(card.select('sd')['items'])
        self.assertIn(b'Exif\0\0',card.file(still['id']).read_bytes()[:65536])


if __name__=='__main__':
    unittest.main()
