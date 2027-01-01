"""Virtual card envelope tests. Synthetic data contains no executable images."""
import hashlib
import io
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hardware.native.sd_package import (
    HEADER_SIZE, MAX_SIZE, MIN_SIZE, header_size, inspect_package, read_header, read_stream_header,
)


def fixture(parts=(b'part one', b'second field'), *, version=0x10A024AB, pad=True):
    # Exercise header parsing independently of any installed firmware or SDK.
    data = bytearray(max(512, 256 + 16 * len(parts)))
    data[:12] = b'SIGMA FP II '
    struct.pack_into('<IH', data, 20, version, len(parts))
    for i, part in enumerate(parts):
        struct.pack_into('<HHII3xB', data, 256 + 16*i, i, i, len(data), len(part), -sum(part) & 255)
        data.extend(part)
        if pad:
            data.extend(bytes(-len(data) % 256))
    return data


class CardPackage(unittest.TestCase):
    def test_build_numbers(self):
        for build in (0x3288, 0x3290, 0x3291, 0x3292, 0x4abc):
            with self.subTest(build=build):
                data = fixture(version=0x10100000 | build)
                pkg = inspect_package(io.BytesIO(data), len(data))
                self.assertEqual(pkg.version, f'1.01.{build:04X}')
                self.assertEqual(pkg.filename, 'FP2_V101.BIN')

    def test_local_files(self):
        cases = (
            (ROOT/'.local/原厂资料/FP2_V101.BIN', '1.01.3288'),
            (ROOT/'.local/fixtures/FP2-3290-Native/FP2-3290-Native.fp2sim', '1.01.3290'),
            *((path, '1.01.3291') for path in (ROOT/'.local/fixtures').rglob('FP2-mimiMod-3291.fp2sim')),
        )
        for path, version in cases:
            with self.subTest(version=version):
                if not path.is_file():
                    self.skipTest('Local reference unavailable')
                with path.open('rb') as source:
                    pkg = inspect_package(source, path.stat().st_size)
                    self.assertEqual(source.tell(), pkg.size)
                    source.seek(0)
                    self.assertEqual(pkg.digest, hashlib.file_digest(source, 'sha256').hexdigest())
                self.assertEqual((pkg.version, pkg.filename), (version, 'FP2_V101.BIN'))
                self.assertEqual(len(pkg.segments), 16)

    def test_variable_stream_and_boundary(self):
        class ShortReads(io.BytesIO):
            def read(self, n):
                return super().read(min(n, 307))

        data = fixture((b'a', b'b'*(2 << 20), b'c'), pad=False)
        source, output = ShortReads(data + b'next request'), io.BytesIO()
        pkg = inspect_package(source, len(data), output)
        self.assertEqual(source.read(12), b'next request')
        self.assertEqual(output.getvalue(), data)
        self.assertEqual(pkg.version, '1.10.24AB')
        self.assertEqual(pkg.filename, 'FP2_V110.BIN')
        self.assertEqual(pkg.digest, hashlib.sha256(data).hexdigest())

    def test_extra_revision_and_extended_table(self):
        data = fixture([b'ab'] * 20, version=0x20210045)
        prefix = data[:HEADER_SIZE]
        end = header_size(prefix, len(data))
        self.assertGreater(end, HEADER_SIZE)
        with self.assertRaises(ValueError):
            read_header(prefix, len(data))
        header = read_header(data[:end], len(data))
        self.assertEqual(header.version, '2.02.1.0045')
        self.assertEqual(header.filename, 'FP2_V202.BIN')
        self.assertEqual(len(inspect_package(io.BytesIO(data), len(data)).segments), 20)

    def test_browse_reads_only_table(self):
        class CardHandle(io.BytesIO):
            def read(self, n):
                return bytearray(super().read(min(75, n)))

        for count in (1, 16, 20):
            data = fixture([b'sample'] * count)
            handle = CardHandle(data)
            self.assertEqual(len(read_stream_header(handle, len(data)).segments), count)
            self.assertEqual(handle.tell(), max(512, 256 + 16 * count))

    def test_untrusted_directory(self):
        for field, offset, fmt, value in (
            ('model', 0, 'B', 0), ('version', 20, 'I', 0xffffffff),
            ('count', 24, 'H', 0), ('extended count', 24, 'H', 65535),
            ('sequence', 272, 'H', 0), ('directory collision', 260, 'I', 256),
            ('overlap', 276, 'I', 513), ('zero size', 264, 'I', 0),
            ('offset outside', 276, 'I', 0xffffffff), ('length outside', 280, 'I', 0xffffffff),
        ):
            with self.subTest(field=field):
                data = fixture()
                struct.pack_into('<'+fmt, data, offset, value)
                with self.assertRaises(ValueError):
                    read_header(data[:HEADER_SIZE], len(data))

    def test_length(self):
        data = fixture()
        for size in (0, MIN_SIZE-1, MAX_SIZE+1, len(data)+1, len(data)-1):
            with self.subTest(size=size), self.assertRaises(ValueError):
                inspect_package(io.BytesIO(data + b'X'), size)
        for cutoff in (0, 511, 512, 515, len(data)-1):
            with self.subTest(cutoff=cutoff), self.assertRaises(ValueError):
                inspect_package(io.BytesIO(data[:cutoff]), len(data))

    def test_payload_sum_and_padding(self):
        for offset in (271, 287, 512, 768):
            data = fixture()
            data[offset] ^= 1
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, '校验失败'):
                inspect_package(io.BytesIO(data), len(data))
        data = fixture()
        data[767] = data[-1] = 0xFF
        pkg = inspect_package(io.BytesIO(data), len(data))
        self.assertEqual(pkg.digest, hashlib.sha256(data).hexdigest())

    def test_output_failure(self):
        class Partial(io.BytesIO):
            def write(self, block):
                return super().write(block[:-1])

        data = fixture()
        with self.assertRaises(OSError):
            inspect_package(io.BytesIO(data), len(data), Partial())


if __name__ == '__main__':
    unittest.main()
