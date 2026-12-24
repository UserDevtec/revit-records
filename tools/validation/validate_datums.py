"""Check project datum identities and geometry against Extractor.Write."""

import json
import math
from pathlib import Path
import sys


def validate(folder, reference):
    p = json.loads((folder / "project_info.json").read_text(encoding="utf8"))
    actual = {r["id"]: r for group in ("grids", "levels") for r in p[group]}
    with reference.open(encoding="utf-8-sig") as file:
        expected = {
            r["id"]: r
            for r in map(json.loads, file)
            if r.get("api_class") in ("Level", "Grid")
        }
    if not expected or actual.keys() != expected.keys():
        raise ValueError(("Datum inventory", actual.keys() ^ expected.keys()))
    for ident, row in actual.items():
        ref = expected[ident]
        if ref["name"] != row["name"]:
            raise ValueError(("Name", ident))
        if ref["api_class"] == "Level":
            z = next(v["value"] for v in ref["parameters"] if v["id"] == -1007102)
            if abs(z * 304.8 - row["elevation_mm"]) > 0.01:
                raise ValueError(("Elevation", ident))
        else:
            loc = ref["location"]
            for key in ("start", "mid", "end", "center"):
                if (
                    loc.get(key) is not None
                    and math.dist(row[key + "_mm"], loc[key]) > 0.01
                ):
                    raise ValueError((key, ident))
            for key in ("length_mm", "radius_mm"):
                if abs((row.get(key) or 0) - (loc.get(key) or 0)) > 0.01:
                    raise ValueError((key, ident))
    print(len(p["grids"]), "grids and", len(p["levels"]), "levels verified")


if __name__ == "__main__":
    validate(Path(sys.argv[1]), Path(sys.argv[2]))
