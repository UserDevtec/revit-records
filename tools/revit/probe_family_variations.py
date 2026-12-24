"""Run with pyRevit on disposable RFA copies. Never save a changed document."""

import os
import clr
import json
import math
import traceback
from Autodesk.Revit import DB
from System import Double, Int32
from System.IO import File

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
                param = slots[key]
                if param.StorageType == DB.StorageType.Integer:
                    manager.Set(param, Int32(value))
                elif param.Definition.GetDataType() == DB.SpecTypeId.Length:
                    manager.Set(param, Double(value / 304.8))
                elif param.Definition.GetDataType() == DB.SpecTypeId.Angle:
                    manager.Set(param, Double(math.radians(value)))
                else:
                    raise ValueError("Expected length in mm, angle in degrees or an integer")
            doc.Regenerate()
            ids = set(case.get("ids", []))
            for cls in (DB.FamilyInstance, DB.GenericForm, DB.GeomCombination):
                ids.update(
                    e.Id.Value for e in DB.FilteredElementCollector(doc).OfClass(cls)
                )
            target = str(j) + ".jsonl"
            export = Extractor.WritePreview if case.get("compact") else Extractor.WriteProbe
            export(
                doc, os.path.join(folder, target), ",".join(str(k) for k in sorted(ids))
            )
            data = dict(path=target, type=kind.Name, edits_mm=edits, saved=saved.Name)
            if case.get("datums"):
                data["datums"] = str(j) + ".datums.json"
                datum_path = os.path.join(folder, data["datums"])
                if case.get("parameters"):
                    Extractor.WriteFamily(doc, datum_path)
                else:
                    Extractor.WriteDatums(doc, datum_path, None)
        except Exception:
            data = dict(error=traceback.format_exc(), type=kind.Name, edits_mm=edits)
        finally:
            tx.RollBack()
        File.AppendAllText(os.path.join(folder, "states.jsonl"),
                           json.dumps(data, ensure_ascii=False) + "\n")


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
