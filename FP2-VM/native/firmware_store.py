"""Private, content-addressed snapshots for FP2 Studio. No user code on the host."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from firmware import DEFAULT, STOCK
from media import decode_icons, icon_table

BIN_SHA = '936bf6b2fb70cbd5de2acf64d16883dc2189cc90d2116ac333a87e642645583a'
BIN_SIZE = 130901760
# App is the second MILBEAUT block. Preserve all headers, the boot stage,
# the first 64 KiB of the app, and every byte after the app (including
# kernel, initramfs, device tree and the final data block).
APP_START, APP_END = 90144, 17532048
PREFIX_SHA = '6a7d1f69b0870e9b57ae916ffcaec0f0bc8278d87baf89395dd3636e027547f4'
SUFFIX_SHA = 'b58f8267b3b2cf46dc2595588acedff2c9280f80e0a8768c8dc1b2c1faa9e1fb'
SIZES = {'1002': 59022448, '2000': 131072, '3004': 512 + 0x2880000}
ID = re.compile('[0-9a-f]{64}')


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _read(path, limit, exact=False, *, digest_only=False):
    # Never block on a FIFO or follow a link supplied as a segment.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as f:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_size > limit
                or (exact and info.st_size != limit)):
            raise ValueError(f'{path.name} 的文件类型或大小不符合 FP2 1.01。')
        if digest_only:
            # Matching a complete upgrade file never needs a 125 MiB buffer.
            digest = hashlib.sha256()
            remaining = info.st_size
            while remaining:
                chunk = f.read(min(remaining, 1024*1024))
                if not chunk:
                    raise ValueError('读取期间文件发生变化，请重试。')
                digest.update(chunk)
                remaining -= len(chunk)
            if f.read(1):
                raise ValueError('读取期间文件发生变化，请重试。')
            return digest.hexdigest()
        data = f.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise ValueError('读取期间文件发生变化，请重试。')
        return data


def _segment(folder, key, expected=None, *, decode=False):
    path = folder / (key + '.bin')
    if folder.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError(f'需要包含 1002、2000 和 3004 的完整分段目录。请检查 {key}.bin。')
    raw = _read(path, SIZES[key], exact=key != '3004')
    digest = _sha(raw)
    if expected is not None and digest != expected:
        raise ValueError(f'{key}.bin 校验失败，文件已变化或损坏。')
    if digest != STOCK[key]:
        if key == '2000':
            raise ValueError('仅支持 FP2 1.01 原版 2000 副控。')
        if key == '1002':
            view = memoryview(raw)
            if (_sha(view[:APP_START+65536]) != PREFIX_SHA
                    or _sha(view[APP_END:]) != SUFFIX_SHA):
                raise ValueError('1002 启动区或系统分段与 FP2 1.01 不兼容。')
            icon_table(raw[APP_START:APP_END])
        if key == '3004' and decode:
            decode_icons(raw)
    return raw, digest


def _id(hashes):
    return _sha(''.join(hashes[key] for key in STOCK).encode('ascii'))


def _manifest(root):
    if not ID.fullmatch(root.name) or root.is_symlink():
        raise ValueError('无效的固件标识。')
    try:
        record = json.loads(_read(root/'manifest.json', 4096).decode('utf8'))
        hashes = record['sha256']
        name = record['name']
        if (record['format'] != 'FP2-1.01' or not isinstance(name, str)
                or not name.isprintable() or not 1 <= len(name) <= 80
                or not isinstance(hashes, dict) or hashes.keys() != STOCK.keys()
                or not all(ID.fullmatch(v) for v in hashes.values())
                or hashes['2000'] != STOCK['2000'] or _id(hashes) != root.name):
            raise ValueError()
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise ValueError('固件清单无效或已被改动。') from exc
    changed = [key for key in STOCK if hashes[key] != STOCK[key]]
    return dict(id=root.name, name=name, custom=bool(changed), changed=changed), hashes


def versions(store):
    """List metadata cheaply. verify() performs validation before activation."""
    store = Path(store)
    if not store.exists():
        return []
    entries = []
    for path in sorted(store.iterdir()):
        if ID.fullmatch(path.name):
            try:
                entries.append(_manifest(path)[0])
            except (OSError, ValueError):
                continue
    return entries


def verify(store, id):
    if not isinstance(id, str) or not ID.fullmatch(id):
        raise ValueError('无效的固件标识。')
    root = Path(store)/id
    entry, hashes = _manifest(root)
    for key in STOCK:
        _segment(root/'segments', key, hashes[key], decode=True)
    return entry


def read_segment(root, key):
    # Recheck the exact bytes going into the guest, independently of the UI.
    # media.icon_pixels calls decode_icons on the actual 3004 bytes next.
    _, hashes = _manifest(root)
    return _segment(root/'segments', key, hashes[key])[0]


def install(store, source):
    """Copy the three runnable segments. The source is never used at boot."""
    store, source = Path(store), Path(source)
    if source.is_symlink():
        raise ValueError('请选择实际文件或目录。')
    if source.is_dir():
        folder = source/'segments' if (source/'segments').is_dir() else source
        label = folder.parent.name if folder.name == 'segments' else folder.name
        stock_only = False
    else:
        # The upgrade container isn't a Linux image. Match the exact 1.01
        # release to its existing verified local extraction. No unpacking
        # of unknown versions and no execution of code from the source.
        if (source.suffix.lower() != '.bin' or not source.is_file()
                or _read(source, BIN_SIZE, exact=True, digest_only=True) != BIN_SHA):
            raise ValueError('仅识别原厂 FP2 1.01 升级包。自定义版本请选择分段目录。')
        folder = DEFAULT/'segments'
        label = source.name
        stock_only = True
    name = ''.join(c for c in label if c.isprintable()).strip()[:80] or 'FP2 1.01'
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=store, prefix='.import-') as tmp:
        package = Path(tmp)/'package'
        output = package/'segments'
        output.mkdir(parents=True)
        hashes = {}
        for key in STOCK:
            raw, hashes[key] = _segment(folder, key, STOCK[key] if stock_only else None, decode=True)
            file = output/(key+'.bin')
            file.write_bytes(raw)
            file.chmod(0o400)
            del raw
        manifest = package/'manifest.json'
        manifest.write_text(json.dumps(dict(format='FP2-1.01', name=name, sha256=hashes),
                                       ensure_ascii=False), encoding='utf8')
        manifest.chmod(0o400)
        target = store/_id(hashes)
        if not target.exists():
            try:
                package.rename(target)
            except OSError:
                if not target.exists():
                    raise
        # Imports with identical runnable bytes share one immutable snapshot.
        return verify(store, target.name)
