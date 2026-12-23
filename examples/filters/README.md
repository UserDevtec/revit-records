# View filters in WebGL

[Open the interactive example](https://userdevtec.github.io/revit-records/view-filters/) or download [Filters.html](Filters.html). Use **View graphics** on the left. **All model geometry** clears the view rules. Open **Project information → Visibility/Graphics** for the selected view's ordered filters, overrides and hidden IDs.

The same four walls and floor appear in four saved 3D views.

| View | Expected result |
| --- | --- |
| 01 Coordination | Five objects. A-01 is red from its element override. A-03 is green from the A prefix rule. The floor is translucent blue. |
| 02 Approved walls | Three objects. The filter hides the two walls with Review in Comments. |
| 03 Isolated pair | Two objects. The floor category and two individual walls are hidden. |
| 04 Clash review | Five objects. The red filter requires both an A prefix and Review status. |

The demo is a reduced report from the synthetic Gallery project. It includes the four 3D views, their filter definitions and the five physical objects. The native documents and raw exports remain local.

## Reproduce the checks

Use a fresh directory, Revit 2026, pyRevit and the [C# exporter](../../native/README.md). Run from the repository root.

```powershell
./native/build.ps1
$env:REVIT_FIXTURES = "$PWD\fixtures\filters"
New-Item -ItemType Directory -Path $env:REVIT_FIXTURES
pyrevit run "$PWD\tools\revit\generate_filters.py" --revit=2026
foreach ($file in Get-ChildItem fixtures/filters/*.rvt) {
    python reader.py $file.FullName "output/filters/$($file.BaseName)"
}
python -m tools.validation.validate_filters fixtures/filters output/filters
```

For the optional browser comparison, install Playwright with `python -m pip install playwright` and `python -m playwright install chromium`. Run `python -m tools.validation.browser_filters fixtures/filters output/filters`. To rebuild the reduced example from the generated Gallery probe, run `python -m tools.gallery.build_filters output/filters/Gallery`. Review the generated page before publishing.

The 28 projects exercise 31 view inventories, including one plan, a template assignment, shared element styles, filter reordering, selection filters, inverse rules, nested AND/OR conditions and numeric comparisons in internal feet. The reference checks compare the decoded rules, matches, stored style values and wall/floor IDs in the Revit view collector. The browser check compares the list of visible objects after each selection and verifies reset.

These checks do not establish pixel equivalence. See the [limits and record layouts](../../docs/FORMAT.md).
