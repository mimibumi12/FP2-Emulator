"""Reproject the factory line drawings into the existing FP2 control UV layout."""
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
PDF=ROOT/'.local/原厂资料/FP2_SC.pdf'
OUT=ROOT/'assets/FP2_GLB/work/controls.png'

def build():
    import pymupdf
    doc=pymupdf.open(PDF)
    paths=doc[20].get_drawings()
    assert len(paths)==963 and len(paths[770]['items'])==132
    out=['<svg xmlns="http://www.w3.org/2000/svg" width="2048" height="2048">',
         '<rect width="2048" height="2048" fill="#131416"/>',
         '<path d="M0 0H2048V608H0Z M1200 640H2048V1040H1200Z M0 1340H2048V1556H0Z M0 1576H240V2032H0Z" fill="#252629"/>']
    # Undo the axonometric projection on the top, back and lower strip.
    def mark(first,last,x,y,w,h,face='back',color='#e1e1df'):
        def unproject(p):
            a,b=p
            if face=='side':return a,b-.639*a
            if face=='top':
                return a-b/.639,b+.202*a
            return a,b+a*(.202 if face=='strip' else .181)
        curves=[]
        for i in range(first,last+1):
            cmds=[]
            lastpoint=None
            for kind,start,*rest in paths[i]['items']:
                if lastpoint!=start:
                    cmds.append(('M', [unproject(start)]))
                cmds.append((kind.upper(),[unproject(pt) for pt in rest]))
                lastpoint=rest[-1]
            curves.append(cmds)
        points=np.array([pt for cmds in curves for _,pts in cmds for pt in pts])
        lo=points.min(axis=0);hi=points.max(axis=0)
        def xy(pt):
            u,v=((pt-lo)/(hi-lo)-.5)*[w,h]+[x,y]
            return f'{u:.3f} {v:.3f}'
        for cmds in curves:
            data=''.join(k+' '.join(map(xy,pts)) for k,pts in cmds)
            out.append(f'<path fill="{color}" fill-rule="evenodd" d="{data}"/>')
    def top(i,j,x,z,w,h):
        mark(i,j,1024+(x-15)*2048/108,304+z*19,w*2048/108,h*19,'top')
    # Both factory top views place REC 9.5 mm left of the record button
    # and on the same line as the switch legends, 11.55 mm ahead of Φ.
    row=-11.55
    top(343,347,-29.2,row,10.2,1.84)  # POWER
    top(339,342,-15.43,row,6.57,1.84)
    top(337,338,-9.41,row,2.24,2.04)
    top(332,336,-2.53,row,8.03,1.84)
    top(348,350,18.9,row,5.38,1.84)  # REC
    top(770,770,32.54,7.35,2.23,2.35)
    top(351,352,35.85,7.35,2.67,2.19)
    for col,(i,j,w,h) in enumerate([(353,356,5.92,1.61),(389,390,3.19,1.94),
            (391,393,4.32,1.63),(384,388,7.54,1.62),(375,383,2.45,2.45)]):
        mark(i,j,200+400*col,840,w*40,h*40)
    for col,(i,j,w,h) in enumerate([(372,373,3.88,2.97),(369,371,4.47,2.79),
            (363,367,7.57,1.58),(359,362,6.34,1.58)]):
        mark(i,j,250+500*col,1181,w*50,h*50,'strip')
    mark(357,358,1024+(30-15)*2048/114,1439,50,60,'strip','#999a9d')
    mark(774,776,120+3.94*240/34,1804-4.2*456/64,12.4,28.6,'side')  # USB 10G
    out.append('</svg>')
    # Bake twice the original texel density. No photography or manual page
    # is included in the mesh, only the paths of the physical markings.
    with pymupdf.open(stream=''.join(out).encode(),filetype='svg') as vector:
        vector[0].get_pixmap(matrix=pymupdf.Matrix(2,2)).save(str(OUT))

if __name__=='__main__':
    build()
