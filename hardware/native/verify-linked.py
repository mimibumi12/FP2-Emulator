"""Check recorded guest traces, decoded graphics, virtual disk and captured frames."""
import gzip
import hashlib
import json
import struct
import subprocess
import tempfile
from pathlib import Path

from companion import RX_SHA
from diagnose import HERE
from firmware import ROOT, parts
from media import START, END, SECTOR, make_image, icon_pixels

RESULTS=HERE/'results/linked'
def read(name):
    return json.loads((RESULTS/(name+'.json')).read_text())

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verify():
    assert sha((ROOT/'segments/2000.bin').read_bytes())==RX_SHA
    blank=read('unformatted')
    assert not blank['mounted'] and int(blank['mount_trace'][2],16)==0x4d303878c
    with tempfile.TemporaryDirectory(prefix='fp2-recheck-') as name:
        directory=Path(name)
        for image,pc in [('0002',0x4d3259eac),('1002',0x4d325a20c)]:
            program=parts(image)[1]
            rec=read(image)
            assert rec['sha256']==sha(program) and rec['rx_image']==RX_SHA
            assert rec['mounted'] and rec['icons_loaded']
            assert [int(i,16) for i in rec['mount_trace'][:5]]==[
                0x4d30386f4,0x4d30386fc,0x4d3038700,0x4d3038714,0x4d3038718]
            assert not {0x4d303878c,0x4d30387b0}.intersection(int(i,16) for i in rec['mount_trace'])
            assert rec['link_trace'][hex(pc)]==rec['accepted_hits']>0
            wire=rec['wire']
            assert 0<wire['paired_aa']<=wire['arm_received']==wire['sub_received']==wire['duplex']
            assert rec['rx_charge_raw']==200
            assert rec['temperature_samples'][:2]==[25.,25.]
            pixels=icon_pixels(program)
            assert sha(pixels)==rec['icon_media_sha256']==rec['icon_ram_sha256']
            assert rec['media_reads']==['0x0','0x800','0x880','0x1a2c','0x7d87454','0x7d8fc54']
            print(image,'guest reads',wire['duplex'],'paired AA',wire['paired_aa'],'timeouts',rec['ready_timeout_hits'])
        make_image(directory,program)
        with (directory/'internal.img').open('rb') as disk:
            disk.seek(454)
            assert struct.unpack('<II',disk.read(8))==(START,END-START)
            disk.seek(START*SECTOR)
            vbr=disk.read(SECTOR)
            assert vbr[3:11]==b'EXFAT   '
            fat,_,heap,_,root=struct.unpack_from('<5I',vbr,80)
            assert START+fat==2176 and START+heap+((root-2)<<vbr[109])==6700
            disk.seek(0x7d87454*SECTOR)
            assert disk.read(len(pixels))==pixels
        for name in ('thermal','battery','update','notice'):
            rec=read(name)
            raw=RESULTS/(name+'.raw.gz')
            data=gzip.decompress(raw.read_bytes())
            assert len(data)==1024*682*2 and sha(data)==rec['sample']['sha256']
            assert rec['sample'] in rec['frames']
            png=directory/(name+'.png')
            subprocess.run(['node',HERE/'buffer-view.cjs',raw,png,'--rgba','--black'],
                           check=True,stdout=subprocess.DEVNULL)
            assert png.read_bytes()==(RESULTS/png.name).read_bytes()
        print('PASS media, saved traces and 4 guest OSD captures. No menu assertion.')

if __name__=='__main__':
    verify()
