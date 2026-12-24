# Drawing set

Explore [views](https://userdevtec.github.io/revit-records/drawing-set/views/), [sheets](https://userdevtec.github.io/revit-records/drawing-set/sheets/) and [schedules](https://userdevtec.github.io/revit-records/drawing-set/schedules/wall-lengths/). The example contains three walls and the registers from a synthetic project with six drafting views. For local projects choose **Project information** and export JSON to inspect the decoded records.

## What was checked

Open **Project Browser** on an imported project to search the drawing tree.
Select a view to open a tab. Pick a viewport on [A-501](https://userdevtec.github.io/revit-records/drawing-set/sheets/a-501/) to see its drafting graphics.
Use the wheel to zoom a drawing and **Fit** to reset it. Select **3D model**
to return to the interactive scene. The sample has six drafting views and
no legend views. The Legends branch appears in projects containing legends.

The browser shows decoded detail lines, supported fills, notes and dimensions
for legends and drafting views. Legend components, symbols and some styles
can be missing. Plans and sections use approximate projections of model
meshes. Sheets normalize placement coordinates to a preview page and use
schematic viewport sizes. Unsupported schedules show field headings only.

The [base fixture](comparison.json) includes a floor plan, 3D view, section, drafting views, sheets, sheet and view registers and two wall schedules. The reader decodes the records in the RVT. The API export is used only during validation.

| Independent Revit 2026 run | View records including sheets | Viewports | Schedule placements | Data cells matched |
| --- | ---: | ---: | ---: | ---: |
| Base | 22 | 9 | 5 | 47 / 47 |
| Hidden and reordered columns, grouping, multiple sort keys | 22 | 9 | 5 | 32 / 32 |
| Text equality filter | 22 | 9 | 5 | 41 / 41 |

[Snowdon Towers Architectural](snowdon-inventory.json) was checked separately using a local copy. The 404 view records include 55 sheets, 45 templates and 96 schedule definitions, of which two are templates. Counts overlap. Checks cover IDs, names, template flags, sheet numbers, and 521 fields in order with field IDs, headings, parameter IDs and hidden flags. They also cover 121 viewport IDs, view and sheet links and detail numbers, plus 68 schedule placements with sheet and schedule links and insertion coordinates. Only aggregate results are published for this model.

## Limits

View records describe the drawing set. Exact rendered plans, elevations, sheet graphics, title blocks and crop extents are outside this comparison. The stored viewport transform origin is distinct from the viewport box center. Only three projection origins were checked with the API in the filtered fixture.

Schedule rows are a limited reconstruction using other decoded records. Supported columns cover sheet number and name, view name and scale, wall mark, comment and whole-millimetre length. Simple sorting, grouping of identical values and text equality are tested. Formatting, totals, formulas, other filters and disciplines may require additional decoding. The 96 Snowdon schedule definitions do not imply their data rows have been reconstructed.

## Reproduce

First build the [junction fixture](../details/README.md). Use a new directory per run. Set REGISTER_VARIANT or FILTERED_REGISTER to 1 for the alternate cases.

```powershell
./native/build.ps1
$env:JUNCTIONS_FIXTURE = "$PWD/output/junctions/Junctions.rvt"
$env:REVIT_FIXTURES = "$PWD/output/drawings"
pyrevit run "$PWD/tools/revit/generate_browser.py" --revit=2026
python reader.py output/drawings/DrawingSet.rvt output/drawings/report
python -m tools.validation.validate_browser output/drawings/report output/drawings/reference.json
python -m tools.gallery.build_browser output/drawings/report
```

For the independent inventory test, set BROWSER_SAMPLE to the absolute path of a local sample copy and REVIT_FIXTURES to a fresh output directory. Run tools/revit/probe_browser.py via pyRevit, read that same copy with reader.py, and pass the reader report folder and API inventory.jsonl to tools.validation.validate_inventory. Keep placements.json beside the inventory for link checks.
