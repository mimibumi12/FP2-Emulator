"""Replay stock 1.01 SPI traffic into an isolated, unmodified RX image.

This is a wire fixture for the RX board. The application CPU is not running.
Nothing is sent to a physical device or a normal Studio profile.
"""
import hashlib
import mmap
import os
from pathlib import Path
import signal
import struct
import subprocess
import tempfile
import time
from firmware import RX_SHA,segment

HERE=Path(__file__).resolve().parent
BOARD=HERE/'.build/rxbuild/qemu-system-rx'
BLOCK=1024


def check(ok,msg):
    if not ok: raise AssertionError(msg)


def exercise(folder,firmware,cut):
    path=folder/'rx.img'
    path.write_bytes(firmware)
    data_path=folder/'rx-data.img'
    data_path.write_bytes(bytes([255])*8192)
    (folder/'rx.bin').write_bytes(bytes([255])*0x60000+firmware)
    (folder/'wires').write_bytes(bytes(4096))
    args=[BOARD,'-M','gdbsim-r5f562n8','-bios','rx.bin','-nodefaults',
          '-no-user-config','-display','none','-serial','none','-monitor','stdio','-nic','none',
          '-d','in_asm,guest_errors','-D','rx.log']
    env={k:v for k,v in os.environ.items() if not k.startswith(('FP2_','RX_','DYLD_','QEMU_'))}
    env.update(FP2_RX='1',FP2_LINK='1',RX_RIIC='1',RX_BATTERY='1',RX_STANDBY='1',
               FP2_INPUTS='1',RX_FLASH=str(path),RX_DATA_FLASH=str(data_path),FP2_UPDATE_DISK='1')
    with (folder/'wires').open('r+b') as f, mmap.mmap(f.fileno(),4096) as page, \
         memoryview(page).cast('I') as w, (folder/'rx.out').open('wb') as out, \
         subprocess.Popen(args,stdin=subprocess.PIPE,stdout=out,stderr=out,cwd=folder,env=env) as proc:
        def wait(predicate,label):
            end=time.monotonic()+3
            while not predicate():
                if proc.poll() is not None or time.monotonic()>=end:
                    raise TimeoutError((label,list(w[:19])))
        def req(level):
            if w[0]!=level:
                w[0]=level
                w[2]+=1
        def send(frame,burst=False):
            req(0)
            reply=bytearray()
            if not burst:
                for c in frame:
                    wait(lambda:w[7] and w[13],'SPI byte armed')
                    w[11]=c
                    w[8]+=1
                    wait(lambda:w[9]==w[8],'SPI byte shifted')
                    reply.append(w[12])
            else:
                for i in range(0,len(frame),16):
                    wait(lambda:w[1] and w[7] and w[13],'PE2 frame ready')
                    edges=w[4]
                    for word in struct.unpack_from('<4I',frame,i):
                        wait(lambda:w[13],'SPI burst armed')
                        w[19]=word
                        w[21]=4
                        w[8]+=4
                        wait(lambda:w[9]==w[8],'SPI word shifted')
                        reply.extend(struct.pack('<I',w[20]))
                    wait(lambda:w[4]!=edges,'PE2 frame consumed')
            req(1)
            if burst:
                wait(lambda:not w[7],'End of SPI transaction')
            else:
                time.sleep(.01)
            return bytes(reply)
        def message(op,data=b'',read=False):
            frame=bytearray(struct.pack('<HH',len(data)+2,op)+data)
            checksum=0
            for c in frame:checksum^=c
            frame.append(checksum)
            frame+=bytes([255])*(-len(frame)%16)
            send(frame,True)
            if read:
                res=send(bytes([255])*16,True)
                length,code=struct.unpack_from('<HH',res)
                check(2<=length<=13 and code==op,('reply',op,res))
                checksum=0
                for c in res[:length+3]:checksum^=c
                check(not checksum,'Reply checksum mismatch')
                return res[4:length+2]
        try:
            wait(lambda:w[6],'reset')
            time.sleep(.15)
            req(1)
            time.sleep(.001)
            for frame in ('ff088832b2aa','0c000000000000000caa','0c000000000000000caa',
                          '1f0916aa','0900000009aa','260224aa','1f0a15aa',
                          '25000000000000000025aa','1f0916aa','1f0a15aa','05888daa',
                          '1b001baa','270027aa','280028aa','240327aa','0202aa'):
                check(send(bytes.fromhex(frame))[-1]==0xaa,'Missing RX acknowledgement')
            time.sleep(.6)
            check(message(5,read=True)==struct.pack('<I',BLOCK),'RX block size')
            before_update=data_path.read_bytes()
            check(before_update!=bytes([255])*8192 and before_update[2048:]==bytes([255])*6144,
                  'Data flash did not preserve the expected untouched blocks')
            print('RX RAM updater ready, reported block size',BLOCK,flush=True)
            t=time.monotonic()
            for start in range(0,len(firmware),BLOCK):
                base=0xfffe0000+start
                location=struct.pack('<II',base,BLOCK)
                message(6,location)
                check(message(7,read=True)==location,'RX address/length readback')
                for j in range(0,BLOCK,128):
                    message(8,struct.pack('<II',base+j,128)+firmware[start+j:start+j+128])
                if cut and start==0:
                    # Only this test process can be interrupted. Observe a genuine change
                    # on disk, then remove power before this block has been rewritten.
                    with path.open('rb') as disk:
                        message(10)
                        wait(lambda:os.pread(disk.fileno(),BLOCK,0)!=firmware[:BLOCK],'first erase')
                        proc.kill()
                        check(proc.wait(timeout=5)==-signal.SIGKILL,'RX shutdown')
                    break
                message(10)
                check(message(1,read=True)==b'\0',f'RX programming error at {start}')
            if not cut:
                print('All',len(firmware)//BLOCK,'RX replies OK in',round(time.monotonic()-t,3),'s')
                message(11,b'\0')
                wait(lambda:(folder/'power.cycle').is_file(),'SWRR reboot')
                check((folder/'power.cycle').read_bytes()==b'\1','Warm selector')
        finally:
            if proc.poll() is None:
                proc.communicate(b'stop\npmemsave 0xfffe0000 131072 readback.bin\npmemsave 0x100000 8192 data.bin\nquit\n',timeout=4)
    trace=(folder/'rx.log').read_text(errors='replace')
    log=(folder/'rx.out').read_text(errors='replace')
    image=path.read_bytes()
    for pc in ('0xfffe74c8','0xfffea333','0x00000838','0x0000054b','0x000007a6'):
        check(pc+':' in trace, f'Missing guest execution {pc}')
    if cut:
        check(image[:BLOCK]!=firmware[:BLOCK] and image[BLOCK:]==firmware[BLOCK:],'Unexpected interruption boundary')
        check(not (folder/'power.cycle').exists(),'Interrupted program must not signal completion')
        print('Interrupted: changed bytes in first block',sum(x!=y for x,y in zip(image,firmware)),
              'other 127 blocks intact')
    else:
        check(log.count('RX_ERASE ')==128 and log.count('RX_PROGRAM_END ')==128,'Missing RX transfers')
        check('RX_FLASH_ERROR' not in log and image==firmware,'RX data mismatch')
        check((folder/'readback.bin').read_bytes()==image,'ROM differs after software reset')
        check('RX SWRR reset, retained=1' in log and 'RX SWRF cleared, selector=1 latched=1' in log,
              'Guest did not consume the warm reset selector')
        print('RX 128 erases and 128 completed blocks, software reset and selector 1')
        for l in log.splitlines():
            if l.startswith(('RX SWRR','RX SWRF')):print(l)
        print('ROM at 0xfffe0000 after reset matches persisted flash')
        print('RX SHA-256',hashlib.sha256(image).hexdigest())
        for addr in ('00100000','00100400'):
            check('RX_DATA_ERASE '+addr in log and 'RX_DATA_PROGRAM '+addr in log,
                  'Missing data flash erase/program cycle')
        check((folder/'data.bin').read_bytes()==data_path.read_bytes(),'Data flash differs after reset')
        print('RX data flash 8 KiB after reset matches backing',
              hashlib.sha256(data_path.read_bytes()).hexdigest())


if __name__=='__main__':
    original=segment('2000')
    check(len(original)==128*BLOCK and hashlib.sha256(original).hexdigest()==RX_SHA,'Stock 2000 required')
    for interrupted in (False,True):
        with tempfile.TemporaryDirectory(prefix='fp2-rx-update-') as name:
            exercise(Path(name),original,interrupted)
    print('PASS. RX-only virtual wire fixture, no claim about camera recovery.')
