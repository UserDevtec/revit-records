"""Build the small public demo only from the synthetic Gallery report."""

import json
from pathlib import Path
import sys
from revit_records.reports import TEMPLATE_DIR
from revit_records.reports.webgl import dump


def build(folder):
    page = (folder / "webgl.html").read_text(encoding="utf8")

    def embedded(name):
        return json.loads(page.split(f'id="{name}">', 1)[1].split("</script>", 1)[0])

    info, scene = embedded("info"), embedded("scene")
    project = info["project"]
    views = [v for v in project["views"] if v["kind"] == "3D View"]
    marks = {"A-01", "B-02", "A-03", "C-04", "F-01"}
    objects = [o for o in scene["candidates"] if o.get("mark") in marks]
    if (
        info["name"] != "Gallery.rvt"
        or len(views) != 4
        or {o["mark"] for o in objects} != marks
        or len(scene["meshes"]) != 5
        or len(project["filters"]) != 3
    ):
        raise ValueError("Expected the four-view Gallery probe")
    # Keep only the display fields needed by this example.
    fields = (
        "id",
        "category_id",
        "category",
        "kind",
        "mark",
        "comments",
        "height_mm",
        "length_mm",
        "area_m2",
    )
    scene["candidates"] = [{k: o[k] for k in fields if k in o} for o in objects]
    scene["counts"] = {"drawn_objects": 5}
    for key in (
        "levels",
        "phases",
        "sheets",
        "viewports",
        "materials",
        "graphics",
        "templates",
        "revisions",
        "locations",
    ):
        project[key] = []
    project.update(
        views=views,
        information={"Example": "Switch between the four views under View graphics."},
        file={},
        library=[],
    )
    info.update(
        name="View filters · Four walls and a floor",
        initialView=views[0]["id"],
        inventory=[],
    )
    template = (TEMPLATE_DIR / "webgl.html").read_text(encoding="utf8")
    dest = Path(__file__).resolve().parents[2] / "examples/filters/Filters.html"
    dest.write_text(
        template.replace("__SCENE__", dump(scene)).replace("__INFO__", dump(info)),
        encoding="utf8",
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
