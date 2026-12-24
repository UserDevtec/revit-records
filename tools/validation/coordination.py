"""Verify coordination data against a separate native export. Never print identities."""

import json
from collections import Counter
from pathlib import Path
import sys


def compare(folder, reference):
    def load(path):
        return json.loads(path.read_text(encoding="utf-8-sig"))

    a = load(folder / "project_info.json")
    b = load(reference)
    result = Counter()

    def check(field, x, y):
        result[field + ("_matched" if x == y else "_different")] += 1

    sets = {w["id"]: w for w in a["worksets"]}
    for w in b["worksets"]:
        check("defaults", sets[w["id"]].get("visible_by_default"), w["visible"])
    views = {v["id"]: v for v in a["views"]}
    for v in b["views"]:
        modes = views[v["id"]].get("workset_overrides", {})
        for row in v["settings"]:
            check(
                "view_worksets",
                modes.get(str(row["id"]), "UseGlobalSetting"),
                row["mode"],
            )
    for w in load(reference.with_suffix(".owners.json")):
        check("owner", sets[w["id"]].get("owner_snapshot"), w["owner"])
    actual = {(m["id"], m["host"], m["linked"]) for m in a["phase_mappings"]}
    expected = {
        (link["id"], r["host"], r["linked"]) for link in b["links"] for r in link["map"]
    }
    check("link_tables", actual, expected)
    result["phase_pairs_matched"] += len(actual & expected)
    styles = {g["id"]: g for g in a["phase_graphics"]}
    for row in b["graphics"]:
        check(
            "styles",
            all(
                styles.get(row["id"], {}).get(k) == row[k]
                for k in ("mode", "material", "color", "pattern", "weight")
            ),
            True,
        )
    materials = {m["id"]: m["color"] for m in a["materials"] if "color" in m}
    for row in b["materials"]:
        check("phase_materials", materials.get(row["id"]), row["color"])
    modes = {
        "ShowOverriden": "Overridden",
        "ShowByCategory": "By category",
        "DontShow": "Hidden",
    }
    filters = {f["id"]: f for f in a["phase_filters"]}
    for row in b["filters"]:
        for status in ("new", "existing", "demolished", "temporary"):
            check(
                "status",
                filters[row["id"]].get(status),
                modes[row["added" if status == "new" else status]],
            )
    return result


if __name__ == "__main__":
    counts = compare(Path(sys.argv[1]), Path(sys.argv[2]))
    print(counts)
    sys.exit(any(k.endswith("_different") for k in counts))
