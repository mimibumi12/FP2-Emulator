"""1002 SYSTEM numbering on two disposable Studio media, including cold boot."""
from contextlib import closing
import datetime
from pathlib import Path
import tempfile
import unittest

from native_playback import Session, press, wait, digest, picture
import studio_image
from studio_card import VirtualCard, CardError


class StorageNaming(unittest.TestCase):
    def test_shared_and_reset_numbers(self):
        with tempfile.TemporaryDirectory() as folder, closing(VirtualCard(Path(folder))) as card:
            first=card.photo()
            before=card.file(first['id']).read_bytes()
            card.select('internal')
            self.assertEqual(card.photo()['name'],'FP_00002.JPG')
            card.select('sd')
            self.assertEqual(card.photo(reset=True)['name'],'FP_00002.JPG')
            self.assertEqual(card.file(first['id']).read_bytes(),before)
            card.begin()
            self.assertTrue(card.finish()['item']['name'].startswith('A001_001_'))
            card.select('internal')
            card.begin()
            self.assertTrue(card.finish()['item']['name'].startswith('A001_002_'))
            card.select('sd')
            card.begin(reset=True)
            self.assertTrue(card.finish()['item']['name'].startswith('A001_002_'))

    def test_date_rollover_and_stop(self):
        with tempfile.TemporaryDirectory() as folder, closing(VirtualCard(Path(folder))) as card:
            today=datetime.date.today()
            date=f'{today:%y%m%d}'
            def seed(subfolder,name):
                dest=card.root/'DCIM'/subfolder
                dest.mkdir(parents=True)
                (dest/name).write_bytes(b'fixture')
            seed(f'{today-datetime.timedelta(days=1):%y%m%d}_0','FP_00002.JPG')
            self.assertEqual(card.photo(reset=True)['name'],'FP_00001.JPG')
            seed(date+'_9','_F_99999.JPG')
            self.assertEqual(card.photo()['id'],f'DCIM/{date}A0/FP_00001.JPG')
            seed(date+'Z9','FP_99999.JPG')
            with self.assertRaises(CardError):
                card.photo()

    def test_non_default_paths_and_stop(self):
        with tempfile.TemporaryDirectory() as folder, closing(VirtualCard(Path(folder))) as card:
            cinema=card.sd_root/'CINEMA'
            cinema.mkdir()
            for name in ('B002_005_20260101.MOV','a002_001_20260101.MOV','1002_001_20260101.MOV'):
                (cinema/name).write_bytes(b'fixture')
            self.assertEqual([i['name'] for i in card.state()['items']],['B002_005_20260101.MOV'])
            self.assertIsNone(card.file('CINEMA/1002_001_20260101.MOV'))
            (cinema/'A001_999_20260101.MOV').write_bytes(b'fixture')
            with self.assertRaises(CardError):
                card.begin()
            self.assertFalse(card.state()['recording'])

    def test_stock_playback_names(self):
        # Keep the simulated JPEG payload, changing only the file name.
        # This does not test Adobe RGB colorimetry or movie transport.
        for name in ('_F_00001.JPG','B002_005_20261229.MOV'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder, closing(Session(None)) as vm:
                image=Path(folder)/'source.png'
                image.write_bytes(studio_image.prepare())
                if name.endswith('.MOV'):
                    vm.card.begin(image)
                    item=vm.card.finish()['item']
                else:
                    item=vm.card.photo(image)
                path=vm.card.file(item['id'])
                renamed=path.rename(path.with_name(name))
                self.assertEqual(vm.card.state()['items'][0]['name'],name)
                vm.start()
                wait(vm,'boot',lambda i,p: i['live'],45)
                self.assertFalse(vm.screen.with_name('settings.in').exists())
                self.assertFalse(vm.reset_photo or vm.reset_movie)
                press(vm,'p')
                if name.endswith('.MOV'):
                    wait(vm,name,lambda i,p: i['playback'] and digest(p)=='c9e3c10174')
                else:
                    picture(vm,(name,studio_image.prepare(renamed.read_bytes(),preview=True)))

    def test_original_system_menu(self):
        with tempfile.TemporaryDirectory() as folder, closing(Session(Path(folder),chart=True)) as vm:
            vm.card.select('internal')
            for _ in range(2):
                vm.card.photo()
                vm.card.begin()
                vm.card.finish()
            vm.card.select('sd')
            def menu(keys,sha):
                press(vm,keys)
                wait(vm,keys,lambda i,p: digest(p)==sha)
            def live(i,p):
                return i['live'] and i['storage']=='sd'
            vm.start()
            wait(vm,'boot',live,45)
            menu('mlddoouro','1b1a38c505')
            menu('muullllddddo','1fbf4188db')
            menu('odo','32c9019684')
            press(vm,'mm')
            wait(vm,'STILL',lambda i,p: live(i,p) and digest(p) in ('861fc6e418','8dc23a6917'))
            self.assertTrue(vm.reset_photo)
            self.assertFalse(vm.reset_movie)
            self.assertEqual(vm.capture('photo')['item']['name'],'FP_00001.JPG')
            press(vm,'X')
            wait(vm,'CINE',lambda i,p: live(i,p) and digest(p) in ('1ead2dd301','f8c8a5fb94'))
            menu('m','2349eb1f20')
            menu('dddd','efa836557d')
            menu('o','98334d7960')
            menu('ddodo','7a7572ac0d')
            press(vm,'mm')
            wait(vm,'CINE',lambda i,p: live(i,p) and digest(p) in ('1ead2dd301','f8c8a5fb94'))
            self.assertTrue(vm.reset_movie)
            vm.capture('record')
            self.assertTrue(vm.capture('finish')['item']['name'].startswith('A001_001_'))
            # The internal library already contains #1 and #2. Both settings
            # must survive a real worker restart without jumping to #3.
            vm.control('restart')
            wait(vm,'cold boot',live,45)
            self.assertTrue(vm.reset_photo and vm.reset_movie)
            self.assertEqual(vm.capture('photo')['item']['name'],'FP_00002.JPG')
            vm.capture('record')
            self.assertTrue(vm.capture('finish')['item']['name'].startswith('A001_002_'))


if __name__=='__main__':
    unittest.main()
