"""Create sheet, schedule and view probes from a synthetic Junctions project."""

import os, traceback, clr
from System.Collections.Generic import List
import Autodesk.Revit.DB as D

base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(os.path.join(base, "native", "RevitRecords.dll"))
from RevitRecords import ProjectBrowser

root = os.environ["REVIT_FIXTURES"]
if not os.path.isdir(root):
    os.makedirs(root)
doc = __revit__.Application.OpenDocumentFile(os.environ["JUNCTIONS_FIXTURE"])


def collect(t):
    return D.FilteredElementCollector(doc).OfClass(t)


def typ(family):
    return next(t.Id for t in collect(D.ViewFamilyType) if t.ViewFamily == family)


def p(x, y):
    return D.XYZ(x / 304.8, y / 304.8, 0)


def sheet(no, name):
    s = D.ViewSheet.Create(doc, D.ElementId.InvalidElementId)
    s.Name = name
    s.SheetNumber = no
    return s


def table(v, title, columns, reverse=False):
    v.Name = title
    d = v.Definition
    fields = []
    for name, caption, width in columns:
        target = D.ElementId(getattr(D.BuiltInParameter, name))
        field = d.AddField(
            next(t for t in d.GetSchedulableFields() if t.ParameterId == target)
        )
        field.ColumnHeading = caption
        field.SheetColumnWidth = width / 304.8
        fields.append(field)
    sort = D.ScheduleSortGroupField(fields[0].FieldId)
    if reverse:
        sort.SortOrder = D.ScheduleSortOrder.Descending
    d.AddSortGroupField(sort)
    return v


tx = D.Transaction(doc, "Drawing set")
try:
    tx.Start()
    level = D.Level.Create(doc, 0.0)
    level.Name = "Ground"
    for i, length in enumerate([6400, 3700, 5100]):
        w = D.Wall.Create(
            doc,
            D.Line.CreateBound(p(0, i * 2600), p(length, i * 2600)),
            level.Id,
            False,
        )
        w.get_Parameter(D.BuiltInParameter.ALL_MODEL_MARK).Set("W-0" + str(3 - i))
        w.get_Parameter(D.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(
            ["Garden", "Lobby", "Studio"][i]
        )
    plan = D.ViewPlan.Create(doc, typ(D.ViewFamily.FloorPlan), level.Id)
    plan.Name = "Ground floor"
    plan.Scale = 50
    ax = D.View3D.CreateIsometric(doc, typ(D.ViewFamily.ThreeDimensional))
    ax.Name = "Wall study"
    ax.Scale = 100
    box = D.BoundingBoxXYZ()
    t = D.Transform.Identity
    t.BasisX = D.XYZ.BasisY
    t.BasisY = D.XYZ.BasisZ
    t.BasisZ = D.XYZ.BasisX
    t.Origin = D.XYZ(3, 0, 0)
    box.Transform = t
    box.Min = D.XYZ(-4, -2, 0)
    box.Max = D.XYZ(22, 16, 10)
    sec = D.ViewSection.CreateSection(doc, typ(D.ViewFamily.Section), box)
    sec.Name = "Across the walls"
    sec.Scale = 25
    sheets = [
        sheet("A-100", "Overview"),
        sheet("A-501", "Facade studies"),
        sheet("A-502", "Edge conditions"),
        sheet("A-900", "Registers"),
    ]
    doc.Regenerate()
    for i, v in enumerate([plan, ax, sec]):
        D.Viewport.Create(doc, sheets[0].Id, v.Id, p(155 + 300 * i, 270))
    for i, v in enumerate(sorted(collect(D.ViewDrafting), key=lambda obj: obj.Name)):
        D.Viewport.Create(doc, sheets[1 + i // 3].Id, v.Id, p(200 + 350 * (i % 3), 264))
    doc.Regenerate()
    tables = []
    tables.append(
        table(
            D.ViewSchedule.CreateSheetList(doc),
            "Sheet register",
            [("SHEET_NUMBER", "Drawing", 36), ("SHEET_NAME", "Description", 72)],
        )
    )
    tables.append(
        table(
            D.ViewSchedule.CreateViewList(doc),
            "View register",
            [("VIEW_NAME", "View title", 78), ("VIEW_SCALE", "Scale", 27)],
            True,
        )
    )
    wall = lambda: D.ViewSchedule.CreateSchedule(
        doc, D.ElementId(D.BuiltInCategory.OST_Walls)
    )
    tables.append(
        table(
            wall(),
            "Wall lengths",
            [
                ("ALL_MODEL_MARK", "Code", 24),
                ("CURVE_ELEM_LENGTH", "Length", 32),
                ("ALL_MODEL_INSTANCE_COMMENTS", "Room", 48),
            ],
        )
    )
    tables.append(
        table(
            wall(),
            "Wall notes",
            [
                ("ALL_MODEL_INSTANCE_COMMENTS", "Space", 55),
                ("ALL_MODEL_MARK", "Reference", 35),
            ],
            True,
        )
    )
    if os.environ.get("REGISTER_VARIANT"):
        d = tables[2].Definition
        d.ClearSortGroupFields()
        d.AddSortGroupField(D.ScheduleSortGroupField(d.GetField(2).FieldId))
        d.GetField(0).IsHidden = True
        d.IsItemized = False
        d = tables[3].Definition
        d.ClearSortGroupFields()
        d.SetFieldOrder(
            List[D.ScheduleFieldId]([d.GetField(1).FieldId, d.GetField(0).FieldId])
        )
        tables[3].Name = "Notes alternate"
        d = tables[0].Definition
        d.ClearSortGroupFields()
        d.AddSortGroupField(
            D.ScheduleSortGroupField(
                d.GetField(1).FieldId, D.ScheduleSortOrder.Descending
            )
        )
        d.AddSortGroupField(D.ScheduleSortGroupField(d.GetField(0).FieldId))
        tables[1].Definition.GetField(1).IsHidden = True

    if os.environ.get("FILTERED_REGISTER"):
        d = tables[2].Definition
        d.AddFilter(
            D.ScheduleFilter(d.GetField(2).FieldId, D.ScheduleFilterType.Equal, "Lobby")
        )
    doc.Regenerate()
    for i, v in enumerate(tables):
        D.ScheduleSheetInstance.Create(
            doc, sheets[3].Id, v.Id, p(50 + i * 160, 350 - i * 30)
        )
    D.ScheduleSheetInstance.Create(doc, sheets[0].Id, tables[2].Id, p(35, 90))
    if tx.Commit() != D.TransactionStatus.Committed:
        raise ValueError("Commit failed")
    doc.SaveAs(os.path.join(root, "DrawingSet.rvt"))
    ProjectBrowser.Write(doc, os.path.join(root, "reference.json"))
except:
    with open(os.path.join(root, "error.txt"), "w") as log:
        log.write(traceback.format_exc())
    raise
finally:
    if tx.HasStarted() and not tx.HasEnded():
        tx.RollBack()
    doc.Close(False)
