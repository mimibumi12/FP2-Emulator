"""Exercise 1002 JPEG thumbnails, zoom and panning through the real RSZ path."""
from contextlib import closing
from pathlib import Path
import struct
import tempfile
import zlib

from native_playback import Session, live, press, wait
import studio_image

RED=(220,36,28)
GREEN=(40,198,48)
BLUE=(30,69,225)
GOLD=(234,186,30)


def quadrants(colors):
    def chunk(name,body):
        return struct.pack('>I',len(body))+name+body+struct.pack('>I',zlib.crc32(name+body))
    def row(a,b):
        return b'\0'+bytes(a)*150+bytes(b)*150
    raster=row(*colors[:2])*100+row(*colors[2:])*100
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',300,200,8,2,0,0,0))+
            chunk(b'IDAT',zlib.compress(raster))+chunk(b'IEND',b''))


def check(vm,folder):
    for i,colors in enumerate(((RED,)*4,(GREEN,)*4,(BLUE,)*4,(RED,GREEN,BLUE,GOLD))):
        image=folder/f'{i}.png'
        image.write_bytes(studio_image.prepare(quadrants(colors)))
        vm.card.photo(image)
    vm.start()
    wait(vm,'cold boot',live,45)

    def match(key,label,samples):
        def matches(info,frame):
            if not info['playback']:
                return False
            for x,y,rgb in samples:
                i=4*(y*1024+x)
                if any(abs(value-reference)>12 for value,reference in zip(frame[i:i+3][::-1],rgb)):
                    return False
            return True
        press(vm,key)
        return wait(vm,label,matches)

    def split(x,y):
        return [(x-10,y-10,RED),(x+10,y-10,GREEN),(x-10,y+10,BLUE),(x+10,y+10,GOLD)]

    # Three solid thumbnails followed by four quadrants on the next row.
    grid=[(185,145,RED),(512,145,GREEN),(837,145,BLUE),(129,292,RED),(246,385,GOLD)]
    match('p','single',split(512,341))
    press(vm,'i')
    wait(vm,'file info',lambda i,p: i['playback'] and p[:42*4096:4].count(255)>80)
    # The 796 x 530 detail preview uses the RSZ divide-by-four path.
    match('i','detail preview',split(255,221))
    match('i','hide info',split(512,341))
    match('L','index',grid)
    match('L','date index',[(133,125,RED),(258,125,GREEN),(383,125,BLUE),
                            (482,104,RED),(534,145,GOLD)])
    match('R','back to index',grid)
    match('R','back to single',split(512,341))
    # 1.3x initially anchors at top left on these files. Each direction
    # moves the underlying photograph by about 64 LCD pixels.
    match('R','1.3x',split(666,443))
    match('r','pan right',split(602,443))
    match('d','pan down',split(602,379))
    match('R','1.6x after pan',split(622,388))
    press(vm,'p')
    wait(vm,'return to viewfinder',live)


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='fp2-resize-') as directory:
        with closing(Session(Path(directory))) as vm:
            check(vm,Path(directory))
