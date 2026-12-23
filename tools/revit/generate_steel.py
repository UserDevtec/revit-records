"""Synthetic fixtures only. Run using pyRevit 2026 in an isolated session."""

import os, traceback, clr, System
import Autodesk.Revit.DB as D
from System.Collections.Generic import List
from Autodesk.Revit.DB import Structure as S

base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(os.path.join(base, "native", "RevitRecords.dll"))
from RevitRecords import Extractor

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


variant = os.environ.get("STEEL_VARIANT", "six")
alternate = variant == "four"
large = variant == "twelve"


def steel(doc):
    for dll in [
        "ASGeometryMgd",
        "ASCADLinkMgd",
        "ASObjectsMgd",
        "Autodesk.SteelConnectionsDB",
    ]:
        loaded = [
            a
            for a in System.AppDomain.CurrentDomain.GetAssemblies()
            if a.GetName().Name == dll
        ]
        # Reuse the registered steel extension. A second load can leave empty proxies.
        if loaded:
            clr.AddReference(loaded[0])
        else:
            clr.AddReferenceToFileAndPath(
                os.path.join(
                    os.environ["ProgramFiles"],
                    "Autodesk",
                    "Revit 2026",
                    "AddIns",
                    "SteelConnections",
                    dll + ".dll",
                )
            )
    from Autodesk.SteelConnectionsDB import FabricationTransaction
    from Autodesk.AdvanceSteel.Geometry import Point3d as P, Vector3d as V, Plane
    from Autodesk.AdvanceSteel.Modelling import (
        Plate,
        InfinitMidScrewBoltPattern as Pattern,
    )
    from Autodesk.AdvanceSteel.CADAccess import FilerObject

    from Autodesk.Revit.DB.Steel import SteelElementProperties as SEP

    loc = clr.GetClrType(Pattern).GetMethod("Connect").GetParameters()[1].ParameterType
    x = V(1, 0, 0)
    y = V(0, 1, 0)
    handles = []
    ids = []
    for z, t in (
        [(-18, 18), (0, 14)]
        if large
        else [(-12, 12), (0, 10)] if alternate else [(-16, 16), (0, 12)]
    ):
        tx = FabricationTransaction(doc, False, "Splice plate")
        try:
            plate = Plate(
                Plane(P(0, 0, z), V(0, 0, 1)),
                P(0, 0, z),
                620.0 if large else 420.0 if alternate else 500.0,
                410.0 if large else 280.0 if alternate else 320.0,
            )
            plate.Thickness = float(t)
            plate.WriteToDb()
            handles.append(plate.GetObjectId())
            ids.append(plate.GetUniqueId())
            log("new " + str(ids[-1]))
            tx.Commit()
        finally:
            tx.Dispose()
        ref = SEP.GetReference(doc, ids[-1])
        if ref is None:
            raise ValueError("Missing steel plate reference")

    from Autodesk.AdvanceSteel.CADAccess import DatabaseManager

    log("bolts")
    tx = FabricationTransaction(doc, False, "Bolt group")
    try:
        parts = [DatabaseManager.Open(h) for h in handles]
        bolts = Pattern(P(0, 0, 0), x, y)
        bolts.WriteToDb()
        bolts.Nx = 4 if large else 2 if alternate else 3
        bolts.Ny = 3 if large else 2
        bolts.Dx = 155 if large else 240 if alternate else 160
        bolts.Dy = 135 if large else 150 if alternate else 180
        bolts.Connect(
            System.Array[FilerObject](parts), System.Enum.Parse(loc, "kOnSite")
        )
        log([bolts.Standard, bolts.Grade, bolts.ScrewDiameter, bolts.NumberOfScrews])
        tx.Commit()
    finally:
        tx.Dispose()


def beams():
    tx = D.Transaction(doc, "Beam ends")
    tx.Start()
    try:
        level = D.Level.Create(doc, 0.0)
        typ = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.ViewFamilyType)
            if t.ViewFamily == D.ViewFamily.ThreeDimensional
        )
        view = D.View3D.CreateIsometric(doc, typ.Id)
        view.DetailLevel = D.ViewDetailLevel.Fine
        doc.LoadFamilySymbol(
            os.path.join(lib, r"Structural Framing\Steel\M_W-Wide Flange.rfa"),
            "W250X49.1",
        )
        if not any(
            t.Family.Name == "M_W-Wide Flange"
            for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
        ):
            doc.LoadFamily(
                os.path.join(lib, r"Structural Framing\Steel\M_W-Wide Flange.rfa")
            )
        sym = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
            if t.Family.Name == "M_W-Wide Flange"
        )
        sym.Activate()
        doc.Regenerate()
        ids = List[D.ElementId]()
        for a, b in [(-1500, -10), (10, 1500)]:
            e = doc.Create.NewFamilyInstance(
                D.Line.CreateBound(
                    p(a, 0, -12 if alternate else -16),
                    p(b, 0, -12 if alternate else -16),
                ),
                sym,
                level,
                S.StructuralType.Beam,
            )
            if alternate:
                S.StructuralFramingUtils.DisallowJoinAtEnd(e, 0)
                S.StructuralFramingUtils.DisallowJoinAtEnd(e, 1)
            ids.Add(e.Id)
        tx.Commit()
        return ids, view
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()


def assembly(ids):
    tx = D.Transaction(doc, "Bolted cover plates")
    tx.Start()
    try:
        initial = S.StructuralConnectionHandler.CreateGenericConnection(doc, ids)
        doc.Regenerate()
        tx.Commit()
        save(doc, "Splice")
        Extractor.WriteInView(doc, os.path.join(root, "SpliceFine.jsonl"), view)
        tx.Start()
        # Let Revit take the member inputs from the committed generic handler.
        ids = List[D.ElementId]()
        ids.Add(initial.Id)
        log("generic " + str(initial.Id))
        for e in D.FilteredElementCollector(doc).WhereElementIsNotElementType():
            if e.Category and e.Category.Id.Value in [-2009038, -2009041]:
                ids.Add(e.Id)
        log("creating " + str(ids.Count))
        handler = S.StructuralConnectionHandler.Create(doc, ids, "Bolted plate splice")
        handler.get_Parameter(D.BuiltInParameter.ALL_MODEL_MARK).Set(
            "SC-12" if large else "SC-04" if alternate else "SC-06"
        )
        log(handler.Id)
        if tx.Commit() != D.TransactionStatus.Committed:
            raise ValueError("Custom connection failed")
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()


seed = app.NewProjectDocument(D.UnitSystem.Metric)
start = os.path.join(root, "Seed.rvt")
seed.SaveAs(start)
seed.Close(False)
doc = __revit__.OpenAndActivateDocument(start).Document
try:
    ids, view = beams()
    __revit__.ActiveUIDocument.ActiveView = view
    steel(doc)
    for e in D.FilteredElementCollector(doc).WhereElementIsNotElementType():
        if e.Category and e.Category.Id.Value in [-2009038, -2009041]:
            opt = D.Options()
            opt.View = view
            g = e.get_Geometry(opt)
            log(
                [
                    e.Id.Value,
                    [str(a.GetType()) for a in g] if g else 0,
                    (
                        e.get_BoundingBox(view).Max.ToString()
                        if e.get_BoundingBox(view)
                        else "none"
                    ),
                ]
            )
    save(doc, "Steel")
    Extractor.WriteInView(doc, os.path.join(root, "Fine.jsonl"), view)
    assembly(ids)
    save(doc, "Joint")
    Extractor.WriteInView(doc, os.path.join(root, "JointFine.jsonl"), view)
except:
    log(traceback.format_exc())
    raise
