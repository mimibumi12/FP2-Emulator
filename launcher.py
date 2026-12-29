"""Own one private loopback viewer and stop both QEMU processes on window exit."""
import signal
import sys
import threading
import json
from pathlib import Path
from bridge import build_server

def main():
    profile = Path.home()/'Library'/'Application Support'/'FP2 Studio'/'1002'
    server = build_server(profile,chart=True)
    shutdown = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *args: shutdown.set())
    def watch_parent():
        # The native application owns the other end of this pipe.
        try:
            for line in sys.stdin.buffer:
                try:
                    # The Mac chooser is the sole writer to this private pipe.
                    path = Path(json.loads(line)['import'])
                    if not path.is_absolute():
                        raise ValueError('请选择本地固件。')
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
    main()
