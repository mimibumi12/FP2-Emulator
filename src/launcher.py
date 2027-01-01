"""Own one private loopback viewer and stop both QEMU processes on window exit."""
import os
import signal
import sys
import threading
import tempfile
import zlib
import json
from pathlib import Path
from bridge import build_server

# Only dedicated lab packages ship an experimental SD update.
NATIVE_EDITION = False
STUDIO_140 = False

def install_lens(source, target):
    from sr1840 import _verified_plf
    try:
        if source.is_symlink() or not source.is_file() or source.stat().st_size > 2*1024*1024:
            raise ValueError
        data = _verified_plf(source)
    except (OSError, ValueError, RuntimeError, EOFError, zlib.error) as exc:
        raise ValueError('镜头固件校验失败，请选择原厂 S-R1840V020.zip 或 4016V020.plf。') from exc
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete_on_close=False) as tmp:
        tmp.write(data)
        tmp.close()
        os.replace(tmp.name, target)


def main():
    # The isolated macOS Python runtime leaves SIGPIPE at its default.
    # A cancelled display request during SD remount must only end that reply.
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    profile = Path.home()/'Library'/'Application Support'/'FP2 Studio'/'1002'
    from firmware_bin import ORIGINAL, NAME, verify_bin
    os.environ['FP2_STUDIO_BIN'] = '1'
    lab = NATIVE_EDITION or (not STUDIO_140 and os.environ.get('FP2_UPDATE_LAB')=='1')
    fixture = os.getenv('FP2_STUDIO_SD_FIXTURE') if lab else None
    if NATIVE_EDITION:
        profile = profile/'Native3290'
        fixture = Path(__file__).resolve().parents[4]/'FP2-3290-Native.fp2sim'
    elif lab:
        profile = profile/('UpdateLab3290' if fixture else 'UpdateLab')
    server = build_server(profile,chart=True)
    local = sys.argv[1:] == ['--local-studio'] and not lab and not STUDIO_140
    lens_file = profile/'Lens'/'4016V020.plf'
    if STUDIO_140 or local:
        server.session.lens_package = lens_file
        if local and not lens_file.exists():
            server.session.lens_package = Path(__file__).resolve().parents[1]/'.local/原厂资料/S-R1840V020.zip'
        if server.session.lens_package.is_file():
            from sr1840 import zoom_at_index
            try:
                server.session.lens_rest=(0,zoom_at_index(0,server.session.lens_package))
                server.session.lens='S-R1840'
            except (OSError,ValueError,RuntimeError,ImportError):
                server.session.lens_package=None
                server.session.warning='无法读取松下 18–40 固件。'
    if STUDIO_140 or local:
        session=server.session
        session.camera_disk=profile/'Native3290'/'System'
        # Use the verified import for new cards. Existing cards remain mounted as-is.
        session.camera_card=ORIGINAL/NAME
    elif lab:
        server.session.native_sd = NATIVE_EDITION
        server.session.store = None
        server.session.system_disk = profile/'System'
        server.session.update_bin = Path(fixture) if fixture else ORIGINAL/NAME
        server.session.firmware_version += ' · SD 升级实验'
    try:
        verify_bin(ORIGINAL/NAME)
    except (OSError, ValueError):
        server.session.firmware = None
        if (ORIGINAL/NAME).exists():
            server.session.warning = '本机固件校验失败，请重新选择 FP2_V101.BIN。'
    shutdown = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *args: shutdown.set())
    def watch_parent():
        # The native application owns the other end of this pipe.
        try:
            for line in sys.stdin.buffer:
                try:
                    # The Mac chooser is the sole writer to this private pipe.
                    command = json.loads(line)
                    setup = 'setup' in command
                    path = Path(command['setup' if setup else 'import'])
                    if not path.is_absolute():
                        raise ValueError('请选择本地固件。')
                    if setup:
                        server.session.setup_firmware(path)
                        result = {'ready': True}
                    elif (STUDIO_140 or local) and path.suffix.lower() in ('.zip', '.plf') and not path.is_dir():
                        install_lens(path, lens_file)
                        with server.session.lock:
                            server.session.lens_package = lens_file
                        result = {'lens': 'S-R1840'}
                    else:
                        result = {'item': server.session.import_firmware(path)}
                except ValueError as exc:
                    result = {'error':str(exc)}
                except (OSError, KeyError, TypeError):
                    result = {'error':'无法导入，请检查固件目录、文件权限和剩余空间。'}
                print('FP2_IMPORT='+json.dumps(result), flush=True)
        finally:
            shutdown.set()
    threading.Thread(target=server.serve_forever,args=(.05,),daemon=True).start()
    try:
        print('FP2_PORT=' + str(server.server_address[1]), flush=True)
        server.session.start()
        threading.Thread(target=watch_parent, daemon=True).start()
        shutdown.wait()
    finally:
        server.shutdown()
        server.session.close()
        server.server_close()

if __name__ == '__main__':
    if sys.argv[1:2] == ['--prepare']:
        from firmware_bin import ORIGINAL, NAME, import_bin, verify_bin
        try:
            if len(sys.argv) == 2:
                verify_bin(ORIGINAL/NAME)
            else:
                import_bin(Path(sys.argv[2]), ORIGINAL)
        except ValueError as exc:
            print(str(exc))
            sys.exit(1)
        except OSError:
            print('请检查固件读取权限和本机剩余空间。')
            sys.exit(1)
        print('OK')
    else:
        main()
