"""Turn locally generated Revit models into a shareable, checked gallery."""

import json, math, sys, tempfile
from pathlib import Path
from revit_records.reader import run

ROOT = Path(__file__).resolve().parents[2] / "examples" / "basic"


def compare(design, refs, result):
    items = {e["id"]: e for e in result["candidates"]}
    counts = result["counts"]
    if not counts["table_ids"] or counts["matched_ids"] != counts["table_ids"]:
        raise ValueError("Incomplete table")
    checks = []
    z = 0
    for level, ids in zip(design, refs, strict=True):
        outline = level["outline_mm"]
        h = level["height_mm"]

        def record(key, kind, properties):
            obj = items.get(key, {})
            errors = [
                k for k, v in dict(kind=kind, **properties).items() if obj.get(k) != v
            ]
            checks.append(
                dict(
                    id=key,
                    kind=kind,
                    status="missing" if not obj else "mismatch" if errors else "pass",
                    fields=errors,
                )
            )

        record(ids["level"], "Level", dict(elevation_mm=z))
        for key, a, b in zip(
            ids["walls"], outline, outline[1:] + outline[:1], strict=True
        ):
            record(
                key,
                "Wall",
                dict(
                    start_mm=a + [z],
                    end_mm=b + [z],
                    height_mm=h,
                    length_mm=round(math.dist(a, b), 3),
                    level=ids["level"],
                ),
            )
        x, y = [max(q) - min(q) for q in zip(*outline)]
        area = (
            abs(
                sum(
                    a[0] * b[1] - b[0] * a[1]
                    for a, b in zip(outline, outline[1:] + outline[:1])
                )
            )
            / 2e6
        )
        record(
            ids["floor"],
            "Floor",
            dict(
                level=ids["level"],
                bounds_mm=[x, y],
                area_m2=round(area, 6),
                outline_mm=outline,
                elevation_mm=z,
            ),
        )
        z += h
    return checks


def preview(design):
    top = design[0]["outline_mm"]
    xs, ys = zip(*top)
    scale = min(265 / (max(xs) - min(xs)), 186 / (max(ys) - min(ys)))
    points = " ".join(
        f"{165+(x-(max(xs)+min(xs))/2)*scale:.2f},{148-(y-(max(ys)+min(ys))/2)*scale:.2f}"
        for x, y in top
    )
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="270" viewBox="0 0 640 270">',
        '<rect width="640" height="270" rx="14" fill="#f2f6f7"/>',
        '<g font-family="sans-serif" font-size="13" letter-spacing="2" fill="#295267"><text x="24" y="30">GROUND PLAN</text><text x="348" y="30">FRONT ELEVATION</text></g>',
        '<path d="M320 24V246" stroke="#cddade"/>',
        f'<polygon points="{points}" stroke="#103b53" fill="#9ddccd" stroke-width="4"/>',
    ]
    levels = [([p[0] for p in s["outline_mm"]], s["height_mm"]) for s in design]
    lo = min(min(x) for x, h in levels)
    hi = max(max(x) for x, h in levels)
    scale = min(255 / (hi - lo), 184 / sum(h for x, h in levels))
    y = 240
    for i, (x, h) in enumerate(levels):
        y -= h * scale
        fill = ("#156a73", "#23506a")[i % 2]
        svg.append(
            f'<rect x="{480+(min(x)-(lo+hi)/2)*scale:.2f}" y="{y:.2f}" width="{(max(x)-min(x))*scale:.2f}" height="{scale*h:.2f}" fill="{fill}" stroke="#fff" stroke-width="1"/>'
        )
    return "".join(svg) + "</svg>"


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")


def build(folder):
    designs = json.loads((ROOT / "designs.json").read_text())
    summary = []
    for name, design in designs.items():
        dest = ROOT / name
        dest.mkdir(exist_ok=True)
        refs = json.loads((folder / (name + ".json")).read_text())
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            run(folder / (name + ".rvt"), out)
            result = json.loads((out / "model.json").read_text())
            checks = compare(design, refs, result)
            passed = sum(c["status"] == "pass" for c in checks)
            total = len(checks)
            title = name.replace("-", " ").title()
            summary.append(
                dict(
                    name=name,
                    storeys=len(design),
                    walls=sum(len(r["walls"]) for r in refs),
                    passed=passed,
                    total=total,
                )
            )
            save(
                dest / "reference.json",
                dict(design=design, created_ids=refs, checks=checks),
            )
            save(dest / "model.json", result)
            svg = preview(design)
            (dest / "plan.svg").write_text(svg, encoding="utf8")
            page = (out / "index.html").read_text(encoding="utf8")
            page = page.replace(
                "<h1>Model overview</h1>",
                f"<h1>{title}</h1><h2>Reference design</h2>{svg}<p>{passed} of {total} created elements matched. Drawings use independent scales.</p><h2>Reader output</h2>",
            )
            (dest / "report.html").write_text(page, encoding="utf8")
            lines = [
                f"# {title}",
                "",
                "![Reference plan and elevation](plan.svg)",
                "",
                f"{passed} of {total} created elements matched. The drawing shows the intended design. The two views use independent scales.",
                "",
                "[Reference and checks](reference.json) · [Reader output](model.json) · [Offline report](report.html) · [Gallery](../README.md)",
                "",
                "| Storey | Height (mm) | Walls | Floor ID |",
                "|---|---:|---:|---:|",
            ]
            for i, (s, r) in enumerate(zip(design, refs), 1):
                lines.append(
                    f"| {i} | {s['height_mm']} | {len(r['walls'])} | {r['floor']} |"
                )
            if passed < total:
                lines += ["", "## Unresolved elements", ""]
                for c in checks:
                    if c["status"] != "pass":
                        issue = (
                            "missing"
                            if c["status"] == "missing"
                            else "decoded with a mismatch in " + ", ".join(c["fields"])
                        )
                        lines.append(f"- {c['kind']} {c['id']} was {issue}.")
            (dest / "README.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    save(ROOT / "summary.json", summary)
    return summary


if __name__ == "__main__":
    build(Path(sys.argv[1]))
