"""Cross-check decoded filter trees, override fields and visible synthetic objects."""

from collections import Counter
import json
from pathlib import Path
import sys
from tools.validation.validate_settings import check as settings_check

CASES = "Baseline Hidden Individual Starts Equal Contains Ends Inverse Offset Below AtMost AtLeast Exact Pattern Multi Layers Nested Sparse Plan Template Reverse And Or Ordered Combined Selection Category Gallery".split()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(ref, info, model):
    counts = Counter()

    def eq(label, a, b):
        if a != b:
            raise ValueError(f"{label}: {a!r} != {b!r}")
        counts[label] += 1

    def style(actual, expected):
        for k, value in expected.items():
            default = (
                None
                if k.endswith("color")
                else {"halftone": False, "transparency": 0}.get(k, -1)
            )
            eq("style " + k, actual.get(k, default), value)

    defs = {r["id"]: r for r in info["filters"]}
    view = next(v for v in info["views"] if v["id"] == ref["id"])
    g = view["visibility"]
    eq("complete maps", g.get("incomplete_overrides", False), False)
    objects = {o["id"]: o for o in g.get("elements", [])}
    hidden = set(g.get("hidden_elements", []))
    eq(
        "hidden IDs",
        sorted(hidden),
        sorted(e["id"] for e in ref["elements"] if e["hidden"]),
    )
    for e in ref["elements"]:
        style(objects.get(e["id"], {}), e["style"])
    applied = g.get("filters", [])
    eq("order", [f["id"] for f in applied], [r["id"] for r in ref["filters"]])
    for a, r in zip(applied, ref["filters"]):
        f = defs[a["id"]]
        for k in ("enabled", "visible"):
            eq(k, a[k], r[k])
        for k in ("name", "categories", "tree"):
            eq(k, f.get(k), r[k])
        eq("matches", sorted(f["matches"]), r["matches"])
        eq("unresolved", f.get("unresolved", 0), 0)
        style(a["style"], r["style"])
        if a["enabled"] and not a["visible"]:
            hidden.update(f["matches"])
    items = [x for x in model["candidates"] if x["kind"] in ("Floor", "Wall")]
    eq(
        "inventory",
        sorted(o["id"] for o in items),
        sorted(e["id"] for e in ref["elements"]),
    )
    visible = sorted(
        x["id"]
        for x in items
        if x["id"] not in hidden and x["category_id"] not in g["hidden"]
    )
    eq("visible IDs", visible, ref["visible"])
    return counts


if __name__ == "__main__":
    root, out = map(Path, sys.argv[1:3])
    total = Counter()
    settings = Counter()
    for name in CASES:
        info = read(out / name / "project_info.json")
        try:
            total.update(
                check(
                    read(root / (name + ".filters.json")),
                    info,
                    read(out / name / "model.json"),
                )
            )
            if name == "Gallery":
                for i in range(2, 5):
                    total.update(
                        check(
                            read(root / f"Gallery.view{i}.json"),
                            info,
                            read(out / name / "model.json"),
                        )
                    )
            settings.update(
                settings_check(read(root / (name + ".settings.json")), info)
            )
        except Exception as exc:
            raise RuntimeError(name) from exc
    print(
        len(CASES), "projects", sum(total.values()), "filter and graphics checks", total
    )
    print(sum(settings.values()), "additional settings checks")
