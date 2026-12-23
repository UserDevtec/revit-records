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
                    and x.get("font") == exp["font"]
                    and abs(x.get("height", 0) - exp["height"]) < 0.001
                    and x.get("runs") == exp["runs"]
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
                actual = x.get("grids", [])
                ok &= len(actual) == len(grids)
                for g, h in zip(grids, actual):
                    ok &= (
                        abs(g["angle"] - h["angle"]) < 1e-8
                        and all(abs(g[k] - h[k]) < 0.001 for k in ("spacing", "shift"))
                        and same(g["origin"], h["origin"])
                        and len(g["segments"]) == len(h["segments"])
                        and same(g["segments"], h["segments"])
                    )
                if ok:
                    counts["hatch grids"] += len(grids)
                for loop in exp["loops"]:
                    for edge in loop:
                        match = next((e for e in edges if equal(e, edge)), None)
                        if not match:
                            ok = False
                        else:
                            edges.remove(match)
                ok &= not edges
            elif kind == "LinearDimension":
                ok &= (
                    x["automatic"] == exp["automatic"] and x["locked"] == exp["locked"]
                )
                if exp["automatic"]:
                    kind = "AutomaticDimension"
                ok &= abs(x["mm"] - exp["mm"]) < 0.001 and x["refs"] == exp["refs"]
            else:
                ok &= equal(x["edge"], exp["edge"]) and all(
                    x.get(k) == exp[k] for k in ("weight", "style", "style_id")
                )
        if ok:
            counts[kind] += 1
        else:
            failures.append((i, kind))
    summary = {
        "matched": dict(counts),
        "failures": failures,
        "unexpected": sorted(rows.keys() - expected.keys()),
        "flagged": [i for v in views for i in v["unsupported"]],
    }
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
