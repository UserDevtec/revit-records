"""Build a public, line-based RFA fixture in a fresh REVIT_FLEX folder via pyRevit."""

import json
import os
import traceback
import clr
from Autodesk.Revit import DB
from System import Double

root = os.environ["REVIT_FLEX"]
template = os.environ.get(
    "LINE_FAMILY_TEMPLATE",
    r"C:\ProgramData\Autodesk\RVT 2026\Family Templates\English\Metric Generic Model line based.rft",
)
app = __revit__.Application
clr.AddReferenceToFileAndPath(os.path.join(root, "RevitRecords.dll"))
from RevitRecords import Extractor


def pt(x, y):
    return DB.XYZ(x / 304.8, y / 304.8, 0)


def build(doc):
    fm = doc.FamilyManager
    tx = DB.Transaction(doc, "Create a constrained rail")
    tx.Start()
    try:
        plan = next(v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
                    if not v.IsTemplate and v.ViewType == DB.ViewType.FloorPlan)
        length = next(p for p in fm.Parameters if p.Id.Value == -1001306)
        height = fm.AddParameter("Rail height", DB.GroupTypeId.Geometry, DB.SpecTypeId.Length, False)
        half = fm.AddParameter("Half width", DB.GroupTypeId.Geometry, DB.SpecTypeId.Length, False)
        fm.NewType("Standard")
        fm.Set(length, Double(1200 / 304.8))
        fm.Set(height, Double(140 / 304.8))
        fm.Set(half, Double(90 / 304.8))
        doc.Regenerate()
        planes = list(DB.FilteredElementCollector(doc).OfClass(DB.ReferencePlane))
        transverse = [p for p in planes if abs(p.Normal.X) > .999]
        left, right = sorted(transverse, key=lambda p: p.BubbleEnd.X)[:2]
        middle = next(p for p in planes if abs(p.Normal.Y) > .999)
        sides = []
        for j in [-1, 1]:
            edge = doc.FamilyCreate.NewReferencePlane(
                pt(-120, j * 90), pt(1350, j * 90), DB.XYZ.BasisZ, plan)
            edge.Name = "Back edge" if j > 0 else "Front edge"
            sides.append(edge)
            doc.Regenerate()
            refs = DB.ReferenceArray()
            refs.Append(middle.GetReference())
            refs.Append(edge.GetReference())
            dim = doc.FamilyCreate.NewLinearDimension(
                plan, DB.Line.CreateBound(pt(-140, -250), pt(-140, 250)), refs)
            dim.FamilyLabel = half
        plane = DB.SketchPlane.Create(doc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ.Zero))
        paths = DB.CurveArrArray()
        path = DB.CurveArray()
        corners = [pt(0, -90), pt(1200, -90), pt(1200, 90), pt(0, 90)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            path.Append(DB.Line.CreateBound(a, b))
        paths.Append(path)
        rail = doc.FamilyCreate.NewExtrusion(True, paths, plane, 140 / 304.8)
        fm.AssociateElementParameterToFamilyParameter(
            rail.get_Parameter(DB.BuiltInParameter.EXTRUSION_END_PARAM), height)
        doc.Regenerate()
        for datum in [left, right] + sides:
            options = DB.Options()
            options.ComputeReferences = True
            solid = next(s for s in rail.get_Geometry(options) if isinstance(s, DB.Solid))
            face = next(f for f in solid.Faces if abs(f.FaceNormal.DotProduct(datum.Normal)) > .999
                        and abs(datum.Normal.DotProduct(f.Origin - datum.BubbleEnd)) < .00001)
            doc.FamilyCreate.NewAlignment(plan, datum.GetReference(), face.Reference)
            doc.Regenerate()
        for name, span, rise, width in [("Short", 750, 110, 75), ("Long", 1900, 240, 150)]:
            fm.NewType(name)
            fm.Set(length, Double(span / 304.8))
            fm.Set(height, Double(rise / 304.8))
            fm.Set(half, Double(width / 304.8))
            doc.Regenerate()
        fm.CurrentType = next(t for t in fm.Types if t.Name == "Standard")
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Rail constraints were rejected")
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
    doc.SaveAs(os.path.join(root, "Rail.rfa"))
    edits = [{str(length.Id.Value): 1640, str(height.Id.Value): 175, str(half.Id.Value): 120}]
    with open(os.path.join(root, "cases.json"), "w") as stream:
        json.dump([dict(key="Rail", datums=True, edits_mm=edits)], stream)


try:
    family = app.NewFamilyDocument(template)
    try:
        build(family)
    finally:
        family.Close(False)
    execfile(os.path.join(os.path.dirname(__file__), "probe_family_variations.py"))
except Exception:
    with open(os.path.join(root, "generation-error.txt"), "w") as stream:
        stream.write(traceback.format_exc())
