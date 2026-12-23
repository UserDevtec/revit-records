"""Run in pyRevit on copies of the installed samples. Never saves the models."""

import clr, os
import Autodesk.Revit.DB as D

base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(os.path.join(base, "native", "RevitRecords.dll"))
from RevitRecords import Extractor

root = os.environ["REVIT_FIXTURES"]
for name, category in [("switch", -2008101), ("fill", -2000190)]:
    path = os.path.join(root, name)
    doc = __revit__.Application.OpenDocumentFile(path + ".rvt")
    try:
        ids = [
            str(e.Id.Value)
            for e in D.FilteredElementCollector(doc).WhereElementIsNotElementType()
            if e.Category and e.Category.Id.Value == category
        ]
        Extractor.WriteProbe(doc, path + "2.jsonl", ",".join(ids))
    finally:
        doc.Close(False)
