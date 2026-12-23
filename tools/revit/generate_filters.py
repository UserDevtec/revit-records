"""Create small independent Revit 2026 graphics probes in a new directory."""

import os, traceback, clr
import Autodesk.Revit.DB as D
from System.Collections.Generic import List

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(os.path.join(ROOT, "native", "RevitRecords.dll"))
from RevitRecords import ViewFilters, Extractor

root = os.environ["REVIT_FIXTURES"]
app = __revit__.Application
C = D.BuiltInCategory
P = D.BuiltInParameter
F = D.ParameterFilterRuleFactory
E = D.ElementId


def ids(*values):
    result = List[E]()
    for value in values:
        result.Add(value)
    return result


def build(name):
    doc = app.NewProjectDocument(D.UnitSystem.Metric)
    try:
        tx = D.Transaction(doc, "Graphics experiments")
        tx.Start()
        try:

            def instances(cls):
                return D.FilteredElementCollector(doc).OfClass(cls)

            typ = next(
                t
                for t in instances(D.ViewFamilyType)
                if t.ViewFamily == D.ViewFamily.ThreeDimensional
            )
            view = D.View3D.CreateIsometric(doc, typ.Id)
            view.Name = "Coordination"
            level = D.Level.Create(doc, 0.0)
            points = [
                D.XYZ(x, y, 0.0) for x, y in ((-2, -2), (24, -2), (24, 17), (-2, 17))
            ]
            loop = D.CurveLoop()
            for a, b in zip(points, points[1:] + points[:1]):
                loop.Append(D.Line.CreateBound(a, b))
            loops = List[D.CurveLoop]()
            loops.Add(loop)
            floor = D.Floor.Create(
                doc, loops, next(iter(instances(D.FloorType))).Id, level.Id
            )
            floor.get_Parameter(P.ALL_MODEL_MARK).Set("F-01")
            walls = []
            for i, mark in enumerate(("A-01", "B-02", "A-03", "C-04")):
                curve = D.Line.CreateBound(D.XYZ(0, i * 5, 0), D.XYZ(22, i * 5, 0))
                wall = D.Wall.Create(doc, curve, level.Id, False)
                wall.get_Parameter(P.ALL_MODEL_MARK).Set(mark)
                wall.get_Parameter(P.ALL_MODEL_INSTANCE_COMMENTS).Set(
                    "Review" if i < 2 else "Approved"
                )
                wall.get_Parameter(P.WALL_USER_HEIGHT_PARAM).Set(6.0 + i * 2)
                walls.append(wall)
            doc.Regenerate()
            solid = next(
                a
                for a in instances(D.FillPatternElement)
                if a.GetFillPattern().IsSolidFill
            )

            def style(n):
                g = D.OverrideGraphicSettings()
                g.SetProjectionLineWeight(n + 1)
                g.SetProjectionLineColor(D.Color(11 + n, 37, 93))
                g.SetCutLineWeight(6)
                g.SetCutLineColor(D.Color(152, 54, 30 + n))
                g.SetSurfaceForegroundPatternId(solid.Id)
                g.SetSurfaceForegroundPatternColor(
                    D.Color(*[(225, 52, 49), (20, 151, 121), (40, 99, 220)][n])
                )
                g.SetSurfaceTransparency(15 * n)
                g.SetHalftone(n == 2)
                return g

            def add(label, rule, visible=True, enabled=True, index=None):
                f = D.ParameterFilterElement.Create(
                    doc, label, ids(E(C.OST_Walls)), rule
                )
                view.AddFilter(f.Id)
                view.SetFilterVisibility(f.Id, visible)
                view.SetIsFilterEnabled(f.Id, enabled)
                if index is not None:
                    view.SetFilterOverrides(f.Id, style(index))

            mark = E(P.ALL_MODEL_MARK)
            note = E(P.ALL_MODEL_INSTANCE_COMMENTS)
            rule = D.ElementParameterFilter
            first = rule(F.CreateBeginsWithRule(mark, "A-"))
            review = rule(F.CreateEqualsRule(note, "Review"))
            if name in ("Hidden", "Combined"):
                view.HideElements(ids(walls[1].Id, walls[3].Id))
            if name in ("Individual", "Combined"):
                view.SetElementOverrides(walls[0].Id, style(0))
                view.SetElementOverrides(floor.Id, style(2))
            if name == "Category":
                view.SetCategoryHidden(E(C.OST_Floors), True)
                view.SetCategoryOverrides(E(C.OST_Walls), style(1))
            if name == "Starts":
                add("A prefix", first, False)
            if name == "Equal":
                add("Review only", review, True, True, 1)
            if name == "Contains":
                add("Contains 0", rule(F.CreateContainsRule(mark, "0")), False, False)
            if name == "Ends":
                add("Last digits", rule(F.CreateEndsWithRule(mark, "03")), False)
            if name == "Inverse":
                add("Other", rule(F.CreateNotEqualsRule(note, "Approved")), False)
            if name == "Offset":
                walls[2].get_Parameter(P.WALL_BASE_OFFSET).Set(2.0)
                add(
                    "Offset",
                    rule(F.CreateGreaterRule(E(P.WALL_BASE_OFFSET), 1.0, 0.00001)),
                    False,
                )
            if name in ("Below", "AtMost", "AtLeast", "Exact"):
                walls[1].get_Parameter(P.WALL_BASE_OFFSET).Set(2.0)
                factory = {
                    "Below": F.CreateLessRule,
                    "AtMost": F.CreateLessOrEqualRule,
                    "AtLeast": F.CreateGreaterOrEqualRule,
                    "Exact": F.CreateEqualsRule,
                }[name]
                add(
                    "Elevation",
                    rule(factory(E(P.WALL_BASE_OFFSET), 2.0, 0.00001)),
                    False,
                )
            if name == "Pattern":
                g = D.OverrideGraphicSettings()
                g.SetProjectionLinePatternId(
                    next(iter(instances(D.LinePatternElement))).Id
                )
                g.SetProjectionLineWeight(7)
                g.SetCutForegroundPatternId(solid.Id)
                g.SetCutForegroundPatternColor(D.Color(98, 43, 17))
                view.SetElementOverrides(walls[3].Id, g)
            if name == "Multi":
                filt = D.ParameterFilterElement.Create(
                    doc,
                    "Common",
                    ids(E(C.OST_Walls), E(C.OST_Floors)),
                    rule(F.CreateContainsRule(mark, "-0")),
                )
                view.AddFilter(filt.Id)
                view.SetFilterOverrides(filt.Id, style(0))
            if name == "Layers":
                view.SetCategoryOverrides(E(C.OST_Walls), style(2))
                view.SetElementOverrides(walls[0].Id, style(0))
                add("A prefix", first, True, True, 1)
            if name == "Nested":
                last = rule(F.CreateEndsWithRule(mark, "04"))
                add(
                    "Nested",
                    D.LogicalOrFilter(last, D.LogicalAndFilter(first, review)),
                    False,
                )
            if name == "Sparse":
                g = D.OverrideGraphicSettings()
                g.SetProjectionLineColor(D.Color(98, 132, 17))
                view.SetElementOverrides(walls[3].Id, g)
                view.SetElementOverrides(walls[0].Id, g)
                add("A prefix", first, True, False, 0)
            if name == "Plan":
                plan_type = next(
                    t
                    for t in instances(D.ViewFamilyType)
                    if t.ViewFamily == D.ViewFamily.FloorPlan
                )
                view = D.ViewPlan.Create(doc, plan_type.Id, level.Id)
                view.HideElements(ids(walls[3].Id))
                view.SetElementOverrides(walls[2].Id, style(0))
                add("Review only", review, False)
            if name == "Template":
                add("Review only", review, False)
                t = view.CreateViewTemplate()
                t.Name = "Review template"
                view.ViewTemplateId = t.Id
            if name == "Reverse":
                add("A prefix", first, True, True, 1)
                add("Review only", review, True, True, 2)
                for fid in list(view.GetOrderedFilters())[:1]:
                    view.RemoveFilter(fid)
                    view.AddFilter(fid)
                    view.SetFilterOverrides(fid, style(1))
            if name == "And":
                add("Both", D.LogicalAndFilter(first, review), False)
            if name == "Or":
                add("Either", D.LogicalOrFilter(first, review), False)
            if name in ("Combined", "Ordered"):
                add("A prefix", first, True, True, 1)
                add("Review only", review, name == "Ordered", True, 2)
            if name == "Selection":
                sel = D.SelectionFilterElement.Create(doc, "Manual selection")
                sel.SetElementIds(ids(floor.Id, walls[2].Id))
                view.AddFilter(sel.Id)
                view.SetFilterVisibility(sel.Id, False)
            demo = []
            if name == "Gallery":
                view.Name = "01  Coordination"
                add("Mark starts with A", first, True, True, 1)
                view.SetElementOverrides(walls[0].Id, style(0))
                view.SetElementOverrides(floor.Id, style(2))
                demo.append(view)
                view = D.View3D.CreateIsometric(doc, typ.Id)
                view.Name = "02  Approved walls"
                add("Hide walls under review", review, False)
                view.SetCategoryOverrides(E(C.OST_Walls), style(1))
                demo.append(view)
                view = D.View3D.CreateIsometric(doc, typ.Id)
                view.Name = "03  Isolated pair"
                view.HideElements(ids(walls[1].Id, walls[3].Id))
                view.SetCategoryHidden(E(C.OST_Floors), True)
                view.SetElementOverrides(walls[2].Id, style(0))
                demo.append(view)
                view = D.View3D.CreateIsometric(doc, typ.Id)
                view.Name = "04  Clash review"
                add(
                    "Prefix and status",
                    D.LogicalAndFilter(first, review),
                    True,
                    True,
                    0,
                )
                view.SetCategoryOverrides(E(C.OST_Walls), style(2))
                demo.append(view)
                view = demo[0]
            if tx.Commit() != D.TransactionStatus.Committed:
                raise ValueError("Commit failed")
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        base = os.path.join(root, name)
        doc.SaveAs(base + ".rvt")
        ViewFilters.Write(doc, view, base + ".filters.json")
        for index, other in enumerate(demo[1:]):
            ViewFilters.Write(doc, other, base + ".view" + str(index + 2) + ".json")
        Extractor.WriteSettings(doc, base + ".settings.json")
        Extractor.Write(doc, base + ".jsonl")
    finally:
        doc.Close(False)


for (
    name
) in "Baseline Hidden Individual Starts Equal Contains Ends Inverse Offset Below AtMost AtLeast Exact Pattern Multi Layers Nested Sparse Plan Template Reverse And Or Ordered Combined Selection Category Gallery".split():
    if os.environ.get("REVIT_CASES") and name not in os.environ["REVIT_CASES"].split(
        ","
    ):
        continue
    try:
        build(name)
    except Exception:
        with open(os.path.join(root, name + ".error"), "w") as f:
            f.write(traceback.format_exc())
