"""Exercise the 1.01 SIGM cover path in a throwaway recording and VM."""
from contextlib import closing
import io
from pathlib import Path
import struct
import tempfile
import time
import unittest

from native_playback import Session, live, press, wait
from studio_card import CardError, _atom, _seal_movie
import studio_image


class MovieCover(unittest.TestCase):
    def test_multichunk_and_invalid_files(self):
        # Force overlapping shifts across the one-MiB copy boundary.
        data=bytes(range(256))*4300
        def raw(first):
            table=_atom(b'stco',struct.pack('>IIII',0,2,first,first+987654))
            for key in (b'stbl',b'minf',b'mdia',b'trak',b'moov'):
                table=_atom(key,table)
            return _atom(b'ftyp',b'qt  ')+table+_atom(b'wide',b'')+_atom(b'mdat',data)
        movie=raw(len(raw(0))-len(data))
        for bad,limit in ((movie[:-1],2<<20),(raw(1),2<<20),(movie,len(movie))):
            stream=io.BytesIO(bad)
            with self.assertRaises(CardError):
                _seal_movie(stream,b'cover',limit)
            self.assertEqual(stream.getvalue(),bad)
        stream=io.BytesIO(movie)
        _seal_movie(stream,b'cover',2<<20)
        result=stream.getvalue()
        offset=len(result)-len(data)
        self.assertEqual(result[offset:],data)
        self.assertEqual(struct.unpack_from('>QQ',result,result.index(b'co64')+12),
                         (offset,offset+987654))

    def test_standby_publishes_finished_recording(self):
        with tempfile.TemporaryDirectory() as tmp, closing(Session(Path(tmp))) as vm:
            vm.start()
            wait(vm,'cold boot',live,45)
            worker=vm.worker
            sd=vm.screen.with_name('sd.img')
            before=sd.stat().st_ino
            # Shutting down a live recording finalizes it before standby.
            vm.card.begin()
            time.sleep(.5)
            self.assertEqual(vm.control('stop')['state'],'stopped')
            self.assertTrue(vm.card.state()['items'][0]['video'])
            vm.control('start')
            wait(vm,'wake',live)
            press(vm,'p')
            def movie(info,pixels):
                center=340*4096+512*4
                return info['playback'] and sd.stat().st_ino!=before and pixels[center:center+3]==bytes([255]*3)
            wait(vm,'new MOV after standby',movie)
            self.assertIs(vm.worker,worker)

    def test_recorded_cover_and_exit(self):
        with tempfile.TemporaryDirectory(prefix='fp2-movie-') as tmp:
            with closing(Session(Path(tmp))) as vm:
                image=Path(tmp)/'source.png'
                image.write_bytes(studio_image.prepare())
                vm.card.begin(image)
                time.sleep(1)
                clip=vm.card.finish()['item']
                path=vm.card.file(clip['id'])
                movie=path.read_bytes()
                start=movie.index(b'SIGM')
                length=struct.unpack_from('>I',movie,start-4)[0]
                cover=movie[start+36:start+length-4]
                self.assertEqual(movie[start+4:start+36],bytes(32))
                self.assertTrue(cover.startswith(b'\xff\xd8\xff\xdb'))
                self.assertIn(b'\xff\xc0\x00\x11\x08\x04\x38\x07\x80\x03',cover)
                self.assertTrue(cover.endswith(b'\xff\xd9'))
                self.assertNotIn(b'Exif\0\0',cover)
                self.assertIn(b'avc1',movie)
                self.assertIn(b'free',movie)
                self.assertEqual(struct.unpack_from('>Q',movie,movie.index(b'co64')+12)[0],
                                 movie.index(b'mdat')+4)
                vm.start()
                worker=vm.worker
                wait(vm,'cold boot',live,45)
                press(vm,'p')
                def visible(info,pixels):
                    # 16:9 chart pixels and the firmware's white play triangle.
                    if not info['playback']:
                        return False
                    for x,rgb in ((161,(255,0,0)),(512,(255,255,255)),(717,(0,0,255))):
                        off=(1024*340+x)*4
                        if any(abs(a-b)>10 for a,b in zip(pixels[off:off+3][::-1],rgb)):
                            return False
                    return True
                wait(vm,'movie cover',visible)
                press(vm,'o')
                time.sleep(1)
                press(vm,'i')
                wait(vm,'movie info',lambda i,p: visible(i,p) and p[:42*4096:4].count(255)>80)
                press(vm,'p')
                wait(vm,'exit',live)
                self.assertIs(vm.worker,worker)
                self.assertIsNone(worker.poll())
                self.assertEqual(path.read_bytes(),movie)


if __name__=='__main__':
    unittest.main()
