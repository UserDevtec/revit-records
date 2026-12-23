# Construction details

[Inspect the three drawings](https://userdevtec.github.io/revit-records/construction-details/) or open Details.html offline. On the site, open a trusted RVT and select **Details** when recognized drafting views are present. Select a shape or note to inspect decoded fields. Source dimensions are in millimetres. Printed browser pages fit the available space.

These original Revit 2026 drafting studies use the junction checklist from [OpenAEC, Bouwkundig detailleren](https://open-aec.com/wiki/bouwkundig-detailleren/). They exercise graphic records and annotation relationships. They are illustrative 2D sections. Engineering, tolerances, material specifications, fire resistance, thermal and moisture performance require project-specific design. The studies do not establish regulatory compliance.

| Section at 1:5 | Regions | Boundary lines | Other lines | Arcs | Notes | Dimensions in mm |
|---|---:|---:|---:|---:|---:|---|
| [Facade base](https://userdevtec.github.io/revit-records/construction-details/d01-facade-base/) | 30 | 120 | 24 | 2 | 15 | 565, 465 |
| [Window sill](https://userdevtec.github.io/revit-records/construction-details/d02-window-sill/) | 33 | 132 | 32 | 0 | 15 | 170, 465 |
| [Roof parapet](https://userdevtec.github.io/revit-records/construction-details/d03-roof-parapet/) | 45 | 184 | 30 | 0 | 14 | 550, 465 |

## What survives

The [independent comparison](comparison.json) checks view ID, name and scale, element ID and owner, note content and insertion point, 27 leader elbows and endpoints, curve endpoints and midpoints, region boundary membership, fill type and foreground color, pattern name, eight diagonal grid angles and spacings, dimension values and ordered element references. Coordinate tolerance is 0.001 mm. The counts for leaders and grids are nested within their parent elements. A smaller 1:2 variant also passed these checks on 75 regions. The API export never supplies the offline drawing.

## What is lost or unverified

- The 226 automatic sketch dimensions in the API export are excluded from display and comparison. Their constraints and editing behavior are not reconstructed.
- The SVG approximates line styles, weights, font metrics, text layout, arrowheads, dimension ticks and placement. It does not preserve rich text or exact print formatting. Graphic comparison is by field, without pixel matching.
- Tested layouts cover straight boundaries, semicircles, plain notes with zero or one straight leader, solid fills, single continuous diagonal hatches and two-reference linear dimensions. Other layouts may be skipped. The flagged count covers recognized records only.
- Material labels describe drafting types. There is no 3D wall, thermal model, associative section, sheet or product specification behind these drawings. No claim is made about all built-in parameters.

## Reproduce

Run from the repository root with Revit 2026 and pyRevit available. Use a new output directory.

```powershell
./native/build.ps1
$env:REVIT_FIXTURES = "$PWD/output/junctions"
pyrevit run "$PWD/tools/revit/generate_details.py" --revit=2026
python reader.py output/junctions/Junctions.rvt output/junctions/report
python -m tools.validation.validate_drafting output/junctions/report output/junctions/drafting.jsonl
```

The validator reads Junctions.jsonl beside the drafting reference to identify automatic constraints. The reader writes drafting.json and drafting.html alongside webgl.html. Keep original RVT and raw API exports local.
