"""ImageIO scene and encoder checks, using synthetic in-memory fixtures."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import studio_image as scene


def sample(data,x,y):
    start=(1024*y+x)*4
    b,g,r,a=data[start:start+4]
    assert a==255
    return r,g,b


def fixture(profile=None,rotate=False,width=128,height=64):
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    result=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))
    if profile:
        result+=chunk(b'iCCP',b'profile\0\0'+zlib.compress(profile))
    if rotate:
        # EXIF orientation 6, rotate 90 degrees clockwise.
        result+=chunk(b'eXIf',b'MM\0*'+struct.pack('>IHHHIHHI',8,1,274,3,1,6,0,0))
    result+=chunk(b'tEXt',b'Comment\0private-source-comment')
    row=b'\0'+bytes((180,90,65,255))*64+bytes((0,255,0,255))*64
    return result+chunk(b'IDAT',zlib.compress(row*64))+chunk(b'IEND',b'')


def registers():
    # Synthetic 12-bit CC1 with negative cross-talk, upper/lower clipping
    # and three distinct 49-knot transfer curves to catch channel swaps.
    matrix=(256,(-256)&4095,0, 0,512,0, 0,0,256)
    x=[round(i*16383/48) for i in range(49)]
    y=[round(i*1023/48) for i in range(49)]
    return struct.pack('<205H',*matrix,*x,*y,*[k//2 for k in y],*reversed(y))


class Scene(unittest.TestCase):
    def test_reference_and_encoders(self):
        png,lcd=scene.prepare_pair()
        self.assertEqual(struct.unpack('>II',png[16:24]),(3840,2560))
        self.assertIn(b'sRGB',png[:1024])
        self.assertEqual(len(lcd),1024*682*4)
        self.assertEqual(lcd,scene.prepare(png,preview=True))
        self.assertEqual(sample(lcd,146,170),(115,78,64))
        self.assertEqual(sample(lcd,146,340),(255,0,0))
        self.assertEqual(sample(lcd,125,420),(0,0,0))
        self.assertEqual(sample(lcd,900,420),(255,255,255))
        video=scene.video_frame(png)
        self.assertEqual(len(video),1920*1080*3)
        start=(600*1920+290)*3
        self.assertEqual(video[start:start+3],bytes((255,0,0)))
        jpeg=scene.jpeg(png)
        self.assertIn(b'Exif\0\0',jpeg[:65536])
        self.assertIn(b'FP2 Studio',jpeg[:65536])
        self.assertIn(b'\xff\xd8\xff',jpeg[4:65536])  # embedded thumbnail
        self.assertGreater(sample(scene.prepare(jpeg,preview=True),146,340)[0],245)

    def test_orientation_matte_and_privacy(self):
        png,lcd=scene.prepare_pair(fixture(rotate=True))
        self.assertNotIn(b'private-source-comment',png)
        self.assertEqual(sample(lcd,512,180),(180,90,65))
        self.assertEqual(sample(lcd,512,500),(0,255,0))
        self.assertEqual(sample(lcd,240,340),(0,0,0))
        tinted=scene.prepare(fixture(rotate=True),profile=registers(),preview=True)
        self.assertEqual(sample(tinted,240,340),(0,0,0))

    def test_color_management(self):
        profile=Path('/System/Library/ColorSync/Profiles/Display P3.icc').read_bytes()
        lcd=scene.prepare(fixture(profile=profile),preview=True)
        for value,expected in zip(sample(lcd,275,341),(193,83,57)):
            self.assertAlmostEqual(value,expected,delta=2)

    def test_r2y(self):
        png,lcd=scene.prepare_pair(fixture(),registers())
        self.assertEqual(lcd,scene.prepare(png,preview=True))
        self.assertEqual(sample(lcd,275,341),(90,26,242))
        self.assertEqual(sample(lcd,775,341),(0,127,255))

    def test_r2y_cc0_and_clip(self):
        # A full-strength shared CC0 row before the synthetic CC1. The red
        # filter from 1002 includes a signed term. A tighter red ceiling
        # makes the white-balance clip order visible on the same fixture.
        def profile(ceiling):
            return registers()+struct.pack('<6H',1802,(-1060)&4095,281,ceiling,8837,16383)
        bright=scene.prepare(fixture(),profile(16383),preview=True)
        dim=scene.prepare(fixture(),profile(4096),preview=True)
        self.assertEqual(sample(bright,275,341),(0,127,73))
        self.assertEqual(sample(dim,275,341),(0,89,166))
        self.assertEqual(sample(bright,775,341),(0,0,255))
        for bad in (profile(0),profile(16384),profile(1024)[:-1],
                    registers()+bytes(12),registers()+b'\xff'*12):
            self.assertFalse(scene._valid_profile(bad))

    def test_r2y_requires_valid_registers(self):
        valid=registers()
        raw=scene.prepare(fixture(),preview=True)
        with tempfile.TemporaryDirectory() as tmp:
            panel=Path(tmp)/'panel.bgra'
            snapshot=panel.with_name('r2y.profile')
            self.assertIsNone(scene.profile(panel))
            snapshot.write_bytes(valid)
            self.assertEqual(scene.profile(panel),valid)
            for bad in (valid[:-1],bytes(410),b'\xff\xff'+valid[2:],valid[:-2]+b'\xff\xff'):
                snapshot.write_bytes(bad)
                self.assertIsNone(scene.profile(panel))
                self.assertEqual(scene.prepare(fixture(),bad,preview=True),raw)

    def test_reject_invalid(self):
        for data in (b'',b'bad input',bytes(scene.MAX_BYTES+1),fixture(width=16385),
                     fixture(width=9000,height=9000),fixture()[:30]):
            with self.assertRaises(ValueError):
                scene.prepare_pair(data)
        for convert in (scene.jpeg,scene.video_frame):
            with self.assertRaises(ValueError):
                convert(fixture())


if __name__=='__main__':
    unittest.main()
