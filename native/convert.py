"""Convert a local Revit Records JSONL export into OBJ and CSV without Revit."""

import csv
import json
import sys
from pathlib import Path


def convert(source, dest):
    dest.mkdir(parents=True, exist_ok=False)
    vertex = 1
    with (
        source.open(encoding="utf-8-sig") as lines,
        (dest / "geometry.obj").open("w", encoding="utf8") as mesh,
        (dest / "parameters.csv").open("w", encoding="utf-8-sig", newline="") as params,
        (dest / "elements.csv").open("w", encoding="utf-8-sig", newline="") as elements,
    ):
        index = csv.writer(elements)
        fields = [
            "id",
            "uid",
            "api_class",
            "category",
            "name",
            "type_id",
            "level_id",
            "is_type",
        ]
        index.writerow(fields + ["parts", "errors"])
        table = csv.writer(params)
        keys = ["id", "name", "storage", "spec", "value", "shared"]
        table.writerow(["element_id"] + keys)
        mesh.write("# Revit Records - coordinates in millimetres\n")
        for line in lines:
            row = json.loads(line)
            eid = int(row["id"])
            parts = row.get("geometry", [])
            index.writerow(
                [row.get(k) for k in fields] + [len(parts), "; ".join(row["errors"])]
            )
            for param in row.get("parameters", []):
                table.writerow([eid] + [param.get(k) for k in keys])
            if parts:
                mesh.write(f"o element_{eid}\n")
            for part in parts:
                kind = part["kind"]
                points = (
                    part["vertices_mm"]
                    if kind == "mesh"
                    else [part["position_mm"]] if kind == "point" else part["points_mm"]
                )
                for x, y, z in points:
                    mesh.write(f"v {x} {y} {z}\n")
                if kind == "mesh":
                    for triangle in part["indices"]:
                        if len(triangle) != 3 or any(
                            i < 0 or i >= len(points) for i in triangle
                        ):
                            raise ValueError(f"Invalid triangle on element {eid}")
                        mesh.write(
                            "f " + " ".join(str(vertex + i) for i in triangle) + "\n"
                        )
                elif kind == "point":
                    mesh.write(f"p {vertex}\n")
                elif len(points) > 1:
                    mesh.write(
                        "l "
                        + " ".join(str(vertex + i) for i in range(len(points)))
                        + "\n"
                    )
                vertex += len(points)


if __name__ == "__main__":
    convert(Path(sys.argv[1]), Path(sys.argv[2]))
