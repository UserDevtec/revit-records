"""Standalone output: JSON, OBJ and a browser viewer with embedded data."""

from pathlib import Path
import json
from mesh import export


def report(out, items, counts, source_name="Local model"):
    meshes = export(out, items)
    for r in items:
        r.pop("_faces", None)
    counts["drawn_objects"] = len(meshes)
    model = dict(counts=counts, candidates=items)
    (out / "model.json").write_text(
        json.dumps(model, indent=2, allow_nan=False), encoding="utf-8"
    )
    page = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    if (out / "family_structure.json").is_file():
        from family_structure import panel

        content = panel(
            json.loads((out / "family_structure.json").read_text(encoding="utf-8"))
        )
        page = page.replace("</header>", "</header>" + content, 1)
    data = json.dumps(
        dict(**model, meshes=meshes), separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")
    from webgl import render

    render(out, source_name, data)
    (out / "index.html").write_text(page.replace("__MODEL__", data), encoding="utf-8")
