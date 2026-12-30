"""Limit the Studio SD hot-swap exception to 1002's own menu text."""
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'hardware/native'))
from firmware import DEFAULT, parts, menu_text_only


class MenuStorage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock=parts('1002')[1]

    def test_table_matches_analysis(self):
        rows=json.loads((DEFAULT/'resources/menus/all_languages.json').read_text())
        self.assertEqual(len(rows),1316)
        for i,row in enumerate(rows):
            pointers=struct.unpack_from('<17Q',self.stock,0x1035f00+i*17*8)
            self.assertEqual(len(row),17)
            for ptr,value in zip(pointers,row.values()):
                start=ptr-0x4d3000000
                self.assertEqual(self.stock[start:self.stock.index(0,start)],value.encode())

    def test_changes(self):
        offset=0xf33398
        program=bytearray(self.stock)
        self.assertEqual(program[offset:offset+15],'撮影モード'.encode())
        program[offset:offset+15]=b'FP2 STUDIO DEMO'
        self.assertTrue(menu_text_only(program))
        for i in (0x12340,offset+15,0x1035f00,0x753958):
            program[i]^=1
            self.assertFalse(menu_text_only(program),hex(i))
            program[i]^=1
        for c in (0,0xff,ord('%'),10):
            program[offset]=c
            self.assertFalse(menu_text_only(program))


if __name__=='__main__':
    unittest.main()
