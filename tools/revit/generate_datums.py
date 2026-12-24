"""Add reference axes to a private working copy of the synthetic house."""

import os, traceback, clr
import Autodesk.Revit.DB as D

root = os.environ["REVIT_FIXTURES"]
clr.AddReferenceToFileAndPath(
    os.path.abspath(
        os.path.join(os.path.dirname(__file__), "../../native/RevitRecords.dll")
    )
)
from RevitRecords import Extractor


def pt(x, y):
    return D.XYZ(x / 304.8, y / 304.8, 0.0)


doc = __revit__.Application.OpenDocumentFile(os.path.join(root, "house-copy.rvt"))
try:
    tx = D.Transaction(doc, "Set out the house")
    tx.Start()
    try:
        for i, x in enumerate([0, 4000, 8000, 12000]):
            grid = D.Grid.Create(doc, D.Line.CreateBound(pt(x, -1800), pt(x, 9800)))
            grid.Name = str(i + 1)
        for letter, y in zip("ABC", [0, 4000, 8000]):
            grid = D.Grid.Create(doc, D.Line.CreateBound(pt(-1800, y), pt(13800, y)))
            grid.Name = letter
        curve = D.Arc.Create(pt(0, -1800), pt(12000, -1800), pt(6000, -3300))
        D.Grid.Create(doc, curve).Name = "D"
        roof = D.Level.Create(doc, 12800.0 / 304.8)
        roof.Name = "Roof"
        if tx.Commit() != D.TransactionStatus.Committed:
            raise ValueError("Commit failed")
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
    dest = os.path.join(root, "SettingOut")
    doc.SaveAs(dest + ".rvt")
    Extractor.Write(doc, dest + ".jsonl")
finally:
    doc.Close(False)
