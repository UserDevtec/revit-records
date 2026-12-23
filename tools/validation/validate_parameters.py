"""Compare offline output against values recorded inside Revit."""

import json, sys, tempfile
from pathlib import Path
from revit_records.reader import run

FIELDS = {
    "Level": {"name": (-1008000, 1), "elevation_mm": (-1007102, 304.8)},
    "Wall": {
        "height_mm": (-1001105, 304.8),
        "length_mm": (-1004005, 304.8),
        "base_offset_mm": (-1001108, 304.8),
        "top_offset_mm": (-1001109, 304.8),
        "level": (-1001107, 1),
    },
    "Floor": {
        "area_m2": (-1012805, 0.3048**2),
        "perimeter_mm": (-1001953, 304.8),
        "thickness_mm": (-1001900, 304.8),
        "offset_mm": (-1001951, 304.8),
        "level": (-1001952, 1),
        "structural": (-1001954, 1),
    },
}
for kind in ("Floor", "Wall"):
    FIELDS[kind].update(
        type_id=(-1002050, 1), comments=(-1010106, 1), mark=(-1001203, 1)
    )


def check(folder):
    count = 0
    elements = 0
    for name in ("marks", "comments", "both", "offset", "unicode", "slab"):
        api = json.loads((folder / (name + ".api.json")).read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as work:
            out = Path(work) / "read"
            run(folder / (name + ".rvt"), out)
            model = json.loads((out / "model.json").read_text(encoding="utf-8"))
        items = {str(o["id"]): o for o in model["candidates"]}
        for key, row in api.items():
            obj = items[key]
            elements += 1
            for prop, (param, scale) in FIELDS[obj["kind"]].items():
                actual = obj.get(prop)
                if str(param) not in row:
                    if prop in ("comments", "mark") and actual is None:
                        continue
                    raise ValueError((name, key, prop, "reference missing"))
                expected = row[str(param)][1]
                if scale == 1:
                    ok = actual == expected
                else:
                    ok = actual is not None and abs(actual - expected * scale) < (
                        1e-6 if prop == "area_m2" else 0.001
                    )
                if not ok:
                    raise ValueError((name, key, prop, actual, expected * scale))
                count += 1
    print(elements, "elements,", count, "parameter comparisons passed")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
