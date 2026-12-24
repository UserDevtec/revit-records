# Material and detail studies

Open [Family detail levels](https://userdevtec.github.io/revit-records/family-detail-levels/) and switch **Detail level** between Coarse, Medium and Fine. The four FreeFormElements store separate visibility flags and material references. The example hides the template's three model lines.

Open [Wall materials](https://userdevtec.github.io/revit-records/material-finishes/) and choose **Assembly sections** or **Cut through walls**. Coarse shows the type fill color. Medium and Fine show layer colors and widths. The sample has the same layers at both levels. Fine also lists color codes. **By view** follows the selected view's stored detail setting and defaults to Fine when unspecified.

**Shaded** uses material graphics colors with directional lighting. **Consistent colors** removes directional lighting. **Appearance** previews supported untextured base colors. External bitmaps, reflectance, lighting assets and cut pattern strokes are outside this preview. Objects with no resolved finish retain category colors. Transparency is sorted per object. A surface override takes priority over material shading. Straight wall cuts are reconstructed where both sides can be intersected. Detail-dependent family visibility currently applies to supported FreeFormElements in family documents.

## Validation

The independent C# export supplies reference values only. Compare the decoded material names, packed RGB colors and transparency against the matching IDs. For axis-aligned mesh faces, compare IDs when the reference has a single possible material on the same plane within the bounding tolerance of 0.1 mm. This excludes ambiguous matches and does not check pixel equivalence.

| Model | Materials checked | Wall faces checked | Floor faces checked |
|---|---:|---:|---:|
| Finishes | 38 | 24 | — |
| Four-storey house | 39 | 304 | — |
| Snowdon Towers Architectural | 220 | 15,816 | 4,918 |
| DetailLevels family | 11 | — | — |

All listed checks passed, including the four family visibility masks and material IDs. In Snowdon the validator also confirmed 205 view detail levels and six type-level coarse fill colors and pattern IDs. There were 1,145 walls and 195 floors with at least one resolved face finish. The Snowdon model and exports stay local.

## Reproduce with Revit 2026

Build the native extractor first. Set REVIT_FIXTURES to a fresh absolute output folder and run tools/revit/generate_finishes.py and tools/revit/generate_detail_levels.py with pyRevit. The latter uses the English Metric Generic Model template. Run the reader on each generated file. For each report run the following command with the corresponding JSONL export.

```sh
python -m tools.validation.validate_finishes output/report output/Finishes.jsonl
python -m tools.gallery.build_finishes output/walls output/setting-out output/family
```

The second input is the [house with grids and levels](../datums/README.md).
