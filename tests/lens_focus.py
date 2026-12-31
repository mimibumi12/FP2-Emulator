"""Hold the real half contact and read the distance from the saved JPEG."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time

from lens_meter import camera
from lens_frames import outlines


def run(home, export=None):
    with camera(home) as (api,wait,base):
        # A fresh body starts in AF at infinity. Wait for actual picture
        # data in the live feed, not just the first LCD overlay.
        wait(lambda s:s['live'] and max(api('frame')[320*4096+450*4:320*4096+450*4+3])>60)
        wait(lambda s:s.get('lensAF') and s.get('focusPosition'))
        for index,mm in ((0,18),(236,40)):
            api('lens/zoom',str(index).encode())
            wait(lambda s:s.get('zoomIndex')==index and s.get('focal10')==mm*10)
            time.sleep(2)
            old=set(base.rglob('*.JPG'))
            before=json.loads(api('state'))
            start=before['focusPosition']
            serial=before['speaker']['serial']
            assert not outlines(api('frame'))
            pressed=time.monotonic()
            api('shutter',b'1')
            try:
                # Measure the first firmware-confirmed lock independently
                # of the target. Never select a frame by its EXIF distance.
                recent=[start]
                locked=None
                def settled(state):
                    nonlocal locked
                    recent.append(state.get('focusPosition'))
                    speaker=state.get('speaker',{})
                    if (locked is None and speaker.get('serial',0)>serial
                            and speaker['events'][serial%8*2]==5):
                        panel=api('frame')
                        if outlines(panel):
                            locked=time.monotonic()-pressed
                            if export:
                                with (export/f'{mm}.bgra').open('xb') as dst:
                                    dst.write(panel)
                    return (locked is not None and recent[-1] is not None
                            and len(set(recent))>1 and len(recent)>=15 and len(set(recent[-10:]))==1)
                sample=wait(settled,45)
                print('Half press',mm,'mm',sample['focusDistanceMm'],'mm, green + AF sound in',
                      round(locked,3),'s',flush=True)
                api('photo',b'')
            finally:
                api('shutter',b'0')
            wait(lambda s:set(base.rglob('*.JPG'))-old,60)
            shot,=set(base.rglob('*.JPG'))-old
            if export:
                with (export/f'{mm}.JPG').open('xb') as dst:
                    dst.write(shot.read_bytes())
            tags=json.loads(subprocess.check_output(['exiftool','-j','-n','-FocalLength',
                '-SubjectDistance','-FocusSetting','-FNumber','-ExposureTime',shot]))[0]
            assert tags['FocalLength']==mm and tags['FocusSetting']=='AF',tags
            distance=tags['SubjectDistance']*1000
            # A circle smaller than one input pixel is unresolved by
            # the supplied 1024 px plate, regardless of JPEG dimensions.
            blur=mm**2*abs(distance-500)*1024/(36*tags['FNumber']*500*(distance-mm))
            print('AF',mm,'mm',distance,'mm',round(blur,3),'px',flush=True)
            assert abs(distance-500)<60 and blur<1 and distance>mm,tags
            assert shot.read_bytes().endswith(b'\xff\xd9')
            wait(lambda s:s.get('live'))
            time.sleep(2)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--export',type=Path)
    args=parser.parse_args()
    if args.export:args.export.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='fp2-focus-') as folder:
        run(Path(folder),args.export)
