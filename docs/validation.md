# Testing the offline reader

Run commands from the repository root. Start with `python -m unittest discover`. This suite requires no Revit installation. Keep original files and raw exports out of Git.

## Advanced comparisons

Generate the reference files in an isolated Revit 2026 batch session with pyRevit and the English metric family templates. Set GENERIC_TEMPLATE to the metric generic model template if the directory differs. Use a new directory. Check for .error files if any case is missing.

~~~powershell
./native/build.ps1
$env:REVIT_FIXTURES = "$PWD\fixtures\complex"
pyrevit run "$PWD\tools\revit\generate_complex.py" --revit=2026
python -m tools.validation.validate_complex fixtures/complex
~~~

The offline reader finishes before the comparison opens the C# JSONL. Across 23 projects and six families, 66,962 category comparisons and 642 other checks passed. [Counts by case](../examples/advanced/checks.json) include curve points and radii, opening hosts, offsets, areas, family links and selected values. Most coordinate checks allow 0.0011 mm. Mesh comparisons test axis-aligned extrema within 0.1 mm or 5 mm for curved objects. The circular slab area allows 0.02% for numerical differences. Service runs use simplified sections and are checked by path and parameters only.

For a separate family reference, run **python -m tools.validation.validate_complex output/family --reference reference.jsonl --save validation.json** after decoding. This mode compares collected family instances and populated positive-ID instance and symbol parameters. Missing mesh IDs are reported separately from failed comparisons.

To compare total surface areas, run **python -m tools.validation.audit_surfaces output/family reference.jsonl**. The resulting **surface-checks.csv** shows the maximum extent error and absolute percentage difference between the two triangulated surface areas per family instance. **matched-instances.html** and **matched-instances.obj** contain offline geometry filtered by reference ID and agreement on all six extrema within 0.1 mm. Select an object in the comparison viewer to see both areas. The reference export is only needed for validation.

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
pyrevit run "$PWD\tools\revit\generate_parameters.py" --revit=2026
python -m tools.validation.validate_parameters fixtures/api
~~~

## Reproduce the checks

On Windows with Revit 2026 and pyRevit installed, run the generator in a separate pyRevit batch session. Choose a new directory. The generator creates and saves four projects and their JSON reference lists. The Python reader never consumes those lists.

~~~powershell
$env:REVIT_FIXTURES = "$PWD\fixtures"
pyrevit run "$PWD\tools\revit\generate.py" --revit=2026
python -m tools.validation.validate fixtures
~~~

To contribute evidence, vary one feature at a time and report the Revit build, intended dimensions, observed record tags and failed checks. Avoid posting raw client files or unsanitized extraction folders.

## Check a project against a C# export

~~~powershell
python -m tools.validation.project_coverage output/house fixtures/building3/house4.jsonl
python -m tools.validation.audit_builtins output/house fixtures/building3/house4.jsonl
python -m tools.validation.comparison_view output/house
~~~

The comparison uses the export only after decoding. Mesh checks compare the six bounding coordinates (under 0.1 mm) and summed triangle area (within 1%). They do not prove identical topology. The reference includes analytical meshes. Custom value coverage counts populated positive-ID slots on FamilyInstance and FamilySymbol in the export. Extra offline candidates are outside that metric. The separate builtins.csv lists populated negative-ID slots on walls, door instances, floors, stairs, runs and landings, including unsupported fields. Several API slots can point to the same raw type ID. Lengths use a 0.001 mm tolerance.


## Family explorer

Run `python -m tools.validation.family_structure output/case/family_structure.json reference.family.json` after extracting the RFA. The second file comes from `Extractor.WriteFamily` in a separate Revit session. The standalone reader never consumes the comparison file. The validator accepts older exports and skips fields that the API could not return. A returned zero or false still requires an explicit match.

The local Revit 2026 check covered 233 files. The following counts are observations from that set. They do not measure format coverage across all families or Revit versions.

| Compared with C# | Matched | Available |
| --- | ---: | ---: |
| Positive-ID family parameters, scope and name | 6,762 | 6,762 |
| Parameter group, data type, visibility and reporting flag, each | 6,762 | 6,762 |
| Shared GUID, user-modifiable flag and hide-when-empty flag, each | 5,858 | 5,858 |
| Saved type values | 45,391 | 45,391 |
| Formula strings | 574 | 574 |
| Associated owner and parameter pairs | 876 | 876 |
| Dimension IDs, styles and ordered reference ID lists, each | 1,661 | 1,661 |
| Dimension label results, including the no-label sentinel | 616 | 616 |
| Dimension lock results | 1,628 | 1,628 |
| Single dimension measurements | 714 | 714 |
| Chain segment values and locks, each | 129 | 129 |

An additional fixture exercised all eight combinations of shared parameter visibility, user modification and hiding when empty. Separate element exports confirmed the names for 946 material slots and the family and type names for 393 symbol slots. Slots can reference the same target more than once.

The comparison excludes built-in parameters with negative IDs and internal dimensions owned by embedded families or groups. It checks ordered element IDs, which can repeat, without identifying individual faces or edges. Formula dependencies come from decoded expression nodes. The C# comparison checks formula text and does not independently verify every dependency edge.

## Parametric 3D previews

The [browser solver](../revit_records/reports/templates/family_preview.js) starts each preview from the saved model. It uses numeric formula nodes, reference dimensions, host associations, nested type lengths and two-seed linear arrays. It infers the starting type by matching stored geometry and parameter values. It can also infer relationships from coincident datums and lengths, which can be ambiguous. This is a limited preview of supported relationships. It does not include a general constraint solver, topology-changing cuts, material switching or writable Revit documents.

The Revit 2026 validation used the public Bay sample and ten private RFA copies, including two earlier revisions. Tests covered 191 stored type selections and 28 sets of edits. All 2,885 element comparisons met both limits. The largest difference across the six bounding coordinates was 0.061 mm. The largest relative surface area difference was 0.284%. Counts include unchanged parts and repeated elements across states. The checks do not prove identical mesh topology. The local visibility flag was also compared, independently of inherited parent visibility and view settings.

To reproduce a check, place a disposable copy named `Sample.rfa`, the built `RevitRecords.dll` and a UTF-8 `cases.json` in a fresh directory. Set `REVIT_FLEX` to that directory. The following example uses the sample's depth ID. Substitute a length parameter ID from your report for other models.

```json
[{"key":"Sample","edits_mm":[{"2936":835}]}]
```

```powershell
python reader.py "$env:REVIT_FLEX/Sample.rfa" output/sample
pyrevit run "$PWD/tools/revit/probe_family_variations.py" --revit=2026
node tools/validation/family_preview.js output/sample/webgl.html "$env:REVIT_FLEX/Sample"
node --test tests/family_preview.test.js
```

The pyRevit harness changes each type or input in a temporary transaction, regenerates, calls the C# extractor and rolls back. The collector reads all family instances and extrusions after each change. Generated array members are paired by symbol and position because their new Revit IDs are unavailable in the original file. The Node checker uses the same solver as the browser and reads the C# results only for comparison. Keep these snapshots local.

## Profile tests

Run `python -m unittest tests.test_profiles tests.test_surfaces` to check the Hermite interpolation, panel selection, geometry estimates and truncated input. See [the layout notes](FORMAT.md) for the limits of each method. The offline output includes both decoded fields and estimates. In builtins.csv, fields beginning with estimated_ are derived from geometry. A missing value means the mapping exists but the reader could not supply a value. An unmapped value still needs a decoding rule.
