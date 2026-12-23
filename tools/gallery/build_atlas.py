"""Publish only the geometry and selected fields of the synthetic Atlas."""

import json
import sys
from pathlib import Path
from revit_records.reports import TEMPLATE_DIR
from revit_records.reports.webgl import dump


def build(folder):
    page = (folder / "webgl.html").read_text(encoding="utf8")

    def read(key):
        return json.loads(page.split(f'id="{key}">', 1)[1].split("</script>", 1)[0])

    scene = read("scene")
    meshes = scene["meshes"]
    objects = [r for r in scene["candidates"] if str(r["id"]) in meshes]
    if (
        read("info")["name"] != "Atlas.rvt"
        or len(objects) != 395
        or sum(r["kind"] == "DirectShape" for r in objects) != 182
        or not any(r.get("mark") == "F14 - folded slab" for r in objects)
    ):
        raise ValueError("Expected the synthetic Atlas fixture")
    fields = """id category_id category kind mark comments name height_mm width_mm
        length_mm thickness_mm area_m2 geometry_source host parent children origin_mm
        cut_floor_ids opening_ids shaft_ids type_id risers riser_height_mm treads tread_depth_mm slope diameter_mm""".split()
    data = dict(
        candidates=[{k: r[k] for k in fields if k in r} for r in objects],
        meshes=meshes,
        counts=dict(drawn_objects=len(objects)),
    )
    info = dict(
        name="Category atlas · Revit 2026", inventory=[], categories={}, atlas=True
    )
    template = (TEMPLATE_DIR / "webgl.html").read_text(encoding="utf8")
    dest = Path(__file__).resolve().parents[2] / "examples/atlas/Atlas.html"
    dest.write_text(
        template.replace("__SCENE__", dump(data)).replace("__INFO__", dump(info)),
        encoding="utf8",
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
