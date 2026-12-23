"""Compare offline settings with Revit API references by spec, view and category."""

from collections import Counter
from tools.validation.validate_project_info import check as project_check
import json
from pathlib import Path
import sys

CASES = "Default Template Direct Assigned Units Imperial Excluded Multiple Surface Cut Backdrop Mixed Visibility Axon Single AxonStyle".split()


def check(reference, info):
    counts = Counter()

    def eq(label, value, expected):
        if value != expected:
            raise ValueError(f"{label}: {str(value)[:150]} != {str(expected)[:150]}")
        counts[label] += 1

    units = info["units"]
    for field, key in (
        ("decimal_symbol", "decimalSymbol"),
        ("grouping_symbol", "grouping"),
        ("group_amount", "groupAmount"),
    ):
        eq(field, units[field], reference[key])
    formats = {r["spec"]: r for r in units["formats"]}
    eq("format count", len(formats), len(reference["formats"]))
    for r in reference["formats"]:
        eq("format", formats[r["spec"]], r)
    views = {
        v["id"]: v for v in info["views"] + info["templates"] if "is_template" in v
    }
    eq("view IDs", sorted(views), sorted(v["id"] for v in reference["views"]))
    for v in reference["views"]:
        row = views[v["id"]]
        for field, key, default in (
            ("name", "name", None),
            ("is_template", "template", None),
            ("template_id", "assigned", -1),
            ("excluded_parameters", "excluded", None),
            ("scale", "scale", None),
            ("detail_level", "detail", None),
        ):
            eq(field, row.get(field, default), v[key])
        if v["template"]:
            eq(
                "assigned views",
                sorted(row.get("applied_to", [])),
                sorted(x["id"] for x in reference["views"] if x["assigned"] == v["id"]),
            )
        visibility = row["visibility"]
        eq("hidden IDs", sorted(visibility["hidden"]), sorted(v["hidden"]))
        overrides = {g["id"]: g for g in visibility["overrides"]}
        for cat in v["categories"]:
            actual = overrides.get(cat["id"], {})
            eq("category visibility", cat["id"] in visibility["hidden"], cat["hidden"])
            for key, expected in cat.items():
                if key in ("id", "hidden"):
                    continue
                default = (
                    None
                    if key.endswith("color")
                    else (
                        True
                        if key.endswith("visible")
                        else (
                            False
                            if key == "halftone"
                            else 0 if key == "transparency" else -1
                        )
                    )
                )
                eq(key, actual.get(key, default), expected)
    return counts


if __name__ == "__main__":
    root, out = map(Path, sys.argv[1:3])
    total = Counter()
    other = Counter()
    failed = []
    for name in CASES:
        ref = json.loads(
            (root / (name + ".settings.json")).read_text(encoding="utf-8-sig")
        )
        info = json.loads((out / name / "project_info.json").read_text(encoding="utf8"))
        try:
            total.update(check(ref, info))
            other.update(project_check(root / name, out / name))
        except (ValueError, KeyError) as exc:
            print(name, exc)
            failed.append(name)
    print(
        sum(total.values()),
        "checks passed across",
        len(CASES) - len(failed),
        "projects",
        total,
    )
    print(sum(other.values()), "additional project checks passed")
    if failed:
        raise SystemExit(1)
