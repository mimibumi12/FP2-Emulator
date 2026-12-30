"""Independent SDXC and internal media libraries for the simulated sensor.
The guest gets a private exFAT view. The recorder publishes completed files
only, never screen captures, audio from a microphone, or real camera data.
"""
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import time

STILL = re.compile(r'DCIM/[0-9]{6}[_A-Z][0-9]/(?:FP|_F)_([0-9]{5})\.JPG')
CLIP = re.compile(r'CINEMA/[A-Z]([0-9]{3})_([0-9]{3})_[0-9]{8}\.MOV')
# Allow for exFAT metadata. The emulated eMMC also reserves its final
# 0x2a0000 sectors for private camera data, including the original UI icons.
CAPACITY = 256 * 1024**3 - 32 * 1024**2
INTERNAL_CAPACITY = (64<<30) - (32<<20) - 0x2a0000 * 512
CLUSTER = 128 * 1024


def exclusion_path(root):
    return root.parent/('.'+root.name+'-removed.json')


def exclusions(root):
    path=exclusion_path(root)
    if not path.is_symlink() and path.is_file():
        try:
            data=json.loads(path.read_text())
            if isinstance(data,dict):
                return data
        except (ValueError,OSError):
            pass
    return {}


def identity(stat):
    return [stat.st_ino,stat.st_size,stat.st_mtime_ns]


def media_paths(root,*,include_removed=False):
    if root.is_symlink():
        return
    hidden={} if include_removed else exclusions(root)
    for folder, pattern, valid in (('DCIM','*/*_*.JPG',STILL),('CINEMA','*.MOV',CLIP)):
        base=root/folder
        if base.is_symlink():
            continue
        for path in base.glob(pattern):
            if (valid.fullmatch(path.relative_to(root).as_posix()) and
                    not path.parent.is_symlink() and not path.is_symlink() and path.is_file()):
                if hidden.get(path.relative_to(root).as_posix())!=identity(path.stat()):
                    yield path


class CardError(Exception):
    pass


def _movie_cover(jpeg):
    offset=22+int.from_bytes(jpeg[22:24],'big')
    if jpeg[20:22]!=b'\xff\xe1' or jpeg[offset:offset+10]!=b'\xff\xc0\x00\x11\x08\x04\x38\x07\x80\x03':
        raise CardError('无法读取视频封面。')
    # 1.01 accepts this ImageIO stream in a SIGM atom only if the
    # quantization tables precede SOF0. Do not touch the coded scan.
    body=jpeg[offset:]
    dqt=body.find(b'\xff\xdb')
    sos=body.find(b'\xff\xda')
    if not 0<dqt<sos<65536:
        raise CardError('视频封面缺少量化表。')
    return b'\xff\xd8'+body[dqt:sos]+body[:dqt]+body[sos:]


def _atom(key,payload):
    return struct.pack('>I4s',len(payload)+8,key)+payload


def _seal_movie(temp,cover,limit):
    """Only for our fresh, single-track, +faststart FFmpeg output."""
    invalid=CardError('视频封装结构不完整。')
    end=temp.seek(0,os.SEEK_END)
    temp.seek(0)
    def read(size):
        data=temp.read(size)
        if len(data)!=size:
            raise invalid
        return data
    start,key=struct.unpack('>I4s',read(8))
    if key!=b'ftyp' or not 8<=start<=4096:
        raise invalid
    temp.seek(start)
    size,key=struct.unpack('>I4s',read(8))
    if key!=b'moov' or not 8<=size<=16<<20:
        raise invalid
    original=read(size-8)
    suffix=temp.tell()
    if read(8)==_atom(b'wide',b''):
        suffix+=8
    temp.seek(suffix)
    length,key=struct.unpack('>I4s',read(8))
    if length==1:
        length,=struct.unpack('>Q',read(8))
    if key!=b'mdat' or length!=end-suffix or temp.tell()>=end:
        raise invalid
    first=temp.tell()
    # 1002 looks up the cover at SIGM payload +32. Its movie reader
    # expects co64 offsets even for short clips that fit into stco.
    def rewrite(data,shift,path=(b'trak',b'mdia',b'minf',b'stbl')):
        result=bytearray()
        pos=0
        found=False
        while pos<len(data):
            if pos+8>len(data):
                raise invalid
            count,key=struct.unpack_from('>I4s',data,pos)
            if not 8<=count<=len(data)-pos:
                raise invalid
            payload=data[pos+8:pos+count]
            pos+=count
            if path and key==path[0]:
                if found:
                    raise invalid
                payload=rewrite(payload,shift,path[1:])
                found=True
            elif not path and key in (b'stco',b'co64'):
                # FFmpeg starts another chunk when the preceding one
                # reaches 1 MiB, even when there is only one video track.
                width=4 if key==b'stco' else 8
                entries=int.from_bytes(payload[4:8],'big')
                if found or not entries or len(payload)!=8+width*entries:
                    raise invalid
                offsets=bytearray(payload[:8])
                prev=first-1
                for i in range(8,len(payload),width):
                    offset=int.from_bytes(payload[i:i+width],'big')
                    if (i==8 and offset!=first) or not prev<offset<end:
                        raise invalid
                    offsets.extend(struct.pack('>Q',offset+shift))
                    prev=offset
                key=b'co64'
                payload=offsets
                found=True
            elif len(path)==4 and key==b'udta':
                continue
            result.extend(_atom(key,payload))
        if not found:
            raise invalid
        return result

    udta=_atom(b'udta',_atom(b'SIGM',bytes(32)+cover))
    shift=start+8+len(rewrite(original,0))+len(udta)+8-suffix
    if shift<=0 or end+shift>limit:
        raise CardError('视频封装空间不足。')
    prefix=_atom(b'moov',rewrite(original,shift)+udta)+_atom(b'free',b'')
    # Grow only the unpublished recording. Move mdat backwards in
    # bounded pieces so we never need a second movie-sized buffer.
    while end>suffix:
        n=min(end-suffix,1<<20)
        end-=n
        temp.seek(end)
        data=read(n)
        temp.seek(end+shift)
        temp.write(data)
    temp.seek(start)
    temp.write(prefix)
    temp.flush()


class VirtualCard:
    def __init__(self, profile):
        self.temporary=None
        self.lock=threading.RLock()
        self.proc=None
        self.photo_bytes=None
        if not profile:
            self.temporary=tempfile.TemporaryDirectory(prefix='fp2-card-')
            profile=Path(self.temporary.name)
        self.sd_root=profile/'SD'
        self.internal_root=profile/'Internal'
        for folder in (self.sd_root,self.internal_root):
            if folder.is_symlink():
                raise OSError('存储目录无效。')
            folder.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.storage='sd'
        self.ffmpeg=shutil.which('ffmpeg',path='/opt/homebrew/bin:/usr/local/bin:/usr/bin')
        self.closed=False

    @property
    def root(self):
        return self.sd_root if self.storage=='sd' else self.internal_root

    def select(self,storage):
        with self.lock:
            if storage not in ('sd','internal'):
                raise CardError('请选择 SD 卡或内置存储。')
            if self.closed or self.proc is not None:
                raise CardError('请先停止录像。')
            self.storage=storage
            return self.state()

    def _files(self):
        return sorted(media_paths(self.root),key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True)

    def _describe(self,path):
        # Preserve old SD URLs. An open preview must keep pointing at the
        # original file even when the other drive has the same take number.
        base=self.sd_root if self.storage=='sd' else self.internal_root.parent
        return dict(id=path.relative_to(base).as_posix(),name=path.name,
                    video=path.suffix=='.MOV',time=int(path.stat().st_mtime*1000))

    def state(self):
        with self.lock:
            items=[self._describe(p) for p in self._files()]
            return dict(items=items,storage=self.storage,recording=self.proc is not None,
                        elapsed=time.monotonic()-self.start_time if self.proc else 0)

    def file(self,name):
        root=self.sd_root
        if name.startswith('Internal/'):
            root=self.internal_root
            name=name.removeprefix('Internal/')
        if root.is_symlink() or not (STILL.fullmatch(name) or CLIP.fullmatch(name)):
            return None
        p=root/name
        if p.is_symlink() or p.parent.is_symlink() or p.parent.parent.is_symlink() or not p.is_file():
            return None
        if exclusions(root).get(name)==identity(p.stat()):
            return None
        return p

    def _destination(self,video,reset,reel="A001"):
        if self.closed or not self.ffmpeg:
            raise CardError('无法启动本地影像编码器。')
        if self.proc:
            raise CardError('请先停止录像。')
        if self.root.is_symlink():
            raise CardError('存储目录无效。')
        paths=self._files()
        capacity=CAPACITY if self.storage=='sd' else INTERNAL_CAPACITY
        # Each guest file occupies a whole number of 128 KiB clusters.
        used=sum((p.stat().st_size+CLUSTER-1)//CLUSTER*CLUSTER for p in paths)
        free=min(capacity-used,shutil.disk_usage(self.root).free-32*1024**2)
        if free<2*1024**2:
            raise CardError('存储空间不足。')
        # 1.01 SYSTEM > File Name / Number. The host encoder sees the
        # firmware's two numbering modes. Only count published media, never
        # write an index or guest settings, and charge space to this drive.
        # Removed originals no longer consume guest capacity, but their
        # names are still occupied in the host archive.
        paths=list(media_paths(self.root,include_removed=True))
        day=datetime.date.today()
        other=self.internal_root if self.storage=='sd' else self.sd_root
        if not reset:
            paths.extend(media_paths(other,include_removed=True))
        if video:
            if not re.fullmatch(r'[A-Z][0-9]{3}',reel) or reel[1:]=='000':
                raise CardError('相机 ID 或卷号无效。')
            clip=1+max((int(p.name[5:8]) for p in paths if p.name.startswith(reel+'_')),default=0)
            if clip>999:
                raise CardError(f'{reel} 的剪辑编号已用尽。')
            target=self.root/'CINEMA'/f'{reel}_{clip:03d}_{day:%Y%m%d}.MOV'
        else:
            date=f'{day:%y%m%d}'
            groups='_ABCDEFGHIJKLMNOPQRSTUVWXYZ'
            group,n=max(((groups.index(p.parent.name[6]),int(p.stem[3:]))
                         for p in paths if p.suffix=='.JPG' and
                         (not reset or p.parent.name.startswith(date))),default=(0,0))
            n+=1
            if n%10000==0:
                n+=1
            if n>99999:
                group+=1
                n=1
            if group>=len(groups):
                raise CardError('照片编号已用尽。')
            target=self.root/'DCIM'/f'{date}{groups[group]}{n//10000}'/f'FP_{n:05d}.JPG'
        if target.parent.is_symlink() or target.parent.parent.is_symlink():
            raise CardError('存储目录无效。')
        target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        return target,free

    def _publish(self,temp,target):
        if temp.stat().st_size<256:
            raise CardError('影像编码失败，未保存空文件。')
        os.link(temp,target)  # same volume, atomic and never overwrites a take
        return self._describe(target)

    def photo(self,source=None,step=0,*,reset=False,encoded=None):
        with self.lock:
            target,free=self._destination(False,reset)
            if encoded is not None:
                data=encoded
            elif source is not None:
                from studio_image import jpeg
                try:
                    data=jpeg(Path(source).read_bytes(),step)
                except ValueError as exc:
                    raise CardError(str(exc)) from exc
            else:
                if self.photo_bytes is None:
                    self.photo_bytes=subprocess.check_output([
                        self.ffmpeg,'-v','error','-nostdin','-f','lavfi','-i','color=black:s=3840x2560',
                        '-frames:v','1','-threads','1','-c:v','mjpeg','-q:v','2','-f','image2pipe','pipe:1'],
                        timeout=6)
                data=self.photo_bytes
            if len(data)>free:
                raise CardError('存储空间不足。')
            with tempfile.NamedTemporaryFile(dir=self.root) as temp:
                temp.write(data)
                temp.flush()
                return self._publish(Path(temp.name),target)

    def begin(self,source=None,*,reset=False,prepared=None,reel="A001"):
        with self.lock:
            self.target,free=self._destination(True,reset,reel)
            from studio_image import video_pair,black
            try:
                if prepared is not None:
                    frame,jpeg=prepared
                else:
                    if source is None:
                        png=black()
                    else:
                        with Path(source).open('rb') as src:
                            png=src.read((48<<20)+1)
                    frame,jpeg=video_pair(png)
                cover=_movie_cover(jpeg)
            except ValueError as exc:
                raise CardError(str(exc)) from exc
            if free-len(cover)<1<<20:
                raise CardError('存储空间不足。')
            self.limit=free
            created=datetime.datetime.now(datetime.timezone.utc).isoformat()
            self.temp=tempfile.NamedTemporaryFile(suffix='.mov',dir=self.root)
            try:
                self.proc=subprocess.Popen([
                    self.ffmpeg,'-v','error','-y','-f','rawvideo','-pixel_format','rgb24','-s','1920x1080','-r','24','-i','pipe:0',
                    '-vf','scale=1920:1080:out_color_matrix=bt709','-colorspace','bt709','-color_primaries','bt709',
                    '-color_trc','iec61966-2-1','-an','-c:v','libx264','-tune','zerolatency','-threads','2','-preset','ultrafast','-crf','18',
                    '-pix_fmt','yuv420p','-metadata','creation_time='+created,
                    '-movflags','+faststart','-fs',str(free-len(cover)),'-f','mov',self.temp.name],
                    stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            except Exception:
                self.temp.close()
                raise
            self.cover=cover
            self.start_time=time.monotonic()
            self.stop_event=threading.Event()
            self.clock=threading.Thread(target=self._frames,args=(self.proc,self.stop_event,frame),daemon=True)
            self.clock.start()
            return {'recording':True}

    def _frames(self,proc,stop,frame):
        # Freeze the selected source for the entire take. Do not read the LCD.
        count=0
        try:
            with proc.stdin as pipe:
                while True:
                    elapsed=time.monotonic()-self.start_time
                    if stop.is_set():
                        break
                    due=int(elapsed*24)+1
                    while due>count and not stop.is_set():
                        pipe.write(frame)
                        pipe.flush()
                        count+=1
                    stop.wait(max(.001,count/24-elapsed))
                while count<2:
                    pipe.write(frame)
                    count+=1
        except (BrokenPipeError,OSError):
            pass

    def finish(self):
        with self.lock:
            if not self.proc:
                return {'recording':False}
            proc,self.proc=self.proc,None
            cover,self.cover=self.cover,None
            with self.temp as temp:
                try:
                    self.stop_event.set()
                    self.clock.join(timeout=1)
                    proc.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise CardError('录像未能完成封装。')
                if proc.returncode:
                    raise CardError('无法保存录像，请检查磁盘空间。')
                _seal_movie(temp,cover,self.limit)
                return dict(recording=False,item=self._publish(Path(temp.name),self.target))

    def close(self):
        with self.lock:
            self.closed=True
            try:
                self.finish()
            finally:
                if self.temporary:
                    self.temporary.cleanup()
