"""Build isolated placement studies using families from a local sample project."""

import os, traceback, clr
import Autodesk.Revit.DB as D
from Autodesk.Revit.DB.Structure import StructuralType

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(
    os.path.join(ROOT, "native", "RevitRecords.dll")
)
from RevitRecords import Extractor

app = __revit__.Application
root = os.environ["REVIT_FIXTURES"]
os.makedirs(root)
source = app.OpenDocumentFile(os.environ["REVIT_INPUT"])
try:
    for label, category in [
        ("Lights", D.BuiltInCategory.OST_LightingFixtures),
        ("Furniture", D.BuiltInCategory.OST_Furniture),
        ("Plumbing", D.BuiltInCategory.OST_PlumbingFixtures),
    ]:
        target = app.NewProjectDocument(D.UnitSystem.Metric)
        key = os.path.join(root, label)
        try:
            level = D.FilteredElementCollector(target).OfClass(D.Level).FirstElement()
            seen = set()
            for item in (
                D.FilteredElementCollector(source)
                .OfCategory(category)
                .OfClass(D.FamilyInstance)
            ):
                family = item.Symbol.Family
                if family.Name in seen or not family.IsEditable:
                    continue
                seen.add(family.Name)
                if len(seen) > 8:
                    break
                try:
                    fd = source.EditFamily(family)
                    try:
                        loaded = fd.LoadFamily(target)
                    finally:
                        fd.Close(False)
                    symbol = target.GetElement(next(iter(loaded.GetFamilySymbolIds())))
                    with D.Transaction(target, "Placement study") as t:
                        t.Start()
                        symbol.Activate()
                        target.Regenerate()
                        for n in range(2):
                            pt = D.XYZ(10.0 * len(seen), n * 12.0, 0.0)
                            inst = target.Create.NewFamilyInstance(
                                pt, symbol, level, StructuralType.NonStructural
                            )
                            inst.get_Parameter(
                                D.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS
                            ).Set(label + str(n))
                            if n:
                                D.ElementTransformUtils.RotateElement(
                                    target,
                                    inst.Id,
                                    D.Line.CreateBound(pt, pt + D.XYZ.BasisZ),
                                    0.63,
                                )
                        t.Commit()
                except Exception:
                    with open(key + ".log", "a") as f:
                        f.write(traceback.format_exc())
            target.SaveAs(key + ".rvt")
            Extractor.Write(target, key + ".jsonl")
        finally:
            target.Close(False)
finally:
    source.Close(False)
