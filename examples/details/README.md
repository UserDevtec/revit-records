# Construction details

[Inspect the six drawings](https://userdevtec.github.io/revit-records/construction-details/) or open Details.html offline. On the site, open a trusted RVT and select **Details** when recognized drafting views are present. Select a shape or note to inspect decoded fields. Use **Automatic dimensions** to inspect the sketch measurements. Selecting a region puts related measurements first with an asterisk. Selecting a measurement highlights its referenced lines. Source dimensions are in millimetres. Printed browser pages fit the available space.

These original Revit 2026 drafting studies use the junction checklist from [OpenAEC, Bouwkundig detailleren](https://open-aec.com/wiki/bouwkundig-detailleren/). They exercise graphic records and annotation relationships. They are illustrative 2D sections. Engineering, tolerances, material specifications, fire resistance, thermal and moisture performance require project-specific design. The studies do not establish regulatory compliance.

| Section at 1:5 | Regions | Boundary lines | Other lines | Arcs | Notes | Dimensions in mm |
|---|---:|---:|---:|---:|---:|---|
| [Facade base](https://userdevtec.github.io/revit-records/construction-details/d01-facade-base/) | 30 | 120 | 24 | 2 | 15 | 565, 465 |
| [Window sill](https://userdevtec.github.io/revit-records/construction-details/d02-window-sill/) | 33 | 132 | 32 | 0 | 15 | 170, 465 |
| [Roof parapet](https://userdevtec.github.io/revit-records/construction-details/d03-roof-parapet/) | 45 | 184 | 30 | 0 | 14 | 550, 465 |
| [Window head](https://userdevtec.github.io/revit-records/construction-details/d04-window-head/) | 33 | 132 | 29 | 0 | 13 | 465, 170 |
| [Floor edge](https://userdevtec.github.io/revit-records/construction-details/d05-floor-edge/) | 52 | 208 | 43 | 0 | 15 | 465, 160 |
| [Terrace threshold](https://userdevtec.github.io/revit-records/construction-details/d06-terrace-threshold/) | 30 | 120 | 14 | 0 | 14 | 120, 160 |

## Comparison with the Revit API

The [six-view comparison](comparison.json) checks record IDs and view ownership, names and scale, curve endpoints and midpoints, region edges and foreground fills, text, leader ends and elbows, and dimension values and ordered element references. Coordinate tolerance is 0.001 mm. Leaders and hatch grids belong to parent elements. No API data supplies the offline drawing.

- All 226 automatic dimensions in the original three-view file matched a new C# export. Eight projected distances differed from the length between witness points. Both stored copies of the measured value must agree. The expanded file includes these cases among 457 automatic dimensions, separate from 12 visible dimensions. A separate lock experiment changed three visible dimensions in a copy and checked their flags against C#.
- The reader resolves line style names, IDs and projection pen indices 1, 2, 3, 5 and 7. The SVG uses an approximate width scale. Plot widths and view-specific overrides are unverified.
- 86 notes include Arial and Calibri, two text heights, and mixed bold, italic and underlined runs. The comparison checks those flags character by character. This subset of RichEdit formatting does not cover arbitrary RTF, Unicode escapes or exact font metrics.
- 41 hatch grids cover continuous, crossed, shifted and dashed patterns. The comparison checks angle, origin, spacing, shift and segment lengths. The preview clips lines to the region boundary.

## Limits

Automatic dimensions are inspectable records. The viewer does not solve constraints or reproduce Revit editing behavior. Tested records use two references. Other layouts, multi-segment dimensions, multiple leaders, curved region boundaries and complex fill overrides may be skipped. The flagged count covers recognized records only. Graphic comparisons are by field, without pixel matching.

Material labels describe drafting types. There is no 3D wall, thermal model, associative section, sheet or product specification behind these drawings. No claim is made about all built-in parameters.

## Reproduce

Run from the repository root with Revit 2026 and pyRevit available. Use a new output directory.

```powershell
./native/build.ps1
$env:REVIT_FIXTURES = "$PWD/output/junctions"
pyrevit run "$PWD/tools/revit/generate_details.py" --revit=2026
python reader.py output/junctions/Junctions.rvt output/junctions/report
python -m tools.validation.validate_drafting output/junctions/report output/junctions/drafting.jsonl
```

The validator uses the separate drafting.jsonl reference exported by the current C# helper. The reader writes drafting.json and drafting.html alongside webgl.html. Keep original RVT and raw API exports local.
