# -*- coding: utf-8 -*-
"""Generate isolated synthetic RVT project metadata probes via pyRevit 2026."""

import os, traceback, clr
import Autodesk.Revit.DB as D

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(
    os.path.join(ROOT, "native", "RevitRecords.dll")
)
from RevitRecords import Extractor

root = os.environ["REVIT_FIXTURES"]
app = __revit__.Application


def build(name, n):
    doc = app.NewProjectDocument(D.UnitSystem.Metric)
    try:
        if n:
            tx = D.Transaction(doc, "Project data examples")
            tx.Start()
            try:
                info = doc.ProjectInformation
                info.Name = "Harbour Library" if n == 1 else "Café North"
                info.Number = "PRJ-00" + str(n)
                info.ClientName = "Sample City " + str(n)
                info.Address = (
                    "10 Harbour Lane\r\nSample City" if n == 1 else "12 East Road"
                )
                info.Author = "Demo Team " + str(n)
                info.OrganizationName = "Studio " + str(n)
                info.OrganizationDescription = "Design group " + str(n)
                info.BuildingName = "Block " + str(n)
                info.IssueDate = "2026-01-0" + str(n)
                info.Status = "Concept" if n == 1 else "Review"
                level = D.Level.Create(doc, 0.0)
                level.Name = "Entry " + str(n)
                D.Wall.Create(
                    doc,
                    D.Line.CreateBound(D.XYZ.Zero, D.XYZ(12.0, 0.0, 0.0)),
                    level.Id,
                    False,
                )
                typ = next(
                    t
                    for t in D.FilteredElementCollector(doc).OfClass(D.ViewFamilyType)
                    if t.ViewFamily == D.ViewFamily.FloorPlan
                )
                plan = D.ViewPlan.Create(doc, typ.Id, level.Id)
                plan.Name = "Plan " + str(n)
                plan.Scale = 50 * n
                sheet = D.ViewSheet.Create(doc, D.ElementId.InvalidElementId)
                sheet.SheetNumber = "A-10" + str(n)
                sheet.Name = "Overview " + str(n)
                doc.Regenerate()
                loc = doc.ActiveProjectLocation
                site = loc.GetSiteLocation()
                site.Latitude = 0.85 + n / 100.0
                site.Longitude = 0.08 + n / 100.0
                site.TimeZone = 1.0
                loc.SetProjectPosition(
                    D.XYZ.Zero,
                    D.ProjectPosition(10.0 * n, -12.0 * n, 3.0 * n, 0.12 * n),
                )
                revision = D.Revision.Create(doc)
                revision.Description = "Design update " + str(n)
                revision.RevisionDate = "2026-02-0" + str(n)
                revision.IssuedTo = "Design team"
                revision.IssuedBy = "Project lead"
                D.Viewport.Create(doc, sheet.Id, plan.Id, D.XYZ(1.0, 1.0, 0.0))
                if tx.Commit() != D.TransactionStatus.Committed:
                    raise ValueError("Commit failed")
            finally:
                if tx.HasStarted() and not tx.HasEnded():
                    tx.RollBack()
        base = os.path.join(root, name)
        doc.SaveAs(base + ".rvt")
        Extractor.Write(doc, base + ".jsonl")
        Extractor.WriteProject(doc, base + ".reference.json")
    finally:
        doc.Close(False)


for n, name in enumerate(("Blank", "Harbour", "North")):
    try:
        build(name, n)
    except Exception:
        with open(os.path.join(root, name + ".error"), "w") as f:
            f.write(traceback.format_exc())
