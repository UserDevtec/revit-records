"""Run via pyRevit 2026 in an isolated session with the C# extractor built."""

import os, math, traceback, clr
import Autodesk.Revit.DB as D
from System.Collections.Generic import List
from Autodesk.Revit.DB.Structure import StructuralType

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
clr.AddReferenceToFileAndPath(
    os.path.join(ROOT, "native", "RevitRecords.dll")
)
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


from Autodesk.Revit.DB.Architecture import StairsRun, StairsRunJustification

lib = os.environ.get(
    "REVIT_LIBRARY", r"C:\ProgramData\Autodesk\RVT 2026\Libraries\English\US"
)


class Handler(D.IFailuresPreprocessor):
    def PreprocessFailures(self, access):
        return D.FailureProcessingResult.Continue


def building(doc, count):
    tx = D.Transaction(doc, "Building")
    tx.Start()
    try:
        symbols = []
        for path in [r"Doors\M_Door-Single-Panel.rfa", r"Windows\M_Window-Fixed.rfa"]:
            doc.LoadFamily(os.path.join(lib, path))
            family = os.path.splitext(os.path.basename(path))[0]
            options = sorted(
                [
                    t
                    for t in D.FilteredElementCollector(doc).OfClass(D.FamilySymbol)
                    if t.Family.Name == family
                ],
                key=lambda t: t.Id.Value,
            )
            sym = options[count % len(options)]
            sym.Activate()
            symbols.append(sym)
        ft = next(
            t
            for t in D.FilteredElementCollector(doc).OfClass(D.FloorType)
            if not t.IsFoundationSlab
        )
        levels = []
        h = 2800 + 100 * count
        for i in range(count):
            z = i * h
            level = D.Level.Create(doc, z / 304.8)
            level.Name = "Storey " + str(i + 1)
            levels.append(level)
            loops = List[D.CurveLoop]()
            for ring in [rect(0, 0, 12000, 8000)] + (
                [rect(1700, 2600, 7300, 2300)] if i else []
            ):
                loop = D.CurveLoop()
                for edge in ring:
                    loop.Append(edge)
                loops.Add(loop)
            mark(D.Floor.Create(doc, loops, ft.Id, level.Id), "Slab " + str(i))
            for j, line in enumerate(rect(0, 0, 12000, 8000)):
                w = mark(
                    D.Wall.Create(doc, line, level.Id, False), "Facade %s-%s" % (i, j)
                )
                w.get_Parameter(D.BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(
                    h / 304.8
                )
                doc.Regenerate()
                for k, sym in enumerate(symbols):
                    if j and not k:
                        continue
                    pt = line.Evaluate(0.25 + 0.35 * k, True)
                    ins = doc.Create.NewFamilyInstance(
                        p(pt.X * 304.8, pt.Y * 304.8, z + 900 * k),
                        sym,
                        w,
                        level,
                        StructuralType.NonStructural,
                    )
                    mark(ins, "Opening %s-%s-%s" % (i, j, k))
        if tx.Commit() != D.TransactionStatus.Committed:
            raise ValueError("Transaction failed")
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
    for i in range(count - 1):
        scope = D.StairsEditScope(doc, "Flight")
        try:
            sid = scope.Start(levels[i].Id, levels[i + 1].Id)
            t = D.Transaction(doc, "Straight run")
            t.Start()
            try:
                line = D.Line.CreateBound(
                    p(2000 + 100 * i, 3700, i * h),
                    p(
                        2000 + 100 * i + 280 * (int(math.ceil(h / 180.0)) - 1),
                        3700,
                        i * h,
                    ),
                )
                StairsRun.CreateStraightRun(
                    doc, sid, line, StairsRunJustification.Center
                )
                t.Commit()
            finally:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
            scope.Commit(Handler())
        except Exception:
            if scope.IsActive:
                scope.Cancel()
            with open(os.path.join(root, str(count) + ".stairs"), "w") as f:
                f.write(traceback.format_exc())
            break
    key = os.path.join(root, "house" + str(count))
    doc.SaveAs(key + ".rvt")
    Extractor.Write(doc, key + ".jsonl")


for count in (2, 3, 4):
    doc = app.NewProjectDocument(D.UnitSystem.Metric)
    try:
        building(doc, count)
    except Exception:
        with open(os.path.join(root, str(count) + ".error"), "w") as f:
            f.write(traceback.format_exc())
    finally:
        doc.Close(False)
