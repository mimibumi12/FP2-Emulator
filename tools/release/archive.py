"""Archive a signed --public build only, without firmware or user profiles."""
import hashlib
import plistlib
import subprocess
import sys
import zipfile
from pathlib import Path


def archive(stage, out):
    base = stage.resolve() / 'FP2 Studio'
    app = base / 'FP2 Studio.app'
    contents = app / 'Contents'
    info = plistlib.loads((contents / 'Info.plist').read_bytes())
    assert info['CFBundleShortVersionString'] == '1.6.0'
    assert info['CFBundleVersion'] == '7'
    assert info['LSMinimumSystemVersion'] == '15.0'
    launcher = (contents / 'Resources/Runtime/launcher.py').read_text()
    assert 'STUDIO_140 = True' in launcher and 'session.camera_card=ORIGINAL/NAME' in launcher
    assert (base/'使用说明.txt').read_bytes() == Path(__file__).with_name('公开版说明.txt').read_bytes()
    subprocess.run(['codesign','--verify','--deep','--strict',app],check=True)
    for name in ('Frameworks/libunicorn.2.dylib','Resources/Runtime/lens/S-R1840.glb',
                 'Resources/Runtime/hardware/native/lens_device.py','Resources/Licenses/unicorn-2.1.4.tar.gz'):
        assert (contents/name).is_file(), name
    blocked = {'.plf','.bin','.img','.fp2sim','.cpio','.dtb','.raw','.key','.pem','.settings',
               '.pyc','.log','.mov','.jpg','.dng','.lock','.step'}
    files = sorted(base.rglob('*'))
    for f in files:
        if f.suffix.lower()=='.zip':
            assert f==contents/'Resources/python313.zip', f
        assert not f.is_symlink() and f.name != '.DS_Store', f
        assert f.suffix.lower() not in blocked and 'segments' not in f.parts, f
    out.mkdir(parents=True,exist_ok=False)
    package = out / 'FP2-Studio-1.6.0-Mac-Apple-Silicon.zip'
    with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in files:
            z.write(f,f.relative_to(base.parent))
    with zipfile.ZipFile(package) as z:
        assert z.testzip() is None and len(z.namelist()) == len(files)
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    (out/'SHA256SUMS.txt').write_text(f'{digest}  {package.name}\n')
    print(package,package.stat().st_size,digest)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run with assertions enabled')
    archive(Path(sys.argv[1]),Path(sys.argv[2]))
