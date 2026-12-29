"""Local QEMU scanout, settings-image input and simulator SD media."""
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import fcntl
import re
import tempfile
import json
import os
from pathlib import Path
import select
import shutil
import signal
import time
import subprocess
import sys
import threading
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from studio_card import VirtualCard, CardError
import qr_image

NATIVE = ROOT / 'FP2-VM/native'
sys.path.insert(1, str(NATIVE))
WEB = ROOT / 'web'
SCREEN_BYTES = 1024 * 682 * 4
# Menu, up/down/left/right, OK, QS, Color, Mode, Play, Display, AEL, Focus.
KEYS = frozenset(b'mudlroqcvpiashtLRUDXY')
TYPES = {
    '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
    '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
    '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
    '.woff2': 'font/woff2', '.woff': 'font/woff', '.ico': 'image/x-icon',
    '.glb': 'model/gltf-binary', '.hdr': 'application/octet-stream',
    '.wasm': 'application/wasm',
}


def run_worker(profile=None, media_root=None):
    # Run the native harness in a single-threaded process: it applies resource
    # limits before exec. Pipe EOF also stops both VMs if the UI goes away.
    sys.path.insert(0,str(NATIVE))
    pipe = sys.stdout

    class Viewer:
        # Only Studio opts into the early input clock and the private
        # settings peripheral. Headless diagnostics retain their old timing.
        studio = True
        virtual_sd = True
        card_root = media_root

        def __init__(self, temp):
            self.keys = temp / 'input'
            self.ack = temp / 'studio.ack'
            self.consumed = self.submitted = 0
            self.frame = temp / 'panel.bgra'
            self.scanner = temp / 'qr.active'
            self.ack.write_bytes(bytes(4))
            self.paused = self.off = False
            self.since = None
            self.settle_until = self.exposure_until = 0
            self.settings = None
            self.warning = temp/'storage.warning'
            if profile is not None:
                from settings import CameraSettings
                try:
                    self.settings = CameraSettings(temp, profile)
                except OSError:
                    self.warning.write_text('无法访问设置目录，本次设置仅临时保留。')
            print(json.dumps(str(temp)), file=pipe, flush=True)

        def save(self):
            if self.settings:
                self.settings.sync()
                if self.settings.error:
                    self.warning.write_text(self.settings.error)
                    self.settings = None

        def check_input(self):
            # A queued sequence may take longer to consume than the grace
            # period. Start that period at the actual last key consumption.
            if self.consumed < self.submitted:
                try:
                    consumed = int.from_bytes(self.ack.read_bytes(), 'little')
                except OSError:
                    consumed = self.consumed
                if consumed != self.consumed:
                    self.consumed = consumed
                    self.settle_until = time.monotonic() + .38

        def sync_clocks(self, arm, rx):
            self.check_input()
            self.save()
            if self.since is None and self.frame.is_file():
                self.since = time.monotonic()
            now = time.monotonic()
            # Firmware keeps processing while the file chooser is open.
            if self.scanner.exists():
                self.exposure_until=max(self.exposure_until,(self.since or 0)+55)
            idle = ((self.off and now >= self.settle_until) or
                    (self.since is not None and now - self.since > 12 and now >= self.exposure_until))
            if idle == self.paused:
                return
            for proc in ((arm,rx) if idle else (rx,arm)):
                if proc is not None and proc.poll() is None:
                    proc.stdin.write(b'stop\n' if idle else b'cont\n')
                    proc.stdin.flush()
            self.paused = idle

        def poll(self):
            # Block on the actual input pipe. New input immediately wakes
            # both guest clocks, even while the VM is in standby.
            if select.select([0], [], [], .25 if self.paused else .012)[0]:
                data = os.read(0, 256)
                if not data:
                    # A click on OK followed by closing the window can race
                    # the guest task publishing its new settings block.
                    self.check_input()
                    while self.settings and time.monotonic() < self.settle_until:
                        time.sleep(.012)
                        self.save()
                    self.save()
                    return 0
                for c in data:
                    if c in b'-+':
                        self.off = c == ord('-')
                keys = data.translate(None,b'-+!')
                if keys:
                    with self.keys.open('ab') as f:
                        f.write(keys)
                    self.submitted += len(keys)
                    self.settle_until = time.monotonic() + .38
                    # With dark input the stock P mode can expose for 30 s.
                    if b's' in keys:
                        self.exposure_until = time.monotonic() + 45
                if self.since is not None:
                    self.since = time.monotonic()
            return None

    with redirect_stdout(sys.stderr):
        from diagnose import check
        result = check('1002', 'app', 'menu', live=Viewer)
    if result['stop'] != 'timed sample':
        raise SystemExit(f"Guest stopped: {result['stop']} at {result.get('pc')}")


class Session:
    """One pair of guest CPUs per window, with a private settings store."""
    def __init__(self, profile=None):
        self.profile = None
        self.profile_lock = None
        self.warning = None
        self.off = False
        self.submitted = 0
        if profile is not None:
            try:
                profile.mkdir(parents=True, exist_ok=True, mode=0o700)
                self.profile_lock = (profile/'session.lock').open('ab')
                # Allow an immediately preceding window to flush and exit.
                deadline = time.monotonic() + .75
                while True:
                    try:
                        fcntl.flock(self.profile_lock.fileno(), fcntl.LOCK_EX|fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(.05)
                self.profile = profile
            except BlockingIOError:
                self.warning = '相机设置正在另一窗口使用。本窗口的修改仅临时保留。'
            except OSError:
                self.warning = '无法访问设置目录，本次设置仅临时保留。'
        try:
            self.card = VirtualCard(self.profile)
        except OSError:
            self.warning='SD 目录暂不可用，本次拍摄仅临时保留。'
            self.card=VirtualCard(None)
        self.lock = threading.RLock()
        self.base_warning = self.warning
        self.firmware = 'builtin'
        self.store = self.profile/'Firmware' if self.profile else None
        self.boot_deadline = None
        self.worker = self.screen = self.stamp = self.pixels = None
        self.serial = 0
        self.closed = False
        self.error = None

    def firmware_list(self):
        from firmware_store import versions
        with self.lock:
            items = [dict(id='builtin', name='FP2 1.01', custom=False, changed=[])]
            if self.store and self.store.exists():
                items.extend(versions(self.store))
            return dict(active=self.firmware, items=items, writable=self.store is not None)

    def import_firmware(self, path):
        # This path comes only from the native file chooser via the parent
        # pipe. The loopback API accepts package IDs, never host paths.
        from firmware_store import install
        if not self.store or self.closed:
            raise ValueError('本窗口仅可使用内置固件。')
        return install(self.store, path)

    def switch_firmware(self, selected):
        from firmware_store import verify
        with self.lock:
            if self.closed or self.card.proc is not None:
                raise ValueError('请先结束录像再切换固件。')
            if selected != 'builtin':
                if not self.store or not re.fullmatch('[a-f0-9]{64}',selected):
                    raise ValueError('固件编号无效。')
                # Validate before disturbing the current session. The worker
                # independently checks the actual bytes it consumes.
                verify(self.store, selected)
            self._stop()
            self.firmware = selected
            self.warning = self.base_warning
            self.start()
            return self.state()

    def start(self):
        with self.lock:
            if self.closed or self.worker is not None:
                return
            self.error = None
            self.off = False
            self.submitted = 0
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(('FP2_', 'RX_', 'QEMU_', 'DYLD_', 'PYTHON'))}
            profile = self.profile
            self.boot_deadline = None
            if self.firmware != 'builtin':
                env['FP2_STUDIO_PACKAGE'] = str(self.store/self.firmware)
                profile = self.profile/'Profiles'/self.firmware
                self.boot_deadline = time.monotonic()+40
            try:
                self.worker = subprocess.Popen(
                    [NATIVE / '.venv/bin/python', '-IB', ROOT / 'bridge.py', '--worker',self.card.root,
                     *([profile] if profile else [])],
                    cwd=NATIVE, env=env, start_new_session=True, bufsize=0,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                os.set_blocking(self.worker.stdin.fileno(), False)
            except OSError:
                self.error = '未能启动本机 FP2 虚拟机，请检查原厂运行环境。'

    def _stop(self):
        p = self.worker
        self.worker = self.screen = self.stamp = self.pixels = None
        self.error = None
        if p is None:
            return
        p.stdin.close()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
        finally:
            p.stdout.close()

    def control(self, action):
        with self.lock:
            if action in ('restart','stop'):
                try:
                    self.card.finish()
                except (OSError,CardError):
                    self.warning='本次录像未能保存，请检查可用空间。'
            if action == 'restart':
                self._stop()
                self.start()
            elif action == 'start' and self.worker is None:
                self.start()
            elif self.worker is not None:
                self.off = action == 'stop'
                if not self.off and self.boot_deadline:
                    self.boot_deadline = time.monotonic()+40
                try:
                    self.worker.stdin.write(b'-' if self.off else b'+')
                except BrokenPipeError:
                    self._refresh()
            return self.state()

    def close(self):
        with self.lock:
            self.closed = True
            try:
                self.card.close()
            except (OSError,CardError):
                self.warning='录像保存失败'
            self._stop()
            if self.profile_lock:
                self.profile_lock.close()
                self.profile_lock = None

    def _refresh(self):
        p = self.worker
        if p is None:
            return
        if p.poll() is not None:
            self._stop()
            self.error = ('导入的固件已退出，可切回内置 1.01。' if self.firmware!='builtin'
                          else '虚拟机已意外退出，请检查运行环境并重新启动。')
            return
        if self.screen is None and select.select([p.stdout], [], [], 0)[0]:
            line = p.stdout.readline()
            if line:
                self.screen = Path(json.loads(line)) / 'panel.bgra'
        if (self.boot_deadline and not self.off and time.monotonic()>self.boot_deadline
                and (self.screen is None or not self.screen.is_file())):
            self._stop()
            self.error = '导入的固件启动超时，可切回内置 1.01。'
            return
        if self.screen is None or self.off:
            return
        try:
            st = self.screen.stat()
            if (st.st_ino, st.st_mtime_ns) == self.stamp:
                return
            # The board atomically publishes complete frames by rename.
            with self.screen.open('rb') as f:
                st = os.fstat(f.fileno())
                if st.st_size != SCREEN_BYTES:
                    return
                pixels = f.read(SCREEN_BYTES)
        except FileNotFoundError:
            return
        if len(pixels) == SCREEN_BYTES:
            self.boot_deadline = None
            self.pixels = pixels
            self.stamp = (st.st_ino, st.st_mtime_ns)
            self.serial += 1

    def state(self, after=None):
        return self.display(after)[0]

    def display(self, after=None):
        # Wait outside the lock so a new frame, key or power request cannot
        # be blocked by an idle browser. Never count a temporary partial file.
        deadline = time.monotonic() + .65
        while True:
            with self.lock:
                self._refresh()
                if self.error:
                    return dict(state='error',frame=0,error=self.error,firmware=self.firmware), None
                if self.worker is None or self.off:
                    return dict(state='stopped',frame=0,firmware=self.firmware), None
                info = {'state':'starting','frame':0} if self.pixels is None else {
                    'state':'running','frame':self.serial}
                info['scanner']=bool(self.screen and self.screen.with_name('qr.active').is_file())
                info['firmware']=self.firmware
                if after != info['frame'] or time.monotonic() >= deadline:
                    if self.screen and not self.warning:
                        try:
                            self.warning = self.screen.with_name('storage.warning').read_text()
                        except OSError:
                            pass
                    if self.warning:
                        info['warning'] = self.warning
                    elif self.screen and self.screen.with_name('viewfinder.wait').exists():
                        info['warning'] = '取景未响应。可点右上角重新启动相机，已保存的设置会保留。'
                    return info, self.pixels if after != self.serial else None
            time.sleep(.004 if after else .025)

    def frame(self):
        with self.lock:
            self._refresh()
            return self.serial, None if self.off else self.pixels

    def capture(self, action):
        with self.lock:
            self._refresh()
            if self.off or self.pixels is None or not self.worker:
                raise CardError('请先打开相机。')
            if action=='photo':
                return dict(item=self.card.photo())
            if action=='record':
                return self.card.begin()
            return self.card.finish()

    def scan(self, data):
        with self.lock:
            screen=self.screen
            if not screen or self.off or not screen.with_name('qr.active').exists():
                raise ValueError('请先在相机的管理设置里选择「读取设置」。')
        frame=qr_image.prepare(data)
        with self.lock:
            if self.off or screen!=self.screen or not screen.with_name('qr.active').exists():
                raise ValueError('已经退出读取设置，请重新进入。')
            with tempfile.NamedTemporaryFile(dir=screen.parent) as tmp:
                tmp.write(frame)
                tmp.flush()
                # Publish only after a complete frame is available.
                ready=Path(tmp.name+'.ready')
                os.link(tmp.name,ready)
                try:
                    os.replace(ready,screen.with_name('qr.frame'))
                finally:
                    ready.unlink(missing_ok=True)
            self.worker.stdin.write(b'!')
            return {'scanning':True}

    def key(self, data):
        if not 1<=len(data)<=24 or not KEYS.issuperset(data):
            return 400
        with self.lock:
            if self.off or not self.worker or self.worker.poll() is not None:
                return 409
            self._refresh()
            if self.worker is None:
                return 409
            consumed = 0
            if self.screen:
                try:
                    consumed = int.from_bytes(self.screen.with_name('studio.ack').read_bytes(),'little')
                except OSError:
                    pass
            if self.submitted - consumed + len(data) > 32:
                return 429
            try:
                if self.worker.stdin.write(data) != len(data):
                    return 429
                self.submitted += len(data)
                return 204
            except BrokenPipeError:
                return 409


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def log_message(self, *args):
        pass

    def _headers(self, status, length, typ, etag=None, display=None):
        self.send_response(status)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' blob: data:; connect-src 'self' blob: data:; "
                         "worker-src 'self' blob:; object-src 'none'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if etag:
            self.send_header('ETag', etag)
        if display:
            self.send_header('X-FP2-State',json.dumps(display, ensure_ascii=True, separators=(',',':')))
        if status not in (204, 304):
            self.send_header('Content-Length', str(length))
            self.send_header('Content-Type', typ)
        self.end_headers()

    def reply(self, status, data=b'', etag=None, display=None):
        typ = 'application/octet-stream'
        if isinstance(data, dict):
            data = json.dumps(data, ensure_ascii=False).encode()
            typ = 'application/json; charset=utf-8'
        try:
            self._headers(status, len(data), typ, etag, display)
            if data and self.command != 'HEAD':
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            # View changes and power events abort the outstanding frame wait.
            self.close_connection = True

    def allowed(self):
        host = f'127.0.0.1:{self.server.server_port}'
        origins = self.headers.get_all('Origin', [])
        return (self.headers.get_all('Host', []) == [host] and
                (origins == ['http://' + host] or (not origins and self.command != 'POST')) and
                self.headers.get('Sec-Fetch-Site', 'none') in ('none', 'same-origin'))

    def serve_media(self, name):
        path=self.server.session.card.file(name)
        if not path:
            return self.reply(404)
        with path.open('rb') as f:
            size=os.fstat(f.fileno()).st_size
            first,last=0,size-1
            raw=self.headers.get('Range')
            if raw:
                match=re.fullmatch(r'bytes=([0-9]{0,16})-([0-9]{0,16})',raw)
                if not match or not any(match.groups()):
                    return self.reply(416)
                if match[1]:
                    first=int(match[1])
                    if match[2]:last=min(int(match[2]),last)
                else:first=max(0,size-int(match[2]))
                if first>last:return self.reply(416)
            length=last-first+1
            self.send_response(206 if raw else 200)
            self.send_header('Content-Type','video/quicktime' if path.suffix=='.MOV' else 'image/jpeg')
            self.send_header('Content-Length',str(length))
            self.send_header('Accept-Ranges','bytes')
            self.send_header('Cross-Origin-Resource-Policy','same-origin')
            self.send_header('Cache-Control','private, no-store')
            if raw:self.send_header('Content-Range',f'bytes {first}-{last}/{size}')
            self.end_headers()
            if self.command=='HEAD':return
            f.seek(first)
            try:
                while length:
                    chunk=f.read(min(length,256*1024))
                    if not chunk:break
                    self.wfile.write(chunk)
                    length-=len(chunk)
            except (BrokenPipeError,ConnectionResetError):
                self.close_connection=True

    def do_POST(self):
        if not self.allowed():
            return self.reply(403)
        if self.path == '/api/firmware':
            sizes = self.headers.get_all('Content-Length', [])
            if (self.headers.get_content_type() != 'text/plain' or self.headers.get('Transfer-Encoding')
                    or sizes not in (['7'],['64'])):
                return self.reply(400,{'error':'固件编号无效。'})
            selected = self.rfile.read(int(sizes[0])).decode('ascii', 'replace')
            try:
                return self.reply(200,self.server.session.switch_firmware(selected))
            except ValueError as e:
                return self.reply(409,{'error':str(e)})
            except OSError:
                return self.reply(422,{'error':'无法读取固件副本，请检查文件是否完整。'})
        path = self.path.partition('?')[0]
        if path=='/api/qr':
            sizes=self.headers.get_all('Content-Length',[])
            if (self.headers.get('Transfer-Encoding') or len(sizes)!=1 or
                    not re.fullmatch(r'[0-9]{1,8}',sizes[0]) or not 1<=int(sizes[0])<=qr_image.MAX_BYTES):
                return self.reply(413,{'error':'图片需在 16 MB 以内。'})
            try:
                return self.reply(200,self.server.session.scan(self.rfile.read(int(sizes[0]))))
            except ValueError as e:
                return self.reply(422,{'error':str(e)})
            except OSError:
                return self.reply(503,{'error':'无法送入二维码图片。'})
        capture=path in ('/api/photo','/api/record','/api/finish')
        if not capture and path not in ('/api/key', '/api/restart', '/api/stop', '/api/start'):
            return self.reply(404)
        lengths = self.headers.get_all('Content-Length', [])
        if self.headers.get('Transfer-Encoding') or len(lengths)!=1 or lengths[0] not in (
                {str(i) for i in range(1,25)} if path=='/api/key' else {'0'}):
            return self.reply(400)
        if capture:
            try:
                return self.reply(200,self.server.session.capture(path.split('/')[-1]))
            except CardError as e:
                return self.reply(409,{'error':str(e)})
            except (OSError,subprocess.SubprocessError):
                return self.reply(503,{'error':'无法写入 SD 卡，请检查编码器和可用空间。'})
        if path == '/api/key':
            if self.headers.get_content_type() != 'text/plain':
                return self.reply(415)
            return self.reply(self.server.session.key(self.rfile.read(int(lengths[0]))))
        self.reply(200, self.server.session.control(path.split('/')[-1]))

    def do_GET(self):
        if not self.allowed():
            return self.reply(403)
        path = self.path.partition('?')[0]
        if path == '/api/firmware':
            try:
                return self.reply(200, self.server.session.firmware_list())
            except (ValueError,OSError):
                return self.reply(503,{'error':'无法读取固件列表。'})
        if path=='/api/card':
            return self.reply(200,self.server.session.card.state())
        if path.startswith('/api/media/'):
            return self.serve_media(unquote(path[len('/api/media/'):]))
        if path in ('/api/state','/api/display'):
            value = self.path.partition('?after=')[2]
            after = int(value) if value.isdecimal() and len(value)<=16 else None
            info, pixels = self.server.session.display(after)
            if path == '/api/display' and pixels is not None:
                # Metadata and pixels come from the same locked snapshot.
                return self.reply(200, pixels, display=info)
            return self.reply(200, info)
        if path == '/api/frame':
            serial, pixels = self.server.session.frame()
            if pixels is None:
                return self.reply(204)
            tag = f'"{serial}"'
            if self.headers.get('If-None-Match') == tag:
                return self.reply(304, etag=tag)
            return self.reply(200, pixels, tag)
        path = unquote(path)
        if path == '/model.glb':
            file = ROOT / 'model.glb'
        else:
            parts = ('index.html' if path == '/' else path.removeprefix('/')).split('/')
            if any(not x or x.startswith('.') or '\\' in x or '\0' in x for x in parts):
                return self.reply(404)
            file = WEB.joinpath(*parts)
            if not file.resolve().is_relative_to(WEB):
                return self.reply(404)
        typ = TYPES.get(file.suffix.lower())
        if not typ or not file.is_file():
            return self.reply(404)
        with file.open('rb') as f:
            self._headers(200, os.fstat(f.fileno()).st_size, typ)
            if self.command != 'HEAD':
                shutil.copyfileobj(f, self.wfile, 256 * 1024)

    do_HEAD = do_GET


def build_server(profile=None):
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    httpd.session = Session(profile)
    return httpd


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        run_worker(Path(sys.argv[3]) if len(sys.argv)>3 else None,Path(sys.argv[2]))
    else:
        server = build_server()
        try:
            server.session.start()
            print(f'http://127.0.0.1:{server.server_port}/', flush=True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.session.close()
            server.server_close()
