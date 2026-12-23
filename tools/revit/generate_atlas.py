"""Run via pyRevit 2026 in an isolated session with the C# extractor built."""

import os, math, traceback, json, clr
import Autodesk.Revit.DB as D
from System.Collections.Generic import List
from Autodesk.Revit.DB.Structure import StructuralType

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(os.path.join(ROOT, "native", "RevitRecords.dll"))
from RevitRecords import Extractor

app = __revit__.Application
root = os.environ["REVIT_FIXTURES"]
if not os.path.isdir(root):
    os.makedirs(root)


def p(x, y, z=0):
    return D.XYZ(x / 304.8, y / 304.8, z / 304.8)


def rect(x, y, w, h):
    pts = [p(x, y), p(x + w, y), p(x + w, y + h), p(x, y + h)]
    return [D.Line.CreateBound(a, b) for a, b in zip(pts, pts[1:] + pts[:1])]


def mark(el, name):
    for code, val in [
        (D.BuiltInParameter.ALL_MODEL_MARK, name),
        (D.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, "Example " + name),
    ]:
        param = el.get_Parameter(code)
        if param and not param.IsReadOnly:
            param.Set(val)
    return el


def place(doc, kind, at, level=None):
    f = doc.LoadFamily(os.path.join(source, kind + ".rfa"))
    symbol = next(
        t
        for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
        if t.Family.Name == kind
    )
    if not symbol.IsActive:
        symbol.Activate()
        doc.Regenerate()
    if level:
        return doc.Create.NewFamilyInstance(
            at, symbol, level, StructuralType.NonStructural
        )
    return doc.FamilyCreate.NewFamilyInstance(at, symbol, StructuralType.NonStructural)


def round_profile(x, y, r):
    return [
        D.Arc.Create(p(x, y), r / 304.8, a, a + math.pi, D.XYZ.BasisX, D.XYZ.BasisY)
        for a in (0.0, math.pi)
    ]


from Autodesk.Revit.DB.Architecture import StairsRun, StairsRunJustification

lib = os.environ.get(
    "REVIT_LIBRARY", r"C:\ProgramData\Autodesk\RVT 2026\Libraries\English\US"
)


class Handler(D.IFailuresPreprocessor):
    def PreprocessFailures(self, access):
        return D.FailureProcessingResult.Continue


source = os.environ["ATLAS_FAMILIES"]


def polygon(points):
    return [D.Line.CreateBound(a, b) for a, b in zip(points, points[1:] + points[:1])]


def loops(*profiles):
    result = List[D.CurveLoop]()
    for lines in profiles:
        ring = D.CurveLoop()
        for edge in lines:
            ring.Append(edge)
        result.Add(ring)
    return result


def make(doc):
    from Autodesk.Revit.DB.Plumbing import Pipe, PipeType, PipingSystemType
    from Autodesk.Revit.DB.Mechanical import Duct, DuctType, MechanicalSystemType
    from Autodesk.Revit.DB.Electrical import (
        CableTray,
        CableTrayType,
        Conduit,
        ConduitType,
    )

    log = []

    def record(label, action):
        sub = D.SubTransaction(doc)
        sub.Start()
        try:
            e = action()
            mark(e, label)
            sub.Commit()
            log.append(dict(name=label, id=e.Id.Value))
            return e
        except Exception:
            if sub.HasStarted() and not sub.HasEnded():
                sub.RollBack()
            log.append(dict(name=label, error=traceback.format_exc()))

    def all_of(cls):
        return D.FilteredElementCollector(doc).OfClass(cls)

    def first(cls):
        return all_of(cls).FirstElementId()

    lv = D.Level.Create(doc, 0.0)
    lv.Name = "Atlas ground"
    upper = D.Level.Create(doc, 3000 / 304.8)
    upper.Name = "Atlas upper"
    ft = next(t for t in all_of(D.FloorType) if not t.IsFoundationSlab)

    def floor(*profiles):
        return D.Floor.Create(doc, loops(*profiles), ft.Id, lv.Id)

    def wall(edge):
        w = D.Wall.Create(doc, edge, lv.Id, False)
        w.get_Parameter(D.BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(3200 / 304.8)
        return w

    def straight(x, y):
        return wall(D.Line.CreateBound(p(x, y), p(x + 5400, y)))

    def cut(x, n):
        w = straight(x, 0)
        doc.Regenerate()
        for i in range(n):
            doc.Create.NewOpening(
                w,
                p(x + 500 + i * 1550, 0, 0 if i == 0 and n > 1 else 750),
                p(x + 1600 + i * 1550, 0, 2250),
            )
        return w

    for i in range(4):
        record("W0%d - %d openings" % (i + 1, i), lambda: cut(i * 7200, i))
    record(
        "W05 - short arc",
        lambda: wall(
            D.Arc.Create(
                p(31500, 0), 2800 / 304.8, 0.0, math.pi, D.XYZ.BasisX, D.XYZ.BasisY
            )
        ),
    )
    record(
        "W06 - oblique", lambda: wall(D.Line.CreateBound(p(36000, 0), p(41100, 2300)))
    )

    def profile(x, coords):
        edges = List[D.Curve]()
        for edge in polygon([p(x + a, 6000, b) for a, b in coords]):
            edges.Add(edge)
        return D.Wall.Create(doc, edges, first(D.WallType), lv.Id, False)

    for i, coords in enumerate(
        [
            [(0, 0), (5400, 0), (5400, 2400), (2700, 3900), (0, 2400)],
            [
                (0, 0),
                (5400, 0),
                (5400, 1200),
                (3600, 1200),
                (3600, 2400),
                (1800, 2400),
                (1800, 3600),
                (0, 3600),
            ],
            [(0, 0), (5400, 0), (4400, 3300), (900, 3300)],
            [
                (0, 0),
                (5400, 0),
                (5400, 3200),
                (3500, 3200),
                (3500, 1500),
                (1800, 1500),
                (1800, 3200),
                (0, 3200),
            ],
        ]
    ):
        record(
            ["W07 - gable", "W08 - steps", "W09 - tapered profile", "W10 - notch"][i],
            lambda: profile(7200 * i, coords),
        )

    def hosted():
        w = straight(28800, 6000)
        for i, path in enumerate(
            [r"Doors\M_Door-Single-Panel.rfa", r"Windows\M_Window-Fixed.rfa"]
        ):
            doc.LoadFamily(os.path.join(lib, path))
            family = os.path.splitext(os.path.basename(path))[0]
            sym = next(t for t in all_of(D.FamilySymbol) if t.Family.Name == family)
            sym.Activate()
            doc.Regenerate()
            mark(
                doc.Create.NewFamilyInstance(
                    p(30100 + 2400 * i, 6000, 900 * i),
                    sym,
                    w,
                    lv,
                    StructuralType.NonStructural,
                ),
                ["Door", "Window"][i],
            )
        return w

    record("W11 - hosted openings", hosted)

    def curved():
        return wall(D.Arc.Create(p(36000, 6000), p(41400, 6000), p(38700, 4700)))

    record("W12 - reverse arc", curved)
    for i in range(6):
        x = i * 7200
        outer = rect(x, 11100, 5400, 4100)
        holes = [rect(x + 550 + j * 1550, 12200, 1150, 1450) for j in range(i % 4)]
        if i == 4:
            holes = [round_profile(x + 2700, 13200, 1150)]
        if i == 5:
            holes = [
                rect(x + 600, 12100, 1400, 1700),
                round_profile(x + 3700, 13300, 850),
            ]
        record("F0%d - perforated slab" % (i + 1), lambda: floor(outer, *holes))
    record(
        "F07 - ring",
        lambda: floor(
            round_profile(2700, 20200, 2450), round_profile(2700, 20200, 1050)
        ),
    )
    record("F08 - disk", lambda: floor(round_profile(9900, 20200, 2450)))
    for i, coords in enumerate(
        [
            [(0, 0), (5400, 0), (5400, 1600), (2300, 1600), (2300, 4300), (0, 4300)],
            [
                (0, 0),
                (5400, 0),
                (5400, 4300),
                (4000, 4300),
                (4000, 1600),
                (1600, 1600),
                (1600, 4300),
                (0, 4300),
            ],
            [
                (0, 0),
                (5600, 0),
                (5600, 1900),
                (3600, 1900),
                (3600, 4100),
                (1800, 4100),
                (1800, 1900),
                (0, 1900),
            ],
            [(0, 2000), (1200, 0), (4300, 0), (5600, 2000), (4300, 4300), (1200, 4300)],
        ]
    ):
        record(
            "F%d - %s" % (9 + i, ["L", "U", "T", "hexagon"][i]),
            lambda: floor(
                polygon([p(14400 + 7200 * i + a, 18000 + b) for a, b in coords])
            ),
        )
    record(
        "Ceiling with slot",
        lambda: D.Ceiling.Create(
            doc,
            loops(rect(0, 25000, 5200, 3800), rect(1500, 26100, 1800, 900)),
            D.ElementId.InvalidElementId,
            lv.Id,
        ),
    )

    def roof():
        arr = D.CurveArray()
        for line in rect(7200, 25000, 5400, 3900):
            arr.Append(line)
        return doc.Create.NewFootPrintRoof(
            arr,
            lv,
            next(iter(all_of(D.RoofType))),
            clr.Reference[D.ModelCurveArray](D.ModelCurveArray()),
        )

    record("Roof", roof)
    for j, kind in enumerate(("Drum", "Locker", "Panel", "Unit", "Carrier")):
        record(kind, lambda: place(doc, kind, p(15000 + 2350 * j, 26800), lv))
    for j in range(2):
        x = 28800 + 7200 * j
        for i, label in enumerate(["Pipe", "Duct", "Cable tray", "Conduit"]):
            a = p(x, 25000 + 1100 * i, 600)
            z = p(x + 5400, 25000 + 1100 * i, 600 + j * 1400)

            def run():
                if i == 0:
                    return Pipe.Create(
                        doc, first(PipingSystemType), first(PipeType), lv.Id, a, z
                    )
                if i == 1:
                    return Duct.Create(
                        doc, first(MechanicalSystemType), first(DuctType), lv.Id, a, z
                    )
                if i == 2:
                    return CableTray.Create(doc, first(CableTrayType), a, z, lv.Id)
                return Conduit.Create(doc, first(ConduitType), a, z, lv.Id)

            el = record(label + " " + str(j), run)
            if not j and el is not None and i < 2:
                from Autodesk.Revit.DB.Mechanical import (
                    DuctInsulation,
                    DuctLining,
                    DuctInsulationType,
                    DuctLiningType,
                )
                from Autodesk.Revit.DB.Plumbing import (
                    PipeInsulation,
                    PipeInsulationType,
                )

                invalid = D.ElementId.InvalidElementId
                if i == 0:
                    record(
                        "Pipe insulation",
                        lambda: PipeInsulation.Create(
                            doc, el.Id, first(PipeInsulationType), 25 / 304.8
                        ),
                    )
                if i == 1:
                    record(
                        "Duct insulation",
                        lambda: DuctInsulation.Create(
                            doc, el.Id, first(DuctInsulationType), 30 / 304.8
                        ),
                    )
                    record(
                        "Duct lining",
                        lambda: DuctLining.Create(
                            doc, el.Id, first(DuctLiningType), 8 / 304.8
                        ),
                    )
    from Autodesk.Revit.DB.Mechanical import FlexDuct, FlexDuctType
    from Autodesk.Revit.DB.Plumbing import FlexPipe, FlexPipeType

    for i in range(2):
        pts = List[D.XYZ]()
        for x, y, z in [
            (0, 0, 700),
            (2200, 800, 2300),
            (4200, 100, 1500),
            (6400, 700, 400),
        ]:
            pts.Add(p(15500 + x, 32000 + i * 2700 + y, z))
        if i:
            record(
                "Flex pipe",
                lambda: FlexPipe.Create(
                    doc, first(PipingSystemType), first(FlexPipeType), lv.Id, pts
                ),
            )
        else:
            record(
                "Flex duct",
                lambda: FlexDuct.Create(
                    doc, first(MechanicalSystemType), first(FlexDuctType), lv.Id, pts
                ),
            )
    for j in range(2):
        x = 25700 + 7400 * j
        for i, line in enumerate(rect(x, 31900, 5400, 4200)):
            record("Enclosure %d-%d" % (j, i), lambda: wall(line))
        doc.Regenerate()
        if j:
            record(
                "Space",
                lambda: doc.Create.NewSpace(
                    lv, D.UV((x + 1800) / 304.8, 33500 / 304.8)
                ),
            )
        else:
            record(
                "Room",
                lambda: doc.Create.NewRoom(lv, D.UV((x + 1800) / 304.8, 33500 / 304.8)),
            )
    plan = record(
        "Atlas plan",
        lambda: D.ViewPlan.Create(
            doc,
            next(
                t
                for t in all_of(D.ViewFamilyType)
                if t.ViewFamily == D.ViewFamily.FloorPlan
            ).Id,
            lv.Id,
        ),
    )
    if plan:
        plan.Name = "Atlas plan"
        record(
            "Text note",
            lambda: D.TextNote.Create(
                doc, plan.Id, p(0, -3000), "Category atlas", first(D.TextNoteType)
            ),
        )
        record(
            "Detail line",
            lambda: doc.Create.NewDetailCurve(
                plan, D.Line.CreateBound(p(0, -3500), p(6000, -3500))
            ),
        )
        record(
            "Filled region",
            lambda: D.FilledRegion.Create(
                doc,
                first(D.FilledRegionType),
                plan.Id,
                loops(rect(10000, -4500, 1600, 2200)),
            ),
        )
        sheet = record(
            "Atlas sheet", lambda: D.ViewSheet.Create(doc, D.ElementId.InvalidElementId)
        )
        if sheet:
            sheet.SheetNumber = "AT-01"
            sheet.Name = "Category studies"
            record(
                "Viewport",
                lambda: D.Viewport.Create(doc, sheet.Id, plan.Id, D.XYZ(1.0, 1.0, 0.0)),
            )

    def arch(x, mode):
        a, b, c, d = (
            p(x, 41000),
            p(x + 5400, 41000),
            p(x + 5400, 41000, 2600),
            p(x, 41000, 2600),
        )
        edges = List[D.Curve]()
        for edge in [
            D.Line.CreateBound(a, b),
            D.Line.CreateBound(b, c),
            D.Arc.Create(c, d, p(x + 2700, 41000, 4100)),
            D.Line.CreateBound(d, a),
        ]:
            edges.Add(edge)
        if mode == 1:
            for angle in (0.0, math.pi):
                edges.Add(
                    D.Arc.Create(
                        p(x + 2700, 41000, 1950),
                        880 / 304.8,
                        angle,
                        angle + math.pi,
                        D.XYZ.BasisX,
                        D.XYZ.BasisZ,
                    )
                )
        if mode == 2:
            for line in polygon(
                [
                    p(x + 1300, 41000, 1000),
                    p(x + 4100, 41000, 1000),
                    p(x + 2700, 41000, 2950),
                ]
            ):
                edges.Add(line)
        return D.Wall.Create(doc, edges, first(D.WallType), lv.Id, False)

    for i, name in enumerate(["Arch", "Porthole", "Triangle"]):
        record("W1%d - %s" % (3 + i, name), lambda: arch(i * 7200, i))

    def slot():
        slab = floor(rect(21600, 39000, 5400, 4100))
        doc.Regenerate()
        arr = D.CurveArray()
        for edge in rect(23100, 40000, 2600, 1650):
            arr.Append(edge)
        doc.Create.NewOpening(slab, arr, True)
        return slab

    record("F13 - opening tool", slot)

    def warped(x, y, h):
        slab = floor(rect(x, y, 5400, 4100))
        doc.Regenerate()
        edit = slab.GetSlabShapeEditor()
        edit.Enable()
        doc.Regenerate()
        edit.AddPoint(p(x + 2700, y + 2050, h))
        return slab

    record("F14 - folded slab", lambda: warped(28800, 39000, 1050))
    record("F16 - sunken slab", lambda: warped(21600, 46000, -650))
    record(
        "F17 - triangular opening",
        lambda: floor(
            rect(28800, 46000, 5400, 4100),
            polygon([p(29500, 46800), p(33400, 46800), p(31600, 49500)]),
        ),
    )
    record(
        "F18 - circular pair",
        lambda: floor(
            rect(36000, 46000, 5400, 4100),
            round_profile(37400, 48000, 920),
            round_profile(39900, 48000, 750),
        ),
    )
    record(
        "F15 - canopy",
        lambda: floor(
            [
                D.Line.CreateBound(p(36000, 39000), p(41400, 39000)),
                D.Line.CreateBound(p(41400, 39000), p(41400, 41200)),
                D.Arc.Create(p(41400, 41200), p(36000, 41200), p(38700, 43100)),
                D.Line.CreateBound(p(36000, 41200), p(36000, 39000)),
            ]
        ),
    )

    doc.Regenerate()

    def tilt():
        w = straight(0, 48000)
        w.CrossSection = D.WallCrossSection.SingleSlanted
        doc.Regenerate()
        w.get_Parameter(D.BuiltInParameter.WALL_SINGLE_SLANT_ANGLE_FROM_VERTICAL).Set(
            0.23
        )
        return w

    record("W16 - inclined", tilt)
    record(
        "W17 - curtain",
        lambda: D.Wall.Create(
            doc,
            D.Line.CreateBound(p(7200, 48000), p(12600, 48000)),
            next(t for t in all_of(D.WallType) if t.Kind == D.WallKind.Curtain).Id,
            lv.Id,
            3200 / 304.8,
            0.0,
            False,
            False,
        ),
    )
    record(
        "W18 - quarter",
        lambda: wall(
            D.Arc.Create(
                p(14400, 46700),
                4900 / 304.8,
                0.0,
                math.pi / 2,
                D.XYZ.BasisX,
                D.XYZ.BasisY,
            )
        ),
    )

    plane = D.SketchPlane.Create(
        doc, D.Plane.CreateByNormalAndOrigin(D.XYZ.BasisZ, D.XYZ.Zero)
    )
    record(
        "Model line",
        lambda: doc.Create.NewModelCurve(
            D.Line.CreateBound(p(7800, 32500), p(12300, 34000)), plane
        ),
    )
    record(
        "Grid",
        lambda: D.Grid.Create(doc, D.Line.CreateBound(p(7800, 35000), p(12500, 35000))),
    )
    typ = next(
        t
        for t in all_of(D.ViewFamilyType)
        if t.ViewFamily == D.ViewFamily.ThreeDimensional
    )
    # Separate native shaft and structural probes in the north row.
    doc.Regenerate()
    for i, lev in enumerate([lv, upper]):
        record(
            "F%d - shaft slab" % (19 + i),
            lambda: D.Floor.Create(
                doc, loops(rect(0, 54000, 5400, 4200)), ft.Id, lev.Id
            ),
        )

    def shaft():
        boundary = D.CurveArray()
        for edge in rect(1300, 55000, 2400, 1700):
            boundary.Append(edge)
        return doc.Create.NewOpening(lv, upper, boundary)

    record("Two-storey shaft", shaft)
    from Autodesk.Revit.DB.Structure import (
        AnalyticalMember,
        AnalyticalPanel,
        AnalyticalOpening,
    )

    for i, (a, b) in enumerate(
        [
            (p(8500, 54000), p(8500, 54000, 3500)),
            (p(8500, 54000, 3500), p(13500, 54000, 3500)),
            (p(13500, 54000, 3500), p(8500, 54000)),
        ]
    ):
        record(
            "Member %d" % i,
            lambda: AnalyticalMember.Create(doc, D.Line.CreateBound(a, b)),
        )
    panel = record(
        "Horizontal panel",
        lambda: AnalyticalPanel.Create(doc, loops(rect(15600, 54000, 5400, 4200))[0]),
    )
    if panel:
        record(
            "Panel cut",
            lambda: AnalyticalOpening.Create(
                doc, loops(rect(16900, 55000, 2400, 1700))[0], panel.Id
            ),
        )
    record(
        "Vertical panel",
        lambda: AnalyticalPanel.Create(
            doc,
            loops(
                polygon(
                    [
                        p(23400, 54000),
                        p(28800, 54000),
                        p(28800, 54000, 2600),
                        p(26100, 54000, 3700),
                        p(23400, 54000, 2600),
                    ]
                )
            )[0],
        ),
    )

    view = D.View3D.CreateIsometric(doc, typ.Id)
    view.Name = "Category atlas"
    return lv, upper, log


def categories(doc):
    catalog = []
    index = 0
    for cat in sorted(list(doc.Settings.Categories), key=lambda c: c.Id.Value):
        row = dict(
            category=cat.Name, id=cat.Id.Value, kind=str(cat.CategoryType), examples=[]
        )
        catalog.append(row)
        try:
            row["valid"] = D.DirectShape.IsValidCategoryId(cat.Id, doc)
            if not row["valid"]:
                continue
            x = 46000 + 3400 * (index % 16)
            y = 3000 * (index // 16)
            index += 1
            for n in range(2):
                u = x + 1350 * n
                path = (
                    [(0, 0), (1100, 0), (500, 1500)]
                    if n == 0
                    else [
                        (0, 0),
                        (1100, 0),
                        (1100, 600),
                        (500, 600),
                        (500, 1450),
                        (0, 1450),
                    ]
                )
                ring = polygon([p(u + a, y + b) for a, b in path])
                solid = D.GeometryCreationUtilities.CreateExtrusionGeometry(
                    loops(ring), D.XYZ.BasisZ, (800 + n * 700 + index % 4 * 120) / 304.8
                )
                shape = D.DirectShape.CreateElement(doc, cat.Id)
                geo = List[D.GeometryObject]()
                geo.Add(solid)
                shape.SetShape(geo)
                label = "Tile %03d %s" % (index, ["triangle", "L"][n])
                shape.Name = label
                mark(shape, label)
                row["examples"].append(shape.Id.Value)
        except Exception:
            row["error"] = traceback.format_exc()
    return catalog


def family_tiles(doc, level, base):
    # Probe the category setter in a fresh generic template, never a library file.
    from Autodesk.Revit.DB.Structure import StructuralType

    template = os.environ.get(
        "GENERIC_TEMPLATE",
        r"C:\ProgramData\Autodesk\RVT 2026\Family Templates\English\Metric Generic Model.rft",
    )
    folder = os.path.join(root, "generated")
    os.makedirs(folder)
    result = []
    fam = app.NewFamilyDocument(template)
    try:
        tx = D.Transaction(fam, "Profile")
        tx.Start()
        fam.FamilyManager.NewType("Frame")
        plane = D.SketchPlane.Create(
            fam, D.Plane.CreateByNormalAndOrigin(D.XYZ.BasisZ, D.XYZ.Zero)
        )
        paths = D.CurveArrArray()
        for edges in (rect(0, 0, 1250, 950), rect(250, 220, 750, 510)):
            path = D.CurveArray()
            for edge in edges:
                path.Append(edge)
            paths.Append(path)
        fam.FamilyCreate.NewExtrusion(True, paths, plane, 1400 / 304.8)
        tx.Commit()
        for cat in sorted(
            list(doc.Settings.Categories),
            key=lambda c: (c.Id.Value == -2003400, c.Id.Value),
        ):
            if cat.CategoryType != D.CategoryType.Model:
                continue
            label = "Study" + str(abs(cat.Id.Value))
            tx = D.Transaction(fam, "Change category")
            tx.Start()
            try:
                fam.OwnerFamily.FamilyCategoryId = cat.Id
                if tx.Commit() != D.TransactionStatus.Committed:
                    continue
            except Exception:
                if tx.HasStarted() and not tx.HasEnded():
                    tx.RollBack()
                continue
            row = dict(category=cat.Name, id=cat.Id.Value, name=label, instances=[])
            result.append(row)
            path = os.path.join(folder, label + ".rfa")
            try:
                fam.SaveAs(path)
            except Exception:
                row["error"] = traceback.format_exc()
                continue
            with open(base + ".progress", "a") as f:
                f.write(label + "\n")
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
        fam.Close(False)
    for i, row in enumerate(result):
        if row.get("error"):
            continue
        tx = D.Transaction(doc, "Place " + row["name"])
        tx.Start()
        try:
            doc.LoadFamily(os.path.join(folder, row["name"] + ".rfa"))
            sym = next(
                t
                for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
                if t.Family.Name == row["name"]
            )
            sym.Activate()
            doc.Regenerate()
            for k in range(2):
                at = p(46000 + (i % 12) * 4700 + 2250 * k, 21000 + (i // 12) * 3100)
                el = doc.Create.NewFamilyInstance(
                    at, sym, level, StructuralType.NonStructural
                )
                if k:
                    D.ElementTransformUtils.RotateElement(
                        doc, el.Id, D.Line.CreateBound(at, at + D.XYZ.BasisZ), 0.54
                    )
                mark(el, "Study %03d %s" % (i + 1, ["Frame", "Turned"][k]))
                row["instances"].append(el.Id.Value)
            if tx.Commit() != D.TransactionStatus.Committed:
                raise ValueError("Placement failed")
        except Exception:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
            row["error"] = traceback.format_exc()
            row["instances"] = []
    with open(base + ".families.json", "w") as f:
        json.dump(result, f, default=lambda v: int(str(v)))


def create():
    doc = app.NewProjectDocument(D.UnitSystem.Metric)
    try:
        tx = D.Transaction(doc, "Native features")
        tx.Start()
        seed = app.NewProjectDocument(
            os.environ.get(
                "MEP_TEMPLATE",
                r"C:\ProgramData\Autodesk\RVT 2026\Templates\English\Default-Multi-Discipline_Metric.rte",
            )
        )
        try:
            seedids = List[D.ElementId]()
            for t in D.FilteredElementCollector(seed).WhereElementIsElementType():
                if t.GetType().Name in (
                    "PipeInsulationType",
                    "DuctInsulationType",
                    "DuctLiningType",
                ):
                    seedids.Add(t.Id)
            if seedids.Count:
                D.ElementTransformUtils.CopyElements(
                    seed, seedids, doc, D.Transform.Identity, D.CopyPasteOptions()
                )
        finally:
            seed.Close(False)
        lv, upper, log = make(doc)
        if tx.Commit() != D.TransactionStatus.Committed:
            raise ValueError("Native transaction")
        scope = D.StairsEditScope(doc, "Stairs")
        try:
            sid = scope.Start(lv.Id, upper.Id)
            tx = D.Transaction(doc, "Flight")
            tx.Start()
            line = D.Line.CreateBound(p(0, 33300), p(4480, 33300))
            StairsRun.CreateStraightRun(doc, sid, line, StairsRunJustification.Center)
            tx.Commit()
            scope.Commit(Handler())
            log.append(dict(name="Stairs", id=sid.Value))
        except Exception:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
            if scope.IsActive:
                scope.Cancel()
            log.append(dict(name="Stairs", error=traceback.format_exc()))
        base = os.path.join(root, "Atlas")
        with open(base + ".native.json", "w") as f:
            json.dump(log, f, default=lambda v: int(str(v)))
        tx = D.Transaction(doc, "Category test tiles")
        tx.Start()
        catalog = categories(doc)
        with open(base + ".categories.json", "w") as f:
            json.dump(catalog, f, default=lambda v: int(str(v)))
        if tx.Commit() != D.TransactionStatus.Committed:
            raise ValueError("Category transaction")
        family_tiles(doc, lv, base)
        doc.SaveAs(base + ".rvt")
        Extractor.Write(doc, base + ".jsonl")
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
        doc.Close(False)


try:
    create()
except Exception:
    with open(os.path.join(root, "Atlas.error"), "w") as f:
        f.write(traceback.format_exc())
