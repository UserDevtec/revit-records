"""Audit populated built-in wall and door slots against an independent C# export."""

import csv, json, sys
from collections import Counter, defaultdict
from pathlib import Path

COMMON = {
    -1019000: "ifc_guid",
    -1013201: "design_option_id",
    -1013200: "design_option",
    -1012100: "phase_created_id",
    -1012101: "phase_demolished_id",
    # The API exposes separate type-reference slots with different display labels.
    # Compare raw IDs for each, without inferring the formatted display strings.
    -1002050: "type_id",
    -1002051: "type_id",
    -1002052: "type_id",
    -1002000: "type_id",
    -1001203: "mark",
    -1010106: "comments",
    -1140362: "category_id",
    -1140363: "category_id",
}
BY_CATEGORY = {
    "Walls": {
        -1012829: "base_extension_mm",
        -1012828: "top_extension_mm",
        -1001122: "location_line",
        -1019100: "cross_section",
        -1001007: "room_bounding",
        -1001103: "top_constraint_id",
        -1001105: "height_mm",
        -1001107: "level",
        -1001108: "base_offset_mm",
        -1001109: "top_offset_mm",
        -1004005: "length_mm",
    },
    "Doors": {
        -1001362: "head_height_mm",
        -1001210: "frame_material",
        -1001208: "finish",
        -1001305: "rough_width_mm",
        -1001304: "rough_height_mm",
        -1001361: "sill_mm",
        -1002108: "host",
        -1002062: "level",
        -1001352: "level",
    },
}


def audit(folder, reference):
    model = {
        r["id"]: r
        for r in json.loads((folder / "model.json").read_text(encoding="utf8"))[
            "candidates"
        ]
    }
    stats = defaultdict(Counter)
    with reference.open(encoding="utf-8-sig") as source, (folder / "builtins.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as out:
        writer = csv.writer(out)
        writer.writerow(
            [
                "id",
                "category",
                "parameter_id",
                "name",
                "field",
                "status",
                "actual",
                "expected_mm_or_raw",
            ]
        )
        for r in map(json.loads, source):
            cat = r.get("category")
            if (cat, r.get("api_class")) not in [
                ("Walls", "Wall"),
                ("Doors", "FamilyInstance"),
            ]:
                continue
            row = model.get(r["id"], {})
            for p in r.get("parameters", []):
                pid = p["id"]
                expected = p["value"]
                if pid >= 0 or expected is None:
                    continue
                key = BY_CATEGORY[cat].get(pid, COMMON.get(pid))
                if pid == -1001105 and "unconnected_height_mm" in row:
                    key = "unconnected_height_mm"
                actual = row.get(key)
                if key and key.endswith("_mm"):
                    expected *= 304.8
                if not key:
                    status = "unmapped"
                elif actual is None:
                    status = "missing"
                elif (
                    abs(actual - expected) < 0.001
                    if key.endswith("_mm")
                    else actual == expected
                ):
                    status = "matched"
                else:
                    status = "different"
                stats[cat][status] += 1
                writer.writerow(
                    [r["id"], cat, pid, p["name"], key, status, actual, expected]
                )
    print(dict(stats))
    (folder / "builtins.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    audit(Path(sys.argv[1]), Path(sys.argv[2]))
