# C# reference extractor

This optional tool runs inside Revit in a separate pyRevit batch session. It reads a trusted local document, writes one JSON object per collected instance or type, then closes the document without saving. The offline Python reader works independently of this tool.

## Run on Windows

Tested with Revit 2026.5, pyRevit, the .NET 9 SDK compiler and .NET 10 runtime. The build references the installed RevitAPI assembly. Earlier builds may target a different runtime. The build script accepts an optional -RevitDir argument.

~~~powershell
./native/build.ps1
$env:REVIT_INPUT = (Resolve-Path fixtures/api/both.rvt).Path
$env:REVIT_OUTPUT = "$PWD\reference.jsonl"
pyrevit run "$PWD\native\export.py" --revit=2026
python native/convert.py reference.jsonl output/converted
~~~

Choose an existing output directory and a new filename. The output may contain private data. Keep it outside version control. The .NET assembly is built locally from source.

The converter writes geometry.obj, elements.csv and parameters.csv. OBJ object names use element IDs. Import coordinates as millimetres. CSV values are raw, so import text fields as text in spreadsheet software.

## Data

Join instance type_id and level_id to other rows by id. Use uid for Revit unique IDs. Parameters include a name, numeric ID, storage kind, specification, shared GUID where available and raw API value in internal units. A null value means unset or unsupported. Parameter names depend on the language of Revit.

Mesh coordinates are millimetres. Each triangle indexes the vertices of its own mesh starting at zero. Solids are triangulated per face. Curves are tessellated. Geometry instances use their instance geometry. This is a geometric approximation with fine detail and visible objects only. It does not reconstruct parametric constraints, expand linked documents or enumerate every family type configuration. An empty geometry array can be normal. Inspect errors on each row. Collector coverage differs from the internal element table.

On the synthetic two-storey parameter model named **both**, the test run returned 2,459 rows and 19,281 parameter entries with no reported row errors. This is one integration test, not a coverage guarantee.

## Family structure

For an RFA, optionally set REVIT_STRUCTURE to a new JSON path before running export.py. WriteFamily reads FamilyManager types, formulas, associated parameter owners and target IDs, reference plane endpoints and straight or curved reference line endpoints. The offline decoder currently targets straight reference lines. See [the synthetic lab](../examples/family-lab/README.md) for reproduction instructions.
