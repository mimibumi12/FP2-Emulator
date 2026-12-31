"""Offline checks for the virtual lens serial peer using isolated control files."""
from collections import Counter
from contextlib import chdir, redirect_stderr
import hashlib
from io import StringIO
import os
from pathlib import Path
from struct import pack, unpack
import tempfile
import unittest
from unittest.mock import patch

import lens_device
import sr1840


def request(command, args=b'', payload=b''):
    header = b'LDAFR\0' + bytes([command]) + args.ljust(8, b'\0')
    checksum = (sum(header) + sum(payload)) & 255
    return (header + bytes((checksum, len(payload))) + payload).ljust(81, b'\0')


INIT = request(2)
SYNC = request(9, bytes.fromhex('00030236'))
MF = request(9, b'\x20', bytes(32) + bytes.fromhex('01000252000000a005010100fffffe000000'))
POLL = request(9, payload=bytes(50))


def af_replay():
    """Reproduce two FP2 1.01 AF sweeps from the 18/40 mm mailbox trace."""
    def write(addr, hex_data):
        data = bytes.fromhex(hex_data)
        return request(5, addr.to_bytes(3, 'big') + bytes([len(data)]), data)

    def body(mode):
        return request(9, b'\x20', bytes(32) + bytes([mode])
                       + bytes.fromhex('000252000000a005010100fffffe000000'))

    def motion(data, extended=False):
        return request(9, bytes.fromhex('0000000002') if extended else b'\x01',
                       bytes.fromhex(data).ljust(50, b'\0'))

    fast = request(9, bytes.fromhex('00060236'), bytes(50))
    normal = request(9, bytes.fromhex('00030236'), bytes(50))
    packets = {
        396: INIT, 397: request(0), 398: write(0, '02000252000000a005010100fffffe000000'),
        399: request(0), 400: request(4, bytes.fromhex('00020426')),
        401: request(0), 402: request(0), 403: SYNC, 404: body(2),
        435: fast, 436: body(0), 438: motion('1e52007bc000b401', True),
        440: motion('1f06007bc000b401', True), 446: motion('1df1007bc000b401', True),
        448: motion('1e15007bc000b403', True), 452: normal, 453: body(1), 475: body(2),
        513: fast, 514: body(0), 519: motion('022f365400010000'), 526: motion('0000007bc0020000'),
        528: motion('02227354d2010000'), 530: motion('02227354d2010000'),
        542: motion('0222735286010000'), 546: motion('022f365286010000'),
        549: motion('022f365286010000'), 564: motion('022f3654d2010000'),
        566: motion('2ab0007bc0019003', True), 577: normal, 578: body(1), 597: body(2),
    }
    # Replay body identification before the motion trace. The large static
    # flash dump is covered in the separate DMA test.
    yield 0, write(0xfc, '00000001')
    yield 0, write(7, 'a0050101')
    for i in range(396, 611):
        yield i, packets.get(i, POLL)


class LensDeviceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(chdir(folder.name))
        self.controls = Path('lens.controls')
        self.state = Path('lens.state')
        self.set_controls()

    def set_controls(self, zoom=0, af=0, retracted=0, mounted=1, ring=0):
        self.controls.write_bytes(pack('>BBBBq', zoom, af, retracted, mounted, ring))

    def test_peer_replies_before_the_next_drive_interval(self):
        self.set_controls(af=1)
        frames = iter(packet for index, packet in af_replay() if index <= 440)
        replies = []

        class Peer:
            def recv(self, size, flags):
                return next(frames, b'')

            def sendall(self, blob):
                if len(blob) == 59:
                    replies.append(unpack('>HHBHH6H', blob[:21]))

        lens_device.serve(Peer(), sr1840.DEFAULT)
        # The 438 request changes busy immediately, before physical travel.
        first, second, third = replies[-3:]
        self.assertEqual(first[1], 0x212)
        self.assertEqual(first[3], 7153)
        self.assertEqual(second[3], 7196)
        self.assertEqual(third[3], 7414)
        self.assertTrue(all(p[3] == p[5] for p in replies))

    def test_af_commands_preserve_every_reply_and_drive_irq(self):
        self.set_controls(af=1)
        lens = lens_device.Lens(sr1840.DEFAULT)
        interrupts = Counter()
        enter = lens.cpu._enter

        def record(vector):
            interrupts[vector] += 1
            return enter(vector)

        lens.cpu._enter = record
        completed = hashlib.sha256()
        replies = hashlib.sha256()
        registers = hashlib.sha256()
        for index, packet in af_replay():
            if index == 488:
                self.set_controls(af=1, zoom=236)
            position = lens.cpu.focus_position
            previous = lens.sample_cycles if lens.cpu.initialized else None

            def on_send(reply):
                replies.update(reply)
                if packet[6] == 9:
                    self.assertEqual(lens.cpu.focus_position, position)
                    self.assertEqual(unpack('>HH', reply[:4]), lens.cpu.status)
                    if packet[16]:
                        self.assertEqual(reply[9:21], lens.cpu.frame_samples(previous))
                        self.assertEqual(reply[21:], lens.cpu.registers[0x204:0x22a])

            reply = lens.transfer(packet, on_send)
            if len(reply) == 59 and packet[6] == 9:
                samples = unpack('>6H', reply[9:21])
                self.assertEqual(samples[0], position)
                if index == 440:
                    self.assertEqual(samples, (7414,7373,7332,7290,7259,7228))
                if index == 441:
                    # 120 Hz: actual samples were 7414 -> 7546 -> 7678.
                    self.assertEqual(samples, (7678,7634,7590,7546,7502,7458))
                if index == 449:
                    # Reversal within a frame: 7701 -> 7665 -> 7693.
                    self.assertEqual(samples, (7693,7684,7675,7665,7677,7689))
            # Keep the historical end-of-drive hash as an independent
            # check of CPU state. Only the bus sampling instant changed.
            if packet[6] == 9:
                raw = (lens.cpu.focus_samples + lens.cpu.registers[0x204:0x22a]
                       if packet[16] else b'')
                reply = pack('>HHBHH', *lens.cpu.status, len(raw),
                             lens.cpu.focus_position, lens.cpu.plane_reference) + raw
            completed.update(reply)
            registers.update(lens.cpu.registers)
        # Recorded before changing the host execution windows. Include
        # every response and every intermediate 0xc00-byte register file.
        self.assertEqual(completed.hexdigest(),
                         '81a53879028652d101468cb3e6bcc657895d834c8a24598ac3b89e7b325fe9e9')
        self.assertEqual(replies.hexdigest(),
                         '4893d46453ffe100a74236ca4f02b40b5dc39b8e09488f1e2360416f63582875')
        self.assertEqual(registers.hexdigest(),
                         '1d0c81c3e530f71426fc308154e9bb3d46d4237f9707872c6cdd2b8b24f5d5f8')
        self.assertEqual(interrupts, {14:3934, 25:1235, 26:1235, 129:1235,
                                      20:217, 155:12, 18:5})

    def test_high_rate_queries_do_not_advance_the_motor(self):
        self.set_controls(af=1)
        lens=lens_device.Lens(sr1840.DEFAULT)
        for i,packet in af_replay():
            if i==438:
                break
            lens.transfer(packet)
        self.assertEqual(lens.cpu.slots_per_frame,2)
        lens.sync_frame(2)
        before=lens.cpu.focus_position
        lens.transfer(packet)
        for _ in range(3):
            reply=lens.transfer(POLL)
            self.assertEqual(unpack('>H',reply[5:7])[0],before)
        self.assertEqual(lens.cpu.focus_position,before)
        lens.sync_frame(2)
        self.assertEqual(lens.cpu.focus_position,7196)
        # Even an interval without status requests clocks both drive slots.
        lens.sync_frame(2)
        self.assertEqual(lens.cpu.focus_position,7414)
        # Finish the motion and use the recorded stop and rate exchange.
        for i,packet in af_replay():
            if 440<=i<=452:
                lens.transfer(packet)
                if i<452:
                    lens.sync_frame(2)
        self.assertEqual(lens.cpu.slots_per_frame,8)
        lens.sync_frame(0)
        self.assertFalse(lens.clocked)

    def test_normal_vd_recovers_after_aborted_fast_drive(self):
        self.set_controls(af=1)
        lens=lens_device.Lens(sr1840.DEFAULT)
        for i,packet in af_replay():
            lens.transfer(packet)
            if i==438:
                break
        lens.sync_frame(2)
        self.set_controls(af=0,zoom=236)
        # No serial polling during the mode change. The ring and actuator
        # must still receive all eight drive slots per normal frame.
        for _ in range(12):
            lens.sync_frame(8)
        self.assertEqual(lens.sample_cycles,8)
        self.assertEqual(unpack('>H',self.state.read_bytes()[2:4])[0],400)

    def test_stow_extend_and_status(self):
        self.set_controls(retracted=1)
        lens = lens_device.Lens(sr1840.DEFAULT)
        reply = lens.transfer(INIT)
        self.assertTrue(unpack('>H', reply[:2])[0] & 0x80)
        lens.transfer(SYNC)
        self.set_controls(zoom=232, af=1)
        for _ in range(10):
            reply = lens.transfer(POLL)
        flags, busy, size, position, reference = unpack('>HHBHH', reply[:9])
        self.assertEqual((flags & 0x80, busy, size), (0, 0, 50))
        self.assertEqual(position, lens.cpu.focus_position)
        self.assertEqual(reference, lens.cpu.plane_reference)
        self.assertEqual(reply[9:21], lens.cpu.frame_samples(8))
        self.assertEqual(unpack('>BBHHI', self.state.read_bytes()),
                         (232, 1, 400, position, int.from_bytes(lens.cpu.registers[0x20a:0x20e], 'big')))

    def test_incremental_ring_and_baseline(self):
        self.set_controls(ring=-200)
        lens = lens_device.Lens(sr1840.DEFAULT)
        for packet in (INIT, SYNC, MF, POLL):
            lens.transfer(packet)
        self.assertEqual(lens.cpu.registers[0x225:0x227], bytes(2))
        start = lens.cpu.focus_position
        self.set_controls(ring=100)
        for _ in range(10):
            lens.transfer(POLL)
        self.assertEqual(unpack('>h', lens.cpu.registers[0x225:0x227])[0], -300)
        high = lens.cpu.focus_position
        self.assertGreater(high, start)
        self.set_controls(ring=-200)
        for _ in range(10):
            lens.transfer(POLL)
        self.assertEqual(lens.cpu.registers[0x225:0x227], bytes(2))
        self.assertLess(lens.cpu.focus_position, high)

    def test_disconnect_drops_pending_reply(self):
        replies = []
        controls = self.set_controls
        frames = iter([INIT, SYNC, MF, request(4, bytes.fromhex('000c031c')),
                       bytes(16)+bytes([255])+bytes(64),
                       request(0), INIT, SYNC, MF, POLL])

        class Peer:
            def recv(self, size, flags):
                frame = next(frames, b'')
                if frame and frame[16] == 255:
                    controls(mounted=0, ring=9999)
                elif frame and frame[6] == 0:
                    controls(mounted=1, ring=10000)
                return frame

            def sendall(self, blob):
                replies.append(blob)

        with patch.dict(os.environ, {'LENS_TRACE': '1'}), redirect_stderr(StringIO()) as trace:
            lens_device.serve(Peer(), sr1840.DEFAULT)
        self.assertEqual(replies[0], b'R')
        self.assertEqual(len(replies), 10)
        self.assertEqual(replies[5][4], 0)
        self.assertEqual(replies[-1][4], 50)
        self.assertEqual(replies[-1][21+0x21:21+0x23], bytes(2))
        self.assertIn('position=', trace.getvalue())
        self.assertIn('flags=', trace.getvalue())


if __name__ == '__main__':
    unittest.main()
