"""Normalize a local QR photo for FP2 1.01 QR_READ. No settings writes."""
from pathlib import Path
import subprocess

MAX_BYTES = 16 << 20
WIDTH, HEIGHT = 1600, 804
TOOL = Path(__file__).resolve().parents[1]/'hardware/native/.build/qr-image'


def prepare(data: bytes) -> bytes:
    """Return top-down Y8 pixels, 1600 bytes per row. Never decode settings."""
    if not data or len(data) > MAX_BYTES:
        raise ValueError('请选择一张不超过 16 MB 的二维码图片。')
    try:
        r = subprocess.run([TOOL], input=data, capture_output=True, timeout=12)
    except subprocess.TimeoutExpired:
        raise ValueError('识别超时，请换一张更清晰的二维码图片。') from None
    except OSError:
        raise ValueError('二维码识别组件暂不可用。') from None
    if r.returncode == 2 and r.stderr:
        raise ValueError(r.stderr.decode('utf-8', 'replace').strip().splitlines()[-1][:100])
    if r.returncode or len(r.stdout) != WIDTH * HEIGHT:
        raise ValueError('读取图片失败，请换一张二维码图片。')
    return r.stdout


if __name__ == '__main__':
    import argparse
    import sys

    parser = argparse.ArgumentParser(description='识别一张本地二维码图片并输出 1600 × 804 灰度帧。')
    parser.add_argument('image', type=Path)
    args = parser.parse_args()
    try:
        with args.image.open('rb') as f:
            pixels = prepare(f.read(MAX_BYTES + 1))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if sys.stdout.isatty():
        print('已识别一个二维码。兼容性由相机固件确认。')
    else:
        sys.stdout.buffer.write(pixels)
