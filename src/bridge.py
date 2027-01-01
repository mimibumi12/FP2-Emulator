"""Local QEMU scanout, settings-image input and dual simulator media."""
from contextlib import nullcontext, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import fcntl
import struct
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

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
sys.path.insert(0,str(SRC))
from studio_card import VirtualCard, CardError
import qr_image
import studio_image
from concurrent.futures import ThreadPoolExecutor

NATIVE = ROOT / 'hardware/native'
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
    '.wasm': 'application/wasm', '.wav': 'audio/wav',
}


def speaker_bank():
    """Read only the seven 1.01 AudioSE samples from the verified local BIN."""
    from firmware_bin import BASE, ORIGINAL, NAME, read_region
    app=memoryview(read_region(ORIGINAL/NAME,BASE.image))[BASE.app_start:BASE.app_end]
    # +29ef30 stores the sample count and 4-byte stride; PCM is in
    # the high halfword of each mono I2S source word. +298ae0 indexes
    # a 25-entry gain table per class; all four tables match in 1.01.
    sizes=(6755,3650,3105,3600,6000,5232,5232)
    sources=struct.unpack_from('<7Q',app,0x29f068)
    out=bytearray(app[0xc6cf70:0xc6cf70+50])
    out.extend(struct.pack('<7H',*sizes))
    for source,count in zip(sources,sizes):
        start=source-0x4d3000000
        end=start+count*4
        if start<0xc6d740 or end>0xc8e3d8:
            raise ValueError('Invalid AudioSE range')
        out.extend(app[start:end].cast('H')[1::2].tobytes())
    return bytes(out)


def run_worker(profile=None, media_root=None):
    # Run the native harness in a single-threaded process: it applies resource
    # limits before exec. Pipe EOF also stops both VMs if the UI goes away.
    sys.path.insert(0,str(NATIVE))
    pipe = sys.stdout
    system = Path(os.environ['FP2_SYSTEM_DISK']) if os.getenv('FP2_SYSTEM_DISK') else None
    update_board = system and (system/'emmc.img').exists()
    native_sd = update_board and os.getenv('FP2_NATIVE_SD')=='1'
    if native_sd:
        sys.path.append(str(ROOT/'tools/native_still'))
    cycle = 0
    usb_ports = int(os.getenv('FP2_USB_PORTS','0'))

    class Viewer:
        # Only Studio opts into the early input clock and the private
        # settings peripheral. Headless diagnostics retain their old timing.
        studio = True
        virtual_sd = True
        card_root = media_root
        # Keep the RTC with the locked settings profile, including imported
        # firmware copies. A temporary session has no persistent clock file.
        rtc_file = str(profile / 'fp2-rtc.offset') if profile else ""

        def __init__(self, temp):
            from sd_exchange import SDExchange
            self.exchange = SDExchange(temp, media_root)
            self.observers = []
            if native_sd:
                from native_sd import Observer
                self.observers.append(Observer(temp, media_root))
                if os.getenv('FP2_STUDIO_CAMERA')=='1':
                    self.observers.append(Observer(temp,media_root.with_name('Internal'),internal=True))
            # Publish physical contacts before either guest CPU starts.
            self.cable = temp/'usb.host'
            self.cable.write_bytes(bytes([usb_ports]))
            self.power = temp/'power.cycle'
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
            for observer in self.observers:
                observer.poll()
            self.exchange.sync()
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
            settled = self.consumed == self.submitted and time.monotonic() >= self.settle_until
            keys = self.exchange.poll(arm, settled)
            if keys:
                with self.keys.open('ab') as f:
                    f.write(keys)
                self.submitted += len(keys)
                # A large SD copy may have outlasted the idle timer.
                if self.since is not None:
                    self.since = time.monotonic()
                self.settle_until = time.monotonic() + .38
                # With dark input the stock P mode can expose for 30 s.
                if b's' in keys:
                    self.exposure_until = time.monotonic() + 45
            self.save()
            if self.since is None and self.frame.is_file():
                self.since = time.monotonic()
            now = time.monotonic()
            # Firmware keeps processing while the file chooser is open.
            if self.scanner.exists():
                self.exposure_until=max(self.exposure_until,(self.since or 0)+55)
            idle = ((self.off and now >= self.settle_until) or
                    (self.since is not None and now - self.since > 12 and now >= self.exposure_until))
            # A firmware transfer runs without keys for far longer than the
            # normal 12-second studio idle interval. Do not suspend either CPU.
            idle = idle and not self.exchange.pending and not os.getenv('FP2_SYSTEM_DISK')
            if idle == self.paused:
                return
            for proc in ((arm,rx) if idle else (rx,arm)):
                if proc is not None and proc.poll() is None:
                    proc.stdin.write(b'stop\n' if idle else b'cont\n')
                    proc.stdin.flush()
            self.paused = idle

        def poll(self):
            nonlocal cycle, usb_ports
            if update_board and self.power.is_file():
                # Only the RX board publishes this edge, after executing SWRR
                # and the guest's subsequent reset-cause acknowledgement.
                data=self.power.read_bytes()
                if data not in (b'\x01',b'\x02'):
                    raise RuntimeError("Invalid RX power-cycle event")
                self.save()
                for observer in self.observers:observer.poll(force=True)
                self.exchange.close()
                cable=self.cable.read_bytes()
                if len(cable)==1 and cable[0]<=3:
                    usb_ports=cable[0]
                cycle=data[0]
                return 0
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
                    for observer in self.observers:observer.poll(force=True)
                    self.exchange.close()
                    return 0
                for c in data:
                    if c in b'-+':
                        self.off = c == ord('-')
                self.exchange.queue(data.translate(None,b'-+!'))
                if self.since is not None:
                    self.since = time.monotonic()
            return None

    with redirect_stdout(sys.stderr):
        from diagnose import check
        lock = nullcontext()
        if os.getenv('FP2_SYSTEM_DISK'):
            from system_disk import locked
            lock = locked(os.environ['FP2_SYSTEM_DISK'])
        with lock:
            while True:
                cycle=0
                result = check('1002', 'app', 'menu', live=Viewer)
                if not cycle or result['stop']!='timed sample':
                    break
                # Both QEMUs have exited. Keep the eMMC and RX flash, and
                # dispatch the next boot through the same cold-loader path.
                print('null',file=pipe,flush=True)
                print(f'FP2 RX requested power cycle {cycle}',file=sys.stderr,flush=True)
    if result['stop'] != 'timed sample':
        where=f" at {result['pc']}" if result.get('pc') else ''
        raise SystemExit(f"Guest stopped: {result['stop']}{where}")


class Session:
    """One pair of guest CPUs per window, with a private settings store."""
    def __init__(self, profile=None, *, chart=False, update_bin=None, system_disk=None, native_sd=False):
        # Lab inputs are supplied only by the local harness, never via HTTP.
        self.native_sd = native_sd
        self.camera_disk = self.camera_card = self.camera_lock = None
        self.lens_package = self.lens = None
        self.zoom_index = 0
        self.lens_rest = None
        # Physical selector at first attachment. Preserve manual changes
        # across power cycles and remounts; the firmware handles half-press.
        self.lens_af = True
        self.lens_mounted = True
        self.lens_retracted = False
        self.focus_ring = 0
        self.sd_stage = None
        self.update_bin = Path(update_bin).resolve() if update_bin else None
        self.system_disk = Path(system_disk).resolve() if system_disk else None
        self.profile = None
        self.profile_lock = None
        self.warning = None
        self.off = False
        self.battery_present = True
        self.sd_present = True
        self.sd_changing = False
        self.usb_ports = 0
        self.usb_stale = None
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
            self.warning='存储目录暂不可用，本次拍摄仅临时保留。'
            self.card=VirtualCard(None)
        # Only serialize operations replacing or finalizing the active
        # recorder. Scanout, input and touch stay live during encoding.
        self.capture_lock = threading.Lock()
        self.lock = threading.RLock()
        self.base_warning = self.warning
        from firmware_bin import BASE
        self.firmware = 'builtin'
        self.firmware_version = BASE.version
        self.sd_exchange = True
        self.store = self.profile/'Firmware' if self.profile else None
        self.boot_deadline = None
        self.speaker_boot=0
        self.speaker_last=None
        self.worker = self.screen = self.stamp = self.pixels = None
        # Desktop sessions start with a reference chart. Raw diagnostic
        # sessions retain the black reference used by scanout hash tests.
        self.source = 'chart' if chart else 'black'
        self.original = None
        self.mode = 0
        self.live = False
        self.photo_step = 0
        self.reel = 'A001'
        self.reset_photo = self.reset_movie = False
        self.render = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.rendered = None
        self.usb = False
        self.playing = False
        self.scene_warning = None
        self.audio_test = False
        self.new_photos = False
        self.serial = 0
        self.closed = False
        self.error = None

    def firmware_list(self):
        from firmware_store import versions, builtin_entry, supported_versions
        with self.lock:
            if self.firmware is None:
                return dict(active=None, items=[], writable=False, supported=supported_versions())
            items = [builtin_entry()]
            if self.camera_disk:
                from update_media import installed_build
                try:
                    version=installed_build(self.camera_disk)
                except (OSError,ValueError,EOFError):
                    version='unknown'
                items[0]=dict(items[0],name='FP2 '+version,version=version,installed=version!='unknown')
            if self.store and self.store.exists():
                items.extend(versions(self.store))
            return dict(active=self.firmware, items=items, writable=self.store is not None,
                        supported=supported_versions())

    def setup_firmware(self, path):
        # Only the native picker can supply a path. Keep the viewer alive
        # during the copy and publish the ready state only after validation.
        from firmware_bin import ORIGINAL, import_bin
        if self.firmware is not None or self.closed:
            raise ValueError('已加载固件，请使用固件管理。')
        import_bin(path, ORIGINAL)
        with self.lock:
            self.firmware = 'builtin'
            self.warning = self.base_warning
            if not self.off:
                self.start()

    def import_firmware(self, path):
        # This path comes only from the native file chooser via the parent
        # pipe. The loopback API accepts package IDs, never host paths.
        from firmware_store import install
        if self.firmware is None:
            raise ValueError('请先选择原厂完整固件。')
        if not self.store or self.closed:
            raise ValueError('本窗口仅可使用本机默认固件。')
        return install(self.store, path)

    def switch_firmware(self, selected):
        from firmware_store import verify, builtin_entry
        # Leave the current display and inputs available during hashing.
        with self.lock:
            if self.firmware is None:
                raise ValueError('请先选择原厂完整固件。')
            if not self.battery_present:
                raise ValueError('请先装入电池。')
            if self.closed or self.card.proc is not None:
                raise ValueError('请先结束录像再切换固件。')
            if self.camera_disk and self.native_sd and self.worker and (not self.live or self.off):
                raise ValueError('请等待升级完成，并回到取景画面。')
            previous = self.worker
            if selected != 'builtin':
                if not self.store or not re.fullmatch('[a-f0-9]{64}',selected):
                    raise ValueError('固件编号无效。')
        entry = (builtin_entry() if selected=='builtin' else
                 verify(self.store, selected, check_sd=True))
        with self.capture_lock, self.lock:
            if self.camera_disk and self.native_sd:
                self._refresh()
                if self.worker and (not self.live or self.off):
                    raise ValueError('请回到取景画面再加载固件副本。')
            if not self.battery_present or self.closed or self.worker is not previous or self.card.proc is not None:
                raise ValueError('相机状态已改变，请重新选择固件。')
            self._stop()
            self.firmware = selected
            self.firmware_version = entry['version']
            self.sd_exchange = entry.get('sd_exchange',True)
            self.warning = self.base_warning
            self.start()
            return self.state()

    def start(self):
        with self.lock:
            if not self.battery_present or self.closed or self.firmware is None or self.worker is not None:
                return
            self.error = None
            self.off = False
            self.submitted = 0
            self.new_photos = False
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(('FP2_', 'RX_', 'QEMU_', 'DYLD_', 'PYTHON'))}
            if os.getenv('FP2_AF_TRACE')=='1':
                env['FP2_AF_TRACE']='1'
            if os.environ.get('FP2_STUDIO_BIN'):
                env['FP2_STUDIO_BIN'] = '1'
            if self.lens_package and self.lens_package.is_file() and self.firmware=='builtin':
                env['FP2_SR1840'] = str(self.lens_package)
                env['FP2_ZOOM'] = str(self.zoom_index)
                env['FP2_LENS_AF'] = str(int(self.lens_af))
                env['FP2_RETRACTED'] = str(int(self.lens_retracted))
                env['FP2_MOUNTED'] = str(int(self.lens_mounted))
                env['FP2_FOCUS_RING'] = str(self.focus_ring)
            else:
                self.lens = None
            env['FP2_USB_PORTS']=str(self.usb_ports)
            if not self.sd_present:
                env['FP2_SD_ABSENT']='1'
            if self.camera_disk:
                env['FP2_STUDIO_256']='1'
                # The built-in entry always refers to the camera's installed
                # system. Explicit imports run off-disk and cannot overwrite it.
                if not self.profile:
                    self.error='相机存储不可用，请先退出旧版 FP2 Studio。'
                    return
                if not self.camera_lock:
                    try:
                        self.camera_disk.parent.mkdir(mode=0o700,exist_ok=True)
                        lock=(self.camera_disk.parent/'session.lock').open('ab')
                        try:
                            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                        except OSError:
                            lock.close()
                            raise
                        self.camera_lock=lock
                    except OSError:
                        self.error='无法独占相机存储，请退出旧版 FP2 9x8 后点重新启动。'
                        return
                self.native_sd=self.firmware=='builtin'
                self.system_disk=self.camera_disk if self.native_sd else None
                self.update_bin=self.camera_card if self.native_sd else None
                if self.native_sd:
                    env['FP2_STUDIO_CAMERA']='1'
            if self.native_sd:
                if not self.profile or not self.system_disk:
                    self.error='请关闭正在使用合并版虚拟卡的另一个窗口。'
                    return
                if not self._native_card().exists() and self.update_bin and not self.update_bin.is_file():
                    self.error='未找到虚拟 SD 卡的初始镜像，请检查应用是否完整。'
                    return
                env['FP2_NATIVE_SD']='1'
            if self.update_bin:
                env['FP2_SD_UPDATE'] = str(self.update_bin)
            elif self.sd_stage and self.firmware=='builtin':
                env['FP2_SD_UPDATE'] = str(Path(self.sd_stage.name)/'update.bin')
            if self.system_disk:
                if self.profile is None:
                    self.error = '升级实验室已被占用或无法锁定。'
                    return
                if not self.system_disk.exists() and self.update_bin:
                    from system_disk import initialize
                    try:
                        if self.camera_disk or self.update_bin.suffix=='.fp2sim':
                            from firmware_bin import ORIGINAL, NAME
                            initialize(self.system_disk,ORIGINAL/NAME,combined=True,
                                       internal_root=self.card.internal_root if self.camera_disk else None)
                        else:
                            initialize(self.system_disk,self.update_bin)
                    except (ValueError,OSError,RuntimeError):
                        self.error = '无法创建虚拟系统盘，请检查 1.01 完整固件和本机存储。'
                        return
                if self.camera_disk or (self.update_bin and self.update_bin.suffix=='.fp2sim'):
                    from update_media import installed_build
                    try:
                        installed = installed_build(self.system_disk)
                        self.firmware_version = installed if self.camera_disk else installed+' · SD 升级实验'
                        if installed=='1.01.3288':
                            from system_disk import snapshot
                            checkpoint=self.system_disk.with_name('Before3290')
                            if not checkpoint.exists():
                                snapshot(self.system_disk,checkpoint)
                    except (OSError,ValueError,EOFError):
                        self.firmware_version='unknown'
                        self.error = '系统盘不完整，请从离线快照恢复。'
                        return
                env['FP2_SYSTEM_DISK'] = str(self.system_disk)
            profile = self.profile
            self.boot_deadline = None
            if self.camera_disk and self.native_sd and (self.camera_disk.parent/'fp2-1002.settings').is_file():
                profile=self.camera_disk.parent
            if self.firmware != 'builtin':
                env['FP2_STUDIO_PACKAGE'] = str(self.store/self.firmware)
                profile = self.profile/'Profiles'/self.firmware
                self.boot_deadline = time.monotonic()+40
            try:
                self.worker = subprocess.Popen(
                    [NATIVE / '.venv/bin/python', '-IB', SRC / 'bridge.py', '--worker',self.card.sd_root,
                     *([profile] if profile else [])],
                    cwd=NATIVE, env=env, start_new_session=True, bufsize=0,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                os.set_blocking(self.worker.stdin.fileno(), False)
            except OSError:
                self.error = '未能启动本机 FP2 虚拟机，请检查原厂运行环境。'

    def _stop(self):
        self.rendered = self.pending = None
        self.usb = self.playing = self.live = False
        self.photo_step = 0
        self.reel = 'A001'
        self.reset_photo = self.reset_movie = False
        self.scene_warning = None
        self.audio_test = False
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

    def control(self, action, contacts=None):
        with self.capture_lock, self.lock:
            if action=='battery':
                # A switch can move without a battery. Switch-off normally
                # pauses the VM, but loss of battery contact ends the boot.
                present, switch_on = contacts
                if self.battery_present and present:
                    return self.state()
                self.battery_present = present
                self.off = not switch_on
                action = 'disconnect' if not present else ('start' if switch_on else 'stop')
            elif not self.battery_present:
                raise CardError('请先装入电池。')
            if action in ('restart','stop','disconnect'):
                try:
                    self._finish_recording()
                except (OSError,CardError):
                    self.warning='本次录像未能保存，请检查可用空间。'
            if action == 'disconnect':
                self._stop()
            elif action == 'restart':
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
        with self.capture_lock, self.lock:
            self.closed = True
            self.render.shutdown(wait=False, cancel_futures=True)
            self.original = None
            try:
                self.card.close()
            except (OSError,CardError):
                self.warning='录像保存失败'
            self._stop()
            if self.sd_stage:
                self.sd_stage.cleanup()
                self.sd_stage=None
            if self.camera_lock:
                self.camera_lock.close()
                self.camera_lock=None
            if self.profile_lock:
                self.profile_lock.close()
                self.profile_lock = None

    def _native_card(self):
        from media import STUDIO_SD_NAME
        return self.system_disk.parent/(STUDIO_SD_NAME if self.camera_disk else 'NativeSD.img')

    def _usb_mode(self):
        # Track the publication, not just its contents. A quick replug must
        # not reuse a previous card or cable's confirmed reader session.
        if self.screen:
            try:
                with self.screen.with_name('usb.mode').open('rb') as report:
                    st=os.fstat(report.fileno())
                    if report.read(2)==b'S':
                        return (st.st_ino,st.st_mtime_ns)
            except OSError:
                pass
        return None

    def _publish_lens(self):
        target = self.screen.with_name('lens.controls')
        staged = target.with_suffix('.next')
        staged.write_bytes(bytes([self.zoom_index,self.lens_af,self.lens_retracted,self.lens_mounted])
                           + self.focus_ring.to_bytes(8,'big',signed=True))
        staged.replace(target)

    def lens_control(self, control, value):
        with self.lock:
            self._refresh()
            if not self.lens or self.closed:
                raise CardError('没有安装镜头。')
            if control=='mount':
                self.lens_mounted=bool(value)
            elif not self.lens_mounted:
                raise CardError('请先装上镜头。')
            elif control=='af':
                self.lens_af=bool(value)
            elif control=='retract':
                if self.lens_retracted!=bool(value):
                    self.zoom_index=0
                    self.lens_retracted=bool(value)
            elif self.lens_retracted:
                raise CardError('请先展开镜头。')
            elif control=='zoom':
                self.zoom_index=value
            elif control=='focus':
                if self.off or not self.screen:
                    raise CardError('请先开机。')
                self.focus_ring+=value
            if self.screen:
                self._publish_lens()
                if not self.off:
                    self.worker.stdin.write(b'!')

    def lens_info(self):
        with self.lock:
            if not self.lens:
                return {}
            info=dict(lens=self.lens,lensMounted=self.lens_mounted,lensRetracted=self.lens_retracted,
                      focusRing=self.focus_ring,zoomTarget=self.zoom_index,zoomIndex=self.zoom_index,lensAF=self.lens_af)
            if self.screen and not self.off and self.lens_mounted and not self.lens_retracted:
                try:
                    sample=self.screen.with_name('lens.state').read_bytes()
                except FileNotFoundError:
                    sample=b''
                # Keep the powered reading paired with its sampled index.
                # Re-running a separate MCU for every pending drag sample
                # while holding the panel lock would block subsequent input.
                if len(sample)==10:
                    focal=int.from_bytes(sample[2:4],'big')
                    if 180<=focal<=400:
                        return dict(info,zoomIndex=sample[0],focal10=focal,focusPosition=int.from_bytes(sample[4:6],'big'),
                                    focusDistanceMm=int.from_bytes(sample[6:10],'big'))
            # Mechanical state is available before the first powered sample.
            from sr1840 import zoom_at_index
            if not self.lens_rest or self.lens_rest[0]!=self.zoom_index:
                self.lens_rest=(self.zoom_index,zoom_at_index(self.zoom_index,self.lens_package))
            return dict(info,focal10=self.lens_rest[1])

    def _usb_reader(self):
        if (not (self.usb_ports&1) or self.off or self.closed or not self.battery_present
                or not self.sd_present or self.sd_changing or self.pixels is None
                or not self.worker or self.worker.poll() is not None or self.error):
            return False
        mode=self._usb_mode()
        return mode is not None and mode!=self.usb_stale

    def _usb_state(self):
        return dict(usbPorts=self.usb_ports,usbReader=self._usb_reader())

    def _publish_usb(self, mask):
        cable=self.screen.with_name('usb.host')
        staged=cable.with_suffix('.next')
        staged.write_bytes(bytes([mask]))
        staged.replace(cable)
        self.worker.stdin.write(b'!')  # wake paused clocks, no camera key

    def usb_contact(self, port, connected):
        with self.capture_lock, self.lock:
            self._refresh()
            if self.closed:
                raise CardError('模拟器已关闭。')
            bit=1 if port==2 else 2
            mask=(self.usb_ports | bit) if connected else (self.usb_ports & ~bit)
            if mask!=self.usb_ports:
                if port==2:
                    self.usb_stale=self._usb_mode()
                if self.screen:
                    self._publish_usb(mask)
                self.usb_ports=mask
            return self._usb_state()

    def sd_contact(self, present):
        with self.capture_lock:
            with self.lock:
                self._refresh()
                if self.closed:
                    raise CardError('模拟器已关闭。')
                if present==self.sd_present:
                    return dict(sdPresent=present)
                if self.card.proc and self.card.storage=='sd':
                    raise CardError('请先结束录像。')
                worker=self.worker
                if not worker:
                    # With no battery the next cold boot samples this contact.
                    self.sd_present=present
                    return dict(sdPresent=present)
                if not self.screen:
                    raise CardError('请等待相机启动。')
                ack=self.screen.with_name('sd-contact.ack')
                ack.unlink(missing_ok=True)
                stale=self._usb_mode()
                if worker.stdin.write(b'>' if present else b'<')!=1:
                    raise CardError('SD 卡操作未送达。')
                self.sd_changing=True
                self.usb_stale=stale
            try:
                return self._wait_sd(worker,ack,present)
            finally:
                with self.lock:
                    self.sd_changing=False

    def _wait_sd(self,worker,ack,present):
        # Never hold the scanout lock while waiting for the EXS interrupt.
        deadline=time.monotonic()+9
        while time.monotonic()<deadline and worker.poll() is None:
            try:
                reply=ack.read_bytes()
            except FileNotFoundError:
                reply=None
            if reply==(b'1' if present else b'0'):
                with self.lock:
                    self.sd_present=present
                    return dict(sdPresent=present)
            if reply==b'!':
                break
            time.sleep(.02)
        raise CardError('相机未确认 SD 卡状态，请稍后重试。')

    def _sd_path(self, *, browse=False):
        # Writes require ejection. Only read-only browsing can use the
        # firmware-confirmed SD reader, distinct from the USB SSD target.
        if self.sd_present:
            if not self._usb_reader():
                raise CardError('取出 SD 卡后查看目录')
            if not browse:
                raise CardError('读卡器模式下仅可浏览 SD 卡。')
        if not self.closed and self.native_sd and self.system_disk:
            return self._native_card()
        if self.closed or not self.worker or not self.screen:
            raise CardError('请等待相机启动。')
        return self.screen.with_name('sd.img')

    def sd_directory(self, folder):
        import studio_sd
        with self.capture_lock, self.lock:
            path=self._sd_path(browse=True)
            writable=bool(not self.sd_present and not self.sd_changing and self.firmware=='builtin' and
                          (self.native_sd or (not self.system_disk and self.worker and
                           not self.off and self.live and not self.playing)))
            exports=[] if folder or self.sd_present else self.card.state()['items']
            return dict(entries=studio_sd.directory(path,folder),exports=exports,writable=writable,
                        native=self.native_sd,minSize=studio_sd.MIN_SIZE,maxSize=studio_sd.MAX_SIZE)

    def load_sd(self, stream, size, *, config=False):
        import studio_sd
        with self.lock:
            previous=self.worker
            path=self._sd_path()
            native=self.native_sd
            if self.firmware!='builtin' or (not native and self.system_disk):
                raise CardError('请切回机身固件后再写入虚拟卡。')
            if config and not native:
                raise CardError('请切回内置虚拟机身后再写入 SET.TXT。')
        # Stage before taking the capture lock. The user can reinsert the
        # card during a long transfer, so check the contact again at commit.
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'update.bin'
            if config:
                if not 1<=size<=studio_sd.CONFIG_LIMIT:
                    raise ValueError('SET.TXT 应为 1 至 64 字节。')
                data=stream.read(size)
                if len(data)!=size:
                    raise ValueError('文件传输中断，请重新拖入。')
            else:
                digest=studio_sd.receive(stream,source,size)
            with self.capture_lock, self.lock:
                self._refresh()
                if (self.worker is not previous or self._sd_path()!=path or self.sd_changing or
                        self.firmware!='builtin' or self.native_sd!=native):
                    raise CardError('虚拟卡状态已变化，请重新取卡。')
                if native:
                    # Eject was acknowledged by the virtual SD controller. On
                    # insertion QEMU reopens sd.img, a link to this card path.
                    if config:
                        studio_sd.write_config(path,data)
                    else:
                        studio_sd.write_update(path,source,digest)
                    return self.state()
                if self.card.proc or self.off or not self.live or self.playing:
                    raise CardError('请结束录像并返回取景画面后再写卡。')
                self._stop()
                try:
                    # The development board rebuilds its disposable card at boot.
                    if self.sd_stage is None:
                        self.sd_stage=tempfile.TemporaryDirectory()
                    source.replace(Path(self.sd_stage.name)/'update.bin')
                finally:
                    self.start()
                return self.state()

    def scene_info(self):
        return dict(source=self.source, mode=self.mode, look=studio_image.MODES[self.mode],
                    live=self.live, audioTest=self.audio_test, storage='usb' if self.usb else self.card.storage,
                    playback=self.playing, newPhotos=self.new_photos, sdExchange=self.sd_exchange,
                    nativeStill=self.native_sd)

    def set_audio_test(self, enabled):
        with self.lock:
            if self.closed or self.off or not self.worker or not self.screen or not self.pixels:
                raise CardError('请先打开相机。')
            if self.audio_test!=enabled:
                marker=self.screen.with_name('audio.test')
                if enabled:
                    marker.touch(exist_ok=False)
                else:
                    marker.unlink(missing_ok=True)
                self.audio_test=enabled
                self.worker.stdin.write(b'!')
            return self.scene_info()

    def _publish(self, frame):
        if len(frame) != SCREEN_BYTES:
            raise ValueError('取景画面尺寸无效。')
        with tempfile.NamedTemporaryFile(dir=self.screen.parent, delete=False) as tmp:
            tmp.write(frame)
        os.replace(tmp.name,self.screen.with_name('scene.next'))
        self.worker.stdin.write(b'!')  # wake the two guest clocks after idle

    def set_scene(self, source, data=None):
        with self.lock:
            if self.closed or self.card.proc:
                raise CardError('请先结束录像。')
            if source not in ('chart','image','black') or (source=='image')!=(data is not None):
                raise ValueError('取景来源无效。')
            if not self.worker or not self.screen or self.off or not self.pixels:
                raise CardError('请先打开相机。')
            profile,screen=studio_image.profile(self.screen),self.screen
        # Decode without holding the display / key queue lock. An invalid
        # upload leaves the previous original, preview and capture intact.
        frame=(bytes(SCREEN_BYTES) if source=='black' else
               studio_image.prepare(data,profile,preview=True))
        with self.lock:
            if self.screen!=screen or self.off or self.card.proc or self.closed:
                raise CardError('相机状态已改变，请重试。')
            self._publish(frame)
            self.source,self.original=source,data
            self.rendered=(source,profile)
            self.scene_warning=None
            return self.scene_info()

    def _scene_tick(self):
        try:
            state=self.screen.with_name('scene.state').read_bytes()
        except FileNotFoundError:
            return
        if len(state) not in (6,8,11) or state[0] not in studio_image.MODES:
            return
        self.mode,self.live=state[0],bool(state[1])
        self.playing=bool(state[3])
        self.photo_step=int.from_bytes(state[4:6],"little")
        if len(state)>=8:
            self.reset_photo,self.reset_movie=state[6:8]
        if len(state)==11:
            number=int.from_bytes(state[9:11],'little')
            if 65<=state[8]<=90 and 1<=number<=999:
                self.reel=f'{chr(state[8])}{number:03d}'
        self.usb=state[2]==1
        storage='internal' if state[2]==2 else 'sd'
        if not self.usb and storage!=self.card.storage and not self.card.proc:
            self.card.select(storage)
        # Only one decode in flight. Skip stale results after fast scrolling,
        # replacing a photo, restarting the VM or switching firmware.
        profile=studio_image.profile(self.screen)
        target=(self.source,profile)
        if self.pending:
            job,screen,requested,original=self.pending
            if not job.done():
                return
            self.pending=None
            if (screen==self.screen and requested==target and original is self.original
                    and self.rendered!=target):
                self.rendered=target
                try:
                    self._publish(job.result())
                    self.scene_warning=None
                except (OSError,ValueError) as e:
                    self.scene_warning=str(e) if isinstance(e,ValueError) else '无法送入取景画面。'
        if self.source!='black' and self.rendered!=target and not self.closed:
            job=self.render.submit(studio_image.prepare,self.original,profile,True)
            self.pending=(job,self.screen,target,self.original)
            job.add_done_callback(self._scene_ready)

    def _scene_ready(self, job):
        # Supply the first exposure as soon as its input is ready. Without
        # this the meter samples black until another HTTP request arrives.
        with self.lock:
            if (not self.closed and not self.off and self.screen and self.pending
                    and self.pending[0] is job and not job.cancelled()):
                self._scene_tick()

    def _refresh(self):
        p = self.worker
        if p is None:
            return
        if p.poll() is not None:
            self._stop()
            self.error = ('导入的固件已退出，可切回原厂 1.01。' if self.firmware!='builtin'
                          else '虚拟机已意外退出，请检查运行环境并重新启动。')
            return
        if (self.screen is None or self.system_disk) and select.select([p.stdout], [], [], 0)[0]:
            line = p.stdout.readline()
            if line:
                folder=json.loads(line)
                if folder is None:
                    self.screen=self.pixels=self.stamp=self.pending=self.rendered=None
                    self.playing=self.live=self.usb=False
                    self.submitted=self.photo_step=0
                    return
                self.screen = Path(folder) / 'panel.bgra'
                self.speaker_boot+=1
                self.speaker_last=None
                self.usb_stale=None
                # A cable can move while the worker prepares its boot image.
                try:
                    if self.screen.with_name('usb.host').read_bytes()!=bytes([self.usb_ports]):
                        self.usb_stale=self._usb_mode()
                        self._publish_usb(self.usb_ports)
                except FileNotFoundError:
                    # An RX power cycle already retired this boot folder.
                    self.screen=None
                    return
                self.lens = 'S-R1840' if (Path(folder)/'lens.active').is_file() else None
                if self.lens:
                    self._publish_lens()
                if self.system_disk and (self.system_disk/'emmc.img').exists():
                    from update_media import installed_build
                    try:
                        self.firmware_version=installed_build(self.system_disk)+('' if self.camera_disk else ' · SD 升级实验')
                    except (OSError,ValueError,EOFError):
                        self.firmware_version='unknown'
        if (self.boot_deadline and not self.off and time.monotonic()>self.boot_deadline
                and (self.screen is None or not self.screen.is_file())):
            self._stop()
            self.error = '导入的固件启动超时，可切回原厂 1.01。'
            return
        if self.screen is None or self.off:
            return
        try:
            self._scene_tick()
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

    def speaker_state(self):
        if not self.screen or self.off:
            return None
        try:
            with self.screen.with_name('speaker.state').open('rb') as f:
                data=f.read(23)
        except OSError:
            return None
        if len(data)!=22:
            return None
        serial,rec=struct.unpack_from('<IB',data)
        return dict(boot=self.speaker_boot,serial=serial,rec=rec,events=list(data[5:21])), bool(data[21])

    def display(self, after=None):
        # Wait outside the lock so a new frame, key or power request cannot
        # be blocked by an idle browser. Never count a temporary partial file.
        deadline = time.monotonic() + .65
        while True:
            with self.lock:
                contacts=dict(usbPorts=self.usb_ports,usbReader=False,sdPresent=self.sd_present)
                if not self.battery_present:
                    return dict(contacts,state='setup' if self.firmware is None else 'stopped',frame=0,
                                firmware=self.firmware,firmwareVersion=self.firmware_version,
                                batteryPresent=False,switchOn=not self.off), None
                if self.firmware is None:
                    return dict(contacts,state='setup', frame=0, firmware=None, warning=self.warning), None
                self._refresh()
                if self.error:
                    return dict(contacts,state='error',frame=0,error=self.error,firmware=self.firmware,
                                firmwareVersion=self.firmware_version), None
                if self.worker is None or self.off:
                    return dict(contacts,state='stopped',frame=0,firmware=self.firmware,firmwareVersion=self.firmware_version), None
                info = {'state':'starting','frame':0} if self.pixels is None else {
                    'state':'running','frame':self.serial}
                info['sdPresent']=self.sd_present
                info['scanner']=bool(self.screen and self.screen.with_name('qr.active').is_file())
                info['firmware']=self.firmware
                info['firmwareVersion']=self.firmware_version
                info.update(self.scene_info())
                speaker=self.speaker_state()
                if after != info['frame'] or speaker!=self.speaker_last or time.monotonic() >= deadline:
                    if speaker:
                        info['speaker'],info['recNotify']=speaker
                    if after is not None:
                        self.speaker_last=speaker
                    if self.screen and not self.warning:
                        try:
                            self.warning = self.screen.with_name('storage.warning').read_text()
                        except OSError:
                            pass
                    if self.warning or self.scene_warning:
                        info['warning'] = self.warning or self.scene_warning
                    elif self.screen and self.screen.with_name('viewfinder.wait').exists():
                        info['warning'] = '取景未响应。可点右上角重新启动相机，已保存的设置会保留。'
                    info.update(self._usb_state())
                    return info, self.pixels if after != self.serial else None
            time.sleep(.004 if after else .025)

    def frame(self):
        with self.lock:
            self._refresh()
            return self.serial, None if self.off else self.pixels

    def _media_changed(self):
        if self.native_sd:
            return  # Host video exports do not replace the guest-owned card.
        # Only a removable card has a verified change notification. A
        # closed pipe must not turn a durable capture into a failed save.
        if self.worker and self.card.storage=='sd' and self.sd_exchange and not self.native_sd:
            try:
                if self.worker.stdin.write(b'@')==1:
                    return
            except OSError:
                pass
        self.new_photos=True

    def _finish_recording(self):
        # Standby stops the encoder but keeps the same pair of mounted disks.
        result=self.card.finish()
        if result.get('item'):
            self._media_changed()
        return result

    def capture(self, action):
        # A native still completes asynchronously in the guest. The media
        # observer only exports a copy once the camera closes its MPF file.
        if self.native_sd and action=='photo':
            with self.lock:
                if self._usb_reader():
                    raise CardError('读卡器模式下仅可浏览 SD 卡。')
                if not self.screen or self.key(b's')!=204:
                    raise CardError('全按快门未送达。')
                worker,screen,serial=self.worker,self.screen,self.submitted
            # The web control releases the first detent on return. A pipe
            # write only queues the second detent. Keep the contacts overlapped
            # until the board consumes it, without waiting for AF or a JPEG.
            ack=screen.with_name('studio.ack')
            deadline=time.monotonic()+2
            while time.monotonic()<deadline:
                with self.lock:
                    if self.worker is not worker or self.screen!=screen or worker.poll() is not None:
                        break
                try:
                    count=ack.read_bytes()
                except OSError:
                    break
                if len(count)==4 and int.from_bytes(count,'little')>=serial:
                    return dict(recording=False)
                time.sleep(.002)
            raise CardError('未收到虚拟快门接点确认。')
        with self.capture_lock:
            with self.lock:
                self._refresh()
                if self.off or self.pixels is None or not self.worker:
                    raise CardError('请先打开相机。')
                if action=='finish':
                    return self._finish_recording()
                if self._usb_reader():
                    raise CardError('读卡器模式下仅可浏览 SD 卡。')
                if not self.live:
                    raise CardError('请先返回取景画面。')
                if self.usb:
                    raise CardError('未模拟 USB 存储，请在 SYSTEM → 记录存储中选择 SD 卡或内部存储。')
                if self.card.storage=='sd' and not self.sd_present:
                    raise CardError('请先插入 SD 卡。')
                screen,storage=self.screen,self.card.storage
                source,original=self.source,self.original
                profile=studio_image.profile(screen)
                step,reel=self.photo_step,self.reel
                reset=self.reset_photo if action=='photo' else self.reset_movie
            try:
                output=studio_image.capture(source,original,profile,step,movie=action=='record')
            except ValueError as e:
                raise CardError(str(e)) from e
            with self.lock:
                self._refresh()
                if (not self.worker or self.screen!=screen or self.usb or
                        self._usb_reader() or self.card.storage!=storage):
                    raise CardError('相机或记录存储已改变，请重试。')
                if action=='photo':
                    item=self.card.photo(encoded=output,reset=reset)
                    self._media_changed()
                    return dict(item=item)
                return self.card.begin(prepared=output,reset=reset,reel=reel)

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

    def touch(self, data):
        # One little-endian panel sample. A release is a distinct sample
        # even if the host's entire tap fits between two I2C transactions.
        if len(data)!=4 or (data!=bytes([255])*4 and
                (int.from_bytes(data[:2],'little')>=1024 or int.from_bytes(data[2:],'little')>=682)):
            return 400
        with self.lock:
            if self.closed or self.off or not self.worker or not self.screen or not self.pixels:
                return 409
            try:
                with self.screen.with_name('touch').open('ab') as f:
                    f.write(data)
                self.worker.stdin.write(b'!')
            except OSError:
                return 503
            return 204

    def key(self, data):
        if not 1<=len(data)<=24 or not KEYS.issuperset(data):
            return 400
        # A PLAY sent during a photo must see the new card generation.
        with (self.capture_lock if b'p' in data else nullcontext()), self.lock:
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

    def reply(self, status, data=b'', etag=None, display=None, *, typ='application/octet-stream'):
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
        session=self.server.session
        with session.capture_lock, session.lock:
            if session.sd_present and not name.startswith('Internal/'):
                return self.reply(409,{'error':'取出 SD 卡后查看目录'})
            path=session.card.file(name)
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
        if self.path=='/api/shutter':
            if (self.headers.get_content_type()!='text/plain' or self.headers.get('Transfer-Encoding')
                    or self.headers.get_all('Content-Length')!=['1']):
                return self.reply(400)
            level=self.rfile.read(1)
            if level not in (b'0',b'1'):
                return self.reply(400)
            session=self.server.session
            with session.lock:
                if not session.native_sd or not session.screen or session.closed or session.off:
                    return self.reply(409)
                try:
                    with session.screen.with_name('shutter.half').open('r+b') as contact:
                        contact.write(bytes([int(level)]))
                    session.worker.stdin.write(b'!')
                except OSError:
                    return self.reply(503)
            return self.reply(204)
        if self.path in ('/api/lens/zoom','/api/lens/af','/api/lens/retract','/api/lens/mount','/api/lens/focus'):
            control = self.path.rsplit('/',1)[1]
            lengths = self.headers.get_all('Content-Length', [])
            if (self.headers.get_content_type()!='text/plain' or self.headers.get('Transfer-Encoding')
                    or len(lengths)!=1 or lengths[0] not in ('1','2','3','4')):
                return self.reply(400)
            raw = self.rfile.read(int(lengths[0]))
            if control=='focus':
                if not re.fullmatch(rb'-?[1-9][0-9]{0,2}',raw) or abs(int(raw))>127:
                    return self.reply(400)
            elif not re.fullmatch(rb'0|[1-9][0-9]{0,2}',raw) or int(raw)>(236 if control=='zoom' else 1):
                return self.reply(400)
            try:
                self.server.session.lens_control(control,int(raw))
                return self.reply(204)
            except CardError as error:
                return self.reply(409,{'error':str(error)})
            except OSError:
                return self.reply(503)
        if self.path=='/api/usb':
            lengths=self.headers.get_all('Content-Length',[])
            try:
                if (self.headers.get_content_type()!='application/json' or
                        self.headers.get('Transfer-Encoding') or len(lengths)!=1 or
                        not re.fullmatch('[1-9][0-9]{0,2}',lengths[0]) or int(lengths[0])>128):
                    raise ValueError
                data=json.loads(self.rfile.read(int(lengths[0])))
                if (not isinstance(data,dict) or set(data)!={'port','connected'} or
                        type(data['port']) is not int or data['port'] not in (1,2) or
                        type(data['connected']) is not bool):
                    raise ValueError
                return self.reply(200,self.server.session.usb_contact(**data))
            except ValueError:
                return self.reply(400,{'error':'USB 连接状态无效。'})
            except CardError as error:
                return self.reply(409,{'error':str(error)})
            except OSError:
                return self.reply(503,{'error':'无法切换虚拟 USB 连接。'})
        if self.path=='/api/sd-contact':
            if (self.headers.get_content_type()!='text/plain' or self.headers.get('Transfer-Encoding')
                    or self.headers.get_all('Content-Length',[])!=['1']
                    or (bit:=self.rfile.read(1)) not in (b'0',b'1')):
                return self.reply(400,{'error':'SD 卡状态无效。'})
            try:
                return self.reply(200,self.server.session.sd_contact(bit==b'1'))
            except CardError as error:
                return self.reply(409,{'error':str(error)})
            except OSError:
                return self.reply(503,{'error':'无法切换虚拟 SD 卡。'})
        if self.path == '/api/battery':
            if (self.headers.get_content_type()!='text/plain' or self.headers.get('Transfer-Encoding')
                    or self.headers.get_all('Content-Length',[])!=['2']
                    or (bits:=self.rfile.read(2)) not in (b'00',b'01',b'10',b'11')):
                return self.reply(400,{'error':'电池状态无效。'})
            contacts = (bits[:1]==b'1',bits[1:]==b'1')
            return self.reply(200,self.server.session.control('battery',contacts))
        if self.path in ('/api/sd','/api/sd/SET.TXT'):
            import studio_sd
            config=self.path=='/api/sd/SET.TXT'
            low,high=(1,studio_sd.CONFIG_LIMIT) if config else (studio_sd.MIN_SIZE,studio_sd.MAX_SIZE)
            lengths=self.headers.get_all('Content-Length',[])
            if (self.headers.get_content_type()!='application/octet-stream' or
                    'Transfer-Encoding' in self.headers or len(lengths)!=1 or
                    not re.fullmatch(r'[0-9]{1,10}',lengths[0]) or
                    not low<=int(lengths[0])<=high):
                self.close_connection=True
                return self.reply(413,{'error':'SET.TXT 应为 1 至 64 字节。' if config else '请选择完整的 FP2 升级包。'})
            try:
                result=self.server.session.load_sd(self.rfile,int(lengths[0]),config=config)
            except (ValueError,CardError) as exc:
                self.close_connection=True
                return self.reply(409,{'error':str(exc)})
            except Exception:
                self.close_connection=True
                return self.reply(503,{'error':'写卡失败，请检查虚拟卡、磁盘空间和 APFS 支持。'})
            return self.reply(200,result)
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
        if path=='/api/touch':
            if (self.headers.get('Transfer-Encoding') or self.headers.get_all('Content-Length',[])!=['4']
                    or self.headers.get_content_type()!='text/plain'):
                return self.reply(400)
            return self.reply(self.server.session.touch(self.rfile.read(4)))
        if path=='/api/audio-test':
            if (self.headers.get_content_type()!='text/plain' or self.headers.get('Transfer-Encoding')
                    or self.headers.get_all('Content-Length',[])!=['1']
                    or (data:=self.rfile.read(1)) not in (b'0',b'1')):
                return self.reply(400,{'error':'电平测试信号无效。'})
            try:
                return self.reply(200,self.server.session.set_audio_test(data==b'1'))
            except CardError as e:
                return self.reply(409,{'error':str(e)})
            except OSError:
                return self.reply(503,{'error':'无法切换电平测试信号。'})
        if path in ('/api/scene/chart','/api/scene/black','/api/scene/image'):
            sizes=self.headers.get_all('Content-Length',[])
            upload=path=='/api/scene/image'
            if (self.headers.get('Transfer-Encoding') or len(sizes)!=1 or
                    not re.fullmatch(r'[0-9]{1,8}',sizes[0]) or
                    not (1<=int(sizes[0])<=studio_image.MAX_BYTES if upload else sizes[0]=='0')):
                return self.reply(413,{'error':'图片需在 32 MB 以内。'})
            session=self.server.session
            name=path.rsplit('/',1)[1]
            try:
                data=self.rfile.read(int(sizes[0])) if upload else None
                result=session.set_scene(name,data)
                return self.reply(200,result)
            except CardError as e:
                return self.reply(409,{'error':str(e)})
            except ValueError as e:
                return self.reply(422,{'error':str(e)})
            except OSError:
                return self.reply(503,{'error':'无法切换取景画面。'})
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
                return self.reply(503,{'error':'无法写入存储，请检查编码器和可用空间。'})
        if path == '/api/key':
            if self.headers.get_content_type() != 'text/plain':
                return self.reply(415)
            return self.reply(self.server.session.key(self.rfile.read(int(lengths[0]))))
        try:
            self.reply(200, self.server.session.control(path.split('/')[-1]))
        except CardError as exc:
            self.reply(409,{'error':str(exc)})

    def do_GET(self):
        if not self.allowed():
            return self.reply(403)
        path = self.path.partition('?')[0]
        if path=='/api/speaker-bank':
            try:
                data=speaker_bank()
            except (OSError,ValueError):
                return self.reply(404)
            return self.reply(200,data)
        if path == '/api/firmware':
            try:
                return self.reply(200, self.server.session.firmware_list())
            except (ValueError,OSError):
                return self.reply(503,{'error':'无法读取固件列表。'})
        if path=='/api/sd/photo':
            import studio_sd
            session=self.server.session
            try:
                with session.capture_lock, session.lock:
                    data=studio_sd.photo(session._sd_path(browse=True),unquote(self.path.partition('?file=')[2]))
            except CardError as exc:
                return self.reply(409,{'error':str(exc)})
            except Exception:
                data=None
            return self.reply(200,data,typ='image/jpeg') if data else self.reply(404)
        if path=='/api/sd':
            folder=unquote(self.path.partition('?dir=')[2])
            try:
                result=self.server.session.sd_directory(folder)
            except (ValueError,CardError) as exc:
                return self.reply(409,{'error':str(exc)})
            except Exception:
                return self.reply(503,{'error':'暂时无法读取虚拟卡，请稍后重试。'})
            return self.reply(200,result)
        if path=='/api/card':
            session=self.server.session
            with session.capture_lock, session.lock:
                info=dict(session.card.state(),persistent=session.profile is not None,usb=session.usb)
                if session.sd_present and info['storage']=='sd':
                    info['items']=[]
            return self.reply(200,info)
        if path.startswith('/api/media/'):
            return self.serve_media(unquote(path[len('/api/media/'):]))
        if path in ('/api/state','/api/display'):
            value = self.path.partition('?after=')[2]
            after = int(value) if value.isdecimal() and len(value)<=16 else None
            info, pixels = self.server.session.display(after)
            info.update(self.server.session.lens_info())
            info['halfContact']=self.server.session.native_sd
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
        if path == '/lens/S-R1840.glb':
            file = ROOT / 'lens/S-R1840.glb'
        elif path in ('/model.glb', '/bp91.png', '/bp91-back.png', '/power.png', '/controls.wav'):
            file = ROOT / 'assets' / path[1:]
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


def build_server(profile=None, *, chart=False):
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    httpd.session = Session(profile,chart=chart)
    return httpd


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        run_worker(Path(sys.argv[3]) if len(sys.argv)>3 else None,Path(sys.argv[2]))
    else:
        server = build_server(chart=True)
        try:
            server.session.start()
            print(f'http://127.0.0.1:{server.server_port}/', flush=True)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.session.close()
            server.server_close()
