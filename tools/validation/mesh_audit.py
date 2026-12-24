"""Build a local WebGL audit from project_coverage and a native C# export."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from revit_records.geometry.measure import area, limits


def assembled(row, meshes, reference):
    """Measure a parent including its placed children without changing the model."""
    points = []
    actual = 0
    members = row.get("geometry_members", [])
    if not members:
        return ""
    if str(row["id"]) in meshes:
        members = [dict(id=row["id"])] + members
    for part in members:
        mesh = meshes.get(str(part["id"]))
        if not mesh:
            return "incomplete"
        vertices, faces = mesh
        if "basis" in part:
            m = part["basis"]
            vertices = [
                [
                    x * m[k] + y * m[k + 3] + z * m[k + 6] + a
                    for k, a in enumerate(part["origin_mm"])
                ]
                for x, y, z in vertices
            ]
        points.extend(vertices)
        actual += sum(area([vertices[j] for j in f]) for f in faces if len(f) > 2)
    expected = sum(
        area([g["vertices_mm"][j] for j in f]) for g in reference for f in g["indices"]
    )
    bounds = limits([p for g in reference for p in g["vertices_mm"]])
    if (
        expected
        and points
        and abs(actual / expected - 1) <= 0.01
        and max(abs(x - y) for x, y in zip(limits(points), bounds)) < 0.1
    ):
        return "matched"
    return "different"


def audit(folder, reference):
    with (folder / "coverage.csv").open(encoding="utf-8-sig") as file:
        results = {int(r["id"]): r for r in csv.DictReader(file)}
    page = (folder / "webgl.html").read_text(encoding="utf8")
    marker = 'id="scene">'
    start = page.index(marker) + len(marker)
    end = page.index("</script>", start)
    scene = json.loads(page[start:end])
    rows = {r["id"]: r for r in scene["candidates"]}
    offline = scene["meshes"].copy()
    issues = []
    with reference.open(encoding="utf-8-sig") as file:
        for record in map(json.loads, file):
            i = record["id"]
            result = results.get(i)
            if not result or result["status"] == "matched":
                continue
            geometry = [g for g in record.get("geometry", []) if g.get("indices")]
            row = rows.setdefault(i, dict(id=i, kind=record["api_class"]))
            row["category"] = result["category"]
            row["audit_status"] = result["status"]
            result["with_members"] = assembled(row, offline, geometry)
            issues.append(result)
            if result["status"] == "missing":
                vertices, faces = [], []
                for g in geometry:
                    offset = len(vertices)
                    faces.extend([[j + offset for j in f] for f in g["indices"]])
                    vertices.extend(g["vertices_mm"])
                scene["meshes"][str(i)] = [vertices, faces]
                row.update(geometry_source="C# reference only", display_color="#db523b")
    scene["candidates"] = list(rows.values())
    with (folder / "issues.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "id",
                "category",
                "status",
                "extent_error_mm",
                "surface_error_percent",
                "with_members",
            ],
        )
        writer.writeheader()
        writer.writerows(
            sorted(
                issues,
                key=lambda r: (r["status"] != "missing", r["category"], int(r["id"])),
            )
        )
    print(
        Counter((r["category"], r["with_members"]) for r in issues if r["with_members"])
    )
    page = (
        page[:start]
        + json.dumps(scene, separators=(",", ":")).replace("<", chr(92) + "u003c")
        + page[end:]
    )
    for key, replacement in [
        (
            '<select id="level"',
            '''<label for="audit">Mesh comparison</label>
<select id="audit"><option value="missing">Missing · C# only</option>
<option value="different">Different · offline</option></select>
<small>Missing shows C# reference geometry. Different shows the offline result. <a href="webgl.html">Open original viewer</a></small>
<select id="level"''',
        ),
        (
            'if(r.kind==="Grid"&&info.project&&scope',
            'if(r.audit_status!==$("audit").value)continue; if(r.kind==="Grid"&&info.project&&scope',
        ),
        (
            '\n$("scope").value=initial;',
            '\n$("scope").value="all";',
        ),
        (
            '$("status").textContent=info.reference?',
            """function frameBuilding(){
 const walls=[...rows.values()].filter(r=>r.kind==="Wall"&&r._box);
 if(walls.length)fit(walls)
}
frameBuilding();
$("audit").onchange=()=>{refresh();frameBuilding()};
$("status").textContent=info.reference?""",
        ),
        (
            '$("title").textContent=info.name;',
            '$("title").textContent="Mesh audit · "+info.name;',
        ),
    ]:
        if page.count(key) != 1:
            raise ValueError("Unexpected viewer template: " + key)
        page = page.replace(key, replacement)
    (folder / "audit.html").write_text(page, encoding="utf8")


if __name__ == "__main__":
    audit(Path(sys.argv[1]), Path(sys.argv[2]))
