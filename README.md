# Revit Records

**[Open the online 3D viewer](https://userdevtec.github.io/revit-records/)** and drop a trusted RVT or RFA file onto the page. No installation or account required. The [site](site/README.md) runs the reader locally in a browser worker. Large projects can exceed browser memory.

**[Open the family lab](examples/family-lab/README.md)** for 12 parametric family examples and three projects with nested, rotated and detached components.

**[Open the new multi-storey examples](examples/buildings/README.md)** with hosted doors, windows, stairs, railings and per-element C# comparisons.

Read selected geometry and parameters from trusted Revit 2026 RVT and RFA files offline. The reader needs no Revit installation, API export or Ghidra session.

**[Explore 29 new examples](examples/advanced/README.md)** | [24 building plans](examples/README.md) | [Binary format notes](FORMAT.md) | [C# reference exporter](native/README.md)

![Curved wall, rectangular wall opening, slab voids and a rotated nested family](examples/advanced/preview.png)

## Local WebGL viewer

[Download one of 15 standalone WebGL examples](examples/webgl/README.md), or install the dependencies below and run `python explorer.py --web`. On Windows, `./package.ps1` also builds a ZIP. Extract it and double-click `Start-WebGL.cmd`.

Drop a trusted Revit 2026 project or family onto the page. A temporary Python service on this computer reads files up to 2 GiB. Large files may require substantially more memory and temporary disk space. Choose **Save 3D page** to keep an offline HTML copy containing model data. Use **Open file** to return to the start screen and **Stop viewer** to remove temporary reports. The service also closes after an hour without requests.

Filter by category and level, cut the model by height, or select an element to inspect its decoded values and family links. Room volumes and analytical geometry have separate filters. **Bounds only** draws boxes. **Records without geometry** includes metadata for types, views and other elements. Some categories still have only numeric IDs.

The reader is experimental. It does not yet reproduce every mesh, built-in parameter, family constraint or Revit view. The C# reference is used for testing only.

## Try it in a minute

1. Download the [combined example HTML](examples/advanced/combined2/index.html) with the GitHub download button. Open it locally in a browser.
2. Click a wall, filter by Floors or search for a type or parameter. Drag to rotate and use the wheel to zoom. Dashed boxes mark candidates with bounds but no reconstructed mesh.
3. To read your own file, install Python 3.11 with Tk and run the following in the repository folder.

~~~sh
python -m pip install -r requirements.txt
python explorer.py
~~~

Select a file. A new report folder is created beside it. On Windows you can also build a standalone app with `python -m pip install pyinstaller` and `./package.ps1`. Double-click `output/RevitRecords.exe` or drop a local document onto it.

For scripts, use a fresh destination folder.

~~~sh
python reader.py building.rvt output/building
~~~

Open **output/building/index.html** to explore the decoded model. **geometry.obj** uses millimetres and names objects by element ID. It omits missing geometry bounds. **family_values.csv** and **parameter_definitions.csv** appear when supported definitions are present. Join owner IDs to instance or type IDs. Values are in internal units with a separate millimetre field for recognized lengths. **metadata.csv** lists categories, key candidates and bounds. **parameters.csv** is separate PartAtom data when present.

- **properties.csv** lists fields by element ID, including available Mark and Comments values.
- **model.json** contains tentative classifications and coordinates. Treat these as research results. Check all quantities in Revit.
- **elements.csv** lists global IDs. These include internal objects. A matched ID says nothing about whether its geometry was decoded.
- **records.csv** gives byte offsets into the corresponding p{partition}_{group}_{kind}.bin files. **blocks.csv** connects the extracted records to layout.bin.
- **streams.csv** lists container streams and hashes. The output folder may contain private model information, history and previews. Keep it local.

Use trusted files only. The reader decompresses data in memory and writes raw streams to disk. Unsupported layouts can fail or yield incomplete results. It does not write or repair Revit files.

## Advanced comparisons

Generate the reference files in an isolated Revit 2026 batch session with pyRevit and the English metric family templates. Set GENERIC_TEMPLATE to the metric generic model template if the directory differs. Use a new directory. Check for .error files if any case is missing.

~~~powershell
./native/build.ps1
$env:REVIT_FIXTURES = "$PWD\fixtures\complex"
pyrevit run "$PWD\generate_complex.py" --revit=2026
python validate_complex.py fixtures/complex
~~~

The offline reader finishes before the comparison opens the C# JSONL. Across 23 projects and six families, 66,962 category comparisons and 642 other checks passed. [Counts by case](examples/advanced/checks.json) include curve points and radii, opening hosts, offsets, areas, family links and selected values. Most coordinate checks allow 0.0011 mm. Mesh comparisons test axis-aligned extrema within 0.1 mm or 5 mm for curved objects. The circular slab area allows 0.02% for numerical differences. Service runs use simplified sections and are checked by path and parameters only.

For a separate family reference, run **python validate_complex.py output/family --reference reference.jsonl --save validation.json** after decoding. This mode compares collected family instances and populated positive-ID instance and symbol parameters. Missing mesh IDs are reported separately from failed comparisons.

To compare total surface areas, run **python audit_surfaces.py output/family reference.jsonl**. The resulting **surface-checks.csv** shows the maximum extent error and absolute percentage difference between the two triangulated surface areas per family instance. **matched-instances.html** and **matched-instances.obj** contain offline geometry filtered by reference ID and agreement on all six extrema within 0.1 mm. Select an object in the comparison viewer to see both areas. The reference export is only needed for validation.

A matching box cannot establish correct holes, faces or volume. A file can contain additional internal records, alternate representations and inactive objects. Counts in the viewer can exceed the number of visible objects in Revit. Expect gaps in visibility, joins, complex surfaces, arbitrary sketches, sloped roofs, linked files, formulas and built-in parameters. Other versions are untested. Keep reports private and import CSV fields as text.

## Earlier building checks

Four fresh metric projects generated with Revit 2026 passed the reference checks below. Each storey adds one level, four straight walls and a rectangular floor. A default level is also present. The fourth design was tested after choosing the offsets.

| Project | Storeys | Footprint (mm) | Height per storey (mm) | Global IDs matched | Created elements checked |
|---|---:|---|---:|---:|---:|
| Studio | 1 | 6200 × 4300 | 2850 | 2443 / 2443 | 6 |
| Duplex | 2 | 9500 × 7200 | 3200 | 2460 / 2460 | 12 |
| Tower | 3 | 12800 × 8100 | 3650 | 2477 / 2477 | 18 |
| Block | 4 | 7375 × 5160 | 3075 | 2494 / 2494 | 24 |

These simpler tests compare IDs, levels, wall endpoints, heights and rectangular areas. The advanced examples above add separate controls for curves, holes, nested objects and service runs.

## Parameter checks

Six further projects isolate Mark, Comments, combined text, non-ASCII text, vertical offsets and stand-alone slabs. The generator records API values separately. The offline reader matched 437 selected fields on 69 created elements. This comparison checks the tested fields only. The gallery independently checks 453 elements including floor vertices, area and elevation.

~~~powershell
$env:REVIT_FIXTURES = "$PWD\fixtures\api"
pyrevit run "$PWD\generate_parameters.py" --revit=2026
python validate_parameters.py fixtures/api
~~~

## Reproduce the checks

On Windows with Revit 2026 and pyRevit installed, run the generator in a separate pyRevit batch session. Choose a new directory. The generator creates and saves four projects and their JSON reference lists. The Python reader never consumes those lists.

~~~powershell
$env:REVIT_FIXTURES = "$PWD\fixtures"
pyrevit run "$PWD\generate.py" --revit=2026
python validate.py fixtures
~~~

To contribute evidence, vary one feature at a time and report the Revit build, intended dimensions, observed record tags and failed checks. Avoid posting raw client files or unsanitized extraction folders.

## Open CAD Studio on Windows

Start one Open CAD Studio session. Use a fresh output directory and a new drawing name.

~~~powershell
python explorer.py --export fixtures/building3/house4.rvt output/house
python explorer.py --cad output/house output/House.dwg
~~~

The packaged RevitRecords.exe accepts the same arguments. Set OPEN_CAD_STUDIO to the executable path for a nonstandard installation. The local MCP bridge creates a new drawing with PolyfaceMesh entities in millimetres on RVT_ category layers. It skips analytical surfaces, linework and candidates without faces. Colours identify categories only. Keep the session available until the save and metadata checks finish.

The REVIT_RECORDS XDATA contains a compact selection of up to 55 text entries per object. The bridge checks the element IDs in the live drawing after saving. Use cad-handles.json to join CAD handles to element IDs and model.json or family_values.csv for the fuller data. A second export from the same directory replaces the handle map. Large individual meshes can exceed the MCP message limit. Interrupted transfers can leave an incomplete drawing open.

## Check a project against a C# export

~~~powershell
python project_coverage.py output/house fixtures/building3/house4.jsonl
python audit_builtins.py output/house fixtures/building3/house4.jsonl
python comparison_view.py output/house
~~~

The comparison uses the export only after decoding. Mesh checks compare the six bounding coordinates (under 0.1 mm) and summed triangle area (within 1%). They do not prove identical topology. The reference includes analytical meshes. Custom value coverage counts populated positive-ID slots on FamilyInstance and FamilySymbol in the export. Extra offline candidates are outside that metric. The separate builtins.csv lists populated negative-ID slots on walls, door instances, floors, stairs, runs and landings, including unsupported fields. Several API slots can point to the same raw type ID. Lengths use a 0.001 mm tolerance.


## Profile tests

Run `python -m unittest test_profiles test_surfaces` to check the Hermite interpolation, panel selection, geometry estimates and truncated input. See [the layout notes](FORMAT.md) for the limits of each method. The offline output includes both decoded fields and estimates. In builtins.csv, fields beginning with estimated_ are derived from geometry. A missing value means the mapping exists but the reader could not supply a value. An unmapped value still needs a decoding rule.

Generate a spreadsheet-friendly schedule after CAD export with `python cad_schedule.py output/house`. The resulting CAD-schedule.csv joins handles to element IDs and scalar properties. When coverage.csv is available it includes the offline mesh comparison for each element. The reference export is optional.
