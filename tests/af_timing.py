"""Trace the stock 1002 AF-S half-press path, one cold private boot per focal length.

No LCD polling in the timed interval. The chart is fixed at 500 mm. The
measured endpoint is the first committed green LCD frame, not a motor stop.
"""
import argparse
from collections import defaultdict, deque
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

from lens_frames import outlines
from lens_meter import camera

FIELDS={
    'drive':'last_packet', 'contact':'down', 'key':'debounced dispatched', 'sensor':'sg0 sg1',
    'tx':'packet cmd controller target h7 h11 size word0 word1',
    'rx':'packet position reference flags busy focal10 distance af p0 p1 p2 p3 p4 p5',
    'position':'packet cmd position busy', 'sound':'id level',
    'disp':'green register', 'scan':'green count', 'lcd':'green'
}


def read_events(trace):
    modes={}
    completed=defaultdict(deque)
    for line in trace.with_name('af.lens').read_text().splitlines():
        values=line.split()
        if len(values)==4 and values[0]=='drive':
            packet,cycles,position=map(int,values[1:])
            completed[packet].append((cycles,position))
        elif len(values)==3:
            idx,mode,slots=map(int,values)
            modes[idx]=(mode,slots)
    events=[]
    # A buffered write in progress can leave a partial line on timeout.
    for line in trace.read_text().rpartition('\n')[0].splitlines():
        t,v,event,*values=line.split()
        row=dict(event=event,wall_ns=int(t),virtual_ns=int(v))
        row.update(zip(FIELDS[event].split(),map(int,values),strict=True))
        if row.get('packet') in modes and (event=='rx' or row.get('cmd')==9):
            row['mode'],row['slots']=modes[row['packet']]
        if event=='drive' and completed[row['last_packet']]:
            row['cycles'],row['encoder']=completed[row['last_packet']].popleft()
        events.append(row)
    return events


def cadence(events,kind,select):
    """Summarize contiguous runs. Never bridge two different frame modes."""
    seq=[r for r in events if r['event']==kind]
    intervals={'wall':[],'virtual':[]}
    worst={'wall':0.,'virtual':0.}
    previous=None
    frames=0
    for r in seq:
        if not select(r):
            previous=None
            continue
        frames+=1
        if previous is None:
            start=r
            ticks=0
        else:
            ticks+=1
            for clock,deltas in intervals.items():
                k=clock+'_ns'
                deltas.append((r[k]-previous[k])/1e6)
                slip=(r[k]-start[k])/1e6-ticks*1000/120
                worst[clock]=max(worst[clock],abs(slip))
        previous=r
    stats={'frames':frames,'intervals':len(intervals['wall'])}
    for clock,deltas in intervals.items():
        stats[clock+'_ms']=round(statistics.median(deltas),3) if deltas else None
        if deltas:
            mean=statistics.mean(deltas)
            stats[clock]=dict(mean_ms=round(mean,3),hz=round(1000/mean,3) if mean else None,
                max_ms=round(max(deltas),3),max_abs_drift_vs_120_ms=round(worst[clock],3),
                max_abs_drift_frames=round(worst[clock]*.12,3))
    return stats


def analyse(rows):
    start=next(i for i,r in enumerate(rows) if r['event']=='contact' and r['down'])
    zero=rows[start]
    before=[r for r in rows[:start] if r['event']=='rx']
    assert before, 'No pre-press 09 feedback'
    events=rows[start:]
    def stamp(r):
        return {clock+'_ms':round((r[clock+'_ns']-zero[clock+'_ns'])/1e6,3)
                for clock in ('wall','virtual')}
    for r in events:
        r.update(stamp(r))
    def first(event,predicate=lambda r:True):
        return next((r for r in events if r['event']==event and predicate(r)),None)
    def marks():
        yield 'key',first('key')
        yield 'first_tx09',first('tx',lambda r:r['cmd']==9)
        yield 'sg120',first('sensor',lambda r:r['sg0']==r['sg1']==589)
        yield 'rate120',first('rx',lambda r:r.get('mode')==0 and r.get('slots')==2)
        yield 'target',first('tx',lambda r:r['target']>=0)
        yield 'movement',next((r for r in events if 'position' in r and
                                r['position']!=before[-1]['position']),None)
        for kind in ('disp','scan','lcd'):
            yield kind,first(kind,lambda r:r['green'])
        yield 'sound',first('sound',lambda r:r['id']==5)
    times={k:stamp(r) if r else None for k,r in marks()}
    lcd=times['lcd']
    measured=[r for r in events if lcd is None or r['wall_ms']<=lcd['wall_ms']]
    # Separate the pre-switch interval, emitted 09 transfers and actual
    # V020 mode 0 feedback. Count a missed frame as timing error, not as
    # a new acquisition or a synthetic intermediate sample.
    stats={
        'sensor':cadence(measured,'sensor',lambda r:True),
        'drive120':cadence(measured,'drive',lambda r:True),
        'sensor589':cadence(measured,'sensor',lambda r:r['sg0']==r['sg1']==589),
        'tx09':cadence(measured,'tx',lambda r:r['cmd']==9),
        'tx120':cadence(measured,'tx',lambda r:r['cmd']==9 and r.get('mode')==0 and r.get('slots')==2),
        'mode120':cadence(measured,'rx',lambda r:r.get('mode')==0 and r.get('slots')==2),
    }
    requests=[r for r in measured if r['event']=='tx' and r['target']>=0]
    targets=[r['target'] for r in requests]
    pulses=[r for r in measured if r['event']=='drive']
    completed=sum(r.get('cycles')==2 for r in pulses)
    # A repeated target is still a command. Distinguish it from a new
    # destination, and measure reversals using actual encoder feedback.
    travel=[before[-1]['position']]+[r['encoder'] for r in pulses if 'encoder' in r]
    directions=[b>a for a,b in zip(travel,travel[1:]) if abs(b-a)>3]
    return dict(origin=zero,baseline=before[-1],times=times,cadence=stats,
                two_slot_frames=completed,drive_edges=len(pulses),
                target_changes=sum(a!=b for a,b in zip(targets,targets[1:])),
                reversals=sum(a!=b for a,b in zip(directions,directions[1:])),
                targets=targets,events=events,
                lcd_within_100ms=bool(lcd and lcd['wall_ms']<=100))


def measure(mm,timeout,quick):
    with tempfile.TemporaryDirectory(prefix='fp2-af-',dir='/tmp') as folder:
        home=Path(folder)
        with camera(home) as (api,wait,base):
            trace=next(home.glob('fp2-cpu-*/af.trace'),None)
            assert trace, 'No af.trace. Rebuild the board with af_trace.inc and enable FP2_AF_TRACE.'
            index={18:0,40:236}[mm]
            api('lens/zoom',str(index).encode())
            wait(lambda s:s['live'] and s['lensAF'] and s['focal10']==mm*10 and s['zoomIndex']==index)
            time.sleep(2)
            state=json.loads(api('state'))
            assert state['focusDistanceMm']==0x7fffffff,('not infinity',mm,state['focusPosition'],state['focusDistanceMm'])
            panel=trace.with_name('panel.bgra')
            assert not outlines(panel.read_bytes())
            with trace.open('rb') as source:
                source.seek(0,2)
                api('shutter',b'1')
                try:
                    end=time.monotonic()+timeout
                    green=sound=False
                    boxes=[]
                    partial=b''
                    while time.monotonic()<end:
                        *complete,partial=(partial+source.read()).split(b'\n')
                        for line in complete:
                            if b' lcd ' in line:
                                green|=int(line.split()[3])>0
                            if b' sound 5 ' in line:
                                sound=True
                        if green and sound:
                            # The first enabled green rectangles can precede the
                            # outer black strokes. Keep the original LCD stamp
                            # and require complete borders before full press.
                            boxes=outlines(panel.read_bytes())
                            if boxes:
                                break
                        time.sleep(.012)
                    events=read_events(trace)
                    body=analyse(events)
                    final=json.loads(api('state'))
                    body.update(focal_mm=mm,focus_mm=final['focusDistanceMm'],
                                boxes=boxes,green=green,sound=sound)
                    print(mm,'mm',body['times'],'targets',body['targets'],
                          'distance',body['focus_mm'],'120 Hz timing',
                          {k:v.get('wall') for k,v in body['cadence'].items()
                           if k in ('sensor589','drive120','tx120','mode120')},flush=True)
                    if not quick and green and sound and boxes:
                        api('photo',b'')
                finally:
                    api('shutter',b'0')
            if not quick and green and sound and boxes:
                wait(lambda s:list(base.rglob('*.JPG')),60)
                photo,=base.rglob('*.JPG')
                tags=json.loads(subprocess.check_output(['exiftool','-j','-n','-FocalLength',
                    '-SubjectDistance','-FocusSetting','-AFMode',photo]))[0]
                tags.pop('SourceFile')
                body['exif']=tags
                print('EXIF',tags,flush=True)
            return body


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mm',type=int,choices=[18,40],help='default: two separate cold boots')
    parser.add_argument('--timeout',type=float,default=60)
    parser.add_argument('--quick',action='store_true',help='check lens feedback without taking a JPEG')
    parser.add_argument('--json',type=Path)
    args=parser.parse_args()
    os.environ['FP2_AF_TRACE']='1'
    runs=[]
    for mm in ([args.mm] if args.mm else (18,40)):
        runs.append(measure(mm,args.timeout,args.quick))
        if args.json:
            args.json.write_text(json.dumps(runs,indent=2)+'\n')
    for run in runs:
        assert run['green'] and run['sound'] and run['boxes'],run['times']
        assert run['baseline']['distance']==0x7fffffff
        assert run['baseline']['focal10']==run['focal_mm']*10
        assert run['times']['disp'] and run['times']['movement'] and run['targets']
        assert run['cadence']['mode120']['intervals']>0
        assert run['two_slot_frames']>0 and run['drive_edges']-run['two_slot_frames']<=1
        assert abs(run['drive_edges']-run['cadence']['sensor589']['frames'])<=1
        assert abs(run['focus_mm']-500)<60,run['focus_mm']
        if not args.quick:
            exif=run['exif']
            assert exif['FocusSetting']=='AF' and exif['FocalLength']==run['focal_mm'],exif
            assert abs(exif['SubjectDistance']*1000-500)<60,exif


if __name__=='__main__':
    main()
