"""Compare offline family definitions, associations and datums with a C# export."""

from collections import Counter
import json
from pathlib import Path
import sys


def indexed(rows):
    by_id = {r["id"]: r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError("Duplicate family record ID")
    return by_id


def compare(model, reference):
    totals = Counter()

    def field(name, item, row, key):
        if row.get(key) is None:
            return
        totals[name] += 1
        if key not in item or item[key] is None:
            totals[name + "_missing"] += 1
        elif item[key] == row[key]:
            totals[name + "_matched"] += 1
        else:
            totals[name + "_different"] += 1

    if "dimensions" in reference:
        actual = indexed(model.get("dimensions", []))
        expected = indexed(reference["dimensions"])
        totals["dimensions_extra"] = len(actual.keys() - expected.keys())
        for key, row in expected.items():
            item = actual.get(key, {})
            field("dimensions", item, row, "id")
            for name in ("type_id", "locked", "references", "label_id", "value"):
                field("dimension_" + name, item, row, name)
            if "segments" in row:
                parts = item.get("segments", [])
                totals["segments_extra"] += max(0, len(parts) - len(row["segments"]))
                for j, part in enumerate(row["segments"]):
                    for name in ("locked", "value"):
                        field(
                            "segment_" + name,
                            parts[j] if j < len(parts) else {},
                            part,
                            name,
                        )
    for group in ("planes", "lines", "parameters"):
        actual = indexed(model[group])
        expected = indexed(reference[group])
        totals[group + "_extra"] = len(actual.keys() - expected.keys())
        for key, row in expected.items():
            item = actual.get(key, {})
            totals[group] += 1
            if group != "parameters":
                if (
                    item
                    and item.get("name") == row.get("name")
                    and all(
                        len(item[end]) == len(row[end]) == 3
                        and all(abs(x - y) < 0.001 for x, y in zip(item[end], row[end]))
                        for end in ("start", "end")
                    )
                ):
                    totals[group + "_matched"] += 1
                continue
            if (
                item.get("name") == row["name"]
                and item.get("instance") == row["instance"]
            ):
                totals["parameters_matched"] += 1
            for name in (
                "guid",
                "shared",
                "visible",
                "reporting",
                "hide_when_empty",
                "data_type",
                "group",
            ):
                field(name, item, row, name)
            if row.get("shared"):
                field("user_modifiable", item, row, "user_modifiable")
            if row["formula"]:
                totals["formulas"] += 1
                totals["formulas_matched"] += item.get("formula") == row["formula"]
            elif item.get("formula"):
                totals["formulas_extra"] += 1

            def associations(r):
                return Counter(
                    (link["owner"], link["id"]) for link in r.get("links", [])
                )

            a, b = associations(item), associations(row)
            totals["links"] += sum(b.values())
            totals["links_matched"] += sum((a & b).values())
            totals["links_extra"] += sum((a - b).values())
            values = {v["type"]: v["value"] for v in item.get("values", [])}
            totals["values_extra"] += len(
                values.keys() - {v["type"] for v in row["values"]}
            )
            for slot in row["values"]:
                totals["values"] += 1
                totals["values_matched"] += (
                    values.get(slot["type"], object()) == slot["value"]
                )
    return totals


if __name__ == "__main__":
    print(
        json.dumps(
            compare(
                *(
                    json.loads(Path(arg).read_text(encoding="utf-8-sig"))
                    for arg in sys.argv[1:]
                )
            ),
            indent=2,
        )
    )
