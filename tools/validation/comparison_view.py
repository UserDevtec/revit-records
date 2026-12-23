"""Build a separate comparison view from an existing offline report and coverage CSV."""

import csv, json, sys
from pathlib import Path


def comparison_page(folder):
    page = (folder / "index.html").read_text(encoding="utf8")
    tag = 'id="data" type="application/json">'
    start = page.index(tag) + len(tag)
    end = page.index("</script>", start)
    model = json.loads(page[start:end])
    rows = {r["id"]: r for r in model["candidates"]}
    with (folder / "coverage.csv").open(encoding="utf-8-sig") as file:
        for record in csv.DictReader(file):
            key = int(record["id"])
            row = rows.setdefault(
                key, dict(id=key, kind="Reference only", category=record["category"])
            )
            row["comparison"] = record["status"]
            row["category"] = record["category"]
            if record["extent_error_mm"]:
                row["extent_error_mm"] = round(float(record["extent_error_mm"]), 5)
                row["area_error_percent"] = round(
                    float(record["surface_error_percent"]), 5
                )
    model["candidates"] = [r for r in rows.values() if r.get("comparison")]
    model["counts"]["matched_ids"] = sum(
        r["comparison"] == "matched" for r in model["candidates"]
    )
    model["counts"]["drawn_objects"] = sum(
        r["comparison"] != "missing" for r in model["candidates"]
    )
    page = (
        page[:start]
        + json.dumps(model, separators=(",", ":")).replace("<", chr(92) + "u003c")
        + page[end:]
    )
    page = page.replace("Model overview", "Mesh comparison").replace(
        " matched IDs", " matching meshes"
    )
    page = page.replace(
        '<select aria-label="Geometry status"',
        '<select id="comparison" aria-label="C# comparison"><option value="">All results</option><option value="matched">Teal - Matched</option><option value="different">Red - Different</option><option value="missing">Missing meshes</option></select><select aria-label="Geometry status"',
    )
    page = page.replace(
        "visible=candidates.filter(r=>",
        "visible=candidates.filter(r=>(!$('comparison').value||r.comparison===$('comparison').value)&&",
    )
    page = page.replace(
        "colors[r.category]||colors[r.kind]||'#7b9ba6'",
        "r.comparison==='matched'?'#279c90':'#d25c4c'",
    )
    page = page.replace(
        "window.onresize=draw;",
        "$('comparison').onchange=()=>{if($('comparison').value==='missing')$('boxes').checked=true;filter()};window.onresize=draw;",
    )
    page = page.replace(
        "['category','level','query','status']",
        "['category','level','query','status','comparison']",
    )
    page = page.replace(
        "Select an element to see its properties.",
        "Teal meshes passed the two checks. Red meshes differ. Missing items may have no drawable data.",
    )
    (folder / "comparison.html").write_text(page, encoding="utf8")


if __name__ == "__main__":
    comparison_page(Path(sys.argv[1]))
