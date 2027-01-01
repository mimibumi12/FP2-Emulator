"""Host queue protocol tests only. No simulated photos or firmware state."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import sys
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from bridge import Session, CardError


class ShutterAck(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)
        camera=self.camera=Session(path/'profile',native_sd=True)
        self.addCleanup(camera.close)
        camera.screen=path/'panel.bgra'
        self.ack=path/'studio.ack'
        self.ack.write_bytes(bytes(4))
        camera._refresh=Mock()
        self.sent=Event()
        def send(data):
            self.assertEqual(data,b's')
            self.sent.set()
            return 1
        camera.worker=Mock()
        camera.worker.poll.return_value=None
        camera.worker.stdin.write.side_effect=send
        self.addCleanup(setattr,camera,'worker',None)

    def test_release_waits_for_this_press(self):
        self.camera.submitted=1
        with ThreadPoolExecutor(max_workers=1) as pool:
            result=pool.submit(self.camera.capture,'photo')
            self.assertTrue(self.sent.wait(1))
            self.ack.write_bytes((1).to_bytes(4,'little'))
            with self.assertRaises(TimeoutError):
                result.result(timeout=.05)
            self.ack.write_bytes((2).to_bytes(4,'little'))
            self.assertEqual(result.result(timeout=1),dict(recording=False))

    def test_reboot_does_not_ack_an_old_key(self):
        with ThreadPoolExecutor(max_workers=1) as pool:
            result=pool.submit(self.camera.capture,'photo')
            self.assertTrue(self.sent.wait(1))
            with self.camera.lock:
                self.camera.screen=None
            with self.assertRaises(CardError):
                result.result(timeout=1)

    def test_stopped_worker(self):
        self.camera.worker.poll.return_value=24
        with self.assertRaises(CardError):
            self.camera.capture('photo')
        self.assertFalse(self.sent.is_set())


if __name__=='__main__':
    unittest.main()
