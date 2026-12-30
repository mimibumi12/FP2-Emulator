"""Test SD storage, range reads, exFAT contents and storage across instances."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
from bridge import build_server
from studio_card import VirtualCard, CardError
from media import make_card
from FATtools import disk,Volume


class CardTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.profile=Path(td.name)
        self.card=VirtualCard(self.profile)
        self.addCleanup(self.card.close)

    def stream(self,path):
        probe=shutil.which('ffprobe',path='/opt/homebrew/bin:/usr/local/bin:/usr/bin')
        return json.loads(subprocess.check_output([
            probe,'-v','error','-show_streams','-of','json',path]))['streams'][0]

    def test_real_files_and_card(self):
        a=self.card.photo()
        b=self.card.photo()
        self.assertNotEqual(a['name'],b['name'])
        self.assertIsNone(self.card.file('../session.lock'))
        still=self.stream(self.card.file(a['id']))
        self.assertEqual((still['codec_name'],still['width'],still['height']),('mjpeg',3840,2560))
        self.card.begin()
        with self.assertRaises(CardError):
            self.card.photo()
        time.sleep(1.1)
        clip=self.card.finish()['item']
        movie=self.stream(self.card.file(clip['id']))
        self.assertEqual((movie['codec_name'],movie['width'],movie['height']),('h264',1920,1080))
        self.assertAlmostEqual(float(movie['duration']),1.1,delta=.15)
        self.assertFalse(self.card.finish()['recording'])
        self.card.close()
        again=VirtualCard(self.profile)
        self.addCleanup(again.close)
        self.assertEqual(len(again.state()['items']),3)
        make_card(self.profile,again.root)
        image=self.profile/'sd.img'
        self.assertEqual(image.stat().st_size,64*1024**3)
        with patch.object(disk,'get_size',lambda path:Path(path).stat().st_size):
            volume=Volume.vopen(str(image),'rb')
        try:
            for item in (a,b,clip):
                p=Path(item['id'])
                folder=volume
                for name in p.parts[:-1]:
                    folder=folder.opendir(name)
                f=folder.open(p.name)
                try:
                    self.assertEqual(hashlib.sha256(f.read()).digest(),
                                     hashlib.sha256(again.file(item['id']).read_bytes()).digest())
                finally:f.close()
        finally:volume.close()

    def test_auto_finish_and_ranges(self):
        self.card.begin()
        self.card.close()
        server=build_server(self.profile)
        thread=threading.Thread(target=server.serve_forever,args=(.05,),daemon=True)
        thread.start()
        try:
            url='http://127.0.0.1:%s/api/'%server.server_port
            self.assertFalse(json.load(urlopen(url+'card'))['items'])
            server.session.sd_contact(False)
            item=json.load(urlopen(url+'card'))['items'][0]
            path=server.session.card.file(item['id'])
            self.assertTrue(item['video'])
            raw=path.read_bytes()
            for part,expected in [('0-255',raw[:256]),('-64',raw[-64:]),('100-',raw[100:])]:
                with urlopen(Request(url+'media/'+item['id'],headers={'Range':'bytes='+part})) as response:
                    self.assertEqual(response.status,206)
                    self.assertEqual(response.read(),expected)
        finally:
            server.shutdown()
            server.session.close()
            server.server_close()
            thread.join()

if __name__=='__main__':unittest.main()
