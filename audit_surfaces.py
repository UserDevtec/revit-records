"""Audit offline OBJ surfaces against triangulated C# family instances."""

import csv
import json
import math
from pathlib import Path
import sys


def area(points):
    """Fan triangulation for a triangle or convex strip in XYZ millimetres."""
    origin = points[0]
    vectors = [tuple(x - y for x, y in zip(p, origin)) for p in points[1:]]
    return sum(
        math.hypot(b * f - c * e, c * d - a * f, a * e - b * d) / 2
        for (a, b, c), (d, e, f) in zip(vectors, vectors[1:])
    )


def limits(points):
    return [op(axis) for axis in zip(*points) for op in (min, max)]


def comparison_viewer(folder, objects, results):
    """Filter offline geometry by reference ID and maximum extent error."""
    checks = {row[0]: row for row in results if row[1] < 0.1}
    model = json.loads((folder / "model.json").read_text(encoding="utf-8"))
    rows = [r for r in model["candidates"] if r["id"] in checks]
    for row in rows:
        key, error, expected, measured, delta = checks[row["id"]]
        row["extent_error_mm"] = round(error, 5)
        row["offline_area_mm2"] = round(measured, 3)
        row["reference_area_mm2"] = round(expected, 3)
        if math.isfinite(delta):
            row["area_error_percent"] = round(delta, 5)
    meshes = {key: objects[key] for key in checks}
    counts = dict(matched_ids=len(rows), drawn_objects=len(meshes))
    data = json.dumps(
        dict(candidates=rows, counts=counts, meshes=meshes),
        separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")
    page = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    page = page.replace("Model overview", "Instances matched to C# by ID and bounds")
    (folder / "matched-instances.html").write_text(
        page.replace("__MODEL__", data), encoding="utf-8"
    )


def audit(folder, reference):
    objects = {}
    vertex_count = 0
    with (folder / "geometry.obj").open() as stream:
        for line in stream:
            if line.startswith("o "):
                key = int(line.split("_")[-1])
                offset = vertex_count
                points, faces = objects[key] = ([], [])
            if line.startswith("v "):
                point = list(map(float, line.split()[1:]))
                vertex_count += 1
                points.append(point)
            if line.startswith("f "):
                faces.append([int(i) - offset - 1 for i in line.split()[1:]])

    results = []
    count = 0
    with reference.open(encoding="utf-8-sig") as file, (
        folder / "matched-instances.obj"
    ).open("w", encoding="ascii") as obj:
        obj.write(
            "# Coordinates from offline reader in mm. Filtered by C# instance IDs and extent agreement.\n"
        )
        for record in map(json.loads, file):
            if record["api_class"] != "FamilyInstance":
                continue
            meshes = [g for g in record["geometry"] if g.get("indices")]
            true_points = [p for m in meshes for p in m["vertices_mm"]]
            if not true_points:
                continue
            key = record["id"]
            true_area = sum(
                area([m["vertices_mm"][i] for i in tri])
                for m in meshes
                for tri in m["indices"]
            )
            points, faces = objects.get(key, ([], []))
            measured = sum(area([points[i] for i in face]) for face in faces)
            error = (
                max(abs(x - y) for x, y in zip(limits(true_points), limits(points)))
                if points
                else math.inf
            )
            difference = 100 * abs(measured / true_area - 1) if true_area else math.inf
            results.append((key, error, true_area, measured, difference))
            if error >= 0.1:
                continue
            obj.write(f"o FamilyInstance_{key}\n")
            for x, y, z in points:
                obj.write(f"v {x} {y} {z}\n")
            for face in faces:
                obj.write("f " + " ".join(str(i + count + 1) for i in face) + "\n")
            count += len(points)
    with (folder / "surface-checks.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "id",
                "max_extent_error_mm",
                "api_area_mm2",
                "offline_area_mm2",
                "absolute_area_error_percent",
            ]
        )
        writer.writerows(results)
    comparison_viewer(folder, objects, results)
    print(len(results), "instances with reference meshes")
    print(sum(r[1] < 0.1 for r in results), "within 0.1 mm on all six extrema")
    print(sum(r[-1] <= 1 for r in results), "within 1% on total triangle area")


if __name__ == "__main__":
    audit(Path(sys.argv[1]), Path(sys.argv[2]))
