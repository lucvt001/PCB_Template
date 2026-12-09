"""Make a lightweight STEP: one part, touching solids fused, face colours kept.

usage: python lighten_step.py IN.step OUT.step [--fuzzy MM] [--no-fuse] [--name NAME]

Setup and the full export steps: README.md in this folder (mechanical/scripts).

What it does: reads the KiCad STEP export, drops the assembly tree (one part, no components),
fuses all touching solids into one body (fuzzy tolerance 0.001 mm), carries every face colour
through the fuse, and writes AP214 without 2D p-curves (smaller file).
"""
import sys, time, argparse
sys.path.insert(0, __import__("os").path.dirname(__file__))
from stepload import load, count
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID, TopAbs_SHELL
from OCP.TopExp import TopExp_Explorer
from OCP.OCP.collections import List_TopoDS_Shape as TopTools_ListOfShape, IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as TopTools_IndexedMapOfShape
from OCP.TopExp import TopExp
from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
from OCP.BRep import BRep_Builder
from OCP.TopoDS import TopoDS_Compound
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString, TCollection_AsciiString
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorType
from OCP.TDataStd import TDataStd_Name
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.Interface import Interface_Static
from OCP.IFSelect import IFSelect_RetDone

ap = argparse.ArgumentParser()
ap.add_argument("inp"); ap.add_argument("out")
ap.add_argument("--fuzzy", type=float, default=0.001, help="fuse tolerance in mm")
ap.add_argument("--no-fuse", action="store_true")
ap.add_argument("--name", default="PCB")
a = ap.parse_args()

t0 = time.time()
leaves = load(a.inp)
print(f"loaded {len(leaves)} leaves in {time.time()-t0:.1f} s")

# 1. Placed solids/shells and a colour per placed face.
solids, shells = [], []
fmap = TopTools_IndexedMapOfShape()   # placed faces -> index
fcol = []                             # colour per index
for lf in leaves:
    placed = lf["shape"].Moved(lf["loc"])
    # face colours were recorded on the unplaced shape: index them the same way
    local = TopTools_IndexedMapOfShape()
    for f, c in lf["fcols"].items():
        local.Add(f)
    lc = {}
    for f, c in lf["fcols"].items():
        lc[local.FindIndex(f)] = c
    ex = TopExp_Explorer(lf["shape"], TopAbs_FACE)
    while ex.More():
        f = ex.Current()
        i = local.FindIndex(f)
        c = lc.get(i, lf["color"]) if i else lf["color"]
        pf = f.Moved(lf["loc"])
        j = fmap.Add(pf)
        if j > len(fcol):
            fcol.append(c)
        ex.Next()
    ex = TopExp_Explorer(placed, TopAbs_SOLID)
    n = 0
    while ex.More():
        solids.append(ex.Current()); n += 1; ex.Next()
    if n == 0:
        shells.append(placed)
print(f"{len(solids)} solids, {len(shells)} surface-only parts, {fmap.Extent()} faces")

# 2. Fuse all solids (touching ones merge), keep history for colours.
result_parts = []
if a.no_fuse or len(solids) < 2:
    result_parts = list(solids)
    hist = None
else:
    t = time.time()
    args, tools = TopTools_ListOfShape(), TopTools_ListOfShape()
    args.Append(solids[0])
    for s in solids[1:]:
        tools.Append(s)
    op = BRepAlgoAPI_Fuse()
    op.SetArguments(args); op.SetTools(tools)
    op.SetRunParallel(True); op.SetFuzzyValue(a.fuzzy); op.SetNonDestructive(True)
    op.Build()
    if not op.IsDone():
        raise SystemExit("fuse failed")
    hist = op
    ex = TopExp_Explorer(op.Shape(), TopAbs_SOLID)
    while ex.More():
        result_parts.append(ex.Current()); ex.Next()
    print(f"fused in {time.time()-t:.1f} s -> {len(result_parts)} solids")

# 3. Colour of every result face, via the fuse history.
rcol = {}  # result face index (in rmap) -> colour
rmap = TopTools_IndexedMapOfShape()
comp = TopoDS_Compound(); bb = BRep_Builder(); bb.MakeCompound(comp)
for s in result_parts + shells:
    bb.Add(comp, s)
TopExp.MapShapes_s(comp, TopAbs_FACE, rmap)
for i in range(1, fmap.Extent() + 1):
    f, c = fmap.FindKey(i), fcol[i - 1]
    if hist is None:
        k = rmap.FindIndex(f)
        if k: rcol[k] = c
        continue
    if hist.IsDeleted(f):
        continue
    mods = hist.Modified(f)
    if mods.Size() == 0:
        k = rmap.FindIndex(f)
        if k: rcol[k] = c
    else:
        for m in mods:
            k = rmap.FindIndex(m)
            if k: rcol[k] = c
print(f"coloured {len(rcol)} of {rmap.Extent()} result faces")

# 4. Write one part with face colours (solid colour where uniform).
doc = TDocStd_Document(TCollection_ExtendedString("out"))
st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
root = st.AddShape(comp, False, False)
TDataStd_Name.Set_s(root, TCollection_ExtendedString(a.name))
qc = {}
def q(c):
    if c not in qc:
        qc[c] = Quantity_Color(c[0], c[1], c[2], Quantity_TOC_RGB)
    return qc[c]
nsolidcol = nfacecol = 0
for s in result_parts + shells:
    fl = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(s, TopAbs_FACE, fl)
    cs = [rcol.get(rmap.FindIndex(fl.FindKey(i))) for i in range(1, fl.Extent() + 1)]
    known = {c for c in cs if c}
    if len(known) <= 1:
        c = known.pop() if known else (0.7, 0.7, 0.7)
        lab = st.AddSubShape(root, s)
        if not lab.IsNull():
            ct.SetColor(lab, q(c), XCAFDoc_ColorType.XCAFDoc_ColorSurf); nsolidcol += 1
    else:
        for i, c in enumerate(cs, 1):
            if c is None:
                continue
            lab = st.AddSubShape(root, fl.FindKey(i))
            if not lab.IsNull():
                ct.SetColor(lab, q(c), XCAFDoc_ColorType.XCAFDoc_ColorSurf); nfacecol += 1
print(f"colour labels: {nsolidcol} bodies, {nfacecol} faces")

Interface_Static.SetCVal_s("write.step.schema", "AP214IS")
Interface_Static.SetCVal_s("write.step.unit", "MM")
Interface_Static.SetIVal_s("write.surfacecurve.mode", 0)  # no 2D p-curves: much smaller file
w = STEPCAFControl_Writer(); w.SetColorMode(True); w.SetNameMode(True)
w.Transfer(doc, STEPControl_AsIs)
if w.Write(a.out) != IFSelect_RetDone:
    raise SystemExit("write failed")
print(f"wrote {a.out} in {time.time()-t0:.1f} s total")
