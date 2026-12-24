"""Create a fresh workshared project for offline phase and workset tests."""

import os, traceback, clr
import Autodesk.Revit.DB as D

root = os.environ["REVIT_FIXTURES"]
clr.AddReferenceToFileAndPath(
    os.path.abspath(
        os.path.join(os.path.dirname(__file__), "../../native/RevitRecords.dll")
    )
)
from RevitRecords import Coordination


def build(title, reverse):
    doc = __revit__.Application.NewProjectDocument(D.UnitSystem.Metric)
    try:
        doc.EnableWorksharing("Shared axes", "Shell")
        phases = list(doc.Phases)
        tx = D.Transaction(doc, "Build phase examples")
        tx.Start()
        try:
            sets = [
                D.Workset.Create(doc, name) for name in ("Interior", "Temporary works")
            ]
            level = D.Level.Create(doc, 0)
            walls = []
            for i, (start, end) in enumerate(
                [(0, None), (0, 1), (1, None), (1, 1), (1, None), (0, None)]
            ):
                line = D.Line.CreateBound(D.XYZ(i * 9, 0, 0), D.XYZ(i * 9, 18, 0))
                wall = D.Wall.Create(doc, line, level.Id, False)
                wall.CreatedPhaseId = phases[start].Id
                if end is not None:
                    wall.DemolishedPhaseId = phases[end].Id
                if i % 3:
                    wall.get_Parameter(D.BuiltInParameter.ELEM_PARTITION_PARAM).Set(
                        sets[i % 3 - 1].Id.IntegerValue
                    )
                walls.append(wall)
            settings = (
                D.WorksetDefaultVisibilitySettings.GetWorksetDefaultVisibilitySettings(
                    doc
                )
            )
            settings.SetWorksetVisibility(sets[int(reverse)].Id, False)
            vt = next(
                t
                for t in D.FilteredElementCollector(doc).OfClass(D.ViewFamilyType)
                if t.ViewFamily == D.ViewFamily.ThreeDimensional
            )
            for material in D.FilteredElementCollector(doc).OfClass(D.Material):
                if material.Name in ("Phase-Exist", "Phase-Demo", "Phase-Temp"):
                    colors = {
                        "Phase-Demo": (212, 68, 51),
                        "Phase-Exist": (79, 133, 168),
                        "Phase-Temp": (237, 165, 42),
                    }
                    rgb = colors[material.Name]
                    material.Color = D.Color(*(rgb[::-1] if reverse else rgb))
            pf = D.PhaseFilter.Create(doc, "Study presentation")
            for status in (
                D.ElementOnPhaseStatus.New,
                D.ElementOnPhaseStatus.Existing,
                D.ElementOnPhaseStatus.Temporary,
                D.ElementOnPhaseStatus.Demolished,
            ):
                pf.SetPhaseStatusPresentation(
                    status, D.PhaseStatusPresentation.ShowOverriden
                )
            modes = D.WorksetVisibility
            for n in range(5):
                view = D.View3D.CreateIsometric(doc, vt.Id)
                view.Name = "Study " + str(n)
                view.get_Parameter(D.BuiltInParameter.VIEW_PHASE_FILTER).Set(pf.Id)
                if n > 0:
                    view.SetWorksetVisibility(
                        sets[int(reverse)].Id,
                        modes.Visible if n in (1, 3) else modes.Hidden,
                    )
                if n >= 3:
                    view.SetWorksetVisibility(
                        sets[int(not reverse)].Id,
                        modes.Hidden if n == 3 else modes.Visible,
                    )
            if tx.Commit() != D.TransactionStatus.Committed:
                raise ValueError("Commit failed")
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        link = D.ModelPathUtils.ConvertUserVisiblePathToModelPath(
            os.path.join(root, "Partner.rvt")
        )
        tx = D.Transaction(doc, "Attach partner")
        tx.Start()
        try:
            result = D.RevitLinkType.Create(doc, link, D.RevitLinkOptions(False))
            D.RevitLinkInstance.Create(doc, result.ElementId)
            tx.Commit()
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        opts = D.SaveAsOptions()
        sharing = D.WorksharingSaveAsOptions()
        sharing.SaveAsCentral = True
        opts.SetWorksharingOptions(sharing)
        dest = os.path.join(root, title)
        doc.SaveAs(dest + ".rvt", opts)
        Coordination.Write(doc, dest + ".json")
    finally:
        doc.Close(False)
    Coordination.Owners(dest)


try:
    partner = __revit__.Application.NewProjectDocument(
        os.environ.get("REVIT_PARTNER_TEMPLATE") or D.UnitSystem.Metric
    )
    try:
        partner.SaveAs(os.path.join(root, "Partner.rvt"))
    finally:
        partner.Close(False)
    build("Interior", False)
    build("Temporary", True)
except Exception:
    with open(os.path.join(root, "failure.txt"), "w") as f:
        f.write(traceback.format_exc())
    raise
