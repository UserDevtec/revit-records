# Multi-storey buildings

Download the HTML for a building and open it locally. Choose **Hide walls and roofs** to inspect the stairs. Filter by Windows, click one and use **Isolate** to see its frame. **Inspect Wall** follows the host link. **Reset** returns to the physical model.

| Storeys | Floor spacing | Doors | Windows | Flights | Files |
|---|---:|---:|---:|---:|---|
| 2 | 3000 mm | 2 | 8 | 1 | [Viewer](house2/index.html) / [JSON](house2/model.json) / [OBJ](house2/geometry.obj) / [Checks](house2/checks.json) |
| 3 | 3100 mm | 3 | 12 | 2 | [Viewer](house3/index.html) / [JSON](house3/model.json) / [OBJ](house3/geometry.obj) / [Checks](house3/checks.json) |
| 4 | 3200 mm | 4 | 16 | 3 | [Viewer](house4/index.html) / [JSON](house4/model.json) / [OBJ](house4/geometry.obj) / [Checks](house4/checks.json) |

These are synthetic test assemblies. Each level has a rectangular perimeter and one door, even upstairs. The geometry isolates changes to openings, nested components and stair runs. These are unsuitable as construction designs.

## What was measured

The offline reader produced 228 separate meshes. The C# reference contains 234 records with triangle meshes because Revit also reports the six stairs as assemblies. For those six comparisons the checker combines the run and its supports. This avoids drawing them twice.

All 234 passed a 0.1 mm tolerance on each bounding extremum and 0.01% on the total area of triangulated faces. There were 12,090 other checks including 8,229 categories and 1,536 populated positive-ID custom values on instances and symbols. Equality of area and bounds cannot establish topology, material identity or visibility under all view settings.

## Reproduce

Use a fresh destination, the built [C# exporter](../../native/README.md), pyRevit and the Revit 2026 English US metric content library. Set REVIT_LIBRARY if the library is elsewhere. The generator loads the installed single-panel door and fixed window. Native files and full reference exports stay local.

~~~powershell
./native/build.ps1
$env:REVIT_FIXTURES = "$PWD\fixtures\buildings"
pyrevit run "$PWD\tools\revit\generate_buildings.py" --revit=2026
python -m tools.validation.validate_buildings fixtures/buildings output/buildings
~~~

Check for .error or .stairs logs if a run fails. The decoder only reads the RVT. The checker opens the separate JSONL after decoding.

To measure a different project, create its C# reference with the exporter, then run the following. Project coverage uses 0.1 mm on extrema and 1% on triangle area. It compares records by individual ID without aggregating staircase parts. The comparison viewer uses teal for matches and red for differences. Choose Analytical Surfaces separately to avoid obscuring the physical model.

~~~sh
python reader.py example.rvt output/example
python -m tools.validation.project_coverage output/example reference.jsonl
python -m tools.validation.comparison_view output/example
~~~
