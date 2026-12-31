"""Offline checks for the local S-R1840 V020 ZIP. Never contacts hardware."""
import hashlib
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from struct import unpack_from
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import sr1840


class SR1840Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ZipFile(sr1840.DEFAULT) as archive:
            cls.original = archive.read(sr1840.MEMBER)

    def test_original_archive_and_plf(self):
        data = sr1840.load_config()
        self.assertIsInstance(data, bytes)
        self.assertEqual(len(data), 0xc0000)
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         '07f2f385e417e6babc756356b17aef2692f09af5ac1351f2737b5290b4af0a5b')
        with patch.object(Path, 'open', return_value=BytesIO(self.original)):
            self.assertEqual(sr1840.load_config(sr1840.MEMBER), data)
        self.assertEqual(data[0xc03:0xc06], bytes.fromhex('40 16 02'))
        self.assertEqual(data[0xc06:0xc42].rstrip(), b'LUMIX S 18-40/F4.5-6.3')
        self.assertEqual(data[0xd08:0xd1c].rstrip(), b'Panasonic')
        self.assertEqual(data[0x1bfd:0x1c00], b'FIN')
        self.assertEqual(data[0xb5c00:0xb5c04], b'FIN\0')

    def test_holes_and_explicit_ff(self):
        data, present = sr1840.load_config_with_mask()
        self.assertEqual(len(present), len(data))
        self.assertEqual(present.count(1), 64691)
        self.assertEqual(data[:0xc03], b'\xff' * 0xc03)
        self.assertFalse(any(present[:0xc03]))
        self.assertEqual(present[0x1fa:0x204], bytes(10))
        self.assertEqual(data[0xc60], 0xff)
        self.assertEqual(present[0xc60], 1)
        self.assertEqual(present[0xcfc:0xcff], b'\x01\x00\x01')

    @unittest.skipUnless(find_spec('unicorn'), 'requires native/.venv')
    def test_original_thumb_init(self):
        regs = sr1840.load_boot_registers()
        self.assertEqual(len(regs), 0xc00)
        self.assertEqual(regs[0x1fa:0x204], bytes.fromhex('02 00 00 01 80 03 01 02 02 00'))
        image = sr1840._program(self.original)
        self.assertEqual(image[0x1020a:0x10214], bytes.fromhex('ff ff ff 01 80 03 01 02 ff 00'))
        self.assertEqual(regs[0x204:0x210], image[0x10214:0x10220])

    @unittest.skipUnless(find_spec('unicorn'), 'requires native/.venv')
    def test_fail_if_version_not_in_flash(self):
        data, mask = sr1840.load_config_with_mask()
        present = bytearray(mask)
        present[0xcfe] = 0
        with self.assertRaisesRegex(ValueError, 'Missing S-R1840 data at 0xcfe'):
            sr1840._run_init(sr1840._program(self.original), data, present)

    @unittest.skipUnless(find_spec('unicorn'), 'requires native/.venv')
    def test_compatibility_after_body_writes(self):
        reg = bytearray(sr1840.load_boot_registers())
        reg[0xfc:0x100] = bytes.fromhex('00000001')
        for payload, expected in [('a0050101', 1), ('10010577', 0), ('10010578', 1)]:
            reg[7:11] = bytes.fromhex(payload)
            for switch in (False, True):
                self.assertEqual(sr1840.compatibility(reg, retracted=switch), expected)
        # Without the 0xfc flag, the sensor can still veto a nominal match.
        reg[7:11] = bytes.fromhex('a0050101')
        reg[0xfc:0x100] = bytes(4)
        self.assertEqual(sr1840.compatibility(reg, retracted=True), 0)
        self.assertEqual(sr1840.compatibility(reg, retracted=False), 1)
        with self.assertRaises(ValueError):
            sr1840.compatibility(reg[:8], retracted=False)

    @unittest.skipUnless(find_spec('unicorn'), 'requires native/.venv')
    def test_zoom_knots(self):
        table = unpack_from('<237H', sr1840._program(self.original), 0x22fd4)
        self.assertEqual((table[0], table[-1]), (180, 400))
        for index in (0, 1, 9, 50, 118, 170, 233, 236):
            self.assertEqual(sr1840.zoom_at_index(index), table[index])
        for value in (-1, 237, 0.5):
            with self.assertRaises(ValueError):
                sr1840.zoom_at_index(value)

    @unittest.skipUnless(find_spec('unicorn'), 'requires native/.venv')
    def test_status_serialization(self):
        reg = sr1840.load_boot_registers()
        values = [0x1020300+i for i in range(17)]
        result = sr1840.serialize_status(reg, values)
        self.assertEqual(result[0x204:0x227], bytes.fromhex(
            '0300 0301 0302 01020303 01020304 0305 01020306 01020307 '
            '08 0b 0c 0d 030e 0309 0f 0310'))
        self.assertEqual(result[0x402:0x404], bytes.fromhex('030a'))
        self.assertEqual(result[0x227:0x402], reg[0x227:0x402])
        for bad in (values[:-1], values[:-1]+[-1], values[:-1]+[0x100000000]):
            with self.assertRaises(ValueError):
                sr1840.serialize_status(reg, bad)

    @unittest.skipUnless(find_spec('unicorn'), 'requires native/.venv')
    def test_aperture_tables(self):
        self.assertEqual(sr1840.aperture_status(180, 0x20), (1112, 2304, 1114))
        self.assertEqual(sr1840.aperture_status(180, 0x120), (1112, 2304, 1280))
        self.assertEqual(sr1840.aperture_status(200, 0x120), (1140, 2332, 1313))
        self.assertEqual(sr1840.aperture_status(400, 0x20), (1364, 2560, 1385))
        self.assertEqual(sr1840.aperture_status(400, 0x2a0), (1364, 2560, 2571))
        for pair in ((179,32), (401,32), (200,31), (200,673)):
            with self.assertRaises(ValueError):
                sr1840.aperture_status(*pair)

    @unittest.skipUnless(find_spec('unicorn'), 'requires native/.venv')
    def test_flash_read_requests_for_missing_and_present_tables(self):
        from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2
        data, mask = sr1840.load_config_with_mask()
        vm = sr1840._machine(sr1840._program(self.original))
        for index, base, length, covered in (
            (0xc8e, 0x2c00, 923, 0),
            (0xc9a, 0x3000, 242, 0),
            (0xca0, 0xac00, 1491, 0),
            (0xc94, 0x1500, 1643, 1643),
        ):
            self.assertEqual(int.from_bytes(data[index:index+3], 'big'), base)
            self.assertEqual(int.from_bytes(data[index+3:index+6], 'big'), length)
            self.assertEqual(sum(mask[base:base+length]), covered)
            # Enter the vendor command-04 handler with synthesized input.
            # It schedules an external read. Do not supply data for the holes.
            for offset in range(0, length, 250):
                address = base + offset
                count = min(250, length - offset)
                request = bytes(6) + b'\x04' + address.to_bytes(3, 'big') + bytes([count]) + bytes(5)
                vm.mem_write(0x20007400, request)
                vm.reg_write(UC_ARM_REG_R0, 0x20007400)
                vm.reg_write(UC_ARM_REG_R1, 1)
                vm.reg_write(UC_ARM_REG_R2, 0x20007500)
                vm.reg_write(UC_ARM_REG_LR, 0x238a1)
                sr1840._execute(vm, 0x23abe, 0x238a0)
                self.assertEqual(vm.reg_read(UC_ARM_REG_R0), 2)
                self.assertEqual(unpack_from('<6IB', vm.mem_read(0x20007500, 25)),
                                 (0x2000eb28, 0, address, 0, 5, 0, count))

    def test_wrong_version_truncation_and_corruption(self):
        for offset, reason in ((0x37, 'V020'), (0x4a0ee, 'SHA-256'), (None, 'V020')):
            changed = bytearray(self.original)
            if offset is None:
                changed.pop()
            else:
                changed[offset] ^= 1
            with self.subTest(offset=offset), patch.object(Path, 'open', return_value=BytesIO(changed)):
                with self.assertRaisesRegex(ValueError, reason):
                    sr1840.load_config(sr1840.MEMBER)

    def test_wrong_or_broken_archive(self):
        other = BytesIO()
        with ZipFile(other, 'w') as archive:
            archive.writestr('other.plf', self.original)
        for contents in (other.getvalue(), b'truncated'):
            with patch.object(Path, 'open', return_value=BytesIO(contents)):
                with self.assertRaisesRegex(ValueError, 'ZIP'):
                    sr1840.load_config('other.zip')


if __name__ == '__main__':
    unittest.main()
