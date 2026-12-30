import cadquery as cq
import numpy as np
from pathlib import Path
step=Path(__file__).resolve().parents[3]/'.local/原厂资料/Sigma_FP2_ver1.STEP'
s=cq.importers.importStep(str(step)).val()
print(vars(s.BoundingBox()),len(s.Faces()),flush=True)
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
from OCP.TopAbs import TopAbs_REVERSED
BRepMesh_IncrementalMesh(s.wrapped,.018,False,.14,True)
vs=[]; ts=[]; ns=[]; ids=[]
for i,f in enumerate(s.Faces()):
 l=TopLoc_Location()
 t=BRep_Tool.Triangulation_s(f.wrapped,l)
 if not t: continue
 v=np.array([t.Node(j+1).Transformed(l.Transformation()).Coord() for j in range(t.NbNodes())])
 tri=np.array([t.Triangle(j+1).Get() for j in range(t.NbTriangles())])-1
 if f.wrapped.Orientation()==TopAbs_REVERSED:tri=tri[:,::-1]
 ts.extend(tri+len(vs));vs.extend(v); ids.extend([i]*len(tri))
 a=f.Area()
 if a>1: print('%4d %8.2f %-10s'%(i,a,f.geomType()),' '.join('%7.2f'%x for x in [*v.min(0),*v.max(0)]))
np.savez('body.npz',v=vs,t=ts,i=ids)
print(len(vs),len(ts))
