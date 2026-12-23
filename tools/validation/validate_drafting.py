"""Compare offline drafting views with a separate Revit API export."""

import math, json, sys
from collections import Counter
from pathlib import Path


def check(folder, reference):
    views = json.loads((folder / "drafting.json").read_text(encoding="utf8"))
    rows = {r["id"]: (v["id"], r) for v in views for r in v["items"]}
    expected = {
        r["id"]: r
        for r in map(json.loads, reference.read_text(encoding="utf-8-sig").splitlines())
    }
    with reference.with_name("Junctions.jsonl").open(encoding="utf-8-sig") as file:
        automatic = {
            r["id"] for r in map(json.loads, file) if r.get("category_id") == -2000261
        }
    counts = Counter()
    failures = []

    def same(a, b):
        return math.dist(a, b) < 0.001

    def equal(a, b):
        return (
            a["kind"] == b["kind"]
            and same(a["mid"], b["mid"])
            and any(
                same(a["a"], b[i]) and same(a["b"], b[j])
                for i, j in [("a", "b"), ("b", "a")]
            )
        )

    for i, r in expected.items():
        kind = r["kind"]
        if kind == "ViewDrafting":
            ok = any(
                v["id"] == i and v["scale"] == r["scale"] and v["name"] == r["name"]
                for v in views
            )
        else:
            exp = r["value"]
            if kind == "LinearDimension" and i in automatic:
                counts["automatic constraints excluded"] += 1
                continue
            if i not in rows:
                failures.append((i, kind))
                continue
            owner, x = rows[i]
            ok = (
                owner == r["view"]
                and x["kind"] == kind
                and x.get("type_id", r["type"]) == r["type"]
            )
            if kind == "TextNote":
                ok &= (
                    x["text"] == exp["text"].rstrip("\r")
                    and same(x["at"], exp["at"])
                    and len(x["leaders"]) == len(exp["leaders"])
                    and all(
                        same(a[k], b[k])
                        for a, b in zip(x["leaders"], exp["leaders"])
                        for k in ("end", "elbow")
                    )
                )
                counts["leaders"] += len(x["leaders"])
            elif kind == "FilledRegion":
                edges = [rows[j][1]["edge"] for j in x["edges"]]
                ok &= x["name"] == r["typeName"] and x.get("pattern") == exp["pattern"]
                ok &= x.get("color") == exp["color"]
                grids = exp["grids"]
                if grids:
                    ok &= (
                        len(grids) == 1
                        and abs(x.get("angle", -100) - grids[0]["angle"]) < 1e-8
                        and abs(x.get("spacing", -100) - grids[0]["spacing"]) < 0.001
                    )
                    counts["hatch grids"] += 1
                for loop in exp["loops"]:
                    for edge in loop:
                        match = next((e for e in edges if equal(e, edge)), None)
                        if not match:
                            ok = False
                        else:
                            edges.remove(match)
                ok &= not edges
            elif kind == "LinearDimension":
                ok &= abs(x["mm"] - exp["mm"]) < 0.001 and x["refs"] == exp["refs"]
            else:
                ok &= equal(x["edge"], exp["edge"])
        if ok:
            counts[kind] += 1
        else:
            failures.append((i, kind))
    summary = {
        "matched": dict(counts),
        "excluded_automatic_dimensions": counts["automatic constraints excluded"],
        "failures": failures,
        "unexpected": sorted(rows.keys() - expected.keys()),
        "flagged": [i for v in views for i in v["unsupported"]],
    }
    summary["matched"].pop("automatic constraints excluded", None)
    (folder / "drafting-comparison.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf8"
    )
    print(counts, "failed", len(failures), failures[:12])
    if (
        failures
        or rows.keys() - expected.keys()
        or any(v["unsupported"] for v in views)
    ):
        raise ValueError("Drafting mismatch")


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
