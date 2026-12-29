"""Persist only the FP2 1.01 (1002) camera's own settings, not UI events."""
from pathlib import Path
import fcntl
import hashlib
import os
import struct
import tempfile

SIZE = 0x35F0
MAGIC = b'FP2-1002-ATTR-v1\0'
NAME = 'fp2-1002.settings'


def valid(data):
    def field(at):
        return struct.unpack_from('<I', data, at)[0]
    # Language selection at +0x4a7698 indexes two 16-entry tables by code-1.
    return (len(data) == SIZE and field(0x2B50) == 0x20260014
            and 1 <= field(0x332C) <= 16
            and all(field(0x608*i) == i+1 for i in range(6)))


def decode(blob):
    data = blob[len(MAGIC)+32:]
    if (blob.startswith(MAGIC) and valid(data)
            and blob[len(MAGIC):len(MAGIC)+32] == hashlib.sha256(data).digest()):
        return data
    return None


class CameraSettings:
    """The outer worker also has a profile lock. Reject stale writers here."""
    def __init__(self, temp, profile_dir):
        self.path = Path(profile_dir) / NAME
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.output = Path(temp) / 'settings.out'
        self.stamp = None
        self.error = None
        self.previous = self._read()
        data = decode(self.previous) if self.previous is not None else b''
        if data is None:
            self.error = '设置文件校验失败。本次使用出厂设置，损坏的文件已保留。'
            return
        with (Path(temp) / 'settings.in').open('xb') as f:
            f.write(data)

    def _read(self):
        try:
            with self.path.open('rb') as f:
                return f.read(len(MAGIC)+32+SIZE+1)
        except FileNotFoundError:
            return None

    def sync(self):
        if self.error:
            return False
        try:
            return self._sync()
        except OSError:
            self.error = '无法写入相机设置。请检查存储空间和权限。'
            return False

    def _sync(self):
        try:
            stat = self.output.stat()
        except FileNotFoundError:
            return False
        stamp = stat.st_ino, stat.st_mtime_ns
        if stamp == self.stamp or stat.st_size != SIZE:
            return False
        data = self.output.read_bytes()
        if not valid(data):
            return False
        blob = MAGIC + hashlib.sha256(data).digest() + data
        self.stamp = stamp
        if self.previous == blob:
            return False
        with self.path.with_suffix('.settings.lock').open('ab') as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            if self.previous != self._read():
                self.error = '另一窗口已更新设置。本次会话停止写入。'
                return False
            fd, name = tempfile.mkstemp(dir=self.path.parent, prefix='.settings-')
            try:
                with os.fdopen(fd, 'wb') as f:
                    f.write(blob)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(name, self.path)
            finally:
                Path(name).unlink(missing_ok=True)
        self.previous = blob
        return True
