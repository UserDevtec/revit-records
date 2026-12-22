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
                    if name == "slab":
                        continue
                    wall = DB.Wall.Create(doc, edge, level.Id, False)
                    wall.get_Parameter(DB.BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(
                        storey["height_mm"] / 304.8
                    )
                    annotate(
                        wall, "W-" + str(number) + "-" + str(len(ref["walls"])), name
                    )
                    ref["walls"].append(int(wall.Id.Value))
                loops = List[DB.CurveLoop]()
                loops.Add(loop)
                floor = DB.Floor.Create(doc, loops, ft.Id, level.Id)
                annotate(floor, "F-" + str(number), name)
                ref["floor"] = int(floor.Id.Value)
                refs.append(ref)
                elevation += storey["height_mm"]
            if tx.Commit() != DB.TransactionStatus.Committed:
                raise RuntimeError("Commit failed")
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        reference = {}
        for r in refs:
            for eid in r["walls"] + [r["floor"], r["level"]]:
                from System import Int64

                el = doc.GetElement(DB.ElementId(Int64(eid)))
                values = {}
                for param in el.Parameters:
                    if not param.HasValue:
                        continue
                    key = str(param.Id.Value)
                    if param.StorageType == DB.StorageType.Double:
                        value = param.AsDouble()
                    elif param.StorageType == DB.StorageType.String:
                        value = param.AsString()
                    elif param.StorageType == DB.StorageType.Integer:
                        value = param.AsInteger()
                    elif param.StorageType == DB.StorageType.ElementId:
                        value = int(param.AsElementId().Value)
                    else:
                        continue
                    values[key] = [param.Definition.Name, value]
                reference[str(eid)] = values
        from System.IO import File
        File.WriteAllText(os.path.join(root, name + ".api.json"), json.dumps(reference, ensure_ascii=False, default=lambda value: int(str(value))))
        doc.SaveAs(os.path.join(root, name + ".rvt"))
        with open(os.path.join(root, name + ".json"), "w") as f:
            json.dump(refs, f, default=lambda value: int(str(value)))
    finally:
        doc.Close(False)


def annotate(element, mark, name):
    if name == "offset":
        if mark.startswith("W"):
            element.get_Parameter(DB.BuiltInParameter.WALL_BASE_OFFSET).Set(125 / 304.8)
        else:
            element.get_Parameter(DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(
                85 / 304.8
            )
    if name == "unicode":
        element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(
            "Test " + unichr(945) + " " + unichr(233) + " " + mark
        )
    if name in ("marks", "both", "slab"):
        element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set(mark)
    if name in ("comments", "both", "slab"):
        element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(
            "Check " + mark + " material"
        )


for name in ["offset", "unicode", "marks", "both", "comments", "slab"]:
    try:
        build(
            name,
            [
                dict(
                    height_mm=3175,
                    outline_mm=[
                        (-2300, 1600),
                        (8600, 1600),
                        (8600, 6300),
                        (4600, 9100),
                        (-2300, 9100),
                    ],
                ),
                dict(
                    height_mm=2940,
                    outline_mm=[(300, 100), (6800, 100), (6800, 5500), (300, 5500)],
                ),
            ],
        )
    except Exception:
        with open(os.path.join(root, name + ".error"), "w") as f:
            f.write(traceback.format_exc())
