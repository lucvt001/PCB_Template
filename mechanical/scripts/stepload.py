"""Load a STEP assembly via XCAF and flatten it to (shape, colour, name) leaves with face colours."""
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorType
from OCP.TDF import TDF_Label
from OCP.OCP.collections import Sequence_TDF_Label as TDF_LabelSequence
from OCP.TDataStd import TDataStd_Name
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
from OCP.TopLoc import TopLoc_Location
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID, TopAbs_SHELL
from OCP.IFSelect import IFSelect_RetDone

CTYPES = (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen)


def _rgb(c):
    return (round(c.Red(), 3), round(c.Green(), 3), round(c.Blue(), 3))


def _color(ctool, label=None, shape=None):
    c = Quantity_Color()
    for t in CTYPES:
        if label is not None and ctool.GetColor_s(label, t, c):
            return _rgb(c)
        if shape is not None and ctool.GetColor(shape, t, c):
            return _rgb(c)
    return None


def _name(label):
    n = TDataStd_Name()
    if label.FindAttribute(TDataStd_Name.GetID_s(), n):
        return n.Get().ToExtString()
    return ""


def load(path):
    doc = TDocStd_Document(TCollection_ExtendedString("doc"))
    r = STEPCAFControl_Reader()
    r.SetColorMode(True); r.SetNameMode(True); r.SetLayerMode(False)
    if r.ReadFile(path) != IFSelect_RetDone:
        raise RuntimeError("read failed")
    r.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    leaves = []  # dicts: shape (located), color, name, face_colors {face(located): rgb}

    def walk(label, loc, inherited, name):
        own = _color(ct, label)
        col = own or inherited
        if st.IsReference_s(label):
            ref = TDF_Label(); st.GetReferredShape_s(label, ref)
            walk(ref, loc, col, name or _name(label)); return
        if st.IsAssembly_s(label):
            comps = TDF_LabelSequence(); st.GetComponents_s(label, comps, False)
            for i in range(1, comps.Length() + 1):
                c = comps.Value(i)
                walk(c, loc.Multiplied(st.GetLocation_s(c)), col, _name(c) or name)
            return
        shape = st.GetShape_s(label)
        # face-level colours on sub-shape labels
        fcols = {}
        subs = TDF_LabelSequence(); st.GetSubShapes_s(label, subs)
        for i in range(1, subs.Length() + 1):
            sl = subs.Value(i); sc = _color(ct, sl)
            if sc is None:
                continue
            ss = st.GetShape_s(sl)
            ex = TopExp_Explorer(ss, TopAbs_FACE)
            while ex.More():
                fcols[ex.Current()] = sc; ex.Next()
        if col is None:
            col = _color(ct, shape=shape)
        leaves.append(dict(shape=shape, loc=loc, color=col or (0.7, 0.7, 0.7),
                           name=name or _name(label), fcols=fcols))

    free = TDF_LabelSequence(); st.GetFreeShapes(free)
    for i in range(1, free.Length() + 1):
        walk(free.Value(i), TopLoc_Location(), None, _name(free.Value(i)))
    return leaves


def count(shape, kind):
    ex = TopExp_Explorer(shape, kind); n = 0
    while ex.More():
        n += 1; ex.Next()
    return n
