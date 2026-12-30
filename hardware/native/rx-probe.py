"""Isolated RX candidate. No links to a host device or the main CPU."""
from firmware import ROOT
from pathlib import Path
import hashlib,struct,subprocess,tempfile,resource,re,os
here=Path(__file__).resolve().parent
image=(ROOT/'segments/2000.bin').read_bytes()
if hashlib.sha256(image).hexdigest()!='49eef35b976d194b6471705b7b6202b71c6f7d738cec2d72c5614f141b184f22':
    raise ValueError('Unexpected RX image')
assert struct.unpack_from('<I',image,len(image)-4)[0]==2**32-len(image)
def limits():
    resource.setrlimit(resource.RLIMIT_FSIZE,(4000000,4000000))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
with tempfile.TemporaryDirectory(prefix='fp2-rx-') as tmp:
    d=Path(tmp)
    (d/'core.bin').write_bytes(bytes([255])*0x60000+image)
    args=[here/'.build/rxbuild/qemu-system-rx','-M','gdbsim-r5f562n8','-bios','core.bin',
          '-nodefaults','-display','none','-serial','none','-monitor','none','-nic','none',
          '-d','in_asm,guest_errors,unimp','-D','rx.log']
    args[args.index('-monitor')+1]='stdio'
    with (d/'out').open('wb') as out, subprocess.Popen(
        args,cwd=tmp,stdin=subprocess.PIPE,stdout=out,stderr=out,preexec_fn=limits,
        env={**os.environ,'FP2_RX':'1'}) as proc:
        try:
            proc.wait(timeout=float(os.getenv('RX_SECONDS','1.2')))
        except subprocess.TimeoutExpired:
            pass
        try:
            proc.communicate(b'stop\ninfo registers\nxp /8wx 0xe5c\nxp /1hx 0x11fc\nquit\n',timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
    trace=(d/'rx.log').read_text(errors='replace')
    print('status',proc.returncode,'blocks',trace.count('IN: '),'invalid-width',trace.count('Invalid'))
    key='rx'+os.getenv('RX_VARIANT','')+os.getenv('RX_EDGE','')+('-pull' if os.getenv('RX_PULLUP') else '')
    (here/'.build'/f'{key}.log').write_text(trace)
    out=(d/'out').read_text(errors='replace')
    (here/'.build'/f'{key}-io.log').write_text(out)
    pc=re.findall(r'pc=(0x[0-9a-f]+)',out)
    print('sampled',re.findall(r'PIDR (.+)',out),'ports',re.findall('RX_PORT e (.*)',out),'peripherals',sorted(set(re.findall(r'RIIC (.*)',out))))
    print('PC',pc[-1] if pc else 'unavailable',key,'pin samples',out.count('RX_PIN'), 'SPI',len(re.findall(r'RX[RW] 8838[0-9a-f] ',out)), 'IRQ',re.findall(r'RX_ENABLED (\d+)',out))
