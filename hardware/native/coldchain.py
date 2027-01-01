"""Private Studio eMMC layout for 1002. Sector allocations are VM-specific.

00_boot +0xc330 reads sector 0 from boot1, then 52 sectors from the
user-area LBA stored at byte 64. +0xc690 selects the records by group.
The first record describes a DDR training cache. A blank cache requests
training. The remaining records are in the order used at +0xc854.
"""
from pathlib import Path
import os
import struct

SECTOR=512
BOOT_LBA=1
TABLE_LBA=0x7da0000
DATA_LBA=0x7da1000
RECORD=0x670
TABLE_BYTES=52*SECTOR
DRAM=(0,0x4d3000000,0x4df000000,0x4e1010000,0x4e1000000,0)
SIZES=(90112,17441904,11038752,30121632,26832,303120)


def layout():
    lba=DATA_LBA
    for index,size in enumerate(SIZES):
        if not index:
            yield BOOT_LBA
            continue
        yield lba
        lba+=((size+0x1fffff)//0x200000)*0x1000


LBAS=tuple(layout())


def table():
    records=bytearray(TABLE_BYTES)
    # VM convention. Nonzero table flag, no stored DDR training.
    struct.pack_into('<I',records,4,1)
    struct.pack_into('<I',records,0x18,TABLE_LBA+0x100)
    for n in range(1,len(SIZES)):
        # A zero block count directs 00_boot to round up the byte length.
        # Keep the data blob in a separate group, not CPU executable memory.
        struct.pack_into('<IIIIQQ',records,n*RECORD+0x10,
                         SIZES[n],0,LBAS[n],1 if n<5 else 4,DRAM[n],DRAM[n] if n<3 else 0)
    return records


def provision(folder,segments):
    """Initialize only the reserved ranges of two new, blank VM files."""
    base=Path(folder)
    if tuple(map(len,segments))!=SIZES:
        raise ValueError('Expected all six 1002 components')
    with (base/'boot1.img').open('r+b') as boot, (base/'internal.img').open('r+b') as user:
        if os.fstat(boot.fileno()).st_size<BOOT_LBA*SECTOR+SIZES[0] or os.fstat(user.fileno()).st_size!=64<<30:
            raise ValueError('Wrong Studio eMMC size')
        head=bytearray(SECTOR)
        struct.pack_into('<I',head,0x40,TABLE_LBA)
        writes=[(boot,0,head),(boot,BOOT_LBA,segments[0]),(user,TABLE_LBA,table())]
        writes.extend((user,LBAS[n],segments[n]) for n in range(1,len(SIZES)))
        for f,lba,data in writes:
            f.seek(lba*SECTOR)
            if any(f.read(len(data))):
                raise ValueError('Studio eMMC boot area already occupied')
        for f,lba,data in writes:
            f.seek(lba*SECTOR)
            f.write(data)
        for f in (boot,user):
            f.flush()
            os.fsync(f.fileno())


def read_parts(folder):
    """Host-side reference only. Caller verifies each content digest."""
    root=Path(folder)
    with (root/'boot1.img').open('rb') as boot, (root/'internal.img').open('rb') as user:
        boot.seek(0x40)
        if boot.read(4)!=struct.pack('<I',TABLE_LBA):
            raise ValueError('Bad Studio eMMC locator')
        user.seek(TABLE_LBA*SECTOR)
        if user.read(TABLE_BYTES)!=table():
            raise ValueError('Bad Studio eMMC partition table')
        areas=[]
        for n,lba in enumerate(LBAS):
            f=boot if not n else user
            f.seek(lba*SECTOR)
            data=f.read(SIZES[n])
            if len(data)!=SIZES[n]:
                raise ValueError('Short Studio eMMC read')
            areas.append(data)
        return areas


def _transfer(sock,command):
    """One local QEMU gdbstub packet. Only halt at guest entry, never write code."""
    packet=command.encode('ascii')
    sock.sendall(b'$'+packet+b'#%02x'%(sum(packet)&255))
    response=b''
    while b'#' not in response or len(response.split(b'#')[1])<2:
        block=sock.recv(256)
        if not block or len(response)>4096:
            raise ValueError('Cold QEMU did not reach a boot checkpoint')
        response+=block
    body,check=response.split(b'#',1)
    body=body.removeprefix(b'+').removeprefix(b'$')
    if b'%02x'%(sum(body)&255)!=check[:2]:
        raise ValueError('Invalid QEMU monitor response')
    sock.sendall(b'+')
    return body


def _run(tmp,qemu,timeout,report,*,main_size=None):
    import re
    import socket
    import subprocess
    import time

    if main_size is not None and (type(main_size) is not int or not 0<main_size<=DRAM[2]-DRAM[1]):
        raise ValueError('Invalid RTOS handoff span')
    env={k:v for k,v in os.environ.items() if not k.startswith(('FP2_','DYLD_','QEMU_'))}
    for flag in 'CLOCK DISPLAY DSI MISC EMRESET FABRIC SDHCI MMC PHY WIDE'.split():
        env['FP2_'+flag]='1'
    cmd=[str(qemu),'-M','fp2-quad','-cpu','cortex-a53','-accel','tcg,thread=single',
         '-nodefaults','-no-user-config','-display','none','-monitor','stdio',
         '-serial','none','-nic','none','-no-reboot','-d','int,guest_errors','-D','cpu.log',
         '-device','loader,file=boot,addr=0x8200000,force-raw=on,cpu-num=0',
         '-device','loader,addr=0xdff4000,data=1,data-len=4',
         '-drive','if=none,id=internal,file=emmc,format=raw,snapshot=on',
         '-trace','enable=sdhci_send_command','-S','-gdb','unix:dbg,server=on,wait=off']
    with (tmp/'board.log').open('wb') as err, socket.socket(socket.AF_UNIX) as sock:
        deadline=time.monotonic()+timeout
        proc=subprocess.Popen(cmd,cwd=tmp,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err)
        try:
            while time.monotonic()<deadline and proc.poll() is None:
                try:
                    sock.connect(str(tmp/'dbg'))
                    break
                except (FileNotFoundError,ConnectionRefusedError):
                    time.sleep(.01)
            else:
                raise ValueError('Cold QEMU failed to start')
            sock.settimeout(max(.1,deadline-time.monotonic()))
            # The combined disk hands off the RTOS only. A new bootloader
            # may have valid code at the old build's diagnostic stop points.
            targets=(DRAM[1],) if main_size else DRAM[1:3]
            stops=targets if main_size else (*targets,0x820c194,0x820b0b4,0x820c844)
            for addr in stops:
                if _transfer(sock,f'Z1,{addr:x},4')!=b'OK':
                    raise ValueError('Cannot arm cold boot observation')
            if not _transfer(sock,'c').startswith(b'T05'):
                raise ValueError('Unexpected cold boot stop')
            commands='stop\n'+''.join(f'cpu {i}\ninfo registers\n' for i in range(4))
            sizes=(main_size,) if main_size else SIZES[1:5]
            commands+=''.join(f'pmemsave {DRAM[i]:#x} {size} ram{i}\n'
                              for i,size in enumerate(sizes,1))
            out,_=proc.communicate((commands+'quit\n').encode(),timeout=max(.1,deadline-time.monotonic()))
            pcs=[int(pc,16) for pc in re.findall(rb'PC=([0-9a-fA-F]+)',out)]
            report.append('PC '+' '.join(hex(v) for v in pcs))
            if proc.returncode or not any(pc in targets for pc in pcs):
                raise ValueError('Boot loader stopped before the handoff')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            err.flush()
            stderr=(tmp/'board.log').read_text(errors='replace')
            serial=bytes(int(v,16) for v in re.findall('USIO 5 ([0-9a-f]{2})',stderr))
            report.append(serial.decode(errors='replace').strip())
            report.extend(line for line in stderr.splitlines() if line.startswith(('FP2_STOP','FP2_CPU')))
            if (tmp/'cpu.log').exists():
                report.extend(line for line in (tmp/'cpu.log').read_text(errors='replace').splitlines()
                              if line.startswith(('sdhci_send_command','Exception return')))
    if b'>>> boot loader finished <<<' not in serial:
        raise ValueError('Incomplete 1002 boot console')


def boot_parts(folder,qemu=None,*,timeout=45,log=None):
    """Boot stock EL3 code from the simulated boot ROM, export its DDR handoff.

    The caller must verify the installation before use. All guest writes,
    including PHY training scratch, are private to this run. The application
    VM can continue using its established EL1 / Linux launch conventions.
    """
    import hashlib
    import tempfile
    here=Path(__file__).resolve().parent
    board=Path(qemu).resolve() if qemu else here/'.build/cold-qemu-system-aarch64'
    root=Path(folder)
    report=['FP2 1.01 / 1002 EL3 cold start']
    try:
        refs=read_parts(root)
        with tempfile.TemporaryDirectory(prefix='fp2-boot-') as directory:
            tmp=Path(directory)
            # QEMU eMMC expects both boot areas before the user area.
            # Project only the reserved sectors needed for this boot. Zero
            # pages elsewhere ensure no SD files or personal images leak in.
            with (tmp/'emmc').open('xb') as disk:
                disk.truncate((64<<30)+(8<<20))
                with (root/'boot1.img').open('rb') as boot:
                    disk.write(boot.read((BOOT_LBA*SECTOR)+SIZES[0]))
                with (root/'internal.img').open('rb') as user:
                    for lba,size in [(TABLE_LBA,TABLE_BYTES),*zip(LBAS[1:],SIZES[1:])]:
                        disk.seek((8<<20)+lba*SECTOR)
                        user.seek(lba*SECTOR)
                        disk.write(user.read(size))
            (tmp/'boot').write_bytes(refs[0])
            _run(tmp,board,timeout,report)
            for i in range(1,5):
                ram=(tmp/f'ram{i}').read_bytes()
                if not ram or ram!=refs[i]:
                    raise ValueError(f'Cold DDR handoff differs from eMMC component {i}')
                report.append(f'DDR {DRAM[i]:#x} {len(ram)} sha256={hashlib.sha256(ram).hexdigest()}')
                refs[i]=ram
            return refs
    finally:
        if log is not None:
            Path(log).write_text('\n'.join(report)+'\n',encoding='utf-8')
