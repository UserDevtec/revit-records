"""Compare the offline project report with RevitRecords C# reference data."""

import json, math, sys
from pathlib import Path
from collections import Counter
from revit_records.decode.project_info import FIELDS


def check(base, folder):
    reference = json.loads(
        base.with_suffix(".reference.json").read_text(encoding="utf-8-sig")
    )
    info = json.loads((folder / "project_info.json").read_text(encoding="utf-8"))
    counts = Counter()

    def eq(group, actual, expected):
        if actual != expected:
            raise ValueError(f"{base.name} {group}: {actual!r} != {expected!r}")
        counts[group] += 1

    def index(key):
        return {r["id"]: r for r in info.get(key, [])}

    views = {**index("views"), **index("sheets"), **index("templates")}
    for r in reference["views"]:
        v = views[r["id"]]
        for field in ("name", "scale"):
            eq("view " + field, v.get(field), r[field])
        eq("associated level", v.get("level_id"), r["level"])
        if r["placed"] is not None:
            eq(
                "sheet placements",
                sorted(
                    q["view_id"] for q in info["viewports"] if q["sheet_id"] == r["id"]
                ),
                sorted(r["placed"]),
            )
    for r in reference["locations"]:
        site = index("locations")[r["id"]]
        eq("site name", site["name"], r["name"])
        eq("site reference", site["site_id"], r["site"])
        for attr, key, factor in [
            ("latitude", "Latitude (deg)", 180 / math.pi),
            ("longitude", "Longitude (deg)", 180 / math.pi),
            ("angle", "Rotation (deg)", 180 / math.pi),
            ("time_zone", "UTC offset (h)", 1),
            ("east", "East (mm)", 304.8),
            ("north", "North (mm)", 304.8),
            ("elevation", "Elevation (mm)", 304.8),
        ]:
            eq(
                "location values",
                math.isclose(site[key], r[attr] * factor, abs_tol=1e-5),
                True,
            )
    graphics = index("graphics")
    library = index("library")
    materials = index("materials")
    for item in reference["graphics"]:
        style = graphics[item["id"]]
        eq(
            "graphic style",
            (style["category_id"], style["mode"]),
            (item["category"], item["mode"]),
        )
    for item in reference["lines"]:
        segments = library[item["id"]]["segments"]
        eq(
            "line pattern",
            [(x["kind"], round(x["length_mm"], 6)) for x in segments],
            [(x["kind"], round(x["length"], 6)) for x in item["segments"]],
        )
    with base.with_suffix(".jsonl").open(encoding="utf-8-sig") as file:
        for obj in map(json.loads, file):
            cls = obj.get("api_class")
            k = obj["id"]
            params = {p["id"]: p["value"] for p in obj.get("parameters", [])}
            if cls in (
                "LinePatternElement",
                "FillPatternElement",
                "ParameterElement",
                "ViewFamilyType",
                "HVACLoadSpaceType",
                "BuildingOperatingDaySchedule",
                "BuildingOperatingYearSchedule",
                "ColorFillScheme",
            ):
                eq("library name", library[k]["name"], obj["name"])
            if cls == "Material":
                m = materials[k]
                eq("material name", m["name"], obj["name"])
                for label, pid in [
                    ("transparency", -1002551),
                    ("smoothness", -1002553),
                    ("shininess", -1002554),
                ]:
                    eq("material setting", m[label], params[pid])
                eq(
                    "color",
                    m["color"],
                    "#" + params[-1002550].to_bytes(3, "little").hex(),
                )
            if cls == "ProjectInfo":
                for pid, label in FIELDS.items():
                    expected = params.get(pid)
                    eq(
                        "unset fields" if expected is None else "populated fields",
                        info["information"].get(label),
                        expected,
                    )
            if cls in ("Phase", "Level"):
                eq(
                    cls,
                    index("levels" if cls == "Level" else "phases")[k]["name"],
                    obj["name"],
                )
            for name, group, mapping in [
                (
                    "Revision",
                    "revisions",
                    {
                        -1011951: "number",
                        -1011952: "description",
                        -1011953: "date",
                        -1011954: "issued_to",
                        -1011955: "issued_by",
                    },
                ),
                (
                    "ViewSheet",
                    "sheets",
                    {
                        -1007401: "number",
                        -1007400: "name",
                        -1007404: "drawn_by",
                        -1007405: "checked_by",
                        -1007407: "designed_by",
                        -1007408: "approved_by",
                    },
                ),
                (
                    "ViewPlan",
                    "views",
                    {
                        -1012102: "phase_id",
                        -1012103: "phase_filter_id",
                        -1011002: "detail_level",
                    },
                ),
            ]:
                if cls == name:
                    for pid, field in mapping.items():
                        record = (views if group == "views" else index(group))[k]
                        expected = (
                            params.get(pid)
                            if record.get("is_template")
                            else params[pid]
                        )
                        eq(name, record.get(field), expected)
    return counts


if __name__ == "__main__":
    root = Path(sys.argv[1])
    out = Path(sys.argv[2])
    total = Counter()
    for name in ("Blank", "Harbour", "North"):
        total.update(check(root / name, out / name))
    print(sum(total.values()), total)
