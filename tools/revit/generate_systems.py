"""Synthetic fixtures only. Run using pyRevit 2026 in an isolated session."""

import os, traceback, clr, System
import Autodesk.Revit.DB as D
from System.Collections.Generic import List
from Autodesk.Revit.DB import Structure as S

base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(os.path.join(base, "native", "RevitRecords.dll"))
from RevitRecords import Extractor

if __name__ == "__main__":
    app = __revit__.Application
root = os.environ["REVIT_FIXTURES"]
lib = os.environ.get(
    "REVIT_LIBRARY", r"C:\ProgramData\Autodesk\RVT 2026\Libraries\English\US"
)


def log(x):
    with open(os.path.join(root, "run.txt"), "a") as f:
        f.write(str(x) + "\n")


def p(x, y, z=0):
    return D.XYZ(x / 304.8, y / 304.8, z / 304.8)


def save(doc, name):
    path = os.path.join(root, name)
    doc.SaveAs(path + ".rvt")
    Extractor.Write(doc, path + ".jsonl")
    log("saved " + name)


from Autodesk.Revit.DB import Electrical as E, Mechanical as M, Analysis as A


def seq(T, items):
    a = List[T]()
    for i in items:
        a.Add(i)
    return a


def rect(x, y, w, h):
    pts = [p(x, y), p(x + w, y), p(x + w, y + h), p(x, y + h)]
    return seq(
        D.Curve, [D.Line.CreateBound(a, b) for a, b in zip(pts, pts[1:] + pts[:1])]
    )


class Handler(D.IFailuresPreprocessor):
    def PreprocessFailures(self, access):
        for m in access.GetFailureMessages():
            log(m.GetDescriptionText())
            if m.GetSeverity() != D.FailureSeverity.Warning:
                return D.FailureProcessingResult.ProceedWithRollBack
            access.DeleteWarning(m)
        return D.FailureProcessingResult.Continue


def step(name, action):
    tx = D.Transaction(doc, name)
    try:
        tx.Start()
        opts = tx.GetFailureHandlingOptions()
        opts.SetFailuresPreprocessor(Handler())
        opts.SetClearAfterRollback(True)
        tx.SetFailureHandlingOptions(opts)
        obj = action()
        if tx.Commit() != D.TransactionStatus.Committed:
            raise ValueError("rolled back")
        log(name + " " + str(obj.Id.Value if hasattr(obj, "Id") else obj))
        return obj
    except:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
        log(name + " " + traceback.format_exc())


def first(cls):
    return D.FilteredElementCollector(doc).OfClass(cls).FirstElementId()


alternate = os.environ.get("SYSTEMS_VARIANT") == "large"


def cad_family():
    path = os.path.join(root, "Rectangle.dxf")
    with open(path, "w") as f:
        f.write("0\nSECTION\n2\nENTITIES\n")
        for line in rect(0, 0, 500, 700):
            a, b = line.GetEndPoint(0), line.GetEndPoint(1)
            f.write(
                "0\nLINE\n8\nTest\n10\n%f\n20\n%f\n30\n0\n11\n%f\n21\n%f\n31\n0\n"
                % (a.X * 304.8, a.Y * 304.8, b.X * 304.8, b.Y * 304.8)
            )
        f.write("0\nENDSEC\n0\nEOF\n")
    fam = app.NewFamilyDocument(
        os.environ.get(
            "GENERIC_TEMPLATE",
            r"C:\ProgramData\Autodesk\RVT 2026\Family Templates\English\Metric Generic Model.rft",
        )
    )
    try:
        tx = D.Transaction(fam, "Import test outline")
        tx.Start()
        view = next(
            t
            for t in D.FilteredElementCollector(fam).OfClass(D.ViewPlan)
            if not t.IsTemplate
        )
        config = D.DWGImportOptions()
        config.Unit = D.ImportUnit.Millimeter
        config.Placement = D.ImportPlacement.Origin
        eid = clr.Reference[D.ElementId]()
        ok = fam.Import(path, config, view, eid)
        log("Family CAD " + str(ok))
        tx.Commit()
        fam.SaveAs(os.path.join(root, "Outline.rfa"))
        Extractor.Write(fam, os.path.join(root, "Outline.jsonl"))
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
        fam.Close(False)


def create():
    level = step("Level", lambda: D.Level.Create(doc, 0))
    vt = next(
        t
        for t in D.FilteredElementCollector(doc).OfClass(D.ViewFamilyType)
        if t.ViewFamily == D.ViewFamily.FloorPlan
    )
    plan = step("Plan", lambda: D.ViewPlan.Create(doc, vt.Id, level.Id))
    step("Collection", lambda: D.SheetCollection.Create(doc, "Test sheets"))
    step("Sheet", lambda: D.ViewSheet.Create(doc, D.ElementId.InvalidElementId))
    step("Material", lambda: D.Material.Create(doc, "Probe blue"))
    step(
        "Project",
        lambda: doc.ProjectInformation.get_Parameter(
            D.BuiltInParameter.PROJECT_NUMBER
        ).Set("LAB-308"),
    )

    def area():
        view = D.ViewPlan.CreateAreaPlan(doc, first(D.AreaScheme), level.Id)
        plane = D.SketchPlane.Create(
            doc, D.Plane.CreateByNormalAndOrigin(D.XYZ.BasisZ, D.XYZ.Zero)
        )
        for edge in rect(
            0, 0, 6500 if alternate else 5100, 3700 if alternate else 3200
        ):
            doc.Create.NewAreaBoundaryLine(plane, edge, view)
        doc.Regenerate()
        return doc.Create.NewArea(view, D.UV(1, 1))

    step("Area", area)
    step("Zone", lambda: doc.Create.NewZone(level, doc.Phases[doc.Phases.Size - 1]))
    step("Zone equipment", lambda: M.ZoneEquipment.Create(doc, "Probe AHU"))
    for key in ["Air", "Water", "AirSystem", "WaterLoop"]:
        if hasattr(M.AnalyticalSystemDomain, key):
            step(
                key,
                lambda: M.MEPAnalyticalSystem.Create(
                    doc, getattr(M.AnalyticalSystemDomain, key), "Probe " + key
                ),
            )

    for key in ["PowerSource", "Bus", "TransferSwitch", "Transformer"]:
        step(
            key,
            lambda: E.ElectricalAnalyticalNode.Create(
                doc, getattr(E.ElectricalAnalyticalNodeType, key), "Probe " + key
            ),
        )
    step("Load set", lambda: E.ElectricalAnalyticalLoadSet.Create(doc, "Probe load"))
    step(
        "Style",
        lambda: A.AnalysisDisplayStyle.CreateAnalysisDisplayStyle(
            doc,
            "Probe map",
            A.AnalysisDisplayColoredSurfaceSettings(),
            A.AnalysisDisplayColorSettings(),
            A.AnalysisDisplayLegendSettings(),
        ),
    )

    def result():
        t = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.ViewFamilyType)
            if t.ViewFamily == D.ViewFamily.ThreeDimensional
        )
        view = D.View3D.CreateIsometric(doc, t.Id)
        view.DetailLevel = D.ViewDetailLevel.Fine
        sf = A.SpatialFieldManager.CreateSpatialFieldManager(view, 1)
        data = A.FieldDomainPointsByXYZ(
            seq(D.XYZ, [p(100, 300, 500), p(900, 600, 700)])
        )
        values = A.FieldValues(
            seq(
                A.ValueAtPoint,
                [A.ValueAtPoint(seq(System.Double, [v])) for v in [10.0, 20.0]],
            )
        )
        schema = sf.RegisterResult(
            A.AnalysisResultSchema("Probe sample", "Synthetic samples")
        )
        sf.UpdateSpatialFieldPrimitive(
            sf.AddSpatialFieldPrimitive(), data, values, schema
        )
        return sf

    step("Analysis results", result)
    step(
        "Conduit",
        lambda: E.Conduit.Create(
            doc, first(E.ConduitType), p(6000, 0, 900), p(10800, 0, 900), level.Id
        ),
    )
    step(
        "Continuous conduit",
        lambda: E.Conduit.Create(
            doc,
            next(
                t.Id
                for t in D.FilteredElementCollector(doc).OfClass(E.ConduitType)
                if "without" in t.FamilyName
            ),
            p(6000, -500, 900),
            p(11100, -500, 900),
            level.Id,
        ),
    )
    step(
        "Wire",
        lambda: E.Wire.Create(
            doc,
            first(E.WireType),
            plan.Id,
            E.WiringType.Chamfer,
            seq(
                D.XYZ,
                [p(6000, 1000), p(7950 if alternate else 7500, 2500), p(10000, 2500)],
            ),
            None,
            None,
        ),
    )
    step(
        "Mask",
        lambda: D.FilledRegion.CreateMaskingRegion(
            doc,
            plan.Id,
            seq(D.CurveLoop, [D.CurveLoop.Create(rect(6000, 3500, 2000, 1100))]),
        ),
    )
    step(
        "Fill",
        lambda: D.FilledRegion.Create(
            doc,
            first(D.FilledRegionType),
            plan.Id,
            seq(D.CurveLoop, [D.CurveLoop.Create(rect(8800, 3500, 2200, 1400))]),
        ),
    )

    def image():
        import base64

        path = os.path.join(root, "swatch.png")
        with open(path, "wb") as f:
            f.write(
                base64.b64decode(
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
                )
            )
        t = D.ImageType.Create(
            doc, D.ImageTypeOptions(path, False, D.ImageTypeSource.Import)
        )
        return D.ImageInstance.Create(
            doc,
            plan,
            t.Id,
            D.ImagePlacementOptions(p(5000, 7000), D.BoxPlacement.Center),
        )

    step("Image", image)

    def cw():
        w = D.Wall.Create(
            doc,
            D.Line.CreateBound(p(0, 6000), p(4200, 6000)),
            next(
                t.Id
                for t in D.FilteredElementCollector(doc).OfClass(D.WallType)
                if t.Kind == D.WallKind.Curtain
            ),
            level.Id,
            3000 / 304.8,
            0,
            False,
            False,
        )
        doc.Regenerate()
        return w.CurtainGrid.AddGridLine(
            False, p(2600 if alternate else 1800, 6000, 1000), False
        )

    step("Grid", cw)
    try:
        log(
            "configurations "
            + str(len(D.FabricationConfigurationInfo.GetAllFabricationConfigurations()))
        )
        for e in D.FilteredElementCollector(doc).OfClass(E.Conduit):
            log(["Conduit", e.Id.Value, e.RunId.Value])
        cfg = D.FabricationConfiguration.GetFabricationConfiguration(doc)
        log(
            "fabrication services " + str(len(cfg.GetAllLoadedServices()))
            if cfg
            else "No fabrication configuration"
        )
    except:
        log(traceback.format_exc())

    try:
        cad_family()

        def outline():
            doc.LoadFamily(os.path.join(root, "Outline.rfa"))
            s = next(
                t
                for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
                if t.Family.Name == "Outline"
            )
            s.Activate()
            return doc.Create.NewFamilyInstance(
                p(6600, 7800), s, level, S.StructuralType.NonStructural
            )

        step("Imported family", outline)
    except:
        log(traceback.format_exc())

    def circuit():
        doc.LoadFamily(
            os.path.join(
                lib, r"Electrical\MEP\Electric Power\Terminals\M_Duplex Receptacle.rfa"
            )
        )
        sym = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
            if t.Family.Name == "M_Duplex Receptacle"
        )
        sym.Activate()
        outlet = doc.Create.NewFamilyInstance(
            p(8000, 2000), sym, level, S.StructuralType.NonStructural
        )
        doc.Regenerate()
        return E.ElectricalSystem.Create(
            doc, seq(D.ElementId, [outlet.Id]), E.ElectricalSystemType.PowerCircuit
        )

    step("Circuit", circuit)

    def link():
        other = app.NewProjectDocument(D.UnitSystem.Metric)
        try:
            tx = D.Transaction(other, "Sample")
            tx.Start()
            lv = D.Level.Create(other, 0)
            D.Wall.Create(
                other, D.Line.CreateBound(p(0, 10000), p(4200, 10000)), lv.Id, False
            )
            tx.Commit()
            other.SaveAs(os.path.join(root, "Reference.rvt"))
        finally:
            other.Close(False)

    link()

    def place():
        result = D.RevitLinkType.Create(
            doc,
            D.ModelPathUtils.ConvertUserVisiblePathToModelPath(
                os.path.join(root, "Reference.rvt")
            ),
            D.RevitLinkOptions(False),
        )
        return D.RevitLinkInstance.Create(doc, result.ElementId)

    step("Link", place)
    for t in (
        S.RebarBarType,
        S.AreaReinforcementType,
        S.PathReinforcementType,
        S.FabricAreaType,
        S.FabricSheetType,
    ):
        if first(t) == D.ElementId.InvalidElementId:
            step("Default", lambda: getattr(t, "CreateDefault" + t.__name__)(doc))
    for cls in [
        S.RebarBarType,
        S.RebarShape,
        S.PathReinforcementType,
        S.AreaReinforcementType,
        S.FabricSheetType,
        S.FabricAreaType,
    ]:
        log(str(cls) + " " + str(first(cls)))

    def slab(i):
        ft = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.FloorType)
            if not t.IsFoundationSlab
        )
        f = D.Floor.Create(
            doc,
            seq(
                D.CurveLoop,
                [
                    D.CurveLoop.Create(
                        rect(
                            i * 4000,
                            12500,
                            3300 if alternate else 3000,
                            2800 if alternate else 2400,
                        )
                    )
                ],
            ),
            ft.Id,
            level.Id,
        )
        f.get_Parameter(D.BuiltInParameter.FLOOR_PARAM_IS_STRUCTURAL).Set(1)
        return f

    a, b, c = [step("Test pad", lambda: slab(i)) for i in range(3)]
    inv = D.ElementId.InvalidElementId
    step(
        "Area steel",
        lambda: S.AreaReinforcement.Create(
            doc,
            a,
            D.XYZ.BasisX,
            first(S.AreaReinforcementType),
            first(S.RebarBarType),
            inv,
        ),
    )
    step(
        "Path steel",
        lambda: S.PathReinforcement.Create(
            doc,
            b,
            seq(D.Curve, [D.Line.CreateBound(p(4250, 13700), p(6700, 13700))]),
            True,
            first(S.PathReinforcementType),
            first(S.RebarBarType),
            inv,
            inv,
        ),
    )
    step(
        "Fabric",
        lambda: S.FabricArea.Create(
            doc, c, D.XYZ.BasisX, first(S.FabricAreaType), first(S.FabricSheetType)
        ),
    )


if __name__ == "__main__":
    doc = app.NewProjectDocument(
        os.environ.get(
            "SYSTEMS_TEMPLATE",
            r"C:\ProgramData\Autodesk\RVT 2026\Templates\English\Default-Multi-Discipline_Metric.rte",
        )
    )
    try:
        try:
            create()
        except:
            log(traceback.format_exc())
        save(doc, "Systems")
        Extractor.WriteProject(doc, os.path.join(root, "Project.json"))
    except:
        log(traceback.format_exc())
    finally:
        doc.Close(False)
