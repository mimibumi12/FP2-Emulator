"""Capture only 1024x682 display data submitted by FP2 guest code."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from diagnose import check, HERE
from firmware import EXPECTED


def summary(r):
    fields = ('image', 'seconds', 'profile', 'sha256', 'cpu_exceptions_traced',
              'camera_faults', 'stop', 'op', 'address', 'pc', 'pcs', 'panel_irq',
              'mail', 'frames', 'geometry', 'uart_channels', 'mmc_commands',
              'mount_trace','link_trace','accepted_pc','accepted_hits','ready_timeout_hits',
              'wire','rx_image','rx_i2c','rx_pc','rx_enabled','rx_errors','icon_ram_sha256',
              'icon_media_sha256','icons_loaded','icount_shift','mounted','media_reads',
              'adc_masks','key_state','key_samples','buttons','temperature_samples','temperature_state',
              'rx_charge_raw','rx_therm_raw','ui','key_ui','sensor','frame_events','ui_calls','rsz','prevd','screen_hash')
    out = {k: r[k] for k in fields if k in r}
    out['mailbox_reads'] = list(dict.fromkeys(r.get('mbadr', [])))[:24]
    packets = r.get('dsi', [])
    out['dsi_packets_logged'] = len(packets)
    out['incomplete_payloads'] = sum(int(n) > 4*int(w) for _, n, w in packets)
    out['linux'] = [line for line in r.get('kernel_log', []) if line.startswith(
        ('Booting Linux','Linux version','Run /sbin/finit','Kernel panic','sni_ipcu')) or 'starting eudev' in line][:14]
    return out


def save_frame(frame, directory, rgba=False):
    digest = frame['sha256']
    data = (HERE / '.build' / (digest + '.raw')).read_bytes()
    if len(data) != 1024*682*2 or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Unexpected OSD sample')
    if data == data[:2] * (1024*682):
        return
    path = directory / frame['name']
    raw = path.with_suffix('.raw.gz')
    raw.write_bytes(gzip.compress(data, mtime=0))
    subprocess.run(['node', HERE/'buffer-view.cjs', raw, path.with_suffix('.png'), *(['--rgba','--black'] if rgba else [])], check=True)


def composite(front,back,target):
    def checked(plane):
        path=HERE/'.build'/(plane['sha256']+'.raw')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=plane['sha256']:
            raise ValueError('Unexpected plane hash')
        return path
    cmd=['node',HERE/'buffer-view.cjs',checked(front),target,'--black','--rgba']
    if back: cmd+=['--under',checked(back)]
    subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', choices=list(EXPECTED), default='1002')
    parser.add_argument('--seconds', type=float)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--control', action='store_true', help='Reproduce the old mailbox model')
    group.add_argument('--native',action='store_true',help='Run linked RX, eMMC and 3004 graphics')
    group.add_argument('--menu',action='store_true',help='Run 1002 with sensor timing and press the virtual MENU key once')
    parser.add_argument('--shift',type=int,choices=range(4),default=3)
    args = parser.parse_args()
    if args.menu:
        if args.image!='1002': parser.error('--menu requires the 1002 image')
        os.environ['FP2_KEYS']='2'
        profile='menu'
    elif args.native:
        os.environ['FP2_CHECK_MOUNT']='1'
        profile='inputs'
    else:
        os.environ['FP2_FAULT_LOG']='1'
        profile='scan-control' if args.control else 'scan'
    r=check(args.image,'app',profile,seconds=args.seconds if args.seconds is not None else (65 if args.menu else 25),shift=args.shift)
    directory = Path(tempfile.mkdtemp(prefix='capture-'+args.image+'-', dir=HERE/'.build'))
    (directory/'run.json').write_text(json.dumps(summary(r), indent=2)+'\n')
    seen=set()
    for frame in r.get('frames', []):
        if frame['sha256'] not in seen:
            save_frame(frame,directory,args.native or args.menu)
            seen.add(frame['sha256'])
    if args.native:
        print('Mount:',r.get('mounted'),'Graphics in guest RAM:',r['icons_loaded'],
              'Accepted replies:',r['accepted_hits'],'Ready timeouts:',r['ready_timeout_hits'])
    if args.menu and r.get('ui',{}).get('menu_table',[0])[0]:
        layers={f['name'][-5]:f for f in r['frames']}
        if '6' in layers and '7' in layers:
            composite(layers['6'],layers['7'],directory/'menu.png')
    if args.menu:
        print('Key samples',r.get('key_state'),'UI state',r.get('ui',{}).get('stack'))
    print(directory)
    print('OSD planes with variation:', len(list(directory.glob('*.png'))))
    faults = len(r['camera_faults']) if r['cpu_exceptions_traced'] else 'trace disabled'
    print('Camera CPU faults:', faults, 'Mailbox events:', len(r['mail']))


if __name__ == '__main__':
    main()
