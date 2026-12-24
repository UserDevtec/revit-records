"""Standalone output: JSON, OBJ and a browser viewer with embedded data."""

from pathlib import Path
from revit_records.reports import TEMPLATE_DIR
import json
from revit_records.geometry.mesh import export


def report(out, items, counts, source_name="Local model", record_parameters=None):
    meshes = export(out, items)
    for r in items:
        r.pop("_faces", None)
    counts["drawn_objects"] = len(meshes)
    model = dict(counts=counts, candidates=items)
    if record_parameters:
        model["record_parameters"] = record_parameters
    (out / "model.json").write_text(
        json.dumps(model, indent=2, allow_nan=False), encoding="utf-8"
    )
    page = (TEMPLATE_DIR / "viewer.html").read_text(encoding="utf-8")
    if (out / "family_structure.json").is_file():
        from revit_records.decode.family_structure import panel

        content = panel(
            json.loads((out / "family_structure.json").read_text(encoding="utf-8"))
        )
        page = page.replace("</header>", "</header>" + content, 1)
    data = json.dumps(
        dict(**model, meshes=meshes), separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")
    from revit_records.reports.webgl import render

    render(out, source_name, data)
    (out / "index.html").write_text(page.replace("__MODEL__", data), encoding="utf-8")
