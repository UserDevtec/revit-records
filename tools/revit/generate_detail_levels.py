"""Generate a fresh family detail study in Revit 2026."""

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

template = os.path.join(
    os.environ["ProgramData"],
    "Autodesk",
    "RVT 2026",
    "Family Templates",
    "English",
    "Metric Generic Model.rft",
)
doc = __revit__.Application.NewFamilyDocument(template)
try:
    tx = D.Transaction(doc, "Detail levels")
    tx.Start()
    try:
        for i, (name, red, green, blue, width, height) in enumerate(
            [
                ("Base", 105, 121, 136, 8, 1),
                ("Body", 186, 86, 45, 6, 3),
                ("Cap", 56, 149, 139, 5, 0.6),
                ("Trim", 234, 187, 80, 5.5, 0.2),
            ]
        ):
            mid = D.Material.Create(doc, "RR " + name)
            doc.GetElement(mid).Color = D.Color(Byte(red), Byte(green), Byte(blue))
            z = [0, 1, 4, 4.6][i]
            loop = D.CurveLoop()
            corners = [
                D.XYZ(x * width / 2, y * width / 4, z)
                for x, y in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
            ]
            for j in range(4):
                loop.Append(D.Line.CreateBound(corners[j], corners[(j + 1) % 4]))
            loops = List[D.CurveLoop]()
            loops.Add(loop)
            solid = D.GeometryCreationUtilities.CreateExtrusionGeometry(
                loops, D.XYZ.BasisZ, height
            )
            obj = D.FreeFormElement.Create(doc, solid)
            obj.get_Parameter(D.BuiltInParameter.MATERIAL_ID_PARAM).Set(mid)
            vis = obj.GetVisibility()
            vis.IsShownInCoarse = i < 2
            vis.IsShownInMedium = i < 3
            vis.IsShownInFine = True
            obj.SetVisibility(vis)
        if tx.Commit() != D.TransactionStatus.Committed:
            raise ValueError("Commit failed")
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
    dest = os.path.join(root, "DetailLevels")
    doc.SaveAs(dest + ".rfa")
    Extractor.Write(doc, dest + ".jsonl")
except Exception:
    with open(os.path.join(root, "error.txt"), "w") as file:
        file.write(traceback.format_exc())
finally:
    doc.Close(False)
