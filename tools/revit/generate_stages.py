"""Create a fresh workshared project for offline phase and workset tests."""

import os, json, traceback, clr
import Autodesk.Revit.DB as D

root = os.environ["REVIT_FIXTURES"]
clr.AddReferenceToFileAndPath(
    os.path.abspath(
        os.path.join(os.path.dirname(__file__), "../../native/RevitRecords.dll")
    )
)
from RevitRecords import Extractor


def build():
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
            if tx.Commit() != D.TransactionStatus.Committed:
                raise ValueError("Commit failed")
        finally:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
        opts = D.SaveAsOptions()
        sharing = D.WorksharingSaveAsOptions()
        sharing.SaveAsCentral = True
        opts.SetWorksharingOptions(sharing)
        dest = os.path.join(root, "Stages")
        doc.SaveAs(dest + ".rvt", opts)
        data = dict(
            phases=[[p.Id.Value, p.Name] for p in phases],
            worksets=[
                [w.Id.IntegerValue, w.Name]
                for w in D.FilteredWorksetCollector(doc).OfKind(
                    D.WorksetKind.UserWorkset
                )
            ],
            walls=[
                [
                    w.Id.Value,
                    w.CreatedPhaseId.Value,
                    w.DemolishedPhaseId.Value,
                    w.WorksetId.IntegerValue,
                ]
                for w in walls
            ],
        )
        with open(dest + ".json", "w") as f:
            json.dump(data, f, default=int)
        Extractor.Write(doc, dest + ".jsonl")
    finally:
        doc.Close(False)


try:
    build()
except Exception:
    with open(os.path.join(root, "failure.txt"), "w") as f:
        f.write(traceback.format_exc())
    raise
