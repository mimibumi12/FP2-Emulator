"""Read a SIGMA FP II update as virtual SD media, without interpreting its code.

The header advertises a candidate, not the installed version. The running
camera decides which components to use and whether to start an update.
"""
from dataclasses import dataclass
import hashlib
import struct


HEADER_SIZE = 512
MIN_SIZE = HEADER_SIZE + 1
MAX_SIZE = 0xffffffff  # Card directory offsets and lengths are 32-bit.
_MODEL = b'SIGMA FP II '
_TABLE = 256
_ENTRY = struct.Struct('<HHII3xB')


@dataclass(frozen=True)
class Segment:
    kind: int
    offset: int
    size: int
    checksum: int


@dataclass(frozen=True)
class Header:
    version: str
    filename: str
    size: int
    segments: tuple[Segment, ...]


@dataclass(frozen=True)
class Package(Header):
    digest: str


def format_version(major, minor, extra, build):
    revision = f'.{extra}' if extra else ''
    return f'{major}.{minor:02d}{revision}.{build:04X}'


def header_size(prefix, size):
    """Number of bytes needed for the directory, including the first sector."""
    if not MIN_SIZE <= size <= MAX_SIZE:
        raise ValueError('FP2 升级包长度无效。')
    if len(prefix) < HEADER_SIZE or not prefix.startswith(_MODEL):
        raise ValueError('无法识别 FP2 升级包头。')
    count, = struct.unpack_from('<H', prefix, 24)
    length = max(HEADER_SIZE, _TABLE + _ENTRY.size * count)
    if not count or length >= size:
        raise ValueError('FP2 升级包的分段目录无效。')
    return length


def read_header(header, size):
    """Check the envelope only. Segment sums need the full stream."""
    end = header_size(header, size)
    if len(header) < end:
        raise ValueError('FP2 升级包的分段目录不完整。')
    # Native 1002 +4a2e64 packs the version with shifts 28, 20 and 16.
    word, count = struct.unpack_from('<IH', header, 20)
    major, minor, extra = word >> 28, (word >> 20) & 255, (word >> 16) & 15
    if major > 9 or minor > 99:
        raise ValueError('FP2 版本号无法对应三位升级文件名。')
    version = format_version(major, minor, extra, word & 65535)
    filename = f'FP2_V{major}{minor:02d}.BIN'
    segments = []
    for index in range(count):
        seq, kind, offset, length, check = _ENTRY.unpack_from(header, _TABLE + index * _ENTRY.size)
        if seq != index or not length or offset + length > size:
            raise ValueError(f'FP2 分段 {index} 的编号或长度无效。')
        segments.append(Segment(kind, offset, length, check))
    segments.sort(key=lambda s: s.offset)
    for segment in segments:
        if segment.offset < end:
            raise ValueError('FP2 升级包的分段与目录或其他分段重叠。')
        end = segment.offset + segment.size
    # Original packages round the last segment up to 256 bytes. Padding
    # lies outside the declared data, including when the final pad is absent.
    if size not in (end, (end + 255) & ~255):
        raise ValueError('FP2 升级包长度与分段目录不符。')
    return Header(version, filename, size, tuple(segments))


def _chunks(stream, length):
    while length:
        count = min(length, 1 << 20)
        block = stream.read(count)
        if not block or len(block) > count:
            raise ValueError('FP2 升级包传输不完整。')
        length -= len(block)
        yield block


def _directory(stream, size):
    if not MIN_SIZE <= size <= MAX_SIZE:
        raise ValueError('FP2 升级包长度无效。')
    prefix = b''.join(_chunks(stream, HEADER_SIZE))
    remaining = header_size(prefix, size) - HEADER_SIZE
    return prefix + b''.join(_chunks(stream, remaining))


def read_stream_header(stream, size):
    """Read just the directory from a file or FATtools exFAT handle."""
    return read_header(_directory(stream, size), size)


def inspect_package(stream, size, output=None):
    """Validate one size-bounded transfer, optionally staging its exact bytes.

    The caller supplies the file size or HTTP Content-Length and owns any
    temporary output. Never probe the next request on a persistent connection.
    """
    digest = hashlib.sha256()

    def stage(block):
        digest.update(block)
        if output is not None:
            written = output.write(block)
            # FATtools exFAT handles return None on successful writes.
            if written is not None and written != len(block):
                raise OSError('无法暂存完整的 FP2 升级包。')

    raw = _directory(stream, size)
    info = read_header(raw, size)
    stage(raw)
    cursor = len(raw)
    for segment in info.segments:
        # 1002 +203938 reads the stored size and checksum byte (+15).
        # Preserve gaps and padding for byte-exact SD readback, not sum8.
        for block in _chunks(stream, segment.offset - cursor):
            stage(block)
        total = 0
        for block in _chunks(stream, segment.size):
            stage(block)
            total += sum(block)
        if (total + segment.checksum) & 255:
            raise ValueError(f'FP2 分段 {segment.kind:04X} 校验失败。')
        cursor = segment.offset + segment.size
    for block in _chunks(stream, size - cursor):
        stage(block)
    return Package(info.version, info.filename, size, info.segments, digest.hexdigest())
