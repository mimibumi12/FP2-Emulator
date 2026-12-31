"""Offline V020 application tests. No camera, files or network are modified."""
from struct import pack, unpack, unpack_from
import unittest

import sr1840
from sr1840_runtime import LensMCU, focus_reference, virtual_flash


def transfer(mcu, command, args=b'', payload=b''):
    # Header bytes at the lens mailbox, as seen in FP2 1.01's test trace.
    header = b'LDAFR\0' + bytes([command]) + args.ljust(8, b'\0')
    return mcu.exchange(header + bytes([(sum(header)+sum(payload)) & 255]), payload)


def write(mcu, start, value):
    return transfer(mcu, 5, start.to_bytes(3, 'big') + bytes([len(value)]), value)


def prepare(mcu):
    write(mcu, 0xfc, bytes.fromhex('00000001'))
    write(mcu, 7, bytes.fromhex('a0050101'))
    write(mcu, 0, bytes.fromhex('02000252000000a005010100fffffe000000'))
    transfer(mcu, 2)
    mcu.home()
    mcu.tick(4)


def start_stream(mcu):
    transfer(mcu, 6, bytes.fromhex('0200207bc0000000'))
    mcu.tick(12)
    mcu.exchange(bytes.fromhex('4c4441465200090003023600000000ad'))
    transfer(mcu, 9, b'\x20', bytes(32) + bytes.fromhex('01000252000000a005010100fffffe000000'))
    transfer(mcu, 9, payload=bytes(50))
    mcu.tick(4)


class RuntimeTest(unittest.TestCase):
    def test_vendor_data_preserved(self):
        raw, mask = sr1840.load_config_with_mask()
        model = virtual_flash()
        self.assertEqual(len(model), len(raw))
        self.assertFalse(any(known and a != b for a, b, known in zip(raw, model, mask)))
        self.assertEqual(model[0x2c00:0x2c03], bytes((1, 20, 10)))
        self.assertEqual(unpack_from('>H', model, 0x2c2d)[0], focus_reference(4))
        self.assertEqual(model[0x2c2b:0x2c2b+440], model[0x2c2b+440:0x2c2b+880])

    def test_start_and_read_both_banks(self):
        mcu = LensMCU()
        self.assertEqual(len(mcu.boot_reads), 242)
        self.assertEqual(mcu.boot_reads[-2:], [(0x131c, 2), (0x13d4, 2)])
        self.assertEqual(mcu.registers, sr1840.load_boot_registers())
        _, _, sw = transfer(mcu, 4, bytes.fromhex('0001fa0a'))
        self.assertEqual(sw, bytes.fromhex('02000001800301020200'))
        before = mcu.dma_reads
        flags, busy, packet = transfer(mcu, 4, bytes.fromhex('000c03ff'))
        self.assertEqual(packet, sr1840.load_config()[0xc03:0xd02])
        self.assertEqual((flags, busy, mcu.dma_reads - before), (0x800, 0, 2))
        self.assertEqual(transfer(mcu, 0), (0, 0, b''))
        self.assertEqual(mcu.registers, sr1840.load_boot_registers())

    def test_body_writes_and_isolation(self):
        original = LensMCU()
        other = LensMCU()
        write(original, 0xfc, bytes.fromhex('00000001'))
        for value, result in (('10010577', 0), ('10010578', 1), ('a0050101', 1)):
            write(original, 7, bytes.fromhex(value))
            self.assertEqual(transfer(original, 4, bytes.fromhex('0002ff01'))[2], bytes([result]))
        self.assertEqual(other.registers, sr1840.load_boot_registers())
        self.assertNotEqual(other.registers, original.registers)

    def test_validation_and_homing_timeout(self):
        mcu = LensMCU()
        with self.assertRaises(RuntimeError):
            mcu.home()
        with self.assertRaises(ValueError):
            mcu.exchange(b'')
        with self.assertRaises(ValueError):
            transfer(mcu, 5, bytes.fromhex('00000704'), b'1')
        for index in (-1, 237):
            with self.assertRaises(ValueError):
                mcu.set_zoom(index)
        transfer(mcu, 2)
        with self.assertRaisesRegex(RuntimeError, 'homing'):
            mcu.home(limit=2)
        self.assertEqual(mcu.status[0] & 1, 0)
        mcu.home()
        self.assertEqual(mcu.status, (1, 0))

    def test_supply_limits(self):
        for sample, fault in ((0x554, 8), (0x555, 0), (0x888, 0), (0x889, 8)):
            mcu = LensMCU(supply_adc=sample)
            transfer(mcu, 2)
            self.assertEqual(mcu.status[0] & 8, fault)

    def test_iris_motion_and_busy(self):
        mcu = LensMCU()
        prepare(mcu)
        for position, value in ((32, 1114), (288, 1280), (672, 2301), (32, 1114)):
            flags, busy, _ = transfer(mcu, 6, pack('>BHH', 2, position, 0x7bc0))
            self.assertEqual((flags, busy), (1, 4))
            mcu.tick(24)
            self.assertEqual(mcu.status, (1, 0))
            self.assertEqual(unpack_from('>H', mcu.registers, 0x402)[0], position)
            self.assertEqual(unpack_from('>H', mcu.registers, 0x222)[0], value)

    def test_gpio_and_zoom_after_sync(self):
        mcu = LensMCU()
        prepare(mcu)
        start_stream(mcu)
        for level in (0, 1):
            mcu.set_switch(level)
            mcu.tick(2)
            self.assertEqual(mcu.registers[0x21e] & 1, level)
            mcu.tick()
            self.assertEqual(mcu.registers[0x21e] & 1, 1-level)
        for index, focal in ((0, 180), (118, 268), (236, 400), (0, 180)):
            mcu.set_zoom(index)
            mcu.tick(42)
            self.assertEqual(unpack_from('>H', mcu.registers, 0x208)[0], focal)
            self.assertEqual(mcu.status, (1, 0))
            self.assertEqual(mcu.focus_reference, focus_reference(index))

    def test_retract_and_extend(self):
        mcu = LensMCU()
        mcu.set_retracted(True)
        prepare(mcu)
        self.assertTrue(mcu.retracted)
        self.assertEqual(mcu.registers[0x224] & 4, 4)
        mcu.set_zoom(236)
        mcu.tick(4)
        self.assertTrue(mcu.retracted)
        mcu.set_retracted(False)
        mcu.tick(48)
        self.assertFalse(mcu.retracted)
        self.assertEqual(mcu.registers[0x224] & 4, 0)
        self.assertEqual(unpack_from('>H', mcu.registers, 0x208)[0], 400)
        mcu.set_retracted(True)
        mcu.tick(8)
        self.assertTrue(mcu.retracted)
        self.assertEqual(mcu.status[0] & 0x80, 0x80)
        with self.assertRaises(ValueError):
            mcu.set_retracted(2)

    def test_focus_ring_and_counter_wrap(self):
        mcu = LensMCU()
        mcu.set_switch(0)
        prepare(mcu)
        start_stream(mcu)
        self.assertEqual(mcu.registers[0], 1)
        start = mcu.focus_position
        mcu.turn_focus(-1)
        self.assertEqual(mcu.focus_position, start)
        mcu.tick(48)
        self.assertEqual(mcu.registers[0x225:0x227], b'\0\1')
        self.assertLess(mcu.focus_position, start)
        mcu.turn_focus(12)
        mcu.tick(48)
        self.assertEqual(unpack_from('>h', mcu.registers, 0x225)[0], -11)
        self.assertGreater(mcu.focus_position, start)
        self.assertLess(unpack_from('>I', mcu.registers, 0x20a)[0], 0x7fffffff)
        self.assertEqual(unpack('>6H', mcu.focus_samples)[-1], mcu.focus_position)
        for delta in (0, 128, -128, 2.5):
            with self.assertRaises(ValueError):
                mcu.turn_focus(delta)

    def test_retracted_ring_is_not_a_motor_command(self):
        mcu = LensMCU()
        mcu.set_switch(0)
        prepare(mcu)
        start_stream(mcu)
        mcu.set_retracted(True)
        mcu.tick(48)
        self.assertTrue(mcu.retracted)
        before = mcu.focus_position
        mcu.turn_focus(127)
        mcu.tick(48)
        self.assertEqual(mcu.focus_position, before)
        mcu.turn_focus(-127)
        mcu.tick(48)
        self.assertEqual(mcu.focus_position, before)

    def test_optical_reference_after_zoom(self):
        mcu = LensMCU()
        self.assertEqual(mcu.optical_reference, mcu.focus_reference)
        prepare(mcu)
        start_stream(mcu)
        for index in (0, 118, 232, 236, 0):
            mcu.set_zoom(index)
            mcu.tick(48)
            target = mcu.optical_reference
            self.assertLess(abs(target - mcu.focus_reference), 10)
            payload = pack('>BHH', 2, target, 0x7bc0) + bytes(45)
            transfer(mcu, 9, b'\x01', payload)
            mcu.tick(24)
            self.assertEqual(mcu.focus_position, target)
            self.assertEqual(unpack_from('>I', mcu.registers, 0x20a)[0], 0x7fffffff)

    def test_half_metre_plane_across_zoom(self):
        mcu = LensMCU()
        prepare(mcu)
        start_stream(mcu)
        for index in (0, 41, 87, 130, 194, 236):
            mcu.set_zoom(index)
            mcu.tick(48)
            target=mcu.plane_reference
            self.assertGreater(target, mcu.optical_reference)
            transfer(mcu, 9, b'\x01', pack('>BHH', 2, target, 0x7bc0) + bytes(45))
            mcu.tick(48)
            self.assertEqual(mcu.focus_position, target)
            distance=unpack_from('>I', mcu.registers, 0x20a)[0]
            self.assertLessEqual(abs(distance-500), 1)

    def test_body_can_disable_ring(self):
        mcu = LensMCU()
        mcu.set_switch(0)
        prepare(mcu)
        start_stream(mcu)
        transfer(mcu, 9, b'\x20', bytes(32) + bytes.fromhex('02000252000000a005010100fffffe000000'))
        mcu.tick(8)
        self.assertEqual(mcu.registers[0], 2)
        before = mcu.focus_position
        mcu.turn_focus(16)
        mcu.tick(48)
        self.assertEqual(mcu.focus_position, before)

    def test_focus_backlash_at_same_target(self):
        mcu = LensMCU()
        prepare(mcu)
        start_stream(mcu)
        results = []
        for target in (7400, 7500, 7400, 7400):
            payload = pack('>BHH', 2, target, 0x7bc0) + bytes(45)
            transfer(mcu, 9, b'\x01', payload)
            mcu.tick(24)
            self.assertEqual(mcu.status, (1, 0))
            if target == 7400:
                results.append((mcu.focus_position,
                                unpack_from('>I', mcu.registers, 0x20a)[0]))
        self.assertEqual(results[0][0], 7400)
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[1], results[2])

    def test_focus_round_trip(self):
        mcu = LensMCU()
        prepare(mcu)
        start_stream(mcu)
        samples = []
        for target in (8192, 10560, 7152):
            payload = pack('>BHH', 2, target, 0x7bc0) + bytes(45)
            self.assertTrue(transfer(mcu, 9, b'\x01', payload)[1] & 2)
            mcu.tick(8)
            self.assertGreater(len(set(unpack('>6H', mcu.focus_samples))), 1)
            mcu.tick(40)
            self.assertEqual(mcu.status, (1, 0))
            self.assertLessEqual(abs(mcu.focus_position-target), 4)
            self.assertEqual(unpack('>6H', mcu.focus_samples), (mcu.focus_position,)*6)
            samples.append(unpack_from('>I', mcu.registers, 0x20a)[0])
        self.assertLess(samples[1], samples[0])
        self.assertLess(samples[0], samples[2])

    def test_focus_after_high_rate_sync(self):
        # FP2 1.01 recorded sequence, shortened only by removing idle polls.
        # The 120 Hz request is received with 50 bytes of data.
        mcu = LensMCU()
        prepare(mcu)
        start_stream(mcu)
        empty = bytes(50)
        for rate, expected in ((6, 2), (3, 8), (6, 2)):
            transfer(mcu, 9, bytes((0, rate, 2, 0x36)), empty)
            mcu.tick(8)
            self.assertEqual(unpack('<I', mcu.vm.mem_read(0x40114310, 4))[0], expected)
        for _ in range(10):
            transfer(mcu, 9, payload=empty)
            mcu.tick(8)
        mcu.exchange(bytes.fromhex('4c44414652000900000000020000005c'),
                     bytes.fromhex('19df007bc000b401')+bytes(42))
        mcu.tick(8)
        self.assertLessEqual(abs(mcu.focus_position-0x19df), 4)
        self.assertEqual(mcu.status, (1, 2))
        for _ in range(48):
            transfer(mcu, 9, payload=empty)
            mcu.tick(8)
        self.assertEqual(mcu.status, (1, 0))
        mcu.exchange(bytes.fromhex('4c4441465200090100000000000000e8'),
                     bytes.fromhex('022b370c04010000')+bytes(42))
        positions = []
        for _ in range(10):
            mcu.tick(8)
            positions.append(mcu.focus_position)
            self.assertEqual(unpack('>6H', mcu.focus_samples)[-1], mcu.focus_position)
            transfer(mcu, 9, payload=empty)
        self.assertTrue(all(b > a for a, b in zip(positions, positions[1:])))
        self.assertGreater(positions[-1] - positions[0], 850)

    def test_extended_focus_request_and_timer(self):
        # Replay the camera's former 0x8000 target against nominal lens data.
        # The V020 program limits it to the available motion range.
        mcu = LensMCU()
        prepare(mcu)
        start_stream(mcu)
        flags, busy, _ = mcu.exchange(bytes.fromhex('4c4441465200090000000002000000e4'),
                                      bytes.fromhex('8000007bc000b401') + bytes(42))
        self.assertEqual((flags, busy), (1, 0x212))
        mcu.tick(80)
        self.assertEqual(mcu.status, (1, 2))
        mcu.tick(120)
        self.assertEqual(mcu.status, (1, 0))
        self.assertEqual(mcu.focus_position, unpack_from('>H', sr1840.load_config(), 0xc4c)[0])


if __name__ == '__main__':
    unittest.main()
