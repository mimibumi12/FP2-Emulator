import cadquery as cq,numpy as np
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
from OCP.TopAbs import TopAbs_REVERSED
from OCP.BRepGProp import BRepGProp_Face
from OCP.gp import gp_Pnt,gp_Vec
p=gp_Pnt();n=gp_Vec()
def xy(z):return cq.Workplane('XY',origin=(0,0,z))
base=xy(-.01).circle(5.35).extrude(1.91).edges('>Z').fillet(.25)
plate=(xy(1.9).moveTo(-4.6,-3.7).threePointArc((0,5.9),(4.6,-3.7)).spline([(4.26,-4.8),(5.37,-6.3)],includeCurrent=True,tangents=[(-.63,-.78),(.9,-.43)]).threePointArc((7.08,-9),(4.3,-11.75)).lineTo(-4.3,-11.75).threePointArc((-7.08,-9),(-5.37,-6.3)).spline([(-4.26,-4.8),(-4.6,-3.7)],includeCurrent=True,tangents=[(.9,.43),(-.63,.78)]).close().extrude(2.05))
plate=plate.cut(xy(1.4).center(0,-8.8).slot2D(10.3,2.45).extrude(4)).edges('>Z or <Z').fillet(.2)
cap=xy(3.95).circle(5.83).extrude(1.95).edges('>Z').fillet(.5)
cap=cap.cut(xy(5.2).slot2D(10.5,1.25).extrude(1.4)).edges('>Z').fillet(.13)
vs=[]; ts=[]; ns=[]; ids=[]
for i,obj in enumerate([base,plate,cap]):
 s=obj.val()
 assert s.isValid()
 BRepMesh_IncrementalMesh(s.wrapped,.02,False,.2,True)
 for f in s.Faces():
  l=TopLoc_Location()
  t=BRep_Tool.Triangulation_s(f.wrapped,l)
  v=np.array([t.Node(j+1).Transformed(l.Transformation()).Coord() for j in range(t.NbNodes())])
  g=BRepGProp_Face(f.wrapped)
  for j in range(t.NbNodes()):
   g.Normal(*t.UVNode(j+1).Coord(),p,n)
   ns.append(n.Coord())
  tri=np.array([t.Triangle(j+1).Get() for j in range(t.NbTriangles())])-1
  if f.wrapped.Orientation()==TopAbs_REVERSED:tri=tri[:,::-1]
  ts.extend(tri+len(vs));vs.extend(v); ids.extend([i]*len(tri))
np.savez('lug.npz',v=vs,t=ts,n=ns,i=ids)
