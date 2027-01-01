"""Run the selected camera images. Unknown MMIO terminates the run."""
from pathlib import Path
import argparse
import time
from contextlib import contextmanager, nullcontext
import hashlib
import json
import os
import re
import resource
import struct
import subprocess
import tempfile
from firmware import EXPECTED, ROOT, parts
from companion import companion

HERE = Path(__file__).resolve().parent
QEMU = HERE / '.build/qbuild/qemu-system-aarch64'
PROFILES = {
    'minimal': ('fp2-diag', ''),
    'one-gic': ('fp2-gic', ''),
    'counter': ('fp2-quad', 'SMP FPU MISC'),
    'clock': ('fp2-quad', 'SMP FPU MISC CLOCK'),
    'timers': ('fp2-quad', 'SMP FPU MISC CLOCK PLL GATES CLKSEL'),
    'pwm': ('fp2-quad', 'SMP FPU MISC CLOCK PLL GATES CLKSEL TIMER'),
    'display': ('fp2-quad', 'SMP FPU MISC CLOCK PLL GATES CLKSEL TIMER PWM'),
    'emmc-reset': ('fp2-quad', 'SMP FPU MISC CLOCK PLL GATES CLKSEL TIMER PWM DISPLAY'),
    'emmc-host': ('fp2-quad', 'SMP FPU MISC CLOCK PLL GATES CLKSEL TIMER PWM DISPLAY EMRESET'),
    'noc': ('fp2-quad', 'SMP FPU MISC CLOCK PLL GATES CLKSEL TIMER PWM DISPLAY EMRESET SDHCI'),
}
PROFILES['fabric'] = ('fp2-quad', PROFILES['noc'][1] + ' FABRIC')

PROFILES['tick'] = ('fp2-quad', PROFILES['fabric'][1] + ' TICK')
PROFILES['scheduler'] = ('fp2-quad', PROFILES['tick'][1] + ' HANDOFF')
PROFILES['linux'] = ('fp2-quad', PROFILES['fabric'][1] + ' LINUX LINUX_ONLY')
PROFILES['dual'] = ('fp2-quad', PROFILES['scheduler'][1] + ' LINUX')

PROFILES['shared'] = ('fp2-quad', PROFILES['linux'][1]+' IPC')
PROFILES['joint'] = ('fp2-quad', PROFILES['dual'][1]+' IPC')
PROFILES['paced'] = ('fp2-quad', PROFILES['scheduler'][1]+' PACED')

PROFILES['parallel'] = ('fp2-quad', PROFILES['joint'][1]+' MT')
PROFILES['lockstep'] = ('fp2-quad', PROFILES['joint'][1]+' PACED')

PROFILES['panel'] = ('fp2-quad', PROFILES['lockstep'][1]+' PANEL')
PROFILES['screen'] = ('fp2-quad', PROFILES['paced'][1]+' PANEL')

PROFILES['copy'] = ('fp2-quad', PROFILES['screen'][1]+' COPY')
PROFILES['coupled'] = ('fp2-quad', PROFILES['panel'][1]+' COPY')
PROFILES['concurrent'] = ('fp2-quad', PROFILES['parallel'][1]+' PANEL COPY')

PROFILES['bus'] = ('fp2-quad', PROFILES['copy'][1]+' I2C')
PROFILES['system'] = ('fp2-quad', PROFILES['coupled'][1]+' I2C USB')
PROFILES['async'] = ('fp2-quad', PROFILES['concurrent'][1]+' I2C USB')

PROFILES['imaging'] = ('fp2-quad', PROFILES['bus'][1]+' IMAGING')
PROFILES['camera'] = ('fp2-quad', PROFILES['system'][1]+' IMAGING')

PROFILES['media'] = ('fp2-quad', PROFILES['imaging'][1]+' SLOTS')
PROFILES['combined'] = ('fp2-quad', PROFILES['camera'][1]+' SLOTS')
PROFILES['multi'] = ('fp2-quad', PROFILES['async'][1]+' IMAGING SLOTS')

PROFILES['sensor'] = ('fp2-quad', PROFILES['media'][1]+' SG')
PROFILES['sg-dual'] = ('fp2-quad', PROFILES['combined'][1]+' SG')
PROFILES['sg-multi'] = ('fp2-quad', PROFILES['multi'][1]+' SG')

PROFILES['full'] = ('fp2-quad', PROFILES['sg-multi'][1]+' UART')
PROFILES['full-paced'] = ('fp2-quad', PROFILES['sg-dual'][1]+' UART')
PROFILES['aux'] = ('fp2-quad', PROFILES['sensor'][1]+' UART AUX')

PROFILES['mail'] = ('fp2-quad', PROFILES['full'][1]+' MAIL')
PROFILES['mail-paced'] = ('fp2-quad', PROFILES['full-paced'][1]+' MAIL')

PROFILES['graphics'] = ('fp2-quad', PROFILES['mail'][1]+' AUX')
PROFILES['graphics-paced'] = ('fp2-quad', PROFILES['mail-paced'][1]+' AUX')
PROFILES['serial'] = ('fp2-quad', PROFILES['mail'][1].replace(' MT',''))

PROFILES['storage'] = ('fp2-quad', PROFILES['mail-paced'][1]+' MEDIA')
PROFILES['storage-mt'] = ('fp2-quad', PROFILES['mail'][1]+' MEDIA')

PROFILES['frames'] = ('fp2-quad', PROFILES['storage-mt'][1]+' FRAMES')
PROFILES['frames-paced'] = ('fp2-quad', PROFILES['storage'][1]+' FRAMES')
PROFILES['aux-frames'] = ('fp2-quad', PROFILES['graphics'][1]+' MEDIA FRAMES')
PROFILES['dsi'] = ('fp2-quad', PROFILES['frames'][1]+' DSI')
PROFILES['dsi-paced'] = ('fp2-quad', PROFILES['frames-paced'][1]+' DSI')
PROFILES['wide'] = ('fp2-quad', PROFILES['dsi'][1]+' WIDE')
PROFILES['wide-paced'] = ('fp2-quad', PROFILES['dsi-paced'][1]+' WIDE')
PROFILES['scan'] = ('fp2-quad', PROFILES['dsi'][1]+' SCAN')
PROFILES['scan-paced'] = ('fp2-quad', PROFILES['dsi-paced'][1]+' SCAN')
PROFILES['embedded'] = ('fp2-quad', PROFILES['wide'][1]+' MMC')
PROFILES['embedded-paced'] = ('fp2-quad', PROFILES['wide-paced'][1]+' MMC')
PROFILES['phys'] = ('fp2-quad', PROFILES['embedded'][1]+' PHY SCAN')
PROFILES['phys-paced'] = ('fp2-quad', PROFILES['embedded-paced'][1]+' PHY SCAN')
PROFILES['volume'] = ('fp2-quad', PROFILES['phys'][1]+' EXFAT')
PROFILES['volume-paced'] = ('fp2-quad', PROFILES['phys-paced'][1]+' EXFAT')
PROFILES['linked'] = ('fp2-quad', PROFILES['volume'][1]+' LINK')
PROFILES['linked-paced'] = ('fp2-quad', PROFILES['volume-paced'][1]+' LINK')
PROFILES['native'] = ('fp2-quad', PROFILES['linked-paced'][1]+' ICONS')
PROFILES['inputs'] = ('fp2-quad', PROFILES['native'][1]+' INPUTS')
PROFILES['panel-test'] = ('fp2-quad', PROFILES['inputs'][1]+' REFRESH')
PROFILES['camera-test'] = ('fp2-quad', PROFILES['panel-test'][1]+' SENSOR')
PROFILES['frame-test'] = ('fp2-quad', PROFILES['camera-test'][1]+' BOUNDARY')
PROFILES['slow-test'] = ('fp2-quad',PROFILES['frame-test'][1]+' SYNC30')
PROFILES['preview'] = ('fp2-quad',PROFILES['frame-test'][1]+' DUAL_RATE')
PROFILES['receiver'] = ('fp2-quad',PROFILES['preview'][1]+' IMGRX')
PROFILES['optic'] = ('fp2-quad',PROFILES['receiver'][1]+' LDC')
PROFILES['senclock'] = ('fp2-quad',PROFILES['optic'][1]+' SENTOP')
PROFILES['processing'] = ('fp2-quad',PROFILES['senclock'][1]+' AUX DCE')
PROFILES['slot-test'] = ('fp2-quad', PROFILES['processing'][1]+' PIPE')
PROFILES['menu'] = ('fp2-quad',PROFILES['slot-test'][1]+' EMPTY_SLOTS')
PROFILES['icons-only'] = ('fp2-quad', PROFILES['volume-paced'][1]+' ICONS')
PROFILES['coupled-media'] = ('fp2-quad', PROFILES['linked'][1].replace(' MT',''))
PROFILES['scan-control'] = ('fp2-quad', PROFILES['scan'][1]+' OLD_MAIL')
PROFILES['mail-control'] = ('fp2-quad', PROFILES['mail'][1]+' OLD_MAIL')

def printk_records(ram):
    """Read complete contiguous 4.19 printk records, not static kernel strings."""
    pos=ram.find(b'Booting Linux on physical CPU 0x0000000003 [')-16
    logs=[]
    while 0<=pos<len(ram)-16:
        record_len, text_len=struct.unpack_from('<HH',ram,pos+8)
        if not 16<=record_len<=4096 or text_len>record_len-16:
            break
        logs.append(ram[pos+16:pos+16+text_len].decode(errors='replace'))
        pos+=record_len
    return logs

def limit():
    # Persistent eMMC writes may target the private area near the end of
    # the sparse 64 GiB lab file. Keep the normal diagnostic limit elsewhere.
    maximum=((64<<30)+(8<<20)) if os.getenv('FP2_SYSTEM_DISK') else (32<<20)
    if os.getenv('FP2_NATIVE_SD') and os.getenv('FP2_STUDIO_256')=='1':
        from media import STUDIO_SD_SIZE
        maximum=STUDIO_SD_SIZE
    resource.setrlimit(resource.RLIMIT_FSIZE,(maximum,maximum))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))

@contextmanager
def desktop_panel(temp,enabled):
    if not enabled:
        yield None
        return
    (temp/'input').touch(mode=0o600,exist_ok=False)
    if callable(enabled):
        # A local viewer adapter can consume the same scanout and input files.
        yield enabled(temp)
        return
    with subprocess.Popen([HERE/'.build/Panel',temp],cwd=temp) as viewer:
        try:
            yield viewer
        finally:
            if viewer.poll() is None:
                viewer.terminate()
                try:
                    viewer.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    viewer.kill()


def studio_initrd(segments):
    """Speed up the guest's gzip boot using only its own initramfs and DTB.

    Leave other compression formats, multi-part archives and unknown /chosen
    layouts intact for the guest. No host extraction or cached replacement.
    """
    import zlib
    from firmware import dtb
    from coldchain import DRAM
    archive,tree=segments[3:5]
    if not archive.startswith(b'\x1f\x8b'):
        return
    try:
        chosen=dtb(tree)['/chosen']
        args=chosen['bootargs']
        end=chosen['linux,initrd-end']
        start=struct.pack('>Q',DRAM[3])
        if chosen['linux,initrd-start']!=start or len(end)!=8:
            return
    except (ValueError,AssertionError,KeyError,IndexError,struct.error):
        return
    pattern=rb'(?:^| )initrd=(0x[0-9a-fA-F]+),([0-9]+)(?= |\x00)'
    match=re.search(pattern,args)
    if not match or tree.count(args)!=1 or tree.count(end)!=1:
        return
    if len(match[1])>18 or len(match[2])>10 or int(match[1],16)!=DRAM[3]:
        return
    length=int(match[2])
    if not 0<length<=len(archive) or any(memoryview(archive)[length:]):
        return
    # Host acceleration has a memory budget. Larger images still reach Linux.
    limit=128<<20
    decoder=zlib.decompressobj(31)
    try:
        data=decoder.decompress(memoryview(archive)[:length],limit)
    except zlib.error:
        return
    if not decoder.eof or decoder.unused_data or len(data)>=limit:
        return
    size=str(len(data)).encode()
    if len(size)>len(match[2]):
        return
    # Stay within the original FDT property length. Never touch adjacent nodes.
    new_args=args[:match.start(2)]+size.ljust(len(match[2]))+args[match.end(2):]
    segments[3]=data
    segments[4]=tree.replace(args,new_args).replace(end,struct.pack('>Q',DRAM[3]+len(data)))


def check(name, stage, profile, pll='1200', *, seconds=None, shift=None, live=False):
    idx={'startup':0,'app':1}[stage]
    system = Path(os.environ['FP2_SYSTEM_DISK']) if os.getenv('FP2_SYSTEM_DISK') else None
    rx_image = None
    update_board = system and (system/'emmc.img').exists()
    native_sd = update_board and os.getenv('FP2_NATIVE_SD')=='1'
    if system:
        if not getattr(live,'studio',False) or stage!='app' or name!='1002' or os.getenv('FP2_STUDIO_PACKAGE'):
            raise ValueError('持久化系统盘需要内置机身启动流程。')
        import system_disk
        segments,rx_image=system_disk.boot(system)
    else:
        segments=parts(name)
    data=segments[idx]
    start=(0x8200000,0x4d3000000)[idx]
    model='cortex-a53'+(',has_el3=off,has_el2=off' if idx else '')
    board,flags=PROFILES[profile]
    studio=getattr(live,'studio',False)
    if studio:
        # Lab runs one TCG thread per guest vCPU. QEMU's instruction-count
        # clock requires single-threaded execution. Leave diagnostics intact.
        flags=flags.replace(' PACED',' MT')
    env={k:v for k,v in os.environ.items() if not k.startswith(('FP2_','DYLD_','QEMU_'))}
    for f in flags.split():env['FP2_'+f]=pll if f=='PLL' else '1'
    if 'INPUTS' in flags and os.getenv('FP2_KEYS'):
        sequence=os.environ['FP2_KEYS']
        if not re.fullmatch('[0-8b-e]{1,32}',sequence):
            raise ValueError('Expected up to 32 virtual panel pin numbers')
        env['FP2_KEYS']=sequence
        if name=='1002': env['FP2_KEY_TRACE']='1'
        if os.getenv('FP2_AFTER_LINUX'): env['FP2_AFTER_LINUX']='1'
    if live:
        if profile!='menu' or name!='1002':
            raise ValueError('Live preview requires menu and 1002')
        if studio:
            studio_initrd(segments)
        env['FP2_LIVE']='1'
        if studio and os.getenv('FP2_AF_TRACE')=='1':
            env['FP2_AF_TRACE']='1'
        if studio and hasattr(live,'rtc_file'):
            env['FP2_RTC_FILE']=live.rtc_file
        if not studio:env['FP2_KEY_TRACE']='1'
        env.pop('FP2_KEYS',None)
        env.pop('FP2_AFTER_LINUX',None)
    if 'PANEL' in flags and not studio:
        env['FP2_CAPTURE']='1'
    duration=float(seconds if seconds is not None else os.getenv('FP2_SECONDS','5'))
    if not 0<duration<=300: raise ValueError('Duration out of bounds')
    record=dict(seconds=duration,image=name,stage=stage,profile=profile,board=board,models=flags,
                pll_assumption_mhz=int(pll) if 'PLL' in flags else None,
                bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
    with tempfile.TemporaryDirectory(prefix='fp2-cpu-') as temp_name:
        temp=Path(temp_name)
        (temp/'part').write_bytes(data)
        (temp/'part').chmod(0o400)
        executable=QEMU
        if update_board:
            record['rx_flash']=str((system/'rx.img').absolute())
            model_name='native-update-qemu-system-aarch64' if native_sd else 'update-qemu-system-aarch64'
            executable=QEMU.with_name(model_name)
            if QEMU.parent.name=='qbuild':
                executable=QEMU.parent.parent/model_name
        cmd=[str(executable),'-M',board,'-cpu',model,'-accel','tcg,thread=multi' if 'MT' in flags else 'tcg,thread=single',
             '-nodefaults','-no-user-config','-display','none','-monitor','stdio',
             '-serial','none','-nic','none','-no-reboot','-d','int,guest_errors',
             '-D','run.log','-device',f'loader,file=part,addr={start:#x},force-raw=on,cpu-num=0']
        if 'LINUX_ONLY' in flags:
            cmd=cmd[:-2]
            record.update(stage='linux-only',bytes=len(segments[2]),
                          sha256=hashlib.sha256(segments[2]).hexdigest())
        if 'LINUX' in flags:
            if idx!=1:
                raise ValueError('Linux profiles require app stage')
            record['linux_inputs']={}
            for k,address in [(2,0x4df000000),(3,0x4e1010000),(4,0x4e1000000)]:
                record['linux_inputs'][str(k)]=dict(address=hex(address),bytes=len(segments[k]),
                    sha256=hashlib.sha256(segments[k]).hexdigest())
                blob=temp/f'segment{k}'
                blob.write_bytes(segments[k])
                blob.chmod(0o400)
                cpu=',cpu-num=3' if k==2 else ''
                cmd+=['-device',f'loader,file={blob.name},addr={address:#x},force-raw=on{cpu}']
        if 'IPC' in flags:
            # DT fields for the firmware's mailbox data and provisional sync RAM.
            # 24 buffers of 32 KiB, with a separate sync page after the last slot.
            shared=struct.pack('<4Q',0x4ff100000,0xc0000,0x4ff1c0000,4096)
            (temp/'shared').write_bytes(shared)
            cmd+=['-device','loader,file=shared,addr=0x4ff000008,force-raw=on']
        if 'PACED' in flags:
            shift=int(shift if shift is not None else os.getenv('FP2_SHIFT','0'))
            if not 0<=shift<=3:
                raise ValueError('Expected icount shift 0 to 3')
            record['icount_shift']=shift
            cmd+=['-icount',f'shift={shift},sleep=off']
        if 'SMP' in flags and 'LINUX_ONLY' not in flags:
            for j in range(1,3 if 'LINUX' in flags else 4):
                cmd+=['-device',f'loader,addr={start:#x},cpu-num={j}']
        if 'MEDIA' in flags:
            if not studio:cmd+=['-trace','enable=sdhci_send_command']
            if studio and (system or os.getenv('FP2_SD_UPDATE')):
                for event in ('sdhci_send_command','blk_co_preadv','blk_co_pwritev'):
                    cmd+=['-trace','enable='+event]
            if os.getenv('FP2_SD_LOG'):
                cmd+=['-trace','enable=sdhci_access']
            # The built-in camera uses its persistent eMMC. Imported test
            # copies use a disposable sparse disk.
            if system:
                (temp/'internal.img').symlink_to(system/('emmc.img' if update_board else 'internal.img'))
                (temp/'internal.entries').write_text('[]')
                from update_media import USER
                with (temp/'internal.img').open('rb') as source:
                    source.seek(system_disk.ICON_AT+(USER if update_board else 0))
                    record['icon_media_sha256']=hashlib.sha256(source.read(0x2880000)).hexdigest()
            elif 'EXFAT' in flags:
                from media import make_image
                if 'ICONS' in flags:
                    pixels=make_image(temp,data)
                    record['icon_media_sha256']=hashlib.sha256(pixels).hexdigest()
                    del pixels
                else:
                    make_image(temp)
            else:
                with (temp/'internal.img').open('xb') as disk:
                    disk.truncate((64 if 'PHY' in flags else 8)*1024**3)
            if studio and name=='1002' and 'EXFAT' in flags and not os.getenv('FP2_STUDIO_PACKAGE'):
                # 1.01 reads a separate factory record with the final sector of
                # CMD18 0x7d64000. An absent signature enables *all* special
                # modes, including forced MTP. Retain the existing Studio
                # startup/clock options (0x08/0x04). Never touch a populated
                # record, the user's camera attributes, or the removable SD.
                from update_media import USER
                offset=(USER if update_board else 0)+0x7d640ff*512
                with (temp/'internal.img').open('r+b') as emmc:
                    emmc.seek(offset)
                    if emmc.read(512)==bytes(512):
                        emmc.seek(offset)
                        emmc.write(struct.pack('<8sxI',b'SIGMA fp',0x0c))
            options='if=none,id=internal,file=internal.img,format=raw'
            if system:
                options+=',cache=writeback' if update_board else ',cache=writethrough'
            elif 'PHY' in flags:
                options+=',snapshot=on'
            cmd+=['-drive',options]
            if getattr(live,'virtual_sd',False):
                update=Path(os.environ['FP2_SD_UPDATE']) if os.getenv('FP2_SD_UPDATE') else None
                if native_sd:
                    from native_sd import attach
                    attach(temp,live.card_root,update)
                else:
                    from media import make_card
                    make_card(temp,live.card_root,
                              internal_root=live.card_root.with_name('Internal') if live.card_root and not system else None,
                              update_bin=update)
                if ssd_root:=getattr(live,'ssd_root',None):
                    from media import _populate
                    _populate(make_image(temp,filename='ssd.img',end=0x8000000),ssd_root)
                    env['FP2_SSD']='1'
                    cmd+=['-drive','if=none,id=ssd,file=ssd.img,format=raw,snapshot=on',
                          '-device','usb-storage,drive=ssd,removable=off']
                env['FP2_CARD']='1'
                policy='cache=writeback' if native_sd else 'snapshot=on'
                if os.getenv('FP2_STUDIO_256')=='1':
                    # Decimal MB/s, 2.8 times the 280/100 reference ratings.
                    policy+=',throttling.bps-read=784000000,throttling.bps-write=280000000'
                cmd+=['-drive','if=none,id=sdcard,file=sd.img,format=raw,'+policy]
                if os.getenv('FP2_SD_ABSENT')=='1':
                    # Realize the removable SD backend, then eject before
                    # the first guest instruction. An empty drive at realize
                    # would skip installation of the SD card-change handler.
                    cmd+=['-S']
            if 'MMC' not in flags:
                cmd+=['-device','emmc,drive=internal']
        if 'UART' in flags and not os.getenv("FP2_FAULT_LOG"):
            # The system tick makes instruction exception logs unbounded on long runs.
            cmd[cmd.index('int,guest_errors')]='guest_errors'
        if os.getenv('FP2_BLOCKS'):
            cmd[cmd.index('-d')+1]='in_asm,guest_errors'
            cmd.extend(['-dfilter','0x4d3000000+0x730000'])
        if os.getenv('FP2_CHECK_MOUNT'):
            cmd[cmd.index('-d')+1]='exec,nochain,guest_errors'
            # Both builds share the mount call site. The control task moved.
            shift_pc=0x360 if record['image']=='1002' else 0
            windows=[(0x4d30386f4,0xd0)]
            if 'SENSOR' in flags and record['image']=='1002':
                windows.extend((0x4d3000000+pc,4) for pc in (
                    0x381dc0,0x381e38,0x382104,0x392358,0x381fcc,0x4166b4,
                    0x44d7c8,0x575490,0x480430,0x47f2e0,0x47f8f0,0x4a7110))
            if 'LINK' in flags:
                windows.extend((addr+shift_pc,length) for addr,length in (
                    (0x4d3259e98,0x30),(0x4d3259b5c,0x18),(0x4d3259e50,0x24)))
            cmd.extend(['-dfilter',','.join(f'{pc:#x}+{length:#x}' for pc,length in windows)])
        if 'FABRIC' in flags and profile!='menu':
            for event in ('dist_write','icc_igrpen_write','icc_pmr_write','redist_write','dist_set_irq'):
                cmd+=['-trace','enable='+('gicv3_'+event if not event.startswith('gic') else event)]
        # A log file avoids guest stalls when monitor output exceeds pipe capacity.
        lens = nullcontext(())
        if studio:
            (temp/'shutter.half').write_bytes(bytes(1))
        if studio and (package := os.getenv('FP2_SR1840')):
            from lens_device import connected
            (temp/'lens.controls').write_bytes(bytes([int(os.getenv('FP2_ZOOM','0')),
                                                      int(os.getenv('FP2_LENS_AF','0')),
                                                      int(os.getenv('FP2_RETRACTED','0')),
                                                      int(os.getenv('FP2_MOUNTED','1'))]) +
                                               int(os.getenv('FP2_FOCUS_RING','0')).to_bytes(8,'big',signed=True))
            lens = connected(temp,env,package)
        with lens as lens_fds, desktop_panel(temp,live) as viewer, companion(temp,record,limit,rx_image) as rx, (temp/'monitor.log').open('wb') as monitor, subprocess.Popen(
                              cmd,cwd=temp,env=env,stdin=subprocess.PIPE,stdout=monitor,pass_fds=lens_fds,
                              stderr=subprocess.STDOUT,preexec_fn=limit) as proc:
            try:
                if getattr(live,'virtual_sd',False) and os.getenv('FP2_SD_ABSENT')=='1':
                    proc.stdin.write(b'eject sdcard\ncont\n')
                    proc.stdin.flush()
                if viewer is None:
                    proc.wait(timeout=duration)
                else:
                    started=time.monotonic()
                    sync_clocks=getattr(viewer,'sync_clocks',None)
                    while viewer.poll() is None and proc.poll() is None:
                        if sync_clocks:
                            sync_clocks(proc,rx)
                        if not studio:
                            time.sleep(.045 if sync_clocks else .12)
                    record['seconds']=round(time.monotonic()-started,2)
            except subprocess.TimeoutExpired:
                pass
            if studio:
                # A studio close does not need the diagnostic RAM and icon dumps.
                if proc.poll() is None:
                    proc.communicate(b'quit\n',timeout=3)
                    record['stop']='timed sample'
                else:
                    # Temporary monitor files go away when this boot ends.
                    # Keep the exit status and board fault coordinates only.
                    record['stop']=f'guest exited ({proc.returncode})'
                    with (temp/'monitor.log').open('rb') as log:
                        log.seek(max(0,os.fstat(log.fileno()).st_size-8192))
                        tail=log.read()
                    fault=re.search(rb'FP2_STOP unmapped=(read|write) address=(0x[0-9a-f]+) width=(\d+)',tail)
                    cpu=re.search(rb'FP2_CPU core=(\d+) pc=(0x[0-9a-f]+)',tail)
                    if b'FP2_POLL ' in tail:
                        record['stop']+=' repeated polling'
                    elif b'IDMAC_GEOMETRY ' in tail:
                        record['stop']+=' invalid DMA geometry'
                    if fault:
                        record['stop']+=' '+fault[0].decode('ascii')
                    if cpu:
                        record['pc']=cpu[2].decode('ascii')
                viewer.save()
                return record
            actions=b'stop\ninfo registers -a\n'
            if 'ICONS' in flags:
                actions+=b'pmemsave 0x40399a200 0x1100000 icon0\npmemsave 0x404a9a200 0x1780000 icon1\n'
            if 'INPUTS' in flags and record['image']=='1002':
                watch={'resize_wait':(0x4d74e438c,2),'img_wait':(0x4d74e8834,1),'ae_mask':(0x4d74e9648,1),'ae_ch0':(0x4d74eb4a8,8),'menu_table':(0x4d7838a50,2),'menu_cursor':(0x4d7838a80,1),
                       'lv_key_handler':(0x4d7843618,2),'lv':(0x4d74f4368,1),'config':(0x4d74f5190,1),
                       'sg_run':(0x4d74eb430,1),'sg_frames':(0x4d74eb440,2),
                       'callback':(0x4d7838840,2),'mode':(0x4d703eef8,2),'stack':(0x4d703f1b4,4),
                       'key':(0x4d748cb18,2),'consumer':(0x4d74f51a0,2),
                       'sleep':(0x4d74f437c,1),'pages':(0x4d74f4fe8,104)}
                for n in range(8):
                    watch['stat'+str(n)]=(0x4d74e89a8+0x178*n,5)
                actions+=b'pmemsave 0x4d7ba9000 0x3000 ui-stack\n'
                for field,(addr,words) in watch.items():
                    actions+=f'pmemsave {addr:#x} {words*4:#x} {field}.watch\n'.encode()
            if 'INPUTS' in flags:
                address=0x4d748cc50 if record['image']=='1002' else 0x4d748cc10
                actions+=f'pmemsave {address:#x} 0x10 therm\n'.encode()
            if 'LINUX' in flags:
                actions+=b'pmemsave 0x4df000000 0x600000 kernel0\npmemsave 0x4df600000 0x600000 kernel1\n'
            try:
                output,_=proc.communicate(actions+b'quit\n',timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
        if live and (temp/'panel.bgra').exists():
            record['screen_hash']=hashlib.sha256((temp/'panel.bgra').read_bytes()).hexdigest()
        if 'ICONS' in flags:
            loaded=hashlib.sha256()
            for part in ('icon0','icon1'):
                if (temp/part).exists():
                    loaded.update((temp/part).read_bytes())
            record['icon_ram_sha256']=loaded.hexdigest()
            record['icons_loaded']=loaded.hexdigest()==record['icon_media_sha256']
        stdout=(temp/'monitor.log').read_text(errors='replace')
        if 'INPUTS' in flags:
            if record['image']=='1002' and proc.returncode==0:
                record['ui']={field:struct.unpack(f'<{words}I',(temp/(field+'.watch')).read_bytes())
                    for field,(_,words) in watch.items() if (temp/(field+'.watch')).is_file()}
            if (temp/'ui-stack').exists():
                record['ui_calls']=[]
                for off,(ret,) in enumerate(struct.iter_unpack('<Q',(temp/'ui-stack').read_bytes())):
                    pc=ret-0x4d3000000-4
                    if 0<=pc<0x730000 and pc%4==0:
                        ins,=struct.unpack_from('<I',data,pc)
                        if (ins>>26)==37 or (ins&0xfffffc1f)==0xd63f0000:
                            record['ui_calls'].append((hex(0x9000+8*off),hex(pc)))
            record['key_ui']=re.findall('KEY_UI (.+)',stdout)
            record['key_state']=re.findall('KEY_STATE (.+)',stdout)
            record['buttons']=re.findall('BUTTON (.+)',stdout)
            record['adc_masks']=re.findall('PMC_ADC mask=(.+)',stdout)
            record['key_samples']=re.findall('KEY_SAMPLES (.+)',stdout)[-4:]
            if (temp/'therm').exists():
                values=struct.unpack('<6hI',(temp/'therm').read_bytes())
                record['temperature_samples']=[round(v/256,2) for v in values[:5]]
                record['temperature_state']=values[-1]
        tx=re.findall(r'USIO (\d+) ([0-9a-f]{2})',stdout)
        if tx:
            record['uart_tx_bytes']=len(tx)
            record['uart_channels']={ch:sum(1 for port,_ in tx if port==ch) for ch,_ in tx}
        end=re.search(r'FP2_STOP unmapped=(read|write) address=(0x[0-9a-f]+) width=(\d+)\s+FP2_CPU core=(\d+) pc=(0x[0-9a-f]+)',stdout)
        if proc.returncode==24 and end:
            action,addr,width,core,pc=end.groups()
            record.update(stop='missing MMIO',op=action,address=addr,width=int(width),core=int(core),pc=pc)
        elif proc.returncode==0 and 'PC=' in stdout:
            record.update(stop='timed sample',pcs=re.findall(r'PC=([0-9a-f]+)',stdout))
            if (temp/'kernel1').exists():
                ram=(temp/'kernel0').read_bytes()+(temp/'kernel1').read_bytes()
                record['kernel_log']=printk_records(ram)
        else:
            raise RuntimeError(f'Unexpected stop: {proc.returncode}: {stdout[-460:]}')
        if (temp/'console.bin').exists():
            record['kernel_log']=printk_records((temp/'console.bin').read_bytes())
        if 'FRAMES' in flags:
            frames=[]
            for frame in sorted(temp.glob('frame-*.raw')):
                pixels=frame.read_bytes()
                digest=hashlib.sha256(pixels).hexdigest()
                (HERE/'.build'/(digest+'.raw')).write_bytes(pixels)
                frames.append(dict(name=frame.name,sha256=digest,values=len(set(pixels))))
            record['frames']=frames
        record['panel_irq']=re.findall(r'PANEL (.+)',stdout)
        record['dsi']=re.findall(r'DSI type=(\d+) bytes=(\d+) fifo=(\d+)',stdout)
        record['frame_events']=re.findall(r'FRAME (.+)',stdout)
        record['prevd']=re.findall(r'PREVD (.+)',stdout)
        record['rsz']=re.findall('RSZ (.+)',stdout)
        record['sensor']=re.findall('SENSOR (.+)',stdout)
        record['sg']=re.findall('SG (.+)',stdout)
        record['mbadr']=re.findall(r'MBADR (.+)',stdout)
        record['mail']=re.findall('MAIL (.+)',stdout)
        if 'IDMAC_GEOMETRY' in stdout:
            record['stop']='unsupported DMA'
            record['geometry']=re.findall('IDMAC_GEOMETRY (.+)',stdout)
        record['copies']=re.findall(r'COPY (.+)',stdout)
        record['surfaces']=re.findall(r'SURFACE (.+)',stdout)
        if 'PANEL' in flags:
            record['surface_hashes']={}
            for surface in temp.glob('layer-*.raw'):
                record['surface_hashes'][surface.name]=hashlib.sha256(surface.read_bytes()).hexdigest()
                (HERE/'.build'/(profile+'-'+record['image']+'-'+surface.name)).write_bytes(surface.read_bytes())
        record['display_changes']=re.findall(r'DSET (\w+) (\w+)',stdout)
        record['display_sample']=re.findall(r'DISP (read|write) (0x[0-9a-f]+)',stdout)
        if 'FABRIC' in flags:
            record['banks']=re.findall(r'BANK (.*)',stdout)
            record['polling']='FP2_POLL' in stdout
        log=(temp/'run.log').read_text(errors='replace')
        if record.get('polling'): record['stop']='repeated read'
        record['cpu_exceptions_traced']='int,guest_errors' in cmd
        record['camera_faults']=re.findall(
            r'Taking exception \d+ \[(?!IRQ|SVC|FIQ)[^\]]+\] on CPU [012]\n(?:\.\.\.[^\n]*\n){1,6}',log)[:8]
        record['events']=sorted(set(re.findall(r'Taking exception [0-9]+ \[([^\]]+)\]',log)))
        if os.getenv("FP2_LOG"):
            (HERE/'.build'/('trace-'+profile)).write_text(log)
        record['irq_set']=re.findall(r'distributor write: offset 0x(1[0-7][0-9a-f]) data 0x([0-9a-f]+)',log)
        record['irq_count']=None if not record['cpu_exceptions_traced'] else log.count('[IRQ]')
        if os.getenv('FP2_CHECK_MOUNT'):
            trace=re.findall(r'Trace [^\n]*?\[.*?/([0-9a-fA-F]+)/',log)
            record['mount_trace']=[pc for pc in trace if 0x4d30386f4<=int(pc,16)<0x4d30387c4][:100]
            record['mounted']=([int(pc,16) for pc in record['mount_trace'][:5]]==
                [0x4d30386f4,0x4d30386fc,0x4d3038700,0x4d3038714,0x4d3038718] and
                not any(int(pc,16) in (0x4d303878c,0x4d30387b0) for pc in record['mount_trace']))
            record['link_trace']={hex(int(pc,16)):trace.count(pc) for pc in set(trace) if int(pc,16)>=0x4d3259000}
            if 'LINK' in flags:
                record['accepted_pc']=hex(0x4d3259eac+shift_pc)
                record['accepted_hits']=record['link_trace'].get(record['accepted_pc'],0)
                record['ready_timeout_hits']=record['link_trace'].get(hex(0x4d3259b5c+shift_pc),0)
        record['block_reads']=[int(x,16) for x in re.findall(r'sdhci_send_command CMD1[78] ARG\[0x([0-9a-f]+)\]',log)[:240]]
        record['media_reads']=[hex(lba) for lba in (0,2048,2176,6700,0x7d87454,0x7d8fc54)
                               if lba in record['block_reads']]
        record['mmc_commands']=re.findall(r'sdhci_send_command CMD(\d+)',log)[:60]
        record['spis']=sorted(set(re.findall(r'distributor interrupt (\d+) level changed',log)))
        record['timer_init']=re.findall(r'TMR (.+)',stdout)
        record['svc_count']=None if not record['cpu_exceptions_traced'] else log.count('[SVC]')
        for blob,original in [('part',data)]+[(f'segment{i}',segments[i]) for i in (2,3,4) if 'LINUX' in flags]:
            if (temp/blob).read_bytes()!=original:
                raise RuntimeError('Input changed: '+blob)
    return record

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=list(PROFILES),default='display')
    parser.add_argument('--image',choices=list(EXPECTED))
    parser.add_argument('--stage',choices=['startup','app'],default='app')
    parser.add_argument('--pll',choices=['600','1200'],default='1200')
    parser.add_argument('--seconds',type=float,help='Maximum wall-clock sample duration, up to 300 seconds')
    parser.add_argument('--shift',type=int,choices=range(4),help='Instruction clock shift for paced runs')
    args=parser.parse_args()
    runs=[check(img,args.stage,args.profile,args.pll,seconds=args.seconds,shift=args.shift)
          for img in ([args.image] if args.image else EXPECTED)]
    print(json.dumps(runs[0] if args.image else runs,indent=2))
