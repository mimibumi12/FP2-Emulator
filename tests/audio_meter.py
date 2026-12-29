"""Verify stock CINE meter pixels and DMA samples in a private session."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import threading
from urllib.error import HTTPError
from urllib.request import Request,urlopen

from native_playback import live,press,wait
from bridge import build_server


def lengths(frame):
    # Each original bar starts at x=106. Ignore peak-hold markers.
    return tuple(sum(frame[4*(1024*y+x):4*(1024*y+x)+3]==b'\xff'*3
                     for x in range(106,358)) for y in (595,611))


def check_dma(vm):
    samples=[[],[]]
    for line in vm.screen.with_name("monitor.log").read_text(errors='replace').splitlines():
        if not line.startswith("AUDIO_DMA "):
            continue
        lane,addr,first,opposite=(int(n,16) for n in line.split()[1:])
        assert lane in (0,1)
        assert 0x50504000<=addr<0x50704000 and (addr&0x3fff)==lane*0x2000
        assert (first+opposite)&0xffffffff==0
        samples[lane].append(min(first,opposite))
    assert samples==[[0x20000000,0,0x20000000],[0x08000000,0,0x08000000]],samples


def check(server):
    vm=server.session
    origin=f'http://127.0.0.1:{server.server_port}'
    def signal(value,status=200):
        req=Request(origin+'/api/audio-test',value,{'Origin':origin,'Content-Type':'text/plain'})
        try:
            with urlopen(req,timeout=5) as response:
                assert response.status==status
                assert json.load(response)['audioTest']==(value==b'1')
        except HTTPError as exc:
            assert exc.code==status,(exc.code,status)

    signal(b'1',409)
    vm.start()
    wait(vm,'STILL',live,45)
    signal(b'2',400)
    signal(b'11',400)
    assert not vm.state()['audioTest']
    press(vm,'Xii')
    def meter(i,p):
        return i['live'] and p[567*4096+200*4:567*4096+200*4+3]==b'\x22\xff\x22'
    wait(vm,'CINE silence',lambda i,p: meter(i,p) and lengths(p)==(0,0))
    signal(b'1')
    wait(vm,'stereo',lambda i,p: i['audioTest'] and meter(i,p) and lengths(p)==(168,96))
    signal(b'0')
    wait(vm,'silence',lambda i,p: not i['audioTest'] and meter(i,p) and lengths(p)==(0,0))
    signal(b'1')
    wait(vm,'stereo again',lambda i,p: meter(i,p) and lengths(p)==(168,96))
    check_dma(vm)
    vm.control('restart')
    wait(vm,'restart',lambda i,p: i['live'] and not i['audioTest'],45)
    assert not vm.screen.with_name('audio.test').exists()


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder, build_server(Path(folder)) as server:
        thread=threading.Thread(target=server.serve_forever,args=(.05,),daemon=True)
        thread.start()
        try:
            with closing(server.session):
                check(server)
        finally:
            server.shutdown()
            thread.join()
