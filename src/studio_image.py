"""Local 3:2 sRGB scene, shared by the virtual LCD and the recorder."""
import base64
import struct
import subprocess

import qr_image

TOOL = qr_image.TOOL.with_name('studio-image')
MAX_BYTES = 32 << 20
PREVIEW_BYTES = 1024 * 682 * 4
# 1002 attribute block +0x2c4c, observed while stepping the COLOR selector.
MODES = dict(enumerate(('标准', '浓郁', '沉静', '粉末蓝', '暖金色', '蓝绿色和橙色',
                        'FOV 蓝色经典', 'FOV 黄色经典', '森林绿', '夕阳红', '电影院',
                        '709 Look', '黑白')))


def _valid_profile(data):
    # 9 packed signed words, then shared X and three independent Y curves.
    if not isinstance(data, bytes) or len(data) not in (410,422):
        return False
    if len(data)==422:
        # Full-strength CC0 with three identical rows, then RGB clip limits.
        extra=struct.unpack_from('<6H',data,410)
        if not (0<max(extra[:3])<=4095 and all(0<c<=16383 for c in extra[3:])):
            return False
    words=struct.unpack_from('<205H',data)
    x=words[9:58]
    return (max(words[:9])<=0xfff and x[0]==0 and x[-1]==16383 and
            all(a<b for a,b in zip(x,x[1:])) and max(words[58:])<=1023)


def profile(screen):
    """Get only registers supplied by this VM's active R2Y input path."""
    if not screen:
        return None
    try:
        data=screen.with_name('r2y.profile').read_bytes()
    except OSError:
        return None
    return data if _valid_profile(data) else None


def _run(action, data, profile=None, step=0):
    if action == 'black' or action.endswith(('-black','-chart')):
        data = b''
    elif data is None and action in ('pair', 'preview', 'png'):
        action += '-chart'
        data = b''
    elif not data or len(data) > (48 << 20 if action in ('jpeg', 'video', 'video-pair') else MAX_BYTES):
        raise ValueError('图片无效或超过 32 MB。')
    params=base64.b64encode(profile).decode('ascii') if _valid_profile(profile) else ''
    if action=="jpeg" and step:
        params=str(step)
    try:
        args=[TOOL, action, params]
        if action.startswith('capture-'):
            args.append(str(step) if step else '')
        result = subprocess.run(args,
                                input=data, capture_output=True, timeout=14)
    except subprocess.TimeoutExpired:
        raise ValueError('处理图片超时，请缩小图片后再试。') from None
    except OSError:
        raise ValueError('本地图像组件暂不可用，请重新构建应用。') from None
    if result.returncode == 2 and result.stderr:
        raise ValueError(result.stderr.decode('utf-8', 'replace').strip().splitlines()[-1][:100])
    if result.returncode or not result.stdout:
        raise ValueError('图片处理失败，请更换图片后再试。')
    return result.stdout


def prepare_pair(data=None, profile=None):
    """Return the 3840x2560 PNG and the matching top-down 1024x682 BGRA8."""
    output = _run('pair', data, profile)
    if not output.startswith(b'\x89PNG\r\n\x1a\n', PREVIEW_BYTES):
        raise ValueError('输出图片不完整。')
    return output[PREVIEW_BYTES:], output[:PREVIEW_BYTES]


def prepare(data=None, profile=None, preview=False):
    return _run('preview' if preview else 'png', data, profile)


def black():
    return _run('black', None)


def jpeg(data, step=0):
    """Capture a prepared PNG with local capture time and an EXIF thumbnail."""
    return _run('jpeg', data, step=step)


def video_frame(data):
    """Center-crop a prepared PNG to 1920x1080, top-down RGB24."""
    return _run('video', data)


def video_pair(data):
    """One 16:9 crop for the recorder and its matching JPEG cover."""
    output=_run('video-pair',data)
    return _split_video(output)


def _split_video(output):
    offset=1920*1080*3
    if not output.startswith(b'\xff\xd8',offset) or not output.endswith(b'\xff\xd9'):
        raise ValueError('视频封面不完整。')
    return output[:offset],output[offset:]


def capture(source, data, profile, step=0, *, movie=False):
    """Existing local encoder, using the R2Y and RSZ state at shutter time."""
    suffix={'black':'-black','chart':'-chart','image':''}[source]
    action=('capture-movie' if movie else 'capture-photo')+suffix
    result=_run(action,data,None if source=='black' else profile,step)
    if movie:
        return _split_video(result)
    if not result.startswith(b'\xff\xd8') or not result.endswith(b'\xff\xd9'):
        raise ValueError('输出照片不完整。')
    return result
