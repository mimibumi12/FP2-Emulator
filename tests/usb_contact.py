"""USB cable API, stock RX startup, and read-only reader access policy."""
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
from bridge import build_server
from firmware_bin import BASE
from media import make_image
import studio_sd


class USBContacts(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.server=build_server(self.folder)
        self.vm=self.server.session
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.vm.close)
        thread=threading.Thread(target=self.server.serve_forever,args=(.02,),daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def api(self,name,data=None,status=200,typ='application/json',length=None):
        host='127.0.0.1:%s'%self.server.server_port
        headers={'Origin':'http://'+host,'Content-Type':typ}
        if length is not None:
            headers['Content-Length']=str(length)
        conn=HTTPConnection(host,timeout=30)
        try:
            conn.request('GET' if data is None else 'POST','/api/'+name,data,headers)
            response=conn.getresponse()
            raw=response.read()
            self.assertEqual(response.status,status,(name,raw[:140]))
            if name.startswith('sd/photo?') and status==200:
                self.assertEqual(response.getheader('Content-Type'),'image/jpeg')
            if info:=response.getheader('X-FP2-State'):
                return json.loads(info)
            if response.getheader('Content-Type','').startswith('application/json'):
                return json.loads(raw)
            return raw
        finally:
            conn.close()

    def cable(self,port,connected,mask,reader=False):
        state=self.api('usb',json.dumps(dict(port=port,connected=connected)).encode())
        self.assertEqual(state,dict(usbPorts=mask,usbReader=reader))

    def test_contacts(self):
        for raw in (b'{',b'[]',b'{}',b' '*129,b'{"port":1,"connected":0}',
                    b'{"port":true,"connected":true}',b'{"port":3,"connected":false}',
                    b'{"port":2,"connected":true,"usbReader":true}'):
            self.api('usb',raw,400)
        self.api('usb',b'{"port":2,"connected":true}',400,'text/plain')
        self.assertEqual(self.api('display')['usbPorts'],0)
        self.cable(1,True,2)
        self.cable(2,True,3)
        self.cable(2,True,3)
        self.cable(1,False,1)
        self.assertFalse(self.api('state')['usbReader'])
        self.api('sd',status=409)

    def test_reader_policy(self):
        # Unit fixture: no guest or QEMU is running. Exercise the evidence
        # boundary with an independent test directory and disposable exFAT.
        vm=self.vm
        vm.screen=self.folder/'panel.bgra'
        vm.worker=Mock(stdin=io.BytesIO(),stdout=io.BytesIO())
        vm.worker.poll.return_value=None
        vm.pixels=b'frame'
        vm.live=True
        vm.usb=True
        card=make_image(self.folder,filename='sd.img',end=0x8000000)
        jpeg=b'\xff\xd8unit\xff\xd9'
        with studio_sd.volume(card,'r+b') as root:
            h=root.mkdir('DCIM').mkdir('100001_1').create('FP_00001.JPG')
            h.write(jpeg)
            h.close()
        mode=self.folder/'usb.mode'
        self.cable(1,True,2)
        mode.write_bytes(b'S')
        self.api('sd',status=409)
        self.cable(2,True,3)  # stale report cannot enable this new cable
        self.assertFalse(self.api('display')['usbReader'])
        for value in (b'0',b'I',b'SS',b''):
            mode.write_bytes(value)
            self.api('sd',status=409)
        mode.write_bytes(b'S')
        self.assertTrue(self.api('display')['usbReader'])
        self.cable(1,False,1,True)
        self.assertTrue(vm.usb)  # recording destination is independent
        info=self.api('sd?dir=')
        self.assertFalse(info['writable'])
        self.assertFalse(info['exports'])
        self.assertEqual(info['entries'][0]['name'],'DCIM')
        photo=self.api('sd?dir=DCIM/100001_1')['entries'][0]['photo']
        self.assertEqual(self.api('sd/photo?file='+photo),jpeg)
        self.api('sd?dir=..',status=409)
        self.api('sd',b'',409,'application/octet-stream',BASE.size)
        self.api('record',b'',409)
        self.api('photo',b'',409)
        for attr,val in [('sd_changing',True),('off',True),('sd_present',False)]:
            setattr(vm,attr,val)
            self.assertFalse(self.api('state')['usbReader'])
            setattr(vm,attr,not val)
        self.cable(2,False,0)
        self.api('sd/photo?file='+photo,status=409)
        self.cable(2,True,1)
        self.api('sd',status=409)

    def test_cold_start(self):
        # The real worker runs 1.01. No mode report is supplied by this test.
        self.api('battery',b'00',typ='text/plain')
        self.cable(1,True,2)
        self.assertEqual(self.api('display')['usbPorts'],2)
        self.api('battery',b'11',typ='text/plain')
        until=time.monotonic()+45
        while time.monotonic()<until:
            state=self.api('state')
            self.assertIn(state['state'],('starting','running'),state)
            if state.get('live') and state['state']=='running':
                break
            time.sleep(.1)
        else:
            self.fail('No live view')
        self.assertFalse(self.api('display')['usbReader'])
        host=self.vm.screen.with_name('usb.host')
        self.assertEqual(host.read_bytes(),b'\x02')
        self.assertIn(b'RX_USB AUX attached',host.with_name('rx.out').read_bytes())
        self.cable(2,True,3)
        self.assertEqual(host.read_bytes(),b'\x03')
        self.cable(2,False,2)
        self.assertEqual(host.read_bytes(),b'\x02')
        self.assertEqual(self.api('stop',b'')['usbPorts'],2)
        self.assertFalse(self.api('display')['usbReader'])
        self.cable(1,False,0)
        self.assertEqual(self.api('start',b'')['usbPorts'],0)


if __name__=='__main__':
    unittest.main()
