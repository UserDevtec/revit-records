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


from Autodesk.Revit.DB import Electrical as E


def seq(T, items):
    a = List[T]()
    for i in items:
        a.Add(i)
    return a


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


def cloud():
    typ = D.PointCloudType.Create(doc, "rcs", os.environ["SAMPLE_RCS"])
    tr = D.Transform.CreateTranslation(p(1200, 3400, 500))
    return D.PointCloudInstance.Create(doc, typ.Id, tr)


def lights():
    ids = []
    level = doc.GetElement(first(D.Level))
    for j, name in enumerate(
        [
            r"Lighting\MEP\External\M_Bollard Light.rfa",
            r"Electrical\MEP\Electric Power\Terminals\M_Lighting Switches.rfa",
        ]
    ):
        doc.LoadFamily(os.path.join(lib, name))
        sym = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
            if t.Family.Name == os.path.basename(name)[:-4]
        )
        sym.Activate()
        instance = doc.Create.NewFamilyInstance(
            p(j * 2000, 0), sym, level, S.StructuralType.NonStructural
        )
        doc.Regenerate()
        ids.append(instance.Id)
        log(
            [
                name,
                instance.Id.Value,
                [
                    str(c.ElectricalSystemType)
                    for c in instance.MEPModel.ConnectorManager.Connectors
                    if c.Domain == D.Domain.DomainElectrical
                ],
            ]
        )
    return ids


doc = app.NewProjectDocument(
    os.environ.get(
        "SYSTEMS_TEMPLATE",
        r"C:\ProgramData\Autodesk\RVT 2026\Templates\English\Default-Multi-Discipline_Metric.rte",
    )
)
try:
    if os.environ.get("SAMPLE_RCS"):
        step("Point cloud", cloud)
    ids = step("Lighting", lights)
    if ids:
        for i in range(2):
            step(
                "Control",
                lambda: E.ElectricalSystem.Create(
                    doc, seq(D.ElementId, [ids[i]]), E.ElectricalSystemType.Controls
                ),
            )
    log(
        "Fabrication configurations "
        + str(len(D.FabricationConfigurationInfo.GetAllFabricationConfigurations()))
    )
    save(doc, "Additional")
    Extractor.WriteAdditional(doc, os.path.join(root, "AdditionalData.json"))
except:
    log(traceback.format_exc())
finally:
    doc.Close(False)
