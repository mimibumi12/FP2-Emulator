from pathlib import Path
import shutil,zipfile,subprocess as sp,os,plistlib,sys,re,concurrent.futures
root=Path(__file__).resolve().parents[2]
stage=root/'.local/checks/fieldpack'
assets=stage.parent/'packed.zwcrqG'
public='--public' in sys.argv[2:]
studio=public or '--studio' in sys.argv[2:]
dest=stage/sys.argv[1]/'FP2 Studio'
merged='--native' in sys.argv[2:] and not studio
app=dest/('FP2 9x8.app' if merged else 'FP2 Studio.app')
C=app/'Contents'
M=C/'MacOS'
F=C/'Frameworks'
R=C/'Resources'
L=R/'Licenses'
T=R/'Runtime'
N=T/'hardware/native'
nat=root/'hardware/native'
src=nat/'.build'
site=nat/'.venv/lib/python3.13/site-packages'
brew=Path('/opt/homebrew/opt')
py=brew/'python@3.13/Frameworks/Python.framework/Versions/3.13'
std=py/'lib/python3.13'
def run(*cmd):sp.run(cmd,check=True,stdout=sp.DEVNULL)
def cp(s,d):
 d.parent.mkdir(exist_ok=True,parents=True)
 shutil.copyfile(s,d)
def change(s,d,pairs):
 text=s.read_text()
 for a,b in pairs:
  assert a in text,a
  text=text.replace(a,b)
 d.write_text(text)
for p in (M,F,L,N):p.mkdir(parents=True,exist_ok=False)
original=root/'.local/checks/Studio.template/Contents'
for source,output in [('build.sh','Info.plist'),('app/Icon.swift','Resources/Studio.icns')]:
 if not (original/output).is_file() or (root/source).stat().st_mtime_ns>(original/output).stat().st_mtime_ns:
  run('sh',root/'build.sh','--prepare')
  break
cp(original/'Resources/Studio.icns',R/'Studio.icns')
info=plistlib.loads((original/'Info.plist').read_bytes())
info.update(LSMinimumSystemVersion='15.0',CFBundleIdentifier='local.fp2.studio.preview')
if merged:
 info.update(CFBundleIdentifier='local.fp2.studio.native3290',CFBundleName='FP2 9x8')
(C/'Info.plist').write_bytes(plistlib.dumps(info))
viewer=dest.parent/'Viewer.swift'
change(root/'app/Viewer.swift',viewer,[
 ('Bundle.main.bundleURL.deletingLastPathComponent()', 'Bundle.main.resourceURL!.appendingPathComponent("Runtime", isDirectory:true)'),
 ('base.appendingPathComponent("src/launcher.py")','base.appendingPathComponent("launcher.py")'),
 ('base.appendingPathComponent("hardware/native/.venv/bin/python")','Bundle.main.executableURL!.deletingLastPathComponent().appendingPathComponent("studio-python")'),
 ('无法连接本地模拟器。请检查 bridge.py、模型和原厂固件目录是否完整。','无法启动本地模拟器。请重新完整解压 FP2 Studio。')])
if merged:
 viewer.write_text(viewer.read_text().replace('Studio/1002/" + (lab ? folder : "") + volume','Studio/1002/Native3290/" + volume').replace('FP2 · 相机模拟器','FP2 · 9:8'))
compiler=sp.Popen(['swiftc','-O','-parse-as-library',viewer,'-o',M/'FP2Studio'])
for name in ('model.glb','bp91.png','bp91-back.png','power.png','controls.wav'):
 cp(root/'assets'/name,T/'assets'/name)
for f in (root/'web').rglob('*'):
 if f.is_file() and not f.name.startswith('.'):cp(f,T/f.relative_to(root))
if public:
 import hashlib
 source=stage/'unicorn-2.1.4.tar.gz'
 assert hashlib.sha256(source.read_bytes()).hexdigest()=='00567a70e323f749b419cd86bee4f9115beab7ebba32194581c090cbb7c59cff'
 cp(source,L/source.name)
 cp(site/'unicorn-2.1.4.dist-info/METADATA',L/'Unicorn.txt')
 cp(root/'lens/S-R1840.glb',T/'lens/S-R1840.glb')
 for mod in ('lens_device.py','sr1840.py','sr1840_runtime.py'):
  cp(nat/mod,N/mod)
 for f in (site/'unicorn').rglob('*.py'):
  cp(f,T/f.relative_to(site))
 cp(site/'unicorn/lib/libunicorn.2.dylib',F/'libunicorn.2.dylib')
 # Only load the signed library inside this app, even if the user has a different installation.
 binding=T/'unicorn/unicorn_py3/unicorn.py'
 change(binding,binding,[("    lib = __attempt_load(lib_name) or __attempt_load('libunicorn.so')",
                          "    lib = _load_lib(Path(__file__).resolve().parents[4] / 'Frameworks', lib_name)")])
if studio:
 flags=[('STUDIO_140 = False','STUDIO_140 = True')]
 if not public:
  flags.append(("session.camera_card=ORIGINAL/NAME","session.camera_card=Path(__file__).resolve().parents[1]/'FP2-3290-Native.fp2sim'"))
 change(root/'src/launcher.py',T/'launcher.py',flags)
 cp(root/'tools/native_still/native_sd.py',N/'native_sd.py')
elif merged:
 change(root/'src/launcher.py',T/'launcher.py',[('NATIVE_EDITION = False','NATIVE_EDITION = True')])
 cp(root/'tools/native_still/native_sd.py',N/'native_sd.py')
 html=T/'web/index.html'
 text=html.read_text().replace('拍摄位置跟随相机的 SYSTEM → 记录存储。SD 卡和内部存储独立保存，机内删除和格式化会在重启后保留，电脑上的原件不变。','STILL 请使用全幅 JPEG 和 SD 卡。本机预览保留导出的照片副本。')
 text=text.replace('内置存储需重启载入。机内仅显示视频封面，播放录像请用本机预览。','录像由本机保存，请用本机预览播放。')
 text=text.replace('支持的原厂完整包为 <span id="supportedBins">FP2_V101.BIN</span>。镜头可导入 S-R1840V020.zip 或 4016V020.plf。同版测试副本可选 segments 目录、主程序 01_main.bin 或图标目录 resources/3004。','合并版从 <span id="supportedBins">FP2_V101.BIN</span> 启动。请在相机 SYSTEM → 固件更新 → 相机中升级。')
 html.write_text(text)
else:
 cp(root/'src/launcher.py',T/'launcher.py')
cp(root/'src/studio_image.py',T/'studio_image.py')
cp(root/'src/studio_sd.py',T/'studio_sd.py')
change(root/'src/bridge.py',T/'bridge.py',[('ROOT = SRC.parent','ROOT = SRC'),("NATIVE / '.venv/bin/python'","sys.executable")])
change(root/'src/qr_image.py',T/'qr_image.py',[("Path(__file__).resolve().parents[1]/'hardware/native/.build/qr-image'","Path(__file__).resolve().parents[2]/'MacOS/qr-image'")])
change(root/'src/studio_card.py',T/'studio_card.py',[
 ("shutil.which('ffmpeg',path='/opt/homebrew/bin:/usr/local/bin:/usr/bin')","str(Path(__file__).resolve().parents[2]/'MacOS/ffmpeg')"),
 ("'libx264','-tune','zerolatency','-threads','2','-preset','ultrafast','-crf','18'","'h264_videotoolbox','-allow_sw','1','-realtime','1','-b:v','1M'")])
for mod in ('sd_exchange.py','sd_package.py','coldchain.py','system_disk.py','update_media.py'):cp(nat/mod,N/mod)
cp(nat/'media_journal.py',N/'media_journal.py')
cp(nat/'settings.py',N/'settings.py')
cp(nat/'firmware_store.py',N/'firmware_store.py')
# Standalone Studio has no analysis tree or fallback to extracted files.
firmware=(nat/'firmware.py').read_text()
(N/'firmware.py').write_text(firmware[:firmware.index('PROJECT=')] +
                            'DEFAULT=ROOT=ORIGINAL\n' + firmware[firmware.index('EXPECTED='):])
change(nat/'firmware_bin.py',N/'firmware_bin.py',[
 ("Path(__file__).resolve().parent/'.build/fp2-bin.dylib'","Path(__file__).resolve().parents[4]/'Frameworks/fp2-bin.dylib'")])
run('cc','-O3','-Wall','-Wextra','-dynamiclib',nat/'firmware_bin.c','-o',F/'fp2-bin.dylib')
change(nat/'companion.py',N/'companion.py',[("Path(__file__).resolve().parent/'.build/rxbuild/qemu-system-rx'","Path(__file__).resolve().parents[4]/'MacOS/qemu-system-rx'")])
change(nat/'media.py',N/'media.py',[("Path(__file__).resolve().parent/'.build/icon-decode'","Path(__file__).resolve().parents[4]/'MacOS/icon-decode'")])
change(nat/'diagnose.py',N/'diagnose.py',[("HERE / '.build/qbuild/qemu-system-aarch64'","HERE.parents[3]/'MacOS/qemu-system-aarch64'"),("HERE/'.build'/","temp/")])
for f in (site/'FATtools').rglob('*.py'):cp(f,T/f.relative_to(site))
change(site/'FATtools/mkfat.py',T/'FATtools/mkfat.py',[("if pref_enc == 'UTF-8':","if pref_enc.upper() == 'UTF-8':")])
cp(site/'hexdump.py' ,T/'hexdump.py')
with zipfile.ZipFile(R/'python313.zip','x') as z:
 for f in sorted(std.rglob('*.py')):
  p=f.relative_to(std)
  if set(p.parts)&set('test tests idlelib ensurepip site-packages tkinter turtledemo venv pydoc_data'.split()) or p.name.startswith('_sysconfigdata'): continue
  z.write(f,str(p))
for f in (std/'lib-dynload').glob('*.so'):
 name=f.name.split('.')[0]
 if 'test' in name or name.startswith(('xx','_xx')) or name in ('_ssl','_hashlib','_sqlite3','_lzma','_decimal','_dbm','_curses','_curses_panel','readline'):continue
 cp(f,F/f.name)
cp(py/'Python',F/'libpython3.13.dylib')
for p in ['glib/lib/libglib-2.0.0.dylib','gettext/lib/libintl.8.dylib','pcre2/lib/libpcre2-8.0.dylib']:cp(brew/p,F/Path(p).name)
for f in [src/'qbuild/qemu-system-aarch64',src/'rxbuild/qemu-system-rx',src/'icon-decode',src/'qr-image',src/'studio-image',assets/'studio-python',assets/'ffmpeg-9.0.2/ffmpeg']:cp(f,M/f.name)
for f,d in [(brew/'python@3.13/LICENSE','Python.txt'),(brew/'glib/LGPL-2.1-or-later.txt','LGPL-2.1.txt'),(brew/'gettext/COPYING','GPL-3.txt'),(brew/'pcre2/LICENCE.md','PCRE2.txt'),(src/'qemu-10.2.0/COPYING','GPL-2.txt'),(src/'qemu-10.2.0/LICENSE','QEMU.txt'),(assets/'ffmpeg-9.0.2/COPYING.LGPLv2.1','FFmpeg.txt'),(site/'fattools-1.1.23.dist-info/METADATA','FATtools.txt'),(site/'hexdump-3.3.dist-info/METADATA','hexdump.txt')]:cp(f,L/d)
# Include the exact board source used for this build, including RX instruction
# emulation and the two local flash arrays. No firmware data goes in the app.
run(sys.executable,root/'tools/release/qemu_sources.py',L/'qemu-10.2.0-fp2.tar.xz')
for name in ['ffmpeg-9.0.2.tar.xz','build-ffmpeg.sh','build-qemu.sh','Credits.txt']:
 cp((assets if name.endswith('.tar.xz') else root/'tools/packaging')/name,L/name)
if merged or studio:
 still=root/'tools/native_still'
 merged_lab=root/'archive/experiments/merged_3290'
 if public:
  cp(root/'tools/release/公开版说明.txt',dest/'使用说明.txt')
 else:
  cp((root/'archive/experiments/studio140' if studio else merged_lab)/'使用说明.txt',dest/'使用说明.txt')
  fixture=root/'.local/fixtures/FP2-3290-Native/FP2-3290-Native.fp2sim'
  if studio:
   import hashlib
   assert hashlib.sha256(fixture.read_bytes()).hexdigest()=='9f2010feadfed8c341b0202a6211d3c767423389c3b30ea9cc84463ce3a464fc'
  cp(fixture,(R if studio else dest)/fixture.name)
 cp(src/'native-update-qemu-system-aarch64',M/'native-update-qemu-system-aarch64')
 for f in [*still.glob('*.inc'),still/'board.patch',*([] if public else merged_lab.glob('*.py'))]:
  cp(f,L/'native_still'/f.name)
 jpeg=brew/'jpeg-turbo'
 for f in [jpeg/'LICENSE.md',next((jpeg/'share/doc').glob('*/README.ijg'))]:
  cp(f,L/'jpeg-turbo'/f.name)
if merged:
 # Retain the CINE recorder and its cover. No Swift still encoder in this build.
 swift=(root/'app/studio_image.swift').read_text()
 left=swift.index('    if action == "jpeg" {')
 right=swift.index('    let ctx = surface(1920,1080)',left)
 swift=swift[:left]+'    guard action != "jpeg" else { fail("请使用机身快门。") }\n'+swift[right:]
 source=dest.parent/'video-preview.swift'
 source.write_text(swift)
 run('swiftc','-O',source,'-o',M/'studio-image')
elif not studio:
 cp(root/'archive/experiments/release3290/说明.txt',dest/'使用说明.txt')
 cp(root/'archive/experiments/release3290/升级测试.command',dest/'升级测试.command')
 (dest/'升级测试.command').chmod(0o755)
cp(src/'cold-qemu-system-aarch64',M/'cold-qemu-system-aarch64')
cp(src/'update-qemu-system-aarch64',M/'update-qemu-system-aarch64')
for name in ('cold-qemu.patch','cold-build.py','update-qemu.patch','update-build.py','im_raw.inc'):
 cp(nat/name,L/name)
assert compiler.wait()==0
def fix(f):
 f.chmod(0o755)
 if 'qemu-' in f.name:
  run('strip','-S','-x',f)
  data=f.read_bytes()
  for project in (root, root.parent):
   old=os.fsencode(project)
   data=data.replace(old,b'/build/fp2'.ljust(len(old),b'_'))
  f.write_bytes(data)
 cmd=['install_name_tool']
 if f.suffix=='.dylib':cmd+=['-id','@loader_path/'+f.name]
 for l in sp.check_output(['otool','-L',f],text=True).splitlines()[1:]:
  path=l.strip().split(' (compatibility')[0]
  if path.startswith(('/System/','/usr/lib/')):continue
  name='libpython3.13.dylib' if path.endswith('/Python') else Path(path).name
  if name==f.name:continue
  assert (F/name).exists(),(f,path)
  cmd+=['-change',path,'@loader_path/'+os.path.relpath(F/name,f.parent)]
 if len(cmd)>1:run(*cmd,f)
 # Sign the main executable with the bundle after all helpers are finished.
 if f.name!='FP2Studio':run('codesign','--force','-s','-',f)
with concurrent.futures.ThreadPoolExecutor(6) as pool:list(pool.map(fix,[*F.iterdir(),*M.iterdir()]))
run('codesign','--force','-s','-',app)
run('codesign','--verify','--deep','--strict','--verbose=2',app)
print(app,flush=True)
