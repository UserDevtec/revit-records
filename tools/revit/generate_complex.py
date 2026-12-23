"""Run via pyRevit 2026 in an isolated session with the C# extractor built."""

import os, math, traceback, json, clr
import Autodesk.Revit.DB as D
from System.Collections.Generic import List
from Autodesk.Revit.DB.Structure import StructuralType

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(
    os.path.join(ROOT, "native", "RevitRecords.dll")
)
from RevitRecords import Extractor

app = __revit__.Application
root = os.environ["REVIT_FIXTURES"]
if not os.path.isdir(root):
    os.makedirs(root)
template = os.environ.get(
    "GENERIC_TEMPLATE",
    r"C:\ProgramData\Autodesk\RVT 2026\Family Templates\English\Metric Generic Model.rft",
)


def p(x, y, z=0):
    return D.XYZ(x / 304.8, y / 304.8, z / 304.8)


def rect(x, y, w, h):
    pts = [p(x, y), p(x + w, y), p(x + w, y + h), p(x, y + h)]
    return [D.Line.CreateBound(a, b) for a, b in zip(pts, pts[1:] + pts[:1])]


def mark(el, name):
    for code, val in [
        (D.BuiltInParameter.ALL_MODEL_MARK, name),
        (D.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, "Example " + name),
    ]:
        param = el.get_Parameter(code)
        if param and not param.IsReadOnly:
            param.Set(val)
    return el


def place(doc, kind, at, level=None):
    f = doc.LoadFamily(os.path.join(root, kind + ".rfa"))
    symbol = next(
        t
        for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
        if t.Family.Name == kind
    )
    if not symbol.IsActive:
        symbol.Activate()
        doc.Regenerate()
    if level:
        return doc.Create.NewFamilyInstance(
            at, symbol, level, StructuralType.NonStructural
        )
    return doc.FamilyCreate.NewFamilyInstance(at, symbol, StructuralType.NonStructural)


templates = {
    "Drum": "Metric Furniture.rft",
    "Locker": "Metric Casework.rft",
    "Unit": "Metric Mechanical Equipment.rft",
    "Panel": "Metric Electrical Equipment.rft",
}


def round_profile(x, y, r):
    return [
        D.Arc.Create(p(x, y), r / 304.8, a, a + math.pi, D.XYZ.BasisX, D.XYZ.BasisY)
        for a in (0.0, math.pi)
    ]


def family(doc, name):
    if name in templates:
        fm = doc.FamilyManager
        fm.NewType(name + " A")
        custom = fm.AddParameter(
            "Test span", D.GroupTypeId.Geometry, D.SpecTypeId.Length, False
        )
        fm.Set(custom, 1465 / 304.8)
        text = fm.AddParameter(
            "Service code", D.GroupTypeId.IdentityData, D.SpecTypeId.String.Text, True
        )
        fm.Set(text, "Item " + name)
        plane = D.SketchPlane.Create(
            doc, D.Plane.CreateByNormalAndOrigin(D.XYZ.BasisZ, D.XYZ.Zero)
        )
        profile = D.CurveArray()
        for edge in (
            round_profile(0, 0, 430) if name == "Drum" else rect(-230, -170, 460, 340)
        ):
            profile.Append(edge)
        loops = D.CurveArrArray()
        loops.Append(profile)
        doc.FamilyCreate.NewExtrusion(True, loops, plane, 875 / 304.8)
        return
    child = name == "Insert"
    doc.FamilyManager.NewType("Small" if child else "Assembly")
    if child:
        doc.OwnerFamily.get_Parameter(D.BuiltInParameter.FAMILY_SHARED).Set(1)
    else:
        mark(place(doc, "Insert", p(420, 285, 150)), "Nested")
    plane = D.SketchPlane.Create(
        doc, D.Plane.CreateByNormalAndOrigin(D.XYZ.BasisZ, D.XYZ.Zero)
    )
    profile = D.CurveArray()
    for crv in (rect(0, 0, 320, 215) if child else rect(0, 0, 1500, 800)):
        profile.Append(crv)
    loops = D.CurveArrArray()
    loops.Append(profile)
    doc.FamilyCreate.NewExtrusion(True, loops, plane, (650 if child else 150) / 304.8)


def project(doc, name, k):
    level = D.Level.Create(doc, 0.0)
    level.Name = "Ground " + str(k)
    if name == "equipment":
        for j, kind in enumerate(sorted(templates)):
            x = 1200 + 2400 * j
            pos = p(x, 1900 + k * 230)
            inst = mark(place(doc, kind, pos, level), kind + "-" + str(k))
            inst.LookupParameter("Service code").Set("Unit " + str(j + 10 + k))
            if k:
                D.ElementTransformUtils.RotateElement(
                    doc,
                    inst.Id,
                    D.Line.CreateBound(pos, p(x, 1900 + k * 230, 1000)),
                    0.48,
                )
    if name == "circle":
        ft = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.FloorType)
            if not t.IsFoundationSlab
        )
        loops = List[D.CurveLoop]()
        outlines = [round_profile(2600, 3300, 2400 + 360 * k)]
        if k:
            outlines.append(round_profile(2500, 3500, 620))
        for edges in outlines:
            loop = D.CurveLoop()
            for edge in edges:
                loop.Append(edge)
            loops.Add(loop)
        mark(D.Floor.Create(doc, loops, ft.Id, level.Id), "Disk")
    if name in ("arc", "combined"):
        angle = 0.28 * k
        curve = D.Arc.Create(
            p(-1500 + 700 * k, 12000 + k * 1000),
            (4120 + 525 * k) / 304.8,
            angle,
            angle + 1.25 + k * 0.25,
            D.XYZ.BasisX,
            D.XYZ.BasisY,
        )
        wall = mark(D.Wall.Create(doc, curve, level.Id, False), "Arc-" + str(k))
        wall.get_Parameter(D.BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(
            (3100 + 100 * k) / 304.8
        )
    if name in ("cut", "combined"):
        wall = mark(
            D.Wall.Create(
                doc,
                D.Line.CreateBound(p(-2000, -2600), p(10500, -2600)),
                level.Id,
                False,
            ),
            "Front",
        )
        wall.get_Parameter(D.BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(3400 / 304.8)
        doc.Regenerate()
        doc.Create.NewOpening(
            wall, p(400 + k * 100, -2600, 850), p(2200 + k * 350, -2600, 2250 + k * 100)
        )
    if name in ("void", "combined"):
        ft = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.FloorType)
            if not t.IsFoundationSlab
        )
        loops = List[D.CurveLoop]()
        profiles = [
            rect(-1000, 300, 12000, 7500),
            rect(500 + k * 600, 1500, 1830 + 100 * k, 2450),
        ]
        if k > 0:
            profiles.append(rect(6300, 4200, 1600, 1300))
        for curves in profiles:
            loop = D.CurveLoop()
            for c in curves:
                loop.Append(c)
            loops.Add(loop)
        mark(D.Floor.Create(doc, loops, ft.Id, level.Id), "Perforated")
    if name in ("grid", "combined"):
        for i in range(3):
            grid = D.Grid.Create(
                doc,
                D.Line.CreateBound(p(i * 3900, -4000), p(i * 3900 + 400 * k, 10000)),
            )
            grid.Name = "Axis " + str(i + 1)
        plane = D.SketchPlane.Create(
            doc, D.Plane.CreateByNormalAndOrigin(D.XYZ.BasisZ, D.XYZ.Zero)
        )
        doc.Create.NewModelCurve(
            D.Line.CreateBound(p(-3200, 6750), p(6700, 7250)), plane
        )
    if name in ("pipe", "duct", "tray", "conduit"):
        from Autodesk.Revit.DB.Plumbing import Pipe, PipeType, PipingSystemType
        from Autodesk.Revit.DB.Mechanical import Duct, DuctType, MechanicalSystemType
        from Autodesk.Revit.DB.Electrical import (
            CableTray,
            CableTrayType,
            Conduit,
            ConduitType,
        )

        def first(cls):
            return D.FilteredElementCollector(doc).OfClass(cls).FirstElementId()

        start = p(320 + 700 * k, -1700, 2200)
        end = p(8500, 4300 + k * 1100, 2200 + 300 * k)
        if name == "pipe":
            el = Pipe.Create(
                doc, first(PipingSystemType), first(PipeType), level.Id, start, end
            )
            el.get_Parameter(D.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM).Set(
                (75 + 25 * k) / 304.8
            )
        elif name == "duct":
            el = Duct.Create(
                doc, first(MechanicalSystemType), first(DuctType), level.Id, start, end
            )
        elif name == "tray":
            el = CableTray.Create(doc, first(CableTrayType), start, end, level.Id)
        else:
            el = Conduit.Create(doc, first(ConduitType), start, end, level.Id)
        mark(el, name + "-" + str(k))
    if name in ("ceiling", "roof"):
        outline = rect(-900, 1250, 8900 + k * 2400, 5410 + k * 500)
        if name == "ceiling":
            loops = List[D.CurveLoop]()
            loop = D.CurveLoop()
            for c in outline:
                loop.Append(c)
            loops.Add(loop)
            ceiling = mark(
                D.Ceiling.Create(doc, loops, D.ElementId.InvalidElementId, level.Id),
                "Overhead",
            )
            ceiling.get_Parameter(
                D.BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM
            ).Set((2880 + 350 * k) / 304.8)
        else:
            roof_type = next(iter(D.FilteredElementCollector(doc).OfClass(D.RoofType)))
            profile = D.CurveArray()
            for c in outline:
                profile.Append(c)
            roof = doc.Create.NewFootPrintRoof(
                profile,
                level,
                roof_type,
                clr.Reference[D.ModelCurveArray](D.ModelCurveArray()),
            )
            mark(roof, "Roof")
            roof.get_Parameter(D.BuiltInParameter.ROOF_LEVEL_OFFSET_PARAM).Set(
                (4000 + 650 * k) / 304.8
            )
    if name in ("nested", "combined"):
        inst = mark(place(doc, "Carrier", p(3250 + k * 350, 5200, 0), level), "Parent")
        if k:
            D.ElementTransformUtils.RotateElement(
                doc,
                inst.Id,
                D.Line.CreateBound(
                    p(3250 + k * 350, 5200), p(3250 + k * 350, 5200, 2000)
                ),
                0.3 * k,
            )


def build(name, k=0):
    fam = name in ("Insert", "Carrier") or name in templates
    doc = (
        app.NewFamilyDocument(
            os.path.join(os.path.dirname(template), templates[name])
            if name in templates
            else template
        )
        if fam
        else app.NewProjectDocument(D.UnitSystem.Metric)
    )
    key = name if fam else name + str(k)
    try:
        tx = D.Transaction(doc, "Synthetic " + name)
        tx.Start()
        try:
            if fam:
                family(doc, name)
            else:
                project(doc, name, k)
            if tx.Commit() != D.TransactionStatus.Committed:
                raise RuntimeError("Commit failed")
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        doc.SaveAs(os.path.join(root, key + (".rfa" if fam else ".rvt")))
        Extractor.Write(doc, os.path.join(root, key + ".jsonl"))
    finally:
        doc.Close(False)


for name, k in (
    [
        ("arc", 0),
        ("cut", 0),
        ("void", 0),
        ("grid", 0),
        ("Insert", 0),
        ("Carrier", 0),
        ("nested", 0),
        ("combined", 1),
        ("combined", 2),
        ("ceiling", 0),
        ("ceiling", 1),
        ("roof", 0),
        ("roof", 1),
    ]
    + [(m, i) for i in [0, 1] for m in ["pipe", "duct", "tray", "conduit"]]
    + [(t, 0) for t in sorted(templates)]
    + [(m, i) for i in [0, 1] for m in ["equipment", "circle"]]
):
    if os.path.exists(
        os.path.join(root, (name if name[0].isupper() else name + str(k)) + ".jsonl")
    ):
        continue
    try:
        build(name, k)
    except Exception:
        with open(os.path.join(root, name + str(k) + ".error"), "w") as f:
            f.write(traceback.format_exc())
