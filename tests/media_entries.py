"""Boundary tests for directory-entry recognition using isolated exFAT images."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
from media import make_card
from media_journal import MediaJournal,RECORD
from studio_card import VirtualCard,media_paths,exclusion_path


class Journal(unittest.TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base=Path(directory.name)
        self.card=VirtualCard(self.base)
        self.addCleanup(self.card.close)
        self.root=self.card.sd_root
        for i in range(7):
            self.card.photo()
        folder=self.root/'CINEMA'
        folder.mkdir()
        (folder/'A001_001_20261229.MOV').write_bytes(b'synthetic clip')
        make_card(self.base,self.root)
        self.rows=json.loads((self.base/'sd.entries').read_text())
        self.journal=MediaJournal(self.base,self.root,'sd')

    def removal(self,row):
        pos,name,_,count=row
        start=pos//512*512
        length=((pos%512+count*32+511)//512)*512
        with (self.base/'sd.img').open('rb') as f:
            f.seek(start)
            data=bytearray(f.read(length))
        for i in range(count):
            data[pos-start+i*32]&=127
        return b''.join(RECORD.pack(start+i,data[i:i+512]) for i in range(0,length,512))

    def test_partial_sector_and_retry(self):
        row=next(r for r in self.rows if r[0]%512+32*r[3]>512)
        raw=self.removal(row)
        self.journal.path.write_bytes(raw[:-1])
        self.journal.sync()
        self.assertEqual(len(list(media_paths(self.root))),8)
        with self.journal.path.open('ab') as f:
            f.write(raw[-1:])
        with patch('media_journal.os.replace',side_effect=OSError):
            with self.assertRaises(OSError):
                self.journal.sync()
        self.assertFalse(exclusion_path(self.root).exists())
        self.journal.sync()
        self.assertEqual(len(list(media_paths(self.root))),7)
        self.assertIsNone(self.card.file(row[1]))
        self.assertTrue((self.root/row[1]).is_file())

    def test_movie_and_incomplete_format(self):
        row=next(r for r in self.rows if r[1].endswith('.MOV'))
        self.journal.path.write_bytes(self.removal(row))
        self.journal.sync()
        self.assertIsNone(self.card.file(row[1]))
        self.assertEqual((self.root/row[1]).read_bytes(),b'synthetic clip')
        mbr=bytearray(512)
        mbr[450]=7
        mbr[454:462]=bytes.fromhex('008000000080ff07')
        mbr[510:]=b'\x55\xaa'
        with self.journal.path.open('ab') as f:
            f.write(RECORD.pack(0,mbr))
            f.write(RECORD.pack(0x10200*512,b'\x03'+bytes(31)+b'\x81'+bytes(31)+b'\x82'))
        self.journal.sync()
        self.assertEqual(len(list(media_paths(self.root))),7)


if __name__=='__main__':
    unittest.main()
