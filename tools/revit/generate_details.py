"""Generate three original 1:5 drafting studies in a fresh Revit 2026 document."""

import os, traceback, clr
import Autodesk.Revit.DB as D
from System.Collections.Generic import List

root = os.environ["REVIT_FIXTURES"]
if not os.path.isdir(root):
    os.makedirs(root)
base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(os.path.join(base, "native", "RevitRecords.dll"))
from RevitRecords import Extractor, DetailReference

doc = __revit__.Application.NewProjectDocument(D.UnitSystem.Metric)


def point(x, y):
    return D.XYZ(x / 304.8, y / 304.8, 0)


def line(a, b):
    return doc.Create.NewDetailCurve(view, D.Line.CreateBound(point(*a), point(*b)))


def path(*pts):
    for a, b in zip(pts, pts[1:]):
        line(a, b)


def poly(name, pts):
    loop = D.CurveLoop()
    for a, b in zip(pts, pts[1:] + pts[:1]):
        loop.Append(D.Line.CreateBound(point(*a), point(*b)))
    loops = List[D.CurveLoop]()
    loops.Add(loop)
    return D.FilledRegion.Create(doc, types[name].Id, view.Id, loops)


def rect(name, x, y, w, h):
    return poly(name, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)])


def text(x, y, s):
    return D.TextNote.Create(doc, view.Id, point(x, y), s, note.Id)


def label(y, s, x, z):
    n = text(880, y, s)
    leader = n.AddLeader(D.TextNoteLeaderTypes.TNLT_STRAIGHT_L)
    leader.Elbow = point(840, y - 8)
    leader.End = point(x, z)


def dimension(a, b, y, limit):
    refs = D.ReferenceArray()
    for x in (a, b):
        edge = line((x, limit), (x, y + (20 if y > limit else -20)))
        doc.Regenerate()
        refs.Append(edge.GeometryCurve.Reference)
    doc.Create.NewDimension(view, D.Line.CreateBound(point(a, y), point(b, y)), refs)


def wall(y, n):
    for i in range(n):
        rect("Clay brick", 0, y + 60 * i, 100, 50)
        rect("Mortar", 0, y + 60 * i + 50, 100, 10)
    rect("Mineral wool", 140, y, 160, 60 * n)
    rect("Blockwork", 300, y, 150, 60 * n)
    rect("Plaster", 450, y, 15, 60 * n)
    for i in range(n):
        path((140, y + i * 60), (220, y + i * 60 + 30), (300, y + i * 60))


def base_detail():
    rect("Concrete", -50, -630, 565, 230)
    rect("Concrete", 0, -400, 100, 340)
    rect("Concrete", 300, -400, 150, 150)
    rect("Rigid foam", 140, -400, 160, 400)
    rect("Rigid foam", 450, -380, 350, 130)
    rect("Concrete", 300, -250, 500, 180)
    rect("Blockwork", 300, -70, 150, 70)
    rect("Screed", 465, -70, 335, 55)
    rect("Rigid foam", 450, -70, 15, 70)
    rect("Finish", 465, -15, 335, 15)
    rect("Clay brick", 0, -60, 100, 50)
    wall(0, 7)
    rect("Paving", -300, -210, 290, 60)
    rect("Sand", -300, -400, 300, 190)
    path((-300, -150), (-10, -150))
    path((-10, -55), (0, -55), (140, -40), (140, 45))
    path((450, 90), (450, -4), (490, -4))
    doc.Create.NewDetailCurve(
        view,
        D.Arc.Create(
            point(-140, -300),
            45 / 304.8,
            0,
            3.141592653589793,
            D.XYZ.BasisX,
            D.XYZ.BasisY,
        ),
    )
    doc.Create.NewDetailCurve(
        view,
        D.Arc.Create(
            point(-140, -300),
            45 / 304.8,
            3.141592653589793,
            6.283185307179586,
            D.XYZ.BasisX,
            D.XYZ.BasisY,
        ),
    )
    for args in [
        (400, "100 brick / 40 drained cavity", 90, 370),
        (306, "160 mineral wool", 220, 270),
        (220, "150 blockwork / 15 plaster", 380, 180),
        (130, "Air seal returned to floor", 450, 40),
        (46, "FFL +0 / 15 finish / 55 screed", 680, -8),
        (-70, "180 concrete slab", 690, -162),
        (-180, "130 rigid insulation", 685, -272),
        (-296, "160 perimeter insulation", 212, -324),
        (-440, "565 x 230 foundation beam", 220, -510),
    ]:
        label(*args)
    text(-300, -100, "Grade -150")
    text(-300, -365, "Drain OD 90")
    text(-300, 10, "Weep and cavity tray")
    dimension(-50, 515, -705, -641)
    dimension(0, 465, 525, 432)


def sill():
    wall(-480, 8)
    poly("Stone", [(-60, 12), (140, 42), (140, 78), (-60, 48)])
    rect("Timber", 140, 70, 170, 98)
    rect("Timber", 150, 168, 45, 36)
    rect("Timber", 255, 168, 45, 36)
    rect("Rigid foam", 140, 0, 160, 70)
    poly("Mortar", [(0, 0), (100, 0), (100, 30), (0, 15)])
    rect("Mortar", 310, 0, 140, 34)
    rect("Finish", 310, 34, 205, 28)
    rect("Seal", 195, 168, 60, 10)
    for x in (202, 222, 242):
        rect("Glass", x, 178, 6, 365)
    for x in (208, 228):
        rect("Spacer", x, 178, 14, 12)
    path((-58, 8), (135, 37), (135, 95), (140, 95))
    path((310, 110), (310, 22), (456, 22), (456, -60))
    path((-48, 14), (-48, 3), (-40, 3), (-40, 15))
    path((275, 125), (275, 22), (375, 22), (375, -58))
    for args in [
        (515, "Triple glass / 6-14-6-14-6", 244, 465),
        (410, "Warm edge spacer", 236, 185),
        (302, "Setting block", 229, 174),
        (195, "170 x 98 timber sill", 280, 146),
        (104, "28 internal window board", 490, 48),
        (10, "Insulated support and fixing", 370, 22),
        (-100, "Interior airtight return", 456, -42),
        (-209, "160 insulation / 40 cavity", 224, -160),
        (-325, "150 masonry / 15 plaster", 375, -285),
    ]:
        label(*args)
    text(-270, 132, "Sloped stone sill")
    text(-270, 96, "Secondary flashing")
    text(-270, 60, "Drip groove")
    dimension(140, 310, 620, 213)
    dimension(0, 465, -565, -490)


def roof():
    wall(-480, 8)
    rect("Concrete", 300, 0, 500, 200)
    for material, x, w, start in [
        ("Blockwork", 300, 150, 200),
        ("Mineral wool", 140, 160, 0),
        ("Rigid foam", 450, 100, 200),
    ]:
        rect(material, x, start, w, 384 - start)
        rect(material, x, 434, w, 66)
    for i in range(6):
        rect("Clay brick", 0, i * 60, 100, 50)
        rect("Mortar", 0, i * 60 + 50, 100, 10)
    rect("Clay brick", 0, 434, 100, 50)
    rect("Mortar", 0, 484, 100, 16)
    poly("Rigid foam", [(550, 204), (800, 204), (800, 360), (550, 365)])
    rect("Timber", 0, 500, 550, 35)
    poly(
        "Metal",
        [
            (-40, 487),
            (-40, 552),
            (590, 540),
            (590, 470),
            (585, 470),
            (585, 535),
            (-35, 547),
            (-35, 487),
        ],
    )
    path((450, 290), (450, 202), (800, 202))
    path((800, 363), (553, 368), (553, 384))
    path((553, 434), (553, 534), (0, 542))
    path((800, 367), (557, 372), (557, 384))
    path((557, 434), (557, 532))
    rect("Metal", -90, 384, 660, 5)
    rect("Metal", -90, 429, 660, 5)
    path((-90, 384), (-90, 370))
    for args in [
        (565, "Folded coping with drips", 335, 546),
        (480, "35 timber cap", 425, 517),
        (399, "Emergency overflow sleeve", 568, 405),
        (297, "Membrane and tapered insulation", 725, 365),
        (200, "Vapour control layer", 690, 202),
        (92, "200 concrete roof deck", 703, 120),
        (-30, "100 insulated upstand", 508, 280),
        (-154, "160 cavity insulation", 224, -180),
        (-275, "150 blockwork / 15 plaster", 372, -318),
    ]:
        label(*args)
    text(-320, 347, "Overflow +384")
    text(-320, 287, "Outlet beyond section")
    dimension(0, 550, 630, 565)
    dimension(0, 465, -565, -490)


tx = D.Transaction(doc, "Junction studies")
try:
    tx.Start()

    def all_of(t):
        return D.FilteredElementCollector(doc).OfClass(t)

    drafting = next(
        t for t in all_of(D.ViewFamilyType) if t.ViewFamily == D.ViewFamily.Drafting
    )
    note = next(iter(all_of(D.TextNoteType))).Duplicate("Study 2.5 mm")
    note.get_Parameter(D.BuiltInParameter.TEXT_SIZE).Set(2.5 / 304.8)
    solid = next(
        t for t in all_of(D.FillPatternElement) if t.GetFillPattern().IsSolidFill
    )
    hatch = D.FillPattern(
        "Study diagonal",
        D.FillPatternTarget.Drafting,
        D.FillPatternHostOrientation.ToView,
        0.7853981634,
        3.0 / 304.8,
    )
    diagonal = D.FillPatternElement.Create(doc, hatch)
    original = next(iter(all_of(D.FilledRegionType)))
    types = {}
    for name, color in [
        ("Mortar", "e3d7c6"),
        ("Concrete", "abb6bf"),
        ("Clay brick", "d89477"),
        ("Mineral wool", "f6de95"),
        ("Rigid foam", "ecd28b"),
        ("Blockwork", "ced4d8"),
        ("Plaster", "edece6"),
        ("Stone", "b5aba1"),
        ("Metal", "596879"),
        ("Screed", "c4beb7"),
        ("Timber", "ce9963"),
        ("Glass", "88cede"),
        ("Seal", "384750"),
        ("Spacer", "718897"),
        ("Finish", "d6be9e"),
        ("Paving", "9a9998"),
        ("Sand", "e8d8ba"),
    ]:
        t = original.Duplicate("Section - " + name)
        t.ForegroundPatternId = (
            diagonal.Id if name in ("Blockwork", "Stone", "Screed") else solid.Id
        )
        t.ForegroundPatternColor = D.Color(
            *[int(color[j : j + 2], 16) for j in (0, 2, 4)]
        )
        types[name] = t
    for code, title, draw in [
        ("D01", "Facade base", base_detail),
        ("D02", "Window sill", sill),
        ("D03", "Roof parapet", roof),
    ]:
        view = D.ViewDrafting.Create(doc, drafting.Id)
        view.Name = code + " - " + title
        view.Scale = int(os.environ.get("STUDY_SCALE", "5"))
        text(
            -320,
            790,
            view.Name
            + "    /    Section 1:"
            + str(view.Scale)
            + "    /    Dimensions in mm",
        )
        text(
            -320,
            742,
            "Junction studies    /    Exterior left    /    Interior right    /    Illustrative only",
        )
        draw()
        text(
            -320,
            -782,
            "Verify loading, moisture, fire and thermal performance before design use.",
        )
    tx.Commit()
    doc.SaveAs(os.path.join(root, "Junctions.rvt"))
    DetailReference.Write(doc, os.path.join(root, "drafting.jsonl"))
    Extractor.Write(doc, os.path.join(root, "Junctions.jsonl"))
except:
    with open(os.path.join(root, "error.txt"), "w") as log:
        log.write(traceback.format_exc())
    raise
finally:
    if tx.HasStarted() and not tx.HasEnded():
        tx.RollBack()
    doc.Close(False)
