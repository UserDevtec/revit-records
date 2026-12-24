"""Run with pyRevit on disposable RFA copies. Never save a changed document."""

import os
import clr
import json
import traceback
from Autodesk.Revit import DB
from System import Double

root = os.environ["REVIT_FLEX"]
with open(os.path.join(root, "cases.json")) as stream:
    cases = json.load(stream)
clr.AddReferenceToFileAndPath(os.path.abspath(os.path.join(root, "RevitRecords.dll")))
from RevitRecords import Extractor

app = __revit__.Application


def probe(doc, folder, case):
    manager = doc.FamilyManager
    slots = {str(p.Id.Value): p for p in manager.Parameters}
    saved = manager.CurrentType
    variations = [(t, {}) for t in manager.Types] if case.get("types", True) else []
    variations.extend((saved, edits) for edits in case.get("edits_mm", []))
    for j, (kind, edits) in enumerate(variations):
        tx = DB.Transaction(doc, "Temporary family preview check")
        tx.Start()
        try:
            manager.CurrentType = kind
            for key, value in edits.items():
                manager.Set(slots[key], Double(value / 304.8))
            doc.Regenerate()
            ids = set(case.get("ids", []))
            for cls in (DB.FamilyInstance, DB.Extrusion):
                ids.update(
                    e.Id.Value for e in DB.FilteredElementCollector(doc).OfClass(cls)
                )
            target = str(j) + ".jsonl"
            Extractor.WriteProbe(
                doc, os.path.join(folder, target), ",".join(str(k) for k in sorted(ids))
            )
            data = dict(path=target, type=kind.Name, edits_mm=edits, saved=saved.Name)
        except Exception:
            data = dict(error=traceback.format_exc(), type=kind.Name, edits_mm=edits)
        finally:
            tx.RollBack()
        with open(os.path.join(folder, "states.jsonl"), "a") as f:
            f.write(json.dumps(data) + "\n")


for case in cases:
    folder = os.path.join(root, case["key"])
    os.mkdir(folder)
    try:
        doc = app.OpenDocumentFile(os.path.join(root, case["key"] + ".rfa"))
        try:
            probe(doc, folder, case)
        finally:
            doc.Close(False)
    except Exception:
        with open(os.path.join(folder, "error.txt"), "w") as f:
            f.write(traceback.format_exc())
