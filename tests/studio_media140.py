"""Isolated guest-media import, collision handling and read-only export."""
from pathlib import Path
import sys, tempfile
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'src'),str(root/'hardware/native'),str(root/'tools/native_still')]
from media import make_image, _populate
from native_sd import Observer
from update_media import USER, USER_SIZE, TABLE_LBA, _copy_volume

def check(temp,internal):
    src=temp/'initial'
    rel=Path('DCIM/260101_0/FP_00001.JPG')
    (src/rel.parent).mkdir(parents=True)
    reference=(root/'archive/results/合并版3290/圆环/FP_00001.JPG').read_bytes()
    (src/rel).write_bytes(reference)
    v=make_image(temp,filename='sd.img',end=TABLE_LBA if internal else 0x8000000)
    _populate(v,src)
    if internal:
        with (temp/'internal.img').open('xb') as out,v.open('rb') as disk:
            out.truncate(USER+USER_SIZE)
            _copy_volume(disk,out)
    dest=temp/'export'
    (dest/rel.parent).mkdir(parents=True)
    (dest/rel).write_bytes(b'earlier photo')
    observer=Observer(temp,dest,internal=internal)
    st=observer.path.stat()
    for _ in range(2):
        Observer(temp,dest,internal=internal).poll(force=True)
        assert (dest/rel).read_bytes()==b'earlier photo'
        files=list(dest.rglob('*.JPG'))
        assert len(files)==2 and any(p.read_bytes()==reference for p in files)
        assert observer.path.stat().st_mtime_ns==st.st_mtime_ns
    print('PASS',observer.path.name,'collision preserved, MPF byte identical, unchanged backing')

for internal in (True,False):
    with tempfile.TemporaryDirectory() as home:
        check(Path(home),internal)
