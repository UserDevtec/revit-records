"""Build the example designs in a separate pyRevit 2026 batch session."""

import os, json, traceback
import Autodesk.Revit.DB as DB
from System.Collections.Generic import List

root = os.environ.get("REVIT_FIXTURES", os.path.expanduser("~/RevitExamples"))
if not os.path.isdir(root):
    os.makedirs(root)


def build(name, storeys):
    doc = __revit__.Application.NewProjectDocument(DB.UnitSystem.Metric)
    refs = []
    try:
        tx = DB.Transaction(doc, "Build " + name)
        tx.Start()
        try:
            ft = next(
                t
                for t in DB.FilteredElementCollector(doc).OfClass(DB.FloorType)
                if not t.IsFoundationSlab
            )
            elevation = 0
            for number, storey in enumerate(storeys, 1):
                level = DB.Level.Create(doc, elevation / 304.8)
                level.Name = "Example storey " + str(number)
                ref = dict(level=int(level.Id.Value), walls=[])
                points = [
                    DB.XYZ(x / 304.8, y / 304.8, elevation / 304.8)
                    for x, y in storey["outline_mm"]
                ]
                loop = DB.CurveLoop()
                for a, b in zip(points, points[1:] + points[:1]):
                    edge = DB.Line.CreateBound(a, b)
                    loop.Append(edge)
                    wall = DB.Wall.Create(doc, edge, level.Id, False)
                    wall.get_Parameter(DB.BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(
                        storey["height_mm"] / 304.8
                    )
                    ref["walls"].append(int(wall.Id.Value))
                loops = List[DB.CurveLoop]()
                loops.Add(loop)
                floor = DB.Floor.Create(doc, loops, ft.Id, level.Id)
                ref["floor"] = int(floor.Id.Value)
                refs.append(ref)
                elevation += storey["height_mm"]
            if tx.Commit() != DB.TransactionStatus.Committed:
                raise RuntimeError("Commit failed")
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        doc.SaveAs(os.path.join(root, name + ".rvt"))
        with open(os.path.join(root, name + ".json"), "w") as f:
            json.dump(refs, f, default=lambda value: int(str(value)))
    finally:
        doc.Close(False)


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
with open(os.path.join(ROOT, "examples", "basic", "designs.json")) as f:
    designs = json.load(f)
for name in sorted(designs):
    try:
        build(name, designs[name])
    except Exception:
        with open(os.path.join(root, name + ".error"), "w") as f:
            f.write(traceback.format_exc())
