"""Audit view IDs, names, templates, sheet numbers, fields and placements."""

import json, sys, math
from pathlib import Path


def validate(folder, reference):
    p = json.loads((folder / "project_info.json").read_text(encoding="utf8"))
    api = {
        r["id"]: r
        for r in map(json.loads, reference.read_text(encoding="utf-8-sig").splitlines())
    }
    actual = {r["id"]: r for k in ("views", "templates", "sheets") for r in p[k]}
    schedules = {r["id"]: r for r in p["schedules"]}
    errors = []
    count = 0
    for i, r in api.items():
        v = actual.get(i)
        if (
            not v
            or r["name"] != v["name"]
            or r["number"] != v.get("number")
            or r["template"] != bool(v.get("is_template"))
        ):
            errors.append(("view", i))
        if r["fields"] is None:
            continue
        fields = schedules.get(i, {}).get("fields", [])
        decoded = [
            {k: x[k] for k in ("title", "parameter", "id", "hidden")} for x in fields
        ]
        if decoded != r["fields"]:
            errors.append(("fields", i))
        count += len(r["fields"])
    errors.extend(("extra", i) for i in actual.keys() - api.keys())
    result = dict(
        view_records=len(api),
        sheets=len(p["sheets"]),
        templates=len(p["templates"]),
        schedules_including_templates=len(schedules),
        ordered_fields=count,
        errors=errors,
    )
    source_file = reference.with_name("placements.json")
    if source_file.exists():
        placements = json.loads(source_file.read_text(encoding="utf-8-sig"))
        for source, key in (("ports", "viewports"), ("tables", "schedule_placements")):
            rows = {r["id"]: r for r in p[key]}
            expected = placements[source]
            for r in expected:
                x = rows.pop(r["id"], {})
                good = x.get("sheet_id") == r["sheet"]
                if source == "ports":
                    good = (
                        good
                        and x["view_id"] == r["view"]
                        and x["detail_number"] == r["number"]
                    )
                else:
                    good = (
                        good
                        and x["schedule_id"] == r["schedule"]
                        and math.dist(x["point_mm"], r["point"]) < 0.001
                    )
                if not good:
                    errors.append((source, r["id"]))
            errors.extend(("extra", i) for i in rows)
            result[key] = len(expected)
    print(str(result)[:600])
    (folder / "inventory-comparison.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    if errors:
        raise ValueError("Inventory mismatch")


if __name__ == "__main__":
    validate(*map(Path, sys.argv[1:]))
