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


controls = {
    "Triple": "LabDepth * 3",
    "Half": "LabDepth / 2",
    "Sum": "LabDepth + LabDepth",
    "Difference": "LabDepth - LabOffset",
    "Manual": None,
}
templates = {
    "Linked": "Metric Generic Model.rft",
    "Detached": "Metric Generic Model.rft",
    "Seat": "Metric Furniture.rft",
    "Cabinet": "Metric Casework.rft",
    "Pump": "Metric Mechanical Equipment.rft",
    "Rack": "Metric Generic Model.rft",
    "Bay": "Metric Generic Model.rft",
}


templates.update({key: "Metric Generic Model.rft" for key in controls})


def family(doc, name, k):
    fm = doc.FamilyManager
    fm.NewType("Standard")
    if name in ("Seat", "Rack", "Linked"):
        doc.OwnerFamily.get_Parameter(D.BuiltInParameter.FAMILY_SHARED).Set(1)
    depth = fm.AddParameter(
        "LabDepth", D.GroupTypeId.Geometry, D.SpecTypeId.Length, False
    )
    note = fm.AddParameter(
        "LabCode", D.GroupTypeId.IdentityData, D.SpecTypeId.String.Text, True
    )
    free = fm.AddParameter(
        "LabSpare", D.GroupTypeId.Geometry, D.SpecTypeId.Length, True
    )
    calc = fm.AddParameter(
        "LabDouble", D.GroupTypeId.Geometry, D.SpecTypeId.Length, False
    )
    fm.Set(depth, (350 + 50 * k) / 304.8)
    fm.Set(free, 137 / 304.8)
    fm.Set(note, "Seed-" + name)
    formula = controls.get(name, "LabDepth * 2")
    if name == "Difference":
        offset = fm.AddParameter(
            "LabOffset", D.GroupTypeId.Geometry, D.SpecTypeId.Length, False
        )
        fm.Set(offset, 61 / 304.8)
    if formula:
        fm.SetFormula(calc, formula)
    else:
        fm.Set(calc, 700 / 304.8)
    plan = next(
        v
        for v in D.FilteredElementCollector(doc).OfClass(D.ViewPlan)
        if not v.IsTemplate
    )
    plane = D.SketchPlane.Create(
        doc, D.Plane.CreateByNormalAndOrigin(D.XYZ.BasisZ, D.XYZ.Zero)
    )
    x = 570 + 25 * k
    rp = doc.FamilyCreate.NewReferencePlane(p(x, -480), p(x, 720), D.XYZ.BasisZ, plan)
    rp.Name = "Lab datum " + name
    line = doc.FamilyCreate.NewModelCurve(
        D.Line.CreateBound(p(-300, 10 * k), p(900, 300 + 10 * k)), plane
    )
    line.ChangeToReferenceLine()
    profile = D.CurveArray()
    for edge in rect(-210, -150, 420 + 20 * k, 300 + 10 * k):
        profile.Append(edge)
    loops = D.CurveArrArray()
    loops.Append(profile)
    solid = doc.FamilyCreate.NewExtrusion(True, loops, plane, (350 + 50 * k) / 304.8)
    end = solid.get_Parameter(D.BuiltInParameter.EXTRUSION_END_PARAM)
    fm.AssociateElementParameterToFamilyParameter(end, depth)
    if name == "Detached":
        fm.AssociateElementParameterToFamilyParameter(end, None)
    if name in ("Rack", "Bay"):
        for j, child in enumerate(
            ["Seat", "Linked"] if name == "Rack" else ["Rack", "Cabinet"]
        ):
            inst = mark(
                place(doc, child, p(810 + j * 1650, 220 + j * 500, 0)), "Child-" + child
            )
            if j == 0:
                fm.AssociateElementParameterToFamilyParameter(
                    inst.LookupParameter("LabCode"), note
                )
            else:
                inst.LookupParameter("LabCode").Set("Local-" + child)
    fm.NewType("Tall")
    fm.Set(depth, (780 + 50 * k) / 304.8)
    if not formula:
        fm.Set(calc, 1560 / 304.8)
    fm.Set(free, 241 / 304.8)
    fm.Set(note, "Tall-" + name)


def project(doc, k):
    level = D.Level.Create(doc, k * 3200 / 304.8)
    level.Name = "Test level " + str(k)
    for j, kind in enumerate(
        ["Bay"] if k == 2 else ["Linked", "Detached", "Seat", "Cabinet", "Pump"]
    ):
        doc.LoadFamily(os.path.join(root, kind + ".rfa"))
        symbols = sorted(
            [
                s
                for s in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
                if s.Family.Name == kind
            ],
            key=lambda s: s.Id.Value,
        )
        for t, s in enumerate(symbols):
            if not s.IsActive:
                s.Activate()
            doc.Regenerate()
            pos = p(2500 * j, 3500 * t, k * 3200)
            inst = mark(
                doc.Create.NewFamilyInstance(
                    pos, s, level, StructuralType.NonStructural
                ),
                "Test-" + kind + "-" + str(t),
            )
            inst.LookupParameter("LabCode").Set(
                "Verified-" + str(k) + "-" + kind + "-" + str(t)
            )
            inst.LookupParameter("LabSpare").Set((733 + 10 * j + t) / 304.8)
            if k:
                D.ElementTransformUtils.RotateElement(
                    doc,
                    inst.Id,
                    D.Line.CreateBound(pos, pos + D.XYZ.BasisZ),
                    math.pi / 6,
                )


def build(name, k):
    fam = name in templates
    doc = (
        app.NewFamilyDocument(os.path.join(os.path.dirname(template), templates[name]))
        if fam
        else app.NewProjectDocument(D.UnitSystem.Metric)
    )
    try:
        tx = D.Transaction(doc, "Create controlled sample")
        tx.Start()
        try:
            if fam:
                family(doc, name, k)
            else:
                project(doc, k)
            if tx.Commit() != D.TransactionStatus.Committed:
                raise RuntimeError("Commit failed")
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        path = os.path.join(root, name)
        doc.SaveAs(path + (".rfa" if fam else ".rvt"))
        if fam:
            Extractor.WriteFamily(doc, path + ".family.json")
        Extractor.Write(doc, path + ".jsonl")
    finally:
        doc.Close(False)


for name, k in [
    ("Linked", 0),
    ("Detached", 0),
    ("Seat", 1),
    ("Cabinet", 2),
    ("Pump", 3),
    ("Rack", 4),
    ("Bay", 5),
    ("Baseline", 0),
    ("Rotated", 1),
    ("Nested", 2),
] + [(name, 0) for name in sorted(controls)]:
    if os.path.exists(os.path.join(root, name + ".jsonl")):
        continue
    try:
        build(name, k)
    except Exception:
        with open(os.path.join(root, name + ".error"), "w") as f:
            f.write(traceback.format_exc())
