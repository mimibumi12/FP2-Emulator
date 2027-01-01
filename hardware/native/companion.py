"""An isolated RX sidecar with a shared virtual GPIO/CSIO bus."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import time
from firmware import RX_SHA, segment

FIELDS=('request','ready','requests','sampled_requests','ready_edges','sampled_ready',
        'rx_live','spi_enabled','transactions','duplex','reads','arm_byte','sub_byte','armed','arm_seen','sub_seen','arm_received','sub_received','paired_aa')


def counts(path):
    sample=struct.unpack_from(f'<{len(FIELDS)}I',path.read_bytes())
    return {key:value for key,value in zip(FIELDS,sample) if not key.endswith('_byte')}


@contextmanager
def companion(temp, record, limit, raw=None):
    if 'LINK' not in record['models'].split():
        yield
        return
    if raw is None:
        raw=segment('2000')
    wires=temp/'wires'
    wires.write_bytes(bytes(4096))
    (temp/'rx.bin').write_bytes(b'\xff'*0x60000+raw)
    args=[Path(__file__).resolve().parent/'.build/rxbuild/qemu-system-rx',
          '-M','gdbsim-r5f562n8','-bios','rx.bin','-nodefaults','-no-user-config',
          '-display','none','-serial','none','-monitor','stdio','-nic','none',
          '-d','guest_errors','-D','rx.log']
    env=dict(os.environ,FP2_RX='1',FP2_LINK='1',RX_RIIC='1',RX_BATTERY='1',RX_STANDBY='1')
    env.pop('RX_FLASH',None)
    env.pop('RX_DATA_FLASH',None)
    env.pop('FP2_UPDATE_DISK',None)
    # Only the dedicated, locked lab has a writable code-flash device.
    if record.get('rx_flash'):
        env['RX_FLASH']=str(record['rx_flash'])
        env['FP2_UPDATE_DISK']='1'
        data=Path(record['rx_flash']).with_name('rx-data.img')
        if data.exists():
            env['RX_DATA_FLASH']=str(data)
    if 'INPUTS' in record['models'].split():
        env['FP2_INPUTS']='1'
    with (temp/'rx.out').open('wb') as out, subprocess.Popen(
        args,cwd=temp,stdin=subprocess.PIPE,stdout=out,stderr=out,
        env=env,preexec_fn=limit) as rx:
        try:
            deadline=time.monotonic()+3
            while not counts(wires)['rx_live']:
                if rx.poll() is not None or time.monotonic()>deadline:
                    raise RuntimeError('RX board failed to start')
                time.sleep(0.01)
            yield rx
        finally:
            try:
                rx.communicate(b'stop\ninfo registers\nxp /1wx 0xe70\nxp /1hx 0x11fc\nquit\n', timeout=2)
            except subprocess.TimeoutExpired:
                rx.kill()
                rx.wait()
                raise
        if rx.returncode:
            raise RuntimeError('RX board exited with status '+str(rx.returncode))
    text=(temp/'rx.out').read_text(errors='replace')
    record['wire']=counts(wires)
    record['rx_spi']=re.findall(r'RX([WR] 883[89].*)',text)[:36]
    record['rx_pd']=re.findall(r'RX_PD (.+)',text)[:24]
    record['rx_pins']=re.findall(r'PIDR (.+)',text)
    record['rx_ports']=re.findall(r'RX_PORT (.+)',text)
    record['rx_image']=hashlib.sha256(raw).hexdigest()
    for addr,label in [('e70','rx_charge_raw'),('11fc','rx_therm_raw')]:
        value=re.search(r'(?m)^0*'+addr+r':\s+0x([0-9a-f]+)',text)
        if value: record[label]=int(value[1],16)
    record['rx_enabled']=re.findall(r'RX_ENABLED (\d+)',text)
    record['rx_errors']=[s for s in bytes.fromhex(''.join(re.findall(r'RX_CONSOLE ([a-f0-9]{2})',text))).decode(errors="replace").splitlines() if re.search(r'error|failure|timeout',s,re.I) and not re.search('key|pass|serial',s,re.I)][:5]
    record['rx_pc']=re.findall(r'pc=(0x[0-9a-f]+)',text)
    record['rx_i2c']=sorted(set(re.findall(r'RIIC ([a-f0-9]+ [RW])',text)))
