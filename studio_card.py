"""File-backed SDXC library for the local black sensor simulation.
The guest gets a private exFAT view. The recorder publishes completed files
only, never screen captures, audio from a microphone, or real camera data.
"""
import datetime
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time

STILL = re.compile(r'DCIM/[0-9]{6}[_A-Z][0-9]/FP_([0-9]{5})\.JPG')
CLIP = re.compile(r'CINEMA/A([0-9]{3})_([0-9]{3})_[0-9]{8}\.MOV')
CAPACITY = 64 * 1024**3 - 32 * 1024**2


def media_paths(root):
    for folder, pattern, valid in (('DCIM','*/FP_*.JPG',STILL),('CINEMA','A*.MOV',CLIP)):
        base=root/folder
        if base.is_symlink():
            continue
        for path in base.glob(pattern):
            if (valid.fullmatch(path.relative_to(root).as_posix()) and
                    not path.parent.is_symlink() and not path.is_symlink() and path.is_file()):
                yield path


class CardError(Exception):
    pass


class VirtualCard:
    def __init__(self, profile):
        self.temporary=None
        self.lock=threading.RLock()
        self.proc=None
        self.photo_bytes=None
        if not profile:
            self.temporary=tempfile.TemporaryDirectory(prefix='fp2-card-')
            profile=Path(self.temporary.name)
        self.root=profile/'SD'
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.ffmpeg=shutil.which('ffmpeg',path='/opt/homebrew/bin:/usr/local/bin:/usr/bin')
        self.closed=False

    def _files(self):
        return sorted(media_paths(self.root),key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True)

    def _describe(self,path):
        return dict(id=path.relative_to(self.root).as_posix(),name=path.name,
                    video=path.suffix=='.MOV',time=int(path.stat().st_mtime*1000))

    def state(self):
        with self.lock:
            items=[self._describe(p) for p in self._files()]
            return dict(items=items,recording=self.proc is not None,
                        elapsed=time.monotonic()-self.start_time if self.proc else 0)

    def file(self,name):
        if not (STILL.fullmatch(name) or CLIP.fullmatch(name)):
            return None
        p=self.root/name
        if p.is_symlink() or p.parent.is_symlink() or p.parent.parent.is_symlink() or not p.is_file():
            return None
        return p

    def _destination(self,video):
        if self.closed or not self.ffmpeg:
            raise CardError('无法启动本地影像编码器。')
        if self.proc:
            raise CardError('请先停止录像。')
        paths=self._files()
        free=min(CAPACITY-sum(p.stat().st_size for p in paths),shutil.disk_usage(self.root).free-32*1024**2)
        if free<2*1024**2:
            raise CardError('存储空间不足。')
        day=datetime.date.today()
        if video:
            n=max(((int(m[1])-1)*999+int(m[2]) for p in paths
                   if (m:=CLIP.fullmatch(p.relative_to(self.root).as_posix()))),default=0)
            volume,clip=divmod(n,999)
            if volume>=999:
                raise CardError('视频编号已用尽。')
            target=self.root/'CINEMA'/f'A{volume+1:03d}_{clip+1:03d}_{day:%Y%m%d}.MOV'
        else:
            n=1+max((int(m[1]) for p in paths if (m:=STILL.fullmatch(p.relative_to(self.root).as_posix()))),default=0)
            if n%10000==0:
                n+=1
            if n>99999:
                raise CardError('照片编号已用尽。')
            target=self.root/'DCIM'/f'{day:%y%m%d}_{n//10000}'/f'FP_{n:05d}.JPG'
        if target.parent.is_symlink() or target.parent.parent.is_symlink():
            raise CardError('存储目录无效。')
        target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        return target,free

    def _publish(self,temp,target):
        if temp.stat().st_size<256:
            raise CardError('影像编码失败，未保存空文件。')
        os.link(temp,target)  # same volume, atomic and never overwrites a take
        return self._describe(target)

    def photo(self):
        with self.lock:
            target,_=self._destination(False)
            if self.photo_bytes is None:
                self.photo_bytes=subprocess.check_output([
                    self.ffmpeg,'-v','error','-nostdin','-f','lavfi','-i','color=black:s=3840x2560',
                    '-frames:v','1','-threads','1','-c:v','mjpeg','-q:v','2','-f','image2pipe','pipe:1'],
                    timeout=6)
            with tempfile.NamedTemporaryFile(dir=self.root) as temp:
                temp.write(self.photo_bytes)
                temp.flush()
                return self._publish(Path(temp.name),target)

    def begin(self):
        with self.lock:
            self.target,free=self._destination(True)
            self.temp=tempfile.NamedTemporaryFile(suffix='.mov',dir=self.root)
            try:
                # Scale the uniform black sensor input in the encoder. Use
                # the already opened, private file, never a user file.
                self.proc=subprocess.Popen([
                    self.ffmpeg,'-v','error','-y','-f','rawvideo','-pixel_format','gray','-s','2x2','-r','24','-i','pipe:0',
                    '-vf','scale=1920:1080:flags=neighbor','-an','-c:v','libx264','-tune','zerolatency','-threads','2','-preset','ultrafast','-crf','18',
                    '-pix_fmt','yuv420p','-movflags','+faststart','-fs',str(free),'-f','mov',self.temp.name],
                    stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            except Exception:
                self.temp.close()
                raise
            self.start_time=time.monotonic()
            self.stop_event=threading.Event()
            self.clock=threading.Thread(target=self._frames,args=(self.proc,self.stop_event),daemon=True)
            self.clock.start()
            return {'recording':True}

    def _frames(self,proc,stop):
        # A uniform sensor requires only four gray samples. Feed the
        # encoder on a monotonic clock without capturing a desktop or LCD.
        count=0
        try:
            with proc.stdin as pipe:
                while True:
                    elapsed=time.monotonic()-self.start_time
                    if stop.is_set():
                        break
                    due=int(elapsed*24)+1
                    if due>count:
                        pipe.write(bytes(4*(due-count)))
                        pipe.flush()
                        count=due
                    stop.wait(max(.001,count/24-elapsed))
                if count<2:
                    pipe.write(bytes(4*(2-count)))
        except (BrokenPipeError,OSError):
            pass

    def finish(self):
        with self.lock:
            if not self.proc:
                return {'recording':False}
            proc,self.proc=self.proc,None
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
                return dict(recording=False,item=self._publish(Path(temp.name),self.target))

    def close(self):
        with self.lock:
            self.closed=True
            try:
                self.finish()
            finally:
                if self.temporary:
                    self.temporary.cleanup()
