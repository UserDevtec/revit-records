"""Create independent plan, graphics and unit probes in fresh Revit 2026 projects."""

import os, traceback, clr
import Autodesk.Revit.DB as D
from System.Collections.Generic import List

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(os.path.join(ROOT, "native", "RevitRecords.dll"))
from RevitRecords import Extractor

root = os.environ["REVIT_FIXTURES"]
app = __revit__.Application
C = D.BuiltInCategory


def build(name, n):
    doc = app.NewProjectDocument(
        D.UnitSystem.Imperial if n == 5 else D.UnitSystem.Metric
    )
    try:
        tx = D.Transaction(doc, "Settings probes")
        tx.Start()
        try:
            plan = next(
                v
                for v in D.FilteredElementCollector(doc).OfClass(D.ViewPlan)
                if v.ViewType == D.ViewType.FloorPlan and not v.IsTemplate
            )
            plan.Name = "Entry plan"
            plan.Scale = 50
            if n in (1, 3, 5, 6):
                template = plan.CreateViewTemplate()
                template.Name = "Presentation " + str(n)
                template.Scale = 25 * n
                template.DetailLevel = D.ViewDetailLevel.Fine
                if n == 6:
                    ids = List[D.ElementId]()
                    ids.Add(D.ElementId(D.BuiltInParameter.VIEW_SCALE))
                    template.SetNonControlledTemplateParameterIds(ids)
                if n != 1:
                    plan.ViewTemplateId = template.Id
            if n in (2, 3, 5, 6):
                target = plan if n == 2 else template
                target.SetCategoryHidden(
                    D.ElementId(C.OST_Doors if n != 5 else C.OST_Windows), True
                )
                g = D.OverrideGraphicSettings()
                g.SetProjectionLineColor(D.Color(21 + n, 73, 156))
                g.SetProjectionLineWeight(n + 1)
                g.SetCutLineColor(D.Color(180, 51 + n, 89))
                g.SetCutLineWeight(9)
                g.SetSurfaceTransparency(10 * n)
                g.SetHalftone(n % 2 == 1)
                target.SetCategoryOverrides(
                    D.ElementId(C.OST_Walls if n != 6 else C.OST_Floors), g
                )
                if n == 6:
                    target.SetCategoryHidden(D.ElementId(C.OST_Furniture), True)
            if n in (3, 4, 6):
                units = doc.GetUnits()
                fmt = D.FormatOptions(
                    D.UnitTypeId.Meters if n != 6 else D.UnitTypeId.Centimeters
                )
                fmt.Accuracy = 0.001 if n == 3 else 0.01
                fmt.SuppressTrailingZeros = n != 4
                fmt.UseDigitGrouping = n == 4
                units.SetFormatOptions(D.SpecTypeId.Length, fmt)
                if n != 3:
                    area = D.FormatOptions(D.UnitTypeId.SquareFeet)
                    area.Accuracy = 0.125
                    units.SetFormatOptions(D.SpecTypeId.Area, area)
                    units.DecimalSymbol = D.DecimalSymbol.Comma
                doc.SetUnits(units)
            if n in (7, 8, 9):
                g = D.OverrideGraphicSettings()
                g.SetProjectionLineWeight(12)
                g.SetProjectionLinePatternId(
                    next(
                        iter(
                            D.FilteredElementCollector(doc).OfClass(
                                D.LinePatternElement
                            )
                        )
                    ).Id
                )
                plan.SetCategoryOverrides(D.ElementId(C.OST_Windows), g)
                h = D.OverrideGraphicSettings()
                h.SetProjectionLineColor(D.Color(92, 0, 124))
                h.SetCutLineWeight(4)
                h.SetHalftone(True)
                h.SetSurfaceTransparency(83)
                plan.SetCategoryOverrides(D.ElementId(C.OST_Walls), h)
                if n != 7:
                    solid = next(
                        a
                        for a in D.FilteredElementCollector(doc).OfClass(
                            D.FillPatternElement
                        )
                        if a.GetFillPattern().IsSolidFill
                    )
                    f = D.OverrideGraphicSettings()
                    f.SetSurfaceForegroundPatternId(solid.Id)
                    f.SetSurfaceForegroundPatternColor(D.Color(1, 23, 45))
                    if n == 9:
                        f.SetCutForegroundPatternId(solid.Id)
                        f.SetCutForegroundPatternColor(D.Color(76, 54, 32))
                    plan.SetCategoryOverrides(D.ElementId(C.OST_Floors), f)
                units = doc.GetUnits()
                units.DigitGroupingSymbol = D.DigitGroupingSymbol.Space
                units.DigitGroupingAmount = D.DigitGroupingAmount.Two
                doc.SetUnits(units)
            if n in (10, 11, 12, 14):
                solid = next(
                    a
                    for a in D.FilteredElementCollector(doc).OfClass(
                        D.FillPatternElement
                    )
                    if a.GetFillPattern().IsSolidFill
                )
                g = D.OverrideGraphicSettings()
                g.SetSurfaceBackgroundPatternId(solid.Id)
                g.SetSurfaceBackgroundPatternColor(D.Color(11, 12, 13))
                if n != 10:
                    g.SetCutBackgroundPatternId(solid.Id)
                    g.SetCutBackgroundPatternColor(D.Color(14, 15, 16))
                    g.SetCutLinePatternId(
                        next(
                            iter(
                                D.FilteredElementCollector(doc).OfClass(
                                    D.LinePatternElement
                                )
                            )
                        ).Id
                    )
                if n == 14:
                    g.SetSurfaceForegroundPatternVisible(False)
                    g.SetCutBackgroundPatternVisible(False)
                if n == 12:
                    g.SetSurfaceForegroundPatternVisible(False)
                    g.SetCutForegroundPatternVisible(False)
                    g.SetSurfaceBackgroundPatternVisible(False)
                    g.SetCutBackgroundPatternVisible(False)
                plan.SetCategoryOverrides(D.ElementId(C.OST_Walls), g)
                plan.SetCategoryHidden(D.ElementId(C.OST_Walls), True)
                t = plan.CreateViewTemplate()
                t.Name = "Coordination"
                t2 = plan.CreateViewTemplate()
                t2.Name = "Alternative"
                plan.ViewTemplateId = t2.Id
                units = doc.GetUnits()
                units.DigitGroupingSymbol = D.DigitGroupingSymbol.Dot
                doc.SetUnits(units)
            if n in (13, 15):
                typ = next(
                    t
                    for t in D.FilteredElementCollector(doc).OfClass(D.ViewFamilyType)
                    if t.ViewFamily == D.ViewFamily.ThreeDimensional
                )
                view = D.View3D.CreateIsometric(doc, typ.Id)
                view.Name = "Axonometric"
                t = view.CreateViewTemplate()
                t.Name = "3D review"
                t.SetCategoryHidden(D.ElementId(C.OST_Floors), True)
                if n == 15:
                    g = D.OverrideGraphicSettings()
                    g.SetProjectionLineWeight(4)
                    g.SetSurfaceTransparency(31)
                    t.SetCategoryOverrides(D.ElementId(C.OST_Windows), g)
                view.ViewTemplateId = t.Id
            if tx.Commit() != D.TransactionStatus.Committed:
                raise ValueError("Commit failed")
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        base = os.path.join(root, name)
        doc.SaveAs(base + ".rvt")
        Extractor.WriteSettings(doc, base + ".settings.json")
        Extractor.WriteProject(doc, base + ".reference.json")
        Extractor.Write(doc, base + ".jsonl")
    finally:
        doc.Close(False)


for n, name in enumerate(
    (
        "Default",
        "Template",
        "Direct",
        "Assigned",
        "Units",
        "Imperial",
        "Excluded",
        "Multiple",
        "Surface",
        "Cut",
        "Backdrop",
        "Mixed",
        "Visibility",
        "Axon",
        "Single",
        "AxonStyle",
    )
):
    if os.environ.get("REVIT_CASES") and name not in os.environ["REVIT_CASES"].split(
        ","
    ):
        continue
    try:
        build(name, n)
    except Exception:
        with open(os.path.join(root, name + ".error"), "w") as f:
            f.write(traceback.format_exc())
