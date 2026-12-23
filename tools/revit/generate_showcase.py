"""Synthetic multi-solid families for the category atlas, run with pyRevit 2026."""

import os, math, traceback, clr
import Autodesk.Revit.DB as D
from Autodesk.Revit.DB.Structure import StructuralType

root = os.environ["REVIT_FIXTURES"]
if not os.path.isdir(root):
    os.makedirs(root)
base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(os.path.join(base, "native", "RevitRecords.dll"))
from RevitRecords import Extractor

app = __revit__.Application
template = os.environ.get(
    "GENERIC_TEMPLATE",
    r"C:\ProgramData\Autodesk\RVT 2026\Family Templates\English\Metric Generic Model.rft",
)


def box(x, y, z, w, d, h):
    return (z, h, [(x, y), (x + w, y), (x + w, y + d), (x, y + d)])


def disk(x, y, z, r, h, n=24):
    return (
        z,
        h,
        [
            (
                x + r * math.cos(i * 2 * math.pi / n),
                y + r * math.sin(i * 2 * math.pi / n),
            )
            for i in range(n)
        ],
    )


def legs(w, d, h, t=50):
    return [box(x, y, 0, t, t, h) for x in (0, w - t) for y in (0, d - t)]


def stand(w, d, h):
    return [box(0, 0, 0, w, d, 50), disk(w * 0.5, d * 0.5, 50, 45, h - 50)]


def cabinet(w, d, h, n):
    return (
        [box(0, 0, 0, w, d, h)]
        + [box(i * w / n + 8, -25, 40, w / n - 16, 25, h - 48) for i in range(n)]
        + [box(i * w / n + w / n - 60, -50, h * 0.6, 18, 25, 120) for i in range(n)]
    )


def designs():
    b = box
    c = disk
    yield "Furniture", "Dining chair", legs(480, 470, 425) + [
        b(-15, -15, 425, 510, 500, 40),
        b(0, 420, 465, 480, 50, 410),
    ]
    yield "Furniture", "Round table", [
        c(0, 0, 0, 340, 36),
        c(0, 0, 36, 70, 665),
        c(0, 0, 701, 680, 45, 36),
    ]
    yield "Furniture Systems", "Workstation", legs(1500, 760, 710) + [
        b(-25, -20, 710, 1550, 800, 40),
        b(0, 735, 750, 1500, 30, 450),
        b(530, 420, 750, 390, 220, 35),
        b(705, 500, 785, 40, 50, 190),
        b(400, 470, 975, 650, 55, 375),
    ]
    yield "Casework", "Storage credenza", cabinet(1600, 480, 825, 4) + [
        b(-22, -45, 825, 1644, 545, 45)
    ]
    yield "Casework", "Open bookshelf", [
        b(x, 0, 0, 40, 360, 1950) for x in (0, 490, 980)
    ] + [b(x, 0, z, 450, 360, 35) for x in (40, 530) for z in range(0, 1950, 380)]
    yield "Medical Equipment", "Exam couch", legs(1900, 690, 650, 70) + [
        b(-20, -20, 650, 1940, 730, 125),
        b(50, 65, 775, 390, 560, 90),
    ]
    yield "Food Service Equipment", "Four zone range", cabinet(900, 650, 850, 2) + [
        c(x, y, 850, 128, 26) for x in (225, 675) for y in (175, 475)
    ]
    yield "Plumbing Fixtures", "Pedestal sink", [
        c(0, 0, 0, 135, 710),
        c(0, 0, 710, 320, 65),
        c(0, 0, 775, 320, 110, 24) + (c(0, 0, 775, 256, 110)[2],),
        c(0, 284, 885, 22, 150),
        b(-18, 145, 1035, 36, 160, 29),
    ]
    yield "Plumbing Equipment", "Water heater", [
        c(0, 0, 0, 315, 1440),
        c(0, 0, 1440, 260, 60),
        c(0, 0, 1500, 90, 260),
        c(165, 0, 1500, 30, 110),
        b(-85, -340, 840, 170, 42, 220),
    ]
    yield "Mechanical Equipment", "Twin pump skid", [b(0, 0, 0, 1520, 720, 120)] + [
        c(x, 360, z, r, h)
        for x in (400, 1120)
        for z, r, h in [
            (120, 260, 220),
            (340, 135, 350),
            (690, 210, 315),
            (1005, 150, 55),
        ]
    ]
    yield "Mechanical Equipment", "Condensing unit", [
        b(0, 0, 0, 1250, 730, 890),
        c(625, 365, 890, 320, 60),
        c(625, 365, 950, 110, 30),
    ] + [b(50, -28, z, 1150, 28, 30) for z in range(70, 860, 90)]
    yield "Air Terminals", "Slot diffuser", [
        b(0, 0, 0, 960, 470, 80),
        c(480, 235, 80, 170, 200),
    ] + [b(20, y, -28, 920, 20, 28) for y in range(30, 460, 55)]
    yield "Duct Accessories", "Damper", [
        b(
            0,
            0,
            0,
            800,
            250,
            600,
        )
        + (b(42, 35, 0, 716, 180, 600)[2],)
    ] + [b(x, 35, 0, 20, 180, 600) for x in range(120, 755, 100)] + [
        b(800, 15, 140, 175, 195, 280)
    ]
    yield "Duct Fittings", "Rectangular elbow", [
        (0, 370, [(0, 0), (900, 0), (900, 890), (500, 890), (500, 400), (0, 400)])
    ]
    yield "Pipe Fittings", "Flanged coupling", [
        c(0, 0, 0, 155, 40),
        c(0, 0, 40, 95, 260),
        c(0, 0, 300, 155, 40),
    ]
    yield "Pipe Accessories", "Wheel valve", [
        c(0, 0, 0, 130, 220),
        c(0, 0, 220, 46, 200),
        c(0, 0, 420, 175, 30) + (c(0, 0, 420, 145, 30)[2],),
        b(-145, -15, 420, 290, 30, 30),
    ]
    yield "Sprinklers", "Pendant sprinkler", [
        c(0, 0, 0, 52, 10),
        c(0, 0, 10, 14, 65),
        c(0, 0, 75, 35, 25),
        c(0, 0, 100, 24, 55),
        c(0, 0, 155, 68, 12),
    ]
    yield "Cable Tray Fittings", "Tray tee", [
        (
            0,
            110,
            [
                (0, 0),
                (1100, 0),
                (1100, 320),
                (710, 320),
                (710, 800),
                (390, 800),
                (390, 320),
                (0, 320),
            ],
        )
    ]
    yield "Conduit Fittings", "Junction box", [
        b(0, 0, 0, 220, 220, 85),
        b(-6, -6, 85, 232, 232, 14),
    ] + [c(x, y, 99, 9, 8) for x in (18, 202) for y in (18, 202)]
    yield "Lighting Fixtures", "Floor lamp", [
        c(0, 0, 0, 220, 30),
        c(0, 0, 30, 24, 1470),
        c(0, 0, 1500, 300, 320),
    ]
    yield "Lighting Fixtures", "Linear pendant", [
        b(0, 0, 0, 1520, 180, 92),
        b(14, 10, -16, 1492, 160, 16),
        c(140, 90, 92, 7, 820),
        c(1380, 90, 92, 7, 820),
        b(60, 40, 912, 1400, 100, 52),
    ]
    yield "Lighting Devices", "Twin rocker switch", [
        b(0, 0, 0, 150, 18, 140),
        b(14, -14, 18, 56, 14, 104),
        b(80, -14, 18, 56, 14, 104),
    ]
    yield "Electrical Equipment", "Switchgear", cabinet(1550, 670, 2010, 3) + [
        b(90 + i * 516, -51, 1510, 285, 26, 230) for i in range(3)
    ]
    yield "Electrical Fixtures", "Floor outlet", [
        b(0, 0, 0, 250, 180, 65),
        c(65, 90, 65, 50, 15),
        c(185, 90, 65, 50, 15),
    ]
    yield "Data Devices", "Network rack", [b(0, 0, 0, 600, 800, 2000)] + [
        b(28, -30, z, 544, 30, 55) for z in range(260, 1890, 85)
    ]
    yield "Audio Visual Devices", "Display panel", stand(950, 410, 850) + [
        b(-275, 165, 850, 1500, 80, 870),
        b(-235, 150, 890, 1420, 15, 790),
    ]
    yield "Fire Alarm Devices", "Smoke detector", [
        c(0, 0, 0, 115, 22),
        c(0, 0, 22, 95, 34),
        c(0, 0, 56, 72, 18),
        c(52, 0, 74, 7, 6),
    ]
    yield "Fire Protection", "Extinguisher", [
        c(0, 0, 0, 120, 565),
        c(0, 0, 565, 53, 70),
        b(-50, -18, 635, 215, 36, 32),
        c(-126, 0, 175, 14, 385),
    ]
    yield "Security Devices", "Access gate", [
        b(0, 0, 0, 160, 720, 980),
        b(1050, 0, 0, 160, 720, 980),
        b(160, 330, 210, 860, 30, 740),
    ]
    yield "Signage", "Wayfinding sign", stand(600, 380, 1950) + [
        b(-380, 150, 1950, 1360, 80, 420)
    ]
    yield "Site", "Bollard", [
        c(0, 0, 0, 130, 40),
        c(0, 0, 40, 76, 860),
        c(0, 0, 900, 92, 54),
    ]
    yield "Planting", "Terrace planter", [
        b(0, 0, 0, 920, 920, 450),
        c(460, 460, 450, 80, 1050),
        c(460, 460, 1500, 610, 530, 10),
        c(460, 460, 2030, 410, 340, 10),
    ]
    yield "Hardscape", "Park bench", [
        b(x, 0, 0, 160, 490, 395) for x in (220, 1560)
    ] + [b(0, y, 395, 1920, 105, 65) for y in range(0, 500, 125)]
    yield "Parking", "Vehicle bay", [b(x, 0, 0, 100, 4800, 25) for x in (0, 2400)] + [
        b(100, 4700, 0, 2300, 100, 25),
        b(340, 3980, 0, 1820, 210, 145),
    ]
    yield "Roads", "Raised crossing", [
        b(x, 0, 0, 460, 2600, 100) for x in range(0, 5200, 740)
    ]
    yield "Structural Foundations", "Pad footing", [
        b(0, 0, 0, 1700, 1700, 440),
        b(500, 500, 440, 700, 700, 490),
    ]
    yield "Structural Columns", "Steel I column", [
        b(0, y, 0, 430, 45, 2600) for y in (0, 450)
    ] + [b(196, 45, 0, 38, 405, 2600), b(-95, -62, -65, 620, 620, 65)]
    yield "Columns", "Round column", [
        c(0, 0, 0, 420, 150),
        c(0, 0, 150, 260, 2740),
        c(0, 0, 2890, 350, 120),
    ]
    yield "Piers", "Hammerhead pier", [
        b(0, 0, 0, 1050, 1000, 2680),
        b(-1380, -100, 2680, 3810, 1200, 520),
    ]
    yield "Bearings", "Bridge bearing", [
        b(0, 0, 0, 650, 520, 55),
        c(325, 260, 55, 230, 180),
        b(0, 0, 235, 650, 520, 55),
    ]
    yield "Expansion Joints", "Joint cover", [
        b(x, 0, 0, 120, 1550, 78) for x in (0, 400)
    ] + [b(120, 0, 35, 280, 1550, 24)]
    yield "Bridge Decks", "Twin web deck", [b(0, 0, 0, 3300, 2200, 240)] + [
        b(0, y, -680, 3300, 240, 680) for y in (340, 1620)
    ]
    yield "Structural Framing", "Flanged girder", [
        b(0, 0, z, 3500, 350, 50) for z in (0, 710)
    ] + [b(0, 154, 50, 3500, 42, 660)]
    yield "MEP Ancillary Framing", "Trapeze support", [
        b(0, 0, 0, 1420, 90, 80),
        c(65, 45, 80, 17, 1000),
        c(1355, 45, 80, 17, 1000),
    ]
    yield "Vibration Management", "Isolation mount", [
        c(0, 0, 0, 130, 25),
        c(0, 0, 25, 80, 145),
        c(0, 0, 170, 115, 28),
    ]
    yield "Temporary Structures", "Safety barrier", [
        b(x, 0, 0, 160, 460, 130) for x in (0, 1920)
    ] + [b(x, 190, 130, 75, 75, 1040) for x in (40, 1960)] + [
        b(0, 155, z, 2080, 35, 125) for z in (560, 980)
    ]
    yield "Vertical Circulation", "Lift car", [
        b(0, 0, 0, 1700, 1600, 110),
        b(0, 0, 110, 1700, 1600, 2200) + (b(90, 90, 110, 1520, 1420, 2200)[2],),
        b(0, 0, 2310, 1700, 1600, 90),
        b(290, -36, 110, 550, 36, 2090),
        b(860, -36, 110, 550, 36, 2090),
    ]

    yield "Abutments", "Wing wall support", [
        b(0, 0, 0, 4100, 1900, 400),
        b(200, 1200, 400, 3700, 500, 1650),
        b(200, 120, 400, 300, 1080, 1650),
        b(3600, 120, 400, 300, 1080, 1650),
    ]
    yield "Bridge Cables", "Suspension hanger", [
        c(0, 0, 0, 72, 3200),
        c(0, 0, 3200, 180, 285),
        c(0, 0, -285, 180, 285),
    ]
    yield "Bridge Framing", "Twin girder", [
        b(0, y, 0, 3200, 270, 500) for y in (0, 1450)
    ] + [b(x, 270, 50, 180, 1180, 400) for x in (100, 1450, 2920)]
    yield "Communication Devices", "Antenna array", stand(690, 690, 2400) + [
        b(x, 300, 1320, 125, 94, 880) for x in (110, 455)
    ] + [b(150, 310, 2200, 400, 60, 55)]
    yield "Entourage", "Scale figure", [b(x, 0, 0, 135, 180, 830) for x in (0, 190)] + [
        b(-24, 0, 830, 380, 195, 580),
        c(165, 90, 1410, 60, 60),
        c(165, 90, 1470, 132, 235),
    ] + [b(x, 12, 765, 92, 155, 608) for x in (-116, 356)]
    yield "Generic Models", "Display plinth", [
        b(0, 0, 0, 900, 740, 100),
        b(85, 85, 100, 730, 570, 795),
        b(0, 0, 895, 900, 740, 85),
    ]
    yield "MEP Fabrication Ductwork Stiffeners", "Stiffener frame", [
        b(0, 0, 0, 900, 720, 75) + (b(50, 50, 0, 800, 620, 75)[2],)
    ]
    yield "Mass", "Terraced mass", [
        b(i * 175, i * 150, i * 420, 2700 - 350 * i, 2100 - 300 * i, 420)
        for i in range(5)
    ]
    yield "Mechanical Control Devices", "Thermostat", [
        b(0, 0, 0, 190, 115, 22),
        b(8, 12, 22, 97, 91, 9),
        c(145, 57, 22, 31, 17),
    ]
    yield "Nurse Call Devices", "Call station", [
        b(0, 0, 0, 150, 240, 30),
        c(75, 90, 30, 41, 20),
        b(21, 166, 30, 108, 30, 7),
    ]
    yield "Railings", "Balustrade", [
        b(x, 0, 0, 44, 55, 1010) for x in range(0, 1900, 185)
    ] + [b(-30, -16, 1010, 1950, 90, 65)]
    yield "Specialty Equipment", "Parcel lockers", [
        b(x, 0, z, 410, 470, 380)
        for x in range(0, 1800, 430)
        for z in range(0, 1800, 400)
    ]
    yield "Structural Connections", "Base plate", [b(0, 0, 0, 620, 620, 45)] + [
        c(x, y, 45, 36, 26, 6) for x in (75, 545) for y in (75, 545)
    ]
    yield "Structural Stiffeners", "Gusset plate", [
        (0, 28, [(0, 0), (560, 0), (560, 65), (65, 495), (0, 495)])
    ]
    yield "Structural Tendons", "Strand bundle", [
        c(0, 0, 0, 144, 90),
        c(0, 0, 1600, 144, 90),
    ] + [c(x, y, 90, 25, 1510) for x in (-60, 0, 60) for y in (-60, 0, 60)]
    yield "Telephone Devices", "Desk phone", [
        b(0, 0, 0, 260, 235, 32),
        b(10, 12, 32, 55, 210, 47),
    ] + [b(x, y, 32, 31, 25, 10) for x in (95, 142, 189) for y in (24, 64, 104, 144)]
    yield "Windows", "Mullion window", [
        b(0, 0, 0, 1350, 90, 80),
        b(0, 0, 1440, 1350, 90, 80),
    ] + [b(x, 0, 80, 65, 90, 1360) for x in (0, 644, 1285)] + [
        b(x, 0, 970, 579, 90, 64) for x in (65, 709)
    ]


def point(x, y, z=0):
    return D.XYZ(x / 304.8, y / 304.8, z / 304.8)


def generate(category, name, parts):
    f = app.NewFamilyDocument(template)
    tx = D.Transaction(f, "Create solid profiles")
    try:
        tx.Start()
        f.OwnerFamily.FamilyCategoryId = category.Id
        f.FamilyManager.NewType(name)
        for part in parts:
            z, h = part[:2]
            plane = D.SketchPlane.Create(
                f, D.Plane.CreateByNormalAndOrigin(D.XYZ.BasisZ, point(0, 0, z))
            )
            paths = D.CurveArrArray()
            for loop in part[2:]:
                path = D.CurveArray()
                for a, b in zip(loop, loop[1:] + loop[:1]):
                    path.Append(
                        D.Line.CreateBound(point(a[0], a[1], z), point(b[0], b[1], z))
                    )
                paths.Append(path)
            f.FamilyCreate.NewExtrusion(True, paths, plane, h / 304.8)
        tx.Commit()
        f.SaveAs(os.path.join(root, name + ".rfa"))
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
        f.Close(False)


project = app.NewProjectDocument(D.UnitSystem.Metric)
try:
    tx = D.Transaction(project, "Level")
    tx.Start()
    level = D.Level.Create(project, 0)
    tx.Commit()
    cats = {cat.Name: cat for cat in project.Settings.Categories}
    for i, (category, name, parts) in enumerate(designs()):
        try:
            generate(cats[category], name, parts)
            tx = D.Transaction(project, name)
            tx.Start()
            project.LoadFamily(os.path.join(root, name + ".rfa"))
            sym = next(
                t
                for t in D.FilteredElementCollector(project).OfClass(D.FamilySymbol)
                if t.Family.Name == name
            )
            sym.Activate()
            project.Regenerate()
            for j in range(2):
                at = point((i % 8) * 15500 + 7600 * j, (i // 8) * 8500)
                el = project.Create.NewFamilyInstance(
                    at, sym, level, StructuralType.NonStructural
                )
                if j:
                    D.ElementTransformUtils.RotateElement(
                        project, el.Id, D.Line.CreateBound(at, at + D.XYZ.BasisZ), 0.52
                    )
                el.get_Parameter(D.BuiltInParameter.ALL_MODEL_MARK).Set(
                    name + (" rotated" if j else "")
                )
            tx.Commit()
            message = name
        except:
            if tx.HasStarted() and not tx.HasEnded():
                tx.RollBack()
            message = name + " " + traceback.format_exc()
        with open(os.path.join(root, "progress.txt"), "a") as log:
            log.write(message + "\n")
    project.SaveAs(os.path.join(root, "Showcase.rvt"))
    Extractor.Write(project, os.path.join(root, "Showcase.jsonl"))
finally:
    project.Close(False)
