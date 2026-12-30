"""Catalog of verified FP2 layouts. External manifests cannot register versions."""
import ctypes
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import stat
import tempfile

@dataclass(frozen=True)
class Release:
    version: str
    filename: str
    size: int
    digest: str
    # (segment, offset in BIN, unpadded size, decoded SHA-256).
    regions: tuple
    app_start: int
    app_end: int
    prefix_sha: str
    suffix_sha: str

    @property
    def image(self):
        return self.regions[0][0]

    @property
    def format(self):
        return 'FP2-' + self.version

    @property
    def stock(self):
        return {key: digest for key, _, _, digest in self.regions}


# Register only revisions validated on the current board and UI/SD/QR layouts.
# 0002 in the 1.01 file is another image, not an older update.
BASE = Release(
    '1.01', 'FP2_V101.BIN', 130901760,
    '936bf6b2fb70cbd5de2acf64d16883dc2189cc90d2116ac333a87e642645583a',
    (('1002', 58984192, 59022448, '2f6ede5bb948256357e8e8faba8ad381f4362084d52c2b6cb49ef38bca0aaa08'),
     ('2000', 118006784, 131072, '49eef35b976d194b6471705b7b6202b71c6f7d738cec2d72c5614f141b184f22'),
     ('3004', 118856960, 12044768, 'fa708047c3581a361342ef0f6319c9cad3b9276db315aa919de206ecef5c5436')),
    90144, 17532048,
    '6a7d1f69b0870e9b57ae916ffcaec0f0bc8278d87baf89395dd3636e027547f4',
    'b58f8267b3b2cf46dc2595588acedff2c9280f80e0a8768c8dc1b2c1faa9e1fb')
RELEASES = (BASE,)
# Original 1.01 supplemental regions used only when preparing new eMMC
# images. Keep them out of the selectable image set and import manifests.
FACTORY_REGIONS = (
    ('2003', 118137856, 262144, 'ba780d0489e0208ce7ba2ee0f6c70454afe56dabb013fb583627c71c401cc902'),
    ('2005', 118400000, 36678, 'f9c3548f0ecd0b406b13e97dff4eea4e75ab40e6d10ba6e841194194fd2751a5'),
    ('2006', 118436864, 47957, '75721a4bd50317c7c681921f4e446152399a7272fac1d5d2fe03d90bcd48ef42'),
    ('2007', 118484992, 147428, '0d397f061959ea37e422759bee35c0adb81a773fe7750f220516df00aaa1a639'),
    ('2008', 118632448, 36680, '5cabd5a16e6a8c2fdf7f607dc9739dc401c0f745dbcdaf68bc8baa8a5a843eff'),
    ('2009', 118669312, 36365, '5bb878f78cefdba4555f3c66bb334e7fa03d9d260f9fe7454c82740a6c7bfb81'),
    ('200A', 118705920, 147430, 'a180a519facd02f4b1bad2b2a36d0b6b9761e0592058ff04766e4c5da5bfddf0'),
    ('200B', 118853376, 3536, 'd78dd27b5ebc9e8b4f2331c5b9e45d5e991313ddaf344344f73bc00e0651b4d0'),
)
NAME = BASE.filename
ORIGINAL = Path.home()/'Library/Application Support/FP2 Studio/1002/Original'
LIBRARY = Path(__file__).resolve().parent/'.build/fp2-bin.dylib'


def _open(path, release):
    names = '、'.join(r.filename for r in RELEASES if release is None or r == release)
    if path.suffix.lower()=='.zip':
        raise ValueError(f'请选择完整固件 {names}，开源代码 ZIP 无法启动相机。')
    if path.suffix.lower() != '.bin' or path.is_symlink() or not path.is_file():
        raise ValueError(f'请选择适马 FP2 原厂完整固件 {names}。')
    stream = os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), 'rb')
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode) or not any(
            r.size==info.st_size and (release is None or r==release) for r in RELEASES):
        stream.close()
        raise ValueError(f'固件大小不符。请使用完整的 {names}。')
    return stream


def verify_bin(path, output=None, *, release=BASE):
    """Hash the exact bytes being copied. Bound reads even if the file grows."""
    digest = hashlib.sha256()
    with _open(path, release) as source:
        size = remaining = os.fstat(source.fileno()).st_size
        candidates = [r for r in RELEASES if r.size == size and (release is None or release == r)]
        if not candidates:
            raise ValueError('读取期间固件发生变化，请重试。')
        while remaining:
            block = source.read(min(remaining, 1024 * 1024))
            if not block:
                raise ValueError('读取期间固件发生变化，请重试。')
            digest.update(block)
            if output is not None:
                output.write(block)
            remaining -= len(block)
        if source.read(1):
            raise ValueError('读取期间固件发生变化，请重试。')
        for candidate in candidates:
            if candidate.digest == digest.hexdigest():
                return candidate
        versions = '、'.join(r.version for r in candidates)
        raise ValueError(f'固件校验失败。文件可能已损坏或版本不兼容。对应大小仅支持 FP2 {versions} 原厂完整固件。')


def import_bin(source, folder, *, release=BASE):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.is_symlink():
        raise ValueError('本机固件目录和文件不能是符号链接。')
    with tempfile.TemporaryDirectory(dir=folder, prefix='.import-') as temp:
        stage = Path(temp)/'image.bin'
        with stage.open('xb') as output:
            matched = verify_bin(source, output, release=release)
        target = folder/matched.filename
        if target.is_symlink():
            raise ValueError('本机固件文件不能是符号链接。')
        stage.chmod(0o400)
        stage.replace(target)
        return matched


def read_region(path, key, *, release=BASE):
    # Recheck exactly what the guest will consume, even if the file was
    # replaced between launch-time validation and a later cold restart.
    regions = release.regions + FACTORY_REGIONS if release == BASE else release.regions
    region = next((x for x in regions if x[0] == key), None)
    if not region:
        raise ValueError(f'当前运行配置不支持 {key} 分段。')
    _, offset, size, expected = region
    with _open(path, release) as source:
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
        raise ValueError(f'FP2 {release.version} 固件内容校验失败（{key}）。请重新导入完整固件。')
    return bytes(data)
