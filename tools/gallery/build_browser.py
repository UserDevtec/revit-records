"""Publish only the generated drawing registers and the three sample walls."""

from pathlib import Path
import json, sys
from revit_records.reports import TEMPLATE_DIR
from revit_records.reports.webgl import dump
from tools.gallery.build_atlas import read


def build(folder):
    source = folder / "webgl.html"
    data = read(source)
    info = read(source, "info")
    p = info["project"]
    if info["name"] != "DrawingSet.rvt" or {s["number"] for s in p["sheets"]} != {
        "A-100",
        "A-501",
        "A-502",
        "A-900",
    }:
        raise ValueError("Expected the generated drawing set")
    project = {
        key: p[key]
        for key in ["sheets", "viewports", "schedules", "schedule_placements"]
    }
    project["views"] = [
        {
            k: v[k]
            for k in (
                "name",
                "kind",
                "record_kind",
                "scale",
                "level",
                "phase",
                "sheets",
                "id",
            )
            if k in v
        }
        for v in p["views"]
    ]
    project["filters"] = []
    rows = [
        {
            k: r[k]
            for k in (
                "id",
                "kind",
                "category",
                "category_id",
                "mark",
                "comments",
                "height_mm",
                "length_mm",
                "width_mm",
                "start_mm",
                "end_mm",
            )
            if k in r
        }
        for r in data["candidates"]
        if r["kind"] == "Wall"
    ]
    if len(rows) != 3:
        raise ValueError("Expected three walls")
    scene = dict(
        candidates=rows,
        meshes={str(r["id"]): data["meshes"][str(r["id"])] for r in rows},
        counts=dict(drawn_objects=len(rows)),
    )
    info = dict(
        name="DrawingSet.rvt",
        browserDemo=True,
        drawings=info["drawings"],
        project=project,
        categories={-2000011: "Walls", -2003100: "Sheets", -2000279: "Views"},
        inventory=[],
    )
    page = (
        (TEMPLATE_DIR / "webgl.html")
        .read_text(encoding="utf8")
        .replace("__SCENE__", dump(scene))
        .replace("__INFO__", dump(info))
    )
    out = Path("examples/browser")
    out.mkdir(exist_ok=True)
    (out / "DrawingSet.html").write_text(page, encoding="utf8")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
