"""Own one private loopback viewer and stop both QEMU processes on window exit."""
import os
import signal
import sys
import threading
import json
from pathlib import Path
from bridge import build_server

def main():
    profile = Path.home()/'Library'/'Application Support'/'FP2 Studio'/'1002'
    from firmware_bin import ORIGINAL, NAME, verify_bin
    os.environ['FP2_STUDIO_BIN'] = '1'
    server = build_server(profile,chart=True)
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
                    else:
                        result = {'item': server.session.import_firmware(path)}
                except ValueError as exc:
                    result = {'error':str(exc)}
                except (OSError, KeyError, TypeError):
                    result = {'error':'无法导入，请检查固件目录、文件权限和剩余空间。'}
                print('FP2_IMPORT='+json.dumps(result), flush=True)
        finally:
            shutdown.set()
    worker = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
    worker.start()
    threading.Thread(target=watch_parent, daemon=True).start()
    try:
        print('FP2_PORT=' + str(server.server_address[1]), flush=True)
        server.session.start()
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
