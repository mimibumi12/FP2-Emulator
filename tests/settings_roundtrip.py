"""Optional cold-boot persistence test, isolated from all Studio profiles."""
from contextlib import closing
from pathlib import Path
import hashlib
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
from bridge import Session
from settings import NAME, decode


def wait(vm,target,deadline=8):
    end=time.monotonic()+deadline
    last=None
    digest=''
    while time.monotonic()<end:
        info=vm.state(after=last)
        assert info['state'] not in ('error','stopped') and not info.get('warning'),info
        if info['frame']!=last and info['frame']:
            last,data=vm.frame()
            digest=hashlib.sha256(data).hexdigest()
            if target is None or digest.startswith(target):
                return digest
        else:
            last=info['frame']
    raise TimeoutError((target,digest))


def run(profile,groups):
    with closing(Session(profile)) as vm:
        vm.start()
        wait(vm,None,45)
        for keys,target in groups:
            if '--batch' in sys.argv:
                assert vm.key(keys.encode())==204
            else:
                for key in keys:
                    assert vm.key(key.encode())==204
                    time.sleep(0.46)
            digest=wait(vm,target)
            print(keys,digest[:12],flush=True)
    data=decode((profile/NAME).read_bytes())
    assert data is not None
    return digest,data


def check():
    with tempfile.TemporaryDirectory(prefix='fp2-test-profile-') as td:
        p=Path(td)
        _,a=run(p,[('mlddoouro','1b1a38c505')])
        assert a[0x332c]==1   # 中文
        unit,b=run(p,[('m','bdbab4f34c'),('lddododo','61828a571e')])
        assert b[0x3318]==1  # 英尺
        _,c=run(p,[('mdolo','ccb173a900')])
        assert c[0x2e30]==2  # 光圈优先
        color,d=run(p,[('m','348c725af5'),('rrdouo','73865d754d')])
        assert d[0x2c4c]==1  # RICH
        assert run(p,[('mlddod',unit)])==(unit,d)
        assert run(p,[('mrrd',color)])==(color,d)
        print('Cold restore OK',flush=True)

if __name__=='__main__':
    check()
