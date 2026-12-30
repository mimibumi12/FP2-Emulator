"""FP2 1.01 CINE camera ID / reel selector, with disposable guest settings."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from native_playback import Session, press, wait, digest


class ReelEditor(unittest.TestCase):
    def test_editor_and_numbering(self):
        with tempfile.TemporaryDirectory(prefix='fp2-reel-') as folder, closing(
                Session(Path(folder), chart=True)) as vm:
            def screen(keys, sha, expected):
                press(vm,keys)
                wait(vm,keys,lambda _,pixels: digest(pixels)==sha)
                # Both the live host interface and the guest settings must
                # stay unchanged until the stock editor accepts a selection.
                self.assertEqual(vm.reel,expected)
                raw=vm.screen.with_name('scene.state').read_bytes()
                self.assertEqual(len(raw),11)
                self.assertEqual(chr(raw[8])+f'{int.from_bytes(raw[9:11],"little"):03}',expected)
            cine_frames=('59c0cb4819','1ead2dd301','f8c8a5fb94')
            def live(reel,*,cine=False):
                wait(vm,'live '+reel,lambda info,p:info['live'] and vm.reel==reel
                     and (not cine or digest(p) in cine_frames),40)
            def movie(prefix):
                vm.capture('record')
                item=vm.capture('finish')['item']
                self.assertTrue(item['name'].startswith(prefix+'_'),item['name'])
                self.assertGreater(vm.card.file(item['id']).stat().st_size,256)
                print('movie',item['name'],flush=True)

            vm.start()
            live('A001')
            screen('mlddoouro','1b1a38c505','A001')
            screen('muullllddddo','1fbf4188db','A001')
            press(vm,'mm')
            live('A001')
            press(vm,'X')
            live('A001',cine=True)
            screen('m','2349eb1f20','A001')
            screen('dddd','efa836557d','A001')
            screen('o','98334d7960','A001')
            pid=vm.worker.pid
            screen('o','94d1eff34a','A001')
            screen('u','e9216d55e9','A001')  # A wraps to Z
            screen('m','98334d7960','A001')  # cancel
            # Confirm the upper limits, then go from 999 back to 001.
            screen('ouo','f00d0c49eb','Z001')
            screen('douo','31c50584ec','Z999')
            screen('od','b8ae265f9f','Z999')
            screen('o','b7f93e5405','Z001')
            screen('u','f00d0c49eb','Z001')
            screen('odo','98334d7960','A001')
            screen('od','0205d13772','A001')
            screen('o','433365b9ee','B001')
            screen('d','4869712cde','B001')
            screen('o','82309e4a83','B001')
            screen('u','5f2ee0b7c4','B001')  # 001 wraps to 999
            screen('m','4869712cde','B001')
            screen('od','5b1d9072f2','B001')
            screen('o','fda4ca8d41','B002')
            press(vm,'mm')
            live('B002',cine=True)
            self.assertEqual(vm.worker.pid,pid)
            movie('B002_001')
            vm.control('restart')
            live('B002')
            press(vm,'X')
            live('B002',cine=True)
            movie('B002_002')


if __name__=='__main__':
    unittest.main()
