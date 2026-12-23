"""Generate six original 1:5 drafting studies in a fresh Revit 2026 document."""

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


def stroke(style, *pts):
    for a, b in zip(pts, pts[1:]):
        line(a, b).LineStyle = styles[style]


def head():
    wall(180, 7)
    rect("Concrete", 300, 0, 150, 180)
    rect("Rigid foam", 140, 0, 160, 180)
    rect("Plaster", 450, 0, 15, 180)
    rect("Steel", 0, 160, 130, 10)
    rect("Steel", 120, 170, 10, 135)
    rect("Mortar", 0, 170, 100, 10)
    rect("Timber", 140, -125, 170, 110)
    rect("Seal", 140, -15, 170, 15)
    rect("Timber", 140, -160, 53, 35)
    rect("Timber", 255, -160, 55, 35)
    rect("Seal", 193, -135, 62, 10)
    for x in (202, 222, 242):
        rect("Glass", x, -505, 6, 370)
    for x in (208, 228):
        rect("Spacer", x, -148, 14, 13)
    stroke("Cut", (140, -125), (140, -15), (310, -15), (310, -125))
    stroke("Water", (-18, 171), (0, 181), (136, 196), (136, 335))
    stroke("Air", (310, -60), (310, 0), (450, 0), (450, 100))
    stroke("Fine", (270, -70), (270, 65), (358, 65))
    for args in [
        (580, "100 brick / 40 cavity", 65, 565),
        (486, "160 mineral wool", 240, 452),
        (382, "150 blockwork", 410, 340),
        (280, "Cavity tray and weep", 136, 240),
        (180, "180 concrete lintel", 380, 132),
        (91, "Angle support and bed", 121, 166),
        (6, "15 head joint / airtight return", 300, -8),
        (-108, "170 timber head", 275, -84),
        (-218, "Glazing beads and spacer", 232, -145),
        (-372, "Triple insulating glass", 244, -368),
    ]:
        label(*args)
    dimension(0, 465, 674, 613)
    dimension(140, 310, -583, -175)


def floor_edge():
    wall(-540, 6)
    wall(75, 8)
    for i in range(4):
        rect("Clay brick", 0, -180 + i * 60, 100, 50)
        rect("Mortar", 0, -130 + i * 60, 100, 10)
    rect("Mortar", 0, 60, 100, 15)
    rect("Mineral wool", 140, -180, 160, 255)
    rect("Barrier", 100, -50, 40, 80)
    rect("Concrete", 300, -180, 500, 180)
    rect("Blockwork", 300, 0, 150, 75)
    rect("Rigid foam", 450, 0, 15, 75)
    rect("Acoustic mat", 465, 0, 335, 15)
    rect("Screed", 465, 15, 335, 45)
    rect("Finish", 465, 60, 335, 15)
    rect("Plaster", 465, -195, 335, 15)
    stroke("Cut", (300, 0), (300, -180), (800, -180))
    stroke("Air", (450, 165), (450, 0), (510, 0))
    stroke("Air", (450, -280), (450, -180), (510, -180))
    stroke("Fine", (55, 320), (315, 320), (332, 340))
    stroke("Fine", (55, -300), (315, -300), (332, -280))
    for args in [
        (540, "100 facing masonry", 70, 510),
        (435, "160 continuous insulation", 215, 420),
        (330, "Wall tie", 290, 320),
        (225, "15 perimeter strip", 455, 57),
        (134, "15 floor finish", 720, 67),
        (59, "45 floating screed", 650, 32),
        (-30, "15 resilient layer", 710, 8),
        (-151, "180 concrete slab", 708, -110),
        (-235, "15 ceiling plaster", 690, -187),
        (-330, "Air seal at soffit", 450, -256),
        (-455, "150 blockwork", 380, -440),
    ]:
        label(*args)
    text(-300, 10, "Cavity barrier")
    stroke("Fine", (-170, 0), (118, -10))
    dimension(0, 465, 630, 565)
    dimension(140, 300, -615, -554)


def threshold():
    rect("Concrete", -300, -420, 570, 180)
    rect("Concrete", 300, -420, 500, 180)
    rect("Rigid foam", 270, -420, 30, 180)
    rect("Rigid foam", 300, -240, 500, 165)
    rect("Screed", 310, -75, 490, 60)
    rect("Finish", 310, -15, 490, 15)
    rect("Seal", 300, -75, 10, 75)
    rect("Support", 140, -240, 160, 188)
    rect("Metal", 125, -52, 185, 57)
    rect("Timber", 150, 12, 120, 98)
    rect("Seal", 155, 5, 110, 7)
    for x in (181, 201, 221):
        rect("Glass", x, 110, 6, 390)
    rect("Timber", 150, 110, 26, 38)
    rect("Timber", 232, 110, 38, 38)
    poly("Rigid foam", [(-300, -240), (140, -240), (140, -118), (-300, -127)])
    for x in (-260, -100):
        rect("Support", x, -118 + (x + 260) * 0.02 - 8, 42, 52 - (x + 260) * 0.02)
    rect("Paving", -300, -74, 300, 60)
    rect("Metal", 10, -84, 5, 70)
    rect("Metal", 110, -84, 5, 70)
    rect("Metal", 15, -84, 95, 5)
    for x in range(15, 110, 15):
        rect("Steel", x, -22, 9, 8)
    stroke("Water", (-300, -124), (135, -115), (135, -54), (156, -54))
    stroke("Cut", (125, -52), (125, 5), (310, 5), (310, -52))
    stroke("Air", (300, -30), (300, -74), (415, -74))
    stroke("Fine", (-260, -35), (-260, -57))
    for args in [
        (455, "Triple insulating glass", 224, 430),
        (287, "120 timber leaf", 250, 85),
        (162, "Compression seal", 240, 8),
        (75, "Threshold top +5", 306, 5),
        (4, "Interior floor level 0", 675, 0),
        (-90, "60 screed / 15 finish", 705, -50),
        (-180, "165 rigid insulation", 685, -166),
        (-295, "180 structural slab", 710, -313),
        (-415, "30 separating joint", 286, -376),
    ]:
        label(*args)
    text(-300, 120, "Pavers -14 / recessed channel")
    stroke("Fine", (-90, 88), (69, -16))
    text(-300, -490, "Sloped membrane below paving")
    dimension(150, 270, 574, 166)
    dimension(140, 300, -628, -443)


def pattern(name, rows):
    grids = List[D.FillGrid]()
    for angle, spacing, shift, segments in rows:
        grid = D.FillGrid(angle, spacing / 304.8)
        grid.Shift = shift / 304.8
        if segments:
            from System import Double

            seq = List[Double]()
            for n in segments:
                seq.Add(n / 304.8)
            grid.SetSegments(seq)
        grids.Add(grid)
    pat = D.FillPattern(
        name, D.FillPatternTarget.Drafting, D.FillPatternHostOrientation.ToView
    )
    pat.SetFillGrids(grids)
    return D.FillPatternElement.Create(doc, pat).Id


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
    styles = {}
    for title, weight in [("Fine", 1), ("Water", 5), ("Air", 3), ("Cut", 7)]:
        c = doc.Settings.Categories.NewSubcategory(
            doc.Settings.Categories.get_Item(D.BuiltInCategory.OST_Lines),
            "Study " + title,
        )
        c.SetLineWeight(weight, D.GraphicsStyleType.Projection)
        styles[title] = c.GetGraphicsStyle(D.GraphicsStyleType.Projection)
    heading = note.Duplicate("Heading 3.5 mm")
    heading.get_Parameter(D.BuiltInParameter.TEXT_FONT).Set("Calibri")
    heading.get_Parameter(D.BuiltInParameter.TEXT_SIZE).Set(3.5 / 304.8)
    grids = {
        "Steel": pattern(
            "Steel cross", [(0.7853981634, 1.5, 0, []), (-0.7853981634, 1.5, 0, [])]
        ),
        "Barrier": pattern(
            "Barrier weave", [(0, 1.5, 2, [3, 1]), (1.57079632679, 2, 0, [])]
        ),
        "Acoustic mat": pattern("Resilient layer", [(0, 1, 1.5, [2, 1])]),
        "Support": pattern(
            "Bearing block", [(0.5235987756, 2, 0, []), (-0.5235987756, 2.5, 0, [])]
        ),
    }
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
        ("Steel", "344854"),
        ("Barrier", "b04e30"),
        ("Acoustic mat", "36707c"),
        ("Support", "826849"),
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
        if name in grids:
            t.ForegroundPatternId = grids[name]
        t.ForegroundPatternColor = D.Color(
            *[int(color[j : j + 2], 16) for j in (0, 2, 4)]
        )
        types[name] = t
    for code, title, draw in [
        ("D01", "Facade base", base_detail),
        ("D02", "Window sill", sill),
        ("D03", "Roof parapet", roof),
        ("D04", "Window head", head),
        ("D05", "Floor edge", floor_edge),
        ("D06", "Terrace threshold", threshold),
    ]:
        view = D.ViewDrafting.Create(doc, drafting.Id)
        view.Name = code + " - " + title
        view.Scale = int(os.environ.get("STUDY_SCALE", "5"))
        title_note = D.TextNote.Create(
            doc,
            view.Id,
            point(-320, 790),
            view.Name
            + "    /    Section 1:"
            + str(view.Scale)
            + "    /    Dimensions in mm",
            heading.Id,
        )
        fmt = title_note.GetFormattedText()
        fmt.SetBoldStatus(D.TextRange(0, len(view.Name)), True)
        fmt.SetUnderlineStatus(D.TextRange(0, 3), True)
        fmt.SetItalicStatus(D.TextRange(len(view.Name) + 9, 7), True)
        title_note.SetFormattedText(fmt)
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
