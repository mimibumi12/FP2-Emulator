"""Private, content-addressed snapshots for FP2 Studio. No user code on the host."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile

from firmware import ROOT as DEFAULT, STOCK, original_segment
from firmware_bin import BASE, RELEASES, import_bin, read_region, verify_bin
from media import decode_icons, icon_table

# App is the second MILBEAUT block. Preserve all headers, the boot stage,
# the first 64 KiB of the app, and every byte after the app (including
# kernel, initramfs, device tree and the final data block).
APP_START, APP_END = BASE.app_start, BASE.app_end
SIZES = {key: size for key, _, size, _ in BASE.regions}
SIZES['3004'] = 512 + 0x2880000
ICON_FILES = ('header.bin', 'part_1.bin', 'part_2.bin', 'part_3.bin')
ID = re.compile('[0-9a-f]{64}')


def builtin_entry():
    return dict(id='builtin', name='FP2 '+BASE.version, custom=False, changed=[],
                version=BASE.version, image=BASE.image)


def supported_versions():
    return [dict(version=r.version, image=r.image, filename=r.filename) for r in RELEASES]


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _read(path, limit, exact=False):
    # Never block on a FIFO or follow a link supplied as a segment.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as f:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_size > limit
                or (exact and info.st_size != limit)):
            raise ValueError(f'{path.name} 的文件类型或大小不符合 FP2 1.01。')
        data = f.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise ValueError('读取期间文件发生变化，请重试。')
        return data


def _segment(folder, key, expected=None, *, decode=False):
    path = folder / (key + '.bin')
    if folder.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError(f'需要包含 1002、2000 和 3004 的完整分段目录。请检查 {key}.bin。')
    raw = _read(path, SIZES[key], exact=key != '3004')
    return raw, _validate(raw, key, expected, decode=decode)


def _icon_parts(folder, stock):
    # resources/3004 splits the compressed streams at the three lengths
    # stored in words 3..5 of the verified 1.01 header.
    sizes = (512, *struct.unpack_from('<3I', stock, 12))
    chunks = []
    for name, size in zip(ICON_FILES, sizes):
        path = folder/name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'FP2 1.01 图标分片目录需要原始文件 {name}。')
        chunks.append(_read(path, size, exact=True))
    if chunks[0] != stock[:512]:
        raise ValueError('3004 图标头与 FP2 1.01 不匹配。')
    return b''.join(chunks)


def _validate(raw, key, expected=None, *, decode=False):
    digest = _sha(raw)
    if expected is not None and digest != expected:
        raise ValueError(f'{key}.bin 校验失败，文件已变化或损坏。')
    if digest != STOCK[key]:
        if key == '2000':
            raise ValueError('仅支持 FP2 1.01 原版 2000 副控。')
        if key == '1002':
            view = memoryview(raw)
            if (_sha(view[:APP_START+65536]) != BASE.prefix_sha
                    or _sha(view[APP_END:]) != BASE.suffix_sha):
                raise ValueError('1002 启动区或系统分段与 FP2 1.01 不兼容。')
            icon_table(raw[APP_START:APP_END])
        if key == '3004' and decode:
            decode_icons(raw)
    return digest


def _id(hashes, release=BASE):
    # Keep 1.01's installed IDs and setting directories byte-for-byte.
    # Future releases must remain distinct even if runnable parts coincide.
    prefix = '' if release == BASE else f'{release.format}/{release.image}/'
    data = prefix + ''.join(hashes[key] for key in release.stock)
    return _sha(data.encode('ascii'))


def _manifest(root):
    if not ID.fullmatch(root.name) or root.is_symlink():
        raise ValueError('无效的固件标识。')
    try:
        record = json.loads(_read(root/'manifest.json', 4096).decode('utf8'))
        hashes = record['sha256']
        name = record['name']
        release = next((r for r in RELEASES if r.format == record['format']), None)
        if (release is None or record.get('image', BASE.image) != release.image
                or not isinstance(name, str)
                or not name.isprintable() or not 1 <= len(name) <= 80
                or not isinstance(hashes, dict) or hashes.keys() != release.stock.keys()
                or not all(ID.fullmatch(v) for v in hashes.values())
                or hashes['2000'] != release.stock['2000'] or _id(hashes, release) != root.name):
            raise ValueError()
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise ValueError('固件清单无效或已被改动。') from exc
    changed = [key for key, digest in release.stock.items() if hashes[key] != digest]
    entry = dict(id=root.name, name=name, custom=bool(changed), changed=changed,
                 version=release.version, image=release.image)
    return entry, hashes, release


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


def verify(store, id, *, check_sd=False):
    if not isinstance(id, str) or not ID.fullmatch(id):
        raise ValueError('无效的固件标识。')
    root = Path(store)/id
    entry, hashes, release = _manifest(root)
    if (root/release.filename).exists():
        if hashes != release.stock:
            raise ValueError('完整固件与副本清单不符。')
        verify_bin(root/release.filename, release=release)
        if check_sd:
            entry['sd_exchange'] = release == BASE
        return entry
    if release != BASE:
        raise ValueError('此版本尚未支持分段导入。')
    for key in STOCK:
        raw, digest = _segment(root/'segments', key, hashes[key], decode=True)
        if check_sd and key == '1002':
            entry['sd_exchange'] = digest == STOCK[key]
            if not entry['sd_exchange']:
                from firmware import menu_text_only
                entry['sd_exchange'] = menu_text_only(raw[APP_START:APP_END])
        del raw
    return entry


def read_segment(root, key):
    # Recheck the exact bytes going into the guest, independently of the UI.
    # media.icon_pixels calls decode_icons on the actual 3004 bytes next.
    _, hashes, release = _manifest(root)
    if (root/release.filename).exists():
        if hashes != release.stock:
            raise ValueError('完整固件与副本清单不符。')
        return read_region(root/release.filename, key, release=release)
    if release != BASE:
        raise ValueError('此版本尚未支持分段导入。')
    return _segment(root/'segments', key, hashes[key])[0]


def install(store, source):
    """Keep stock upgrades intact. Only custom inputs need a segment snapshot."""
    store, source = Path(store), Path(source)
    if source.is_symlink():
        raise ValueError('请选择实际文件或目录。')
    main = None
    complete = False
    release = BASE
    split_icons = source.is_dir() and any(os.path.lexists(source/name) for name in ICON_FILES)
    if split_icons:
        # Never silently use stock code for a partial or mixed segment set.
        if source.name.lower() == 'segments' or any(
                p.name.lower() == 'segments' or (p.suffix.lower() == '.bin' and p.name not in ICON_FILES)
                for p in source.iterdir()):
            raise ValueError('请单独选择 resources/3004 图标分片目录，不要混入其他固件分段。')
        label = source.name
        stock_only = True
    elif source.is_dir():
        folder = source/'segments' if (source/'segments').is_dir() else source
        label = folder.parent.name if folder.name == 'segments' else folder.name
        stock_only = False
    else:
        if source.suffix.lower() == '.zip':
            raise ValueError('请选择 FP2 原厂完整固件 BIN，开源代码 ZIP 无法启动相机。')
        if source.suffix.lower() != '.bin' or not source.is_file():
            raise ValueError('请选择 FP2 1.01 升级包、1002 主程序、3004 图标分片目录或完整分段目录。')
        size = source.stat().st_size
        if size == APP_END - APP_START:
            main = _read(source, APP_END - APP_START, exact=True)
        elif size == 17400448 and _sha(_read(source, size, exact=True)) == (
                '08e524899c95c53b9241b448732f8f597ec36306d9c66a146a8f266de8a5637e'):
            raise ValueError('这是 FP2 1.01 的 0002 主程序。当前硬件配置需要 images/1002/01_main.bin。')
        elif not any(r.size == size for r in RELEASES):
            raise ValueError('文件大小不匹配。请选择 FP2 1.01 升级包、images/1002/01_main.bin、resources/3004 或完整分段目录。')
        else:
            complete = True
        label = source.name
        stock_only = True
    name = ''.join(c for c in label if c.isprintable()).strip()[:80] or 'FP2 1.01'
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=store, prefix='.import-') as tmp:
        package = Path(tmp)/'package'
        if complete:
            release = import_bin(source, package, release=None)
            hashes = release.stock
        else:
            output = package/'segments'
            output.mkdir(parents=True)
            hashes = {}
            for key in STOCK:
                if stock_only:
                    raw = original_segment(DEFAULT, key)
                    hashes[key] = STOCK[key]
                else:
                    raw, hashes[key] = _segment(folder, key, decode=True)
                if key == '1002' and main is not None:
                    # Full extraction images/1002/01_main.bin is the payload of
                    # block 1, without its MILBEAUT header. Require a stock base.
                    view = memoryview(raw)
                    raw = b''.join((view[:APP_START], main, view[APP_END:]))
                    del view
                    main = None
                    hashes[key] = _validate(raw, key)
                elif key == '3004' and split_icons:
                    raw = _icon_parts(source, raw)
                    hashes[key] = _validate(raw, key, decode=True)
                file = output/(key+'.bin')
                file.write_bytes(raw)
                file.chmod(0o400)
                del raw
        manifest = package/'manifest.json'
        manifest.write_text(json.dumps(dict(format=release.format, image=release.image, name=name, sha256=hashes),
                                       ensure_ascii=False), encoding='utf8')
        manifest.chmod(0o400)
        target = store/_id(hashes, release)
        if not target.exists():
            try:
                package.rename(target)
            except OSError:
                if not target.exists():
                    raise
        # Imports with identical runnable bytes share one immutable snapshot.
        return verify(store, target.name)
