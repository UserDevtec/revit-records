"""Run with pyrevit run tools/revit/generate.py --revit=2026 in a separate batch session."""

import os, json, traceback
import Autodesk.Revit.DB as DB
from System.Collections.Generic import List

root = os.environ.get(
    "REVIT_FIXTURES", os.path.join(os.path.expanduser("~"), "RevitFixtures")
)
if not os.path.isdir(root):
    os.makedirs(root)


def build(name, width, depth, height, stories):
    app = __revit__.Application
    d = app.NewProjectDocument(DB.UnitSystem.Metric)
    rows = []
    try:
        tx = DB.Transaction(d, "Build synthetic shell")
        tx.Start()
        try:
            ft = next(
                t
                for t in DB.FilteredElementCollector(d).OfClass(DB.FloorType)
                if not t.IsFoundationSlab
            )
            for i in range(stories):
                z = i * height / 304.8
                level = DB.Level.Create(d, z)
                level.Name = "Sample storey " + str(i + 1)
                rows.append([level.Id.Value, "Level", i * height])
                pts = [
                    DB.XYZ(x / 304.8, y / 304.8, z)
                    for x, y in [(0, 0), (width, 0), (width, depth), (0, depth)]
                ]
                loop = DB.CurveLoop()
                for a, b in zip(pts, pts[1:] + pts[:1]):
                    edge = DB.Line.CreateBound(a, b)
                    loop.Append(edge)
                    wall = DB.Wall.Create(d, edge, level.Id, False)
                    wall.get_Parameter(DB.BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(
                        height / 304.8
                    )
                    rows.append(
                        [wall.Id.Value, "Wall", round(edge.Length * 304.8), height]
                    )
                loops = List[DB.CurveLoop]()
                loops.Add(loop)
                floor = DB.Floor.Create(d, loops, ft.Id, level.Id)
                rows.append([floor.Id.Value, "Floor", width * depth / 1000000.0])
            if tx.Commit() != DB.TransactionStatus.Committed:
                raise RuntimeError("Model creation failed")
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        d.SaveAs(os.path.join(root, name + ".rvt"))
        with open(os.path.join(root, name + ".json"), "w") as f:
            json.dump(rows, f, default=lambda value: int(str(value)))
    finally:
        d.Close(False)


try:
    build("studio", 6200, 4300, 2850, 1)
    build("duplex", 9500, 7200, 3200, 2)
    build("block", 7375, 5160, 3075, 4)
    build("tower", 12800, 8100, 3650, 3)
except Exception:
    with open(os.path.join(root, "error.txt"), "w") as f:
        f.write(traceback.format_exc())
    raise
