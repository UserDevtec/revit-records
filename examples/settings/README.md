# View templates, graphics and project units

[Selected results from the 16 projects](results.json) include length and area formats, changed views, template references, hidden counts and category overrides. The sample projects deliberately contain no walls or other physical geometry. Visibility settings can exist even when their categories have no instances.

| Cases | What changes |
| --- | --- |
| Default, Template | Metric baseline and a separate, unassigned plan template |
| Direct, Assigned | Overrides directly on the plan or applied through its template |
| Units, Imperial, Excluded | Length, area, separators, precision, imperial defaults and a scale exclusion |
| Multiple, Surface, Cut | Separate category maps, line patterns and foreground fills |
| Backdrop, Mixed, Visibility, Single | Background fills, two templates, all or selected fill visibility flags |
| Axon, AxonStyle | Isometric view with a template, hidden floors and optional window overrides |

In Assigned, open **Project information → Visibility/Graphics** and select **Entry plan**. The assigned template is Presentation 3. Walls have projection weight 4, projection color #18499c, cut weight 9, cut color #b43659, halftone and 30% transparency. Doors are hidden. **Project Units** shows lengths in meters with an accuracy of 0.001.

## Reproduce

From the repository root on Windows with Python dependencies, Revit 2026 and pyRevit installed, choose fresh directories and run

```powershell
./native/build.ps1
$env:REVIT_FIXTURES = "$PWD\fixtures\settings"
New-Item -ItemType Directory -Path $env:REVIT_FIXTURES
pyrevit run "$PWD\tools\revit\generate_settings.py" --revit=2026
foreach ($file in Get-ChildItem fixtures/settings/*.rvt) {
    python reader.py $file.FullName "output/settings/$($file.BaseName)"
}
python -m tools.validation.validate_settings fixtures/settings output/settings
```

Check for .error files if any case is missing. To retry a subset, set REVIT_CASES to comma-separated case names. Keep RVT files and raw reference exports local.

The [validator](../../tools/validation/validate_settings.py) passed 9,662 settings checks and 31,748 additional project checks on these models. It compares all 150 format rows per project, 64 view and template records, hidden category lists from C# graphics styles, and selected override properties on walls, windows, doors, floors and furniture. Counts include defaults. They measure agreement on these probes. Coverage of other settings remains unknown. See [format notes](../../docs/FORMAT.md) for limitations.
