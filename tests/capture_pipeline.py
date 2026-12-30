"""Compare local one-pass media to the original PNG intermediate, without timestamps."""
import unittest
from image_source import fixture, registers, scene


class Capture(unittest.TestCase):
    def test_pixels(self):
        for source, data, profile in [
                ('black',None,None), ('chart',None,registers()),
                ('image',fixture(rotate=True),registers())]:
            png = scene.black() if source=='black' else scene.prepare(data,profile)
            for step in (0,0x3000,0x5000,0x8000):
                with self.subTest(source=source,step=step):
                    old = scene.jpeg(png,step)
                    new = scene.capture(source,data,profile,step)
                    # Compare full JPEG scan data, excluding EXIF capture time.
                    self.assertTrue(new[new.index(b'\xff\xda'):] == old[old.index(b'\xff\xda'):])
            with self.subTest(source=source,movie=True):
                rgb,cover = scene.video_pair(png)
                frame,thumbnail = scene.capture(source,data,profile,0x3000,movie=True)
                self.assertTrue(rgb==frame)
                self.assertTrue(cover[cover.index(b'\xff\xda'):] == thumbnail[thumbnail.index(b'\xff\xda'):])


if __name__ == '__main__':
    unittest.main()
