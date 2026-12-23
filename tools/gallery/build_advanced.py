"""Build the public examples from generate_complex.py fixtures only."""

from pathlib import Path
import json
import shutil
import sys
import tempfile
from tools.validation.validate_complex import CASES, compare, run

NOTES = {
    "arc0": "Follow a wall centreline from start through midpoint to end",
    "cut0": "Join a rectangular opening to its host wall",
    "void0": "Subtract one inner ring from a slab",
    "grid0": "Compare three grids and a model line",
    "Insert": "A shared rectangular extrusion",
    "Carrier": "An extrusion with a shared child",
    "nested0": "Follow parent, child and type IDs in a project",
    "combined1": "Combine both cuts, a curved wall, grids and a rotated assembly",
    "combined2": "Change the radius, dimensions, angles and positions",
    "ceiling": "Ceiling outline and offset",
    "roof": "Flat footprint roof and level offset",
    "pipe": "Pipe axis and diameter",
    "duct": "Duct axis and section",
    "tray": "Cable tray axis and section",
    "conduit": "Conduit axis and diameter",
    "circle0": "Round slab made of two semicircles",
    "circle1": "Round slab with an off-centre circular cut",
    "equipment": "Four categories with type lengths and instance text",
    "Drum": "Furniture with a round extrusion",
    "Locker": "Casework",
    "Panel": "Electrical equipment",
    "Unit": "Mechanical equipment",
}


def build(root):
    dest = Path(__file__).resolve().parents[2] / "examples" / "advanced"
    lines = [
        "# Read a Revit model offline",
        "",
        "Start with [the combined project](combined2/index.html). Download the HTML using GitHub’s download button and open it locally. Each file contains its own viewer and data. Drag to rotate, zoom with the wheel and click an object to inspect its fields. Try searching for Perforated or filtering by Floors.",
        "",
        "![Offline view of the combined example](preview.png)",
        "",
        "The first examples isolate one feature at a time. Compare the two combined projects to see which fields change. For the service runs, variant 0 is horizontal and variant 1 rises by 300 mm. All 23 projects and six families were generated in Revit 2026. [Rebuild the source files](../../tools/revit/generate_complex.py) or inspect the [comparison counts](checks.json).",
        "",
        "| Example | What to look for | Decoded data | Geometry in mm |",
        "|---|---|---|---|",
    ]
    checks = {}
    for key in CASES:
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "read"
            run(root / (key + (".rfa" if key[0].isupper() else ".rvt")), folder)
            checks[key] = compare(folder, root / (key + ".jsonl"))
            if checks[key]["errors"]:
                raise ValueError(key)
            target = dest / key
            target.mkdir(exist_ok=True, parents=True)
            for name in ("model.json", "geometry.obj", "index.html"):
                shutil.copyfile(folder / name, target / name)
        note = NOTES.get(key) or NOTES[key[:-1]]
        lines.append(
            f"| [{key}]({key}/index.html) | {note} | [JSON]({key}/model.json) | [OBJ]({key}/geometry.obj) |"
        )
    (dest / "README.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    (dest / "checks.json").write_text(
        json.dumps(checks, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
