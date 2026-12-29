"""Read the stock FP2 1.01 update in place. No extracted files or guest code on the host."""
import ctypes
import hashlib
import os
from pathlib import Path
import stat
import tempfile

NAME = 'FP2_V101.BIN'
ORIGINAL = Path.home()/'Library/Application Support/FP2 Studio/1002/Original'
BIN_SHA = '936bf6b2fb70cbd5de2acf64d16883dc2189cc90d2116ac333a87e642645583a'
BIN_SIZE = 130901760
# Offsets and unpadded lengths from the verified FP2 1.01 manifest only.
REGIONS = {'1002': (58984192, 59022448), '2000': (118006784, 131072),
           '3004': (118856960, 12044768)}
LIBRARY = Path(__file__).resolve().parent/'.build/fp2-bin.dylib'


def _open(path):
    if path.suffix.lower() != '.bin' or path.is_symlink() or not path.is_file():
        raise ValueError('请选择适马 FP2 1.01 原厂完整固件 FP2_V101.BIN。')
    stream = os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), 'rb')
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_size != BIN_SIZE:
        stream.close()
        raise ValueError('固件大小不符，请选择完整的 FP2_V101.BIN。')
    return stream


def verify_bin(path, output=None):
    """Hash the exact bytes being copied. Bound reads even if the file grows."""
    digest = hashlib.sha256()
    with _open(path) as source:
        remaining = BIN_SIZE
        while remaining:
            block = source.read(min(remaining, 1024 * 1024))
            if not block:
                raise ValueError('读取期间固件发生变化，请重试。')
            digest.update(block)
            if output is not None:
                output.write(block)
            remaining -= len(block)
        if source.read(1) or digest.hexdigest() != BIN_SHA:
            raise ValueError('固件校验失败。仅支持未修改的 FP2 1.01 原厂完整固件。')


def import_bin(source, folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder/NAME
    if folder.is_symlink() or target.is_symlink():
        raise ValueError('本机固件目录和文件不能是符号链接。')
    with tempfile.TemporaryDirectory(dir=folder, prefix='.import-') as temp:
        stage = Path(temp)/NAME
        with stage.open('xb') as output:
            verify_bin(source, output)
        stage.chmod(0o400)
        stage.replace(target)


def read_region(path, key, expected):
    # Recheck exactly what the guest will consume, even if the file was
    # replaced between launch-time validation and a later cold restart.
    offset, size = REGIONS[key]
    with _open(path) as source:
        header = source.read(512)
        source.seek(offset)
        data = bytearray(size)
        if len(header) != 512 or source.readinto(data) != size:
            raise ValueError('固件读取不完整，请重新导入。')
    unpack = ctypes.CDLL(str(LIBRARY)).fp2_read_region
    unpack.argtypes = (ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t)
    unpack.restype = None
    unpack(header, (ctypes.c_ubyte * size).from_buffer(data), size)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'FP2 1.01 固件内容校验失败（{key}）。请重新导入完整固件。')
    return bytes(data)
