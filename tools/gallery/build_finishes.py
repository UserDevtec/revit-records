"""Publish only the two controlled material studies."""

from pathlib import Path
import sys
from tools.gallery.build_atlas import read
from revit_records.reports import TEMPLATE_DIR
from revit_records.reports.webgl import dump


def build(path, target, name, count):
    page = path / "webgl.html"
    info = read(page, "info")
    scene = read(page)
    if info["name"] != name or len(scene["meshes"]) != count:
        raise ValueError("Expected the generated fixture")
    project = info["project"]
    if project:
        project["file"] = {}
        project["information"] = {}
        project["locations"] = []
    if not project:
        info["family"] = None
        info["inventory"] = []
        scene["candidates"] = [
            r for r in scene["candidates"] if r["kind"] == "FreeFormElement"
        ]
        assert len(scene["candidates"]) == 4
        scene["meshes"] = {
            str(r["id"]): scene["meshes"][str(r["id"])] for r in scene["candidates"]
        }
        scene["counts"] = dict(drawn_objects=4)
    elif count == 4:
        project["views"] = [
            v for v in project["views"] if v["name"].startswith("Finishes - ")
        ]
        assert sorted(v["detail_level"] for v in project["views"]) == [1, 2, 3]
    else:
        info["name"] = "Four-storey house.rvt"
        info["showDatums"] = True
        assert len(project["grids"]) == 8 and len(project["levels"]) == 6
    template = (TEMPLATE_DIR / "webgl.html").read_text(encoding="utf8")
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_text(
        template.replace("__INFO__", dump(info)).replace("__SCENE__", dump(scene)),
        encoding="utf8",
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path("examples/finishes/Finishes.html"), "Finishes.rvt", 4)
    build(Path(sys.argv[2]), Path("site/house.html"), "SettingOut.rvt", 111)
    build(
        Path(sys.argv[3]),
        Path("examples/finishes/DetailLevels.html"),
        "DetailLevels.rfa",
        7,
    )
