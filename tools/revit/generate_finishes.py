"""Generate a fresh compound wall finish study in Revit 2026."""

import os, traceback, clr
import Autodesk.Revit.DB as D
from System.Collections.Generic import List
from System import Byte

root = os.environ["REVIT_FIXTURES"]
clr.AddReferenceToFileAndPath(
    os.path.abspath(
        os.path.join(os.path.dirname(__file__), "../../native/RevitRecords.dll")
    )
)
from RevitRecords import Extractor

doc = __revit__.Application.NewProjectDocument(D.UnitSystem.Metric)
try:
    tx = D.Transaction(doc, "Finish study")
    tx.Start()
    try:
        level = D.Level.Create(doc, 0.0)
        mats = []
        for name, red, green, blue, alpha in [
            ("Terracotta", 184, 73, 42, 0),
            ("Concrete", 132, 141, 146, 0),
            ("Plaster", 249, 218, 147, 0),
            ("Aqua", 53, 162, 183, 54),
        ]:
            mid = D.Material.Create(doc, "RR " + name)
            mat = doc.GetElement(mid)
            mat.Color = D.Color(Byte(red), Byte(green), Byte(blue))
            mat.Transparency = alpha
            mats.append(mid)
        base = next(
            w
            for w in D.FilteredElementCollector(doc).OfClass(D.WallType)
            if w.Kind == D.WallKind.Basic
        )
        for i, stack in enumerate(
            [[(110, 0), (180, 1), (25, 2)], [(160, 3)], [(240, 1)], [(120, 0)]]
        ):
            typ = base.Duplicate("RR Assembly " + str(i))
            layers = List[D.CompoundStructureLayer]()
            for width, k in stack:
                layers.Add(
                    D.CompoundStructureLayer(
                        width / 304.8, D.MaterialFunctionAssignment.Structure, mats[k]
                    )
                )
            typ.SetCompoundStructure(
                D.CompoundStructure.CreateSimpleCompoundStructure(layers)
            )
            solid = next(
                f.Id
                for f in D.FilteredElementCollector(doc).OfClass(D.FillPatternElement)
                if f.GetFillPattern().IsSolidFill
            )
            typ.get_Parameter(
                D.BuiltInParameter.COARSE_SCALE_FILL_PATTERN_ID_PARAM
            ).Set(solid)
            typ.get_Parameter(D.BuiltInParameter.COARSE_SCALE_FILL_PATTERN_COLOR).Set(
                40 + i + 90 * 256 + 163 * 65536
            )
            start = D.XYZ(i * 11.0, 0.0, 0.0)
            line = D.Line.CreateBound(start, start + D.XYZ(9.0, 0.0, 0.0))
            D.Wall.Create(doc, line, typ.Id, level.Id, 9.0, 0.0, i == 0, False)
        vt = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.ViewFamilyType)
            if t.ViewFamily == D.ViewFamily.ThreeDimensional
        )
        for detail in [
            D.ViewDetailLevel.Coarse,
            D.ViewDetailLevel.Medium,
            D.ViewDetailLevel.Fine,
        ]:
            view = D.View3D.CreateIsometric(doc, vt.Id)
            view.Name = "Finishes - " + str(detail)
            view.DetailLevel = detail
        if tx.Commit() != D.TransactionStatus.Committed:
            raise ValueError("Commit failed")
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
    dest = os.path.join(root, "Finishes")
    doc.SaveAs(dest + ".rvt")
    Extractor.Write(doc, dest + ".jsonl")
    Extractor.WriteProject(doc, dest + ".reference.json")
except Exception:
    with open(os.path.join(root, "error.txt"), "w") as file:
        file.write(traceback.format_exc())
finally:
    doc.Close(False)
