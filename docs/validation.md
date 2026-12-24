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

The [browser solver](../revit_records/reports/templates/family_preview.js) starts each preview from the saved model. It uses numeric formula nodes, reference dimensions, host associations, nested type lengths and linear arrays. It infers the starting type by matching stored geometry and parameter values. Coincident datums and equal lengths can be ambiguous.

The reader links combinations to their positive extrusion and cutting forms. It follows radial dimensions, locked tangents and opposing reference planes to rebuild selected horizontal sections. The viewer tessellates their new contours, including circular through holes. Two perpendicular arrays in a supported basket can change member count, pitch, bend radius and wire or strip section. Arbitrary constraint networks, blind pockets, overlapping cuts, general solid intersections, material switching and writing RFA files remain outside this preview.

### Moving reference planes and lines

The [rail fixture generator](../tools/revit/generate_reference_rail.py) builds a line-based family from a metric Revit template, labels the half-width dimensions and locks all four sides to their planes. The public rail page contains the named types and a selection of its decoded records. The separate pivot demo uses synthetic inputs.

The preview reads the built-in Length slot from the family type table, follows parallel plane offsets and applies locked endpoint constraints. It supports a horizontal rotating line centred on a datum and instances attached via the line's sketch plane. For those instances the reader can load alternate symbol surfaces from the file.

The viewer constructs a plane from its trace and cut vector and sizes the transparent rectangle to the model. The trace scope preserves the stored endpoint span. The viewer omits degenerate planes and limits the overview to eight faces. Choose **All references** to display larger sets. The display frame, witness lines and label positions are generated for the view. Reference lines use their finite endpoints. Construction overlays stay separate from the model mesh and its measurements.

Two Revit 2026 runs covered 26 private families and the new rail. The 667 states include 586 type selections and 81 edit sets, including repeated baselines. The browser accepted all 667 states. The validator compared 13,126 plane traces, 29 reference lines and 14,080 labelled dimension values against independent C# exports. All 27,235 comparisons met the limits, including 20,338 changed observations. A trace check compares all six endpoint coordinates. The limits are 0.01 mm for linear quantities and 0.00001 radians for angles. For pairs of resolved planes the validator also checks projected separation against the same dimension.

| Geometry check | Passing states |
|---|---:|
| Generated rail, including the unnamed template type | 5 / 5 |
| Hollow rail with built-in length | 5 / 5 |
| Line-hosted cable lug with eight symbol meshes | 19 / 19 |
| Five clamp families, additional diameter sweep | 35 / 35 |
| Full runs, including the cases above | 666 / 667 |

Across both runs, 2,946 of 2,947 measured objects met the geometry limits. The remaining difference is on an insulator rim. General angular networks, arbitrary work planes and partial-depth cuts remain unresolved.

### Dragging a family reference

The viewer projects displacement onto a plane's direction of motion. A locked line endpoint follows the same input as its plane. For centred horizontal rotation the viewer converts the pointer movement back to the work plane and measures the signed angle. The drag changes the input field and runs the same solver as **Update 3D**. The camera stays fixed during the edit. The original RFA is never written.

The [browser test](../tools/validation/drag_preview.py) used real pointer movements in Chrome on local pages. Revit 2026 generated separate reference states on disposable copies. The browser test captures the mesh displayed after each drag, plus generated members, reference traces and values. The [validator](../tools/validation/family_preview.js) compares these snapshots to C# without solving the state again.

| Model group | Drags passed | Object comparisons within limits |
|---|---:|---:|
| Generated rail | 3 / 3 | 3 / 3 |
| Tubular support and equipment assembly | 8 / 8 | 444 / 444 |
| Rotating cable lug | 4 / 4 | 24 / 24 |
| Five cable clamps | 15 / 15 | 30 / 30 |
| Plate and anchor bolt | 5 / 5 | 17 / 17 |

All 703 datum checks passed, including 192 changed observations. The checks covered 342 plane traces, 7 line traces and 354 labelled dimensions. The largest bounding coordinate difference was below 0.001 mm and the largest relative surface area difference was 0.859%. Counts include unchanged and hidden parts. These cases test individual edits to the saved types. They do not establish that every type or constraint can be driven by dragging.

The viewer supports linear formulas, symmetric half offsets and a recognized diameter clamp. A grip is unavailable when its direction projects to a point or its rotation plane is edge-on. The browser needs no Revit installation. Reproducing the comparison requires an independent export, Playwright and Node. Run `python -m tools.validation.drag_preview viewer/webgl.html reference-folder` on a trusted local report.

### Choosing which dimension changes

The [synthetic plate](https://userdevtec.github.io/revit-records/parametric-plate/) demonstrates why position alone is insufficient. The span between the outside edges of two holes equals the centre spacing plus the diameter. Increasing either input by 10 mm moves each outer edge outwards by 5 mm. Only the spacing edit moves the centres. A reference line locked to the centres and top face can also move with the plate thickness.

The viewer walks the decoded formula instructions to find independent length and angle inputs. It probes each eligible input through the forward reference solver, with all other inputs fixed. The resulting displacement includes the sign of the measured offset, half-span factors, and endpoint locks. For multiple choices the **Drag changes** menu identifies the active input. The properties panel lists linked values. Changing types refreshes the available choices. Inputs that switch a conditional branch outside the recognized clamp and inconsistent spans remain unsupported for dragging.

The additional Revit 2026 run used eight private family copies. Chrome dragged a reference for each of 38 single edits. Of these, 33 used a reference with a choice of two to four inputs. Thirteen used fine motion. All 414 object comparisons and 1,887 datum comparisons met the tolerances, including 543 changed observations. The largest bounding difference was under 0.001 mm and the largest relative surface area difference was 0.905%. The public synthetic example is excluded from those counts.

| Private family group | Single edits passed | Object checks |
|---|---:|---:|
| Two mounting plates | 11 / 11 | 23 / 23 |
| Hollow rail with a locked endpoint | 3 / 3 | 6 / 6 |
| Steel post and bracket offset | 4 / 4 | 240 / 240 |
| Anchor bolt | 6 / 6 | 24 / 24 |
| Two steel profiles | 9 / 9 | 9 / 9 |
| Cable basket | 5 / 5 | 112 / 112 |

A second run applied 26 drags in ten sequences across seven of these families. All ten final states passed, with 160 object checks and 498 datum checks. The browser also verified that later drags preserved earlier inputs. For example, changing a post's tube diameter and then its bracket correction produced the same final offset as the C# regeneration.

Use the optional `--prefer-linked` flag to exercise multi-input references first. When a C# state contains several inputs, the test drags each one in succession and checks that every requested input retains its target value before comparing the final mesh. The counts include unchanged and hidden objects. They do not measure how many arbitrary Revit constraints are supported.

### Nonlinear dimensions and endpoint locks

The [plate example](https://userdevtec.github.io/revit-records/parametric-plate/) starts with a 260 × 130 mm bolt pattern. Its pitch circle has diameter `sqrt(260² + 130²)` or about 290.69 mm. Drag the gauge with one spacing fixed. The other spacing must satisfy the diagonal relation. **Shift** allows finer movement. This synthetic example is separate from the C# comparison.

The reader includes built-in Length in the formula queue and recognizes constraint rows before a binary child of a square root. The viewer evaluates powers alongside products, quotients, square roots and trigonometric operations. For nonlinear inputs it estimates the local direction of travel, then brackets and bisects the projected displacement with the other inputs held fixed. The mesh is rebuilt after the search. An endpoint constrained to several planes uses independent normal directions so that an oblique lock preserves earlier locks. Synthetic tests cover reversed lock order and conflicting planes.

The inverse is local. It can stop at a turning point, near a singularity, on an invalid square root, or when it cannot bracket a solution. It does not search for every possible root. The viewer retains the previous successful shape on failure. Angle inputs use degrees in the interface and radians inside formulas.

Six private library families were tested on disposable copies in Revit 2026. The channel and plates retained their existing formulas. Three copies received a controlled test formula `sqrt(TestDiagonal ^ 2 - TestRise ^ 2)` for the rail's built-in length, a tube diameter and a nested assembly height. The two inputs were initialized to 1.25 and 0.75 times the original dimension for each type. The files were saved separately, decoded again, and checked against independent C# regeneration. The comparison covers 34 browser drags ending in 27 states and 20 further plate states in the same JavaScript solver, including 14 saved types. It includes a six-hole round plate whose hidden rectangular alternative has two open-sided cutouts.

| Family | States passed | Object checks | Datum checks | Numeric formula values |
|---|---:|---:|---:|---:|
| Tapered channel | 5 / 5 | 5 | 220 | 90 |
| Hollow rail | 5 / 5 | 10 | 45 | 10 |
| Tubular support | 6 / 6 | 360 | 108 | 84 |
| Nested support with equipment | 5 / 5 | 238 | 30 | 10 |
| Rounded base plate | 6 / 6 | 6 | 696 | 246 |
| Multi-type mounting plate | 20 / 20 | 60 | 1,880 | 620 |
| **Total** | **47 / 47** | **679** | **2,979** | **1,060** |

The 907 plane traces, five line traces and 2,067 dimensions include 1,615 changed observations. All met their tolerances. The largest object bounds difference was 0.00165 mm or less. The largest relative surface area difference was below 0.86%. Counts include unchanged and hidden parts. These measurements do not establish identical mesh topology or general constraint coverage.

Set both `"datums": true` and `"parameters": true` in a variation case to include `WriteFamily` numeric readouts. The validator checks each numeric formula result for the active type, including values without dimension labels. The tolerance is 0.01 mm for lengths and 0.00001 in internal units otherwise. The browser test uses forward displacement to target a gesture, then independently checks the recovered input, rendered geometry and readouts against the C# snapshots.

### Shared constraints and multiple solutions

In [Two arm positions](https://userdevtec.github.io/revit-records/multiple-solutions/), the pin centre follows `X = 300 + 230 sin(θ)` and `Y = 300 + 230 cos(θ)` in millimetres. The angles 30° and 150° both give X = 415 mm. Selecting the second angle changes Y from 499.19 to 100.81 mm. This is a public synthetic demonstration.

The solver represents parallel-plane spans as signed differences. It propagates from anchored datums before considering a centred pair. A conflicting loop rejects the edit. The browser keeps dragging on a local branch. When a nonlinear reference is selected, it also searches for alternative values of one independent input and checks their full three-dimensional displacement. The check applies to a particular plane or line endpoint. Other constraints and hosted geometry can move.

The search samples angles in [0°, 360°) and positive lengths from 0.1 mm to the greater of 500 mm or four times the current input, capped at 10 million mm. It refines local minima of the positional error and checks the full preview before offering an alternative. It has a limit of 1,200 position evaluations and 12 candidates. It may miss narrow, distant or closely spaced solutions. Cyclic formula dependencies, free-floating networks without an anchor or symmetry, and arbitrary simultaneous equations remain outside this solver.

#### Revit 2026 comparison

Seven private nested families supplied eight test variants. The experiments added formulas to disposable copies. Revit regenerated each test state and the C# exporter captured geometry, datums and numeric formula results. The offline viewer received the RFA alone. The tests compared 78 changes between solutions and nine states at a turning point. Each switch checked the six coordinates of the selected plane trace within 0.0001 mm and tested undo. At a turning point the test required a single solution and an available grip.

| Nested assembly | States passed | Objects | Datums | Formula values |
|---|---:|---:|---:|---:|
| Bracket set | 10 / 10 | 30 | 70 | 30 |
| Anchor bolt | 10 / 10 | 40 | 300 | 210 |
| Cable basket | 10 / 10 | 220 | 300 | 150 |
| Cable lug, two lengths | 10 / 10 | 60 | 70 | 30 |
| Cable lug, angle | 12 / 12 | 72 | 84 | 36 |
| Steel post and bracket | 15 / 15 | 900 | 270 | 225 |
| Bolt connection | 10 / 10 | 50 | 320 | 230 |
| Threaded rod connection | 10 / 10 | 110 | 500 | 290 |
| **Total** | **87 / 87** | **1,482** | **1,914** | **1,201** |

The 1,123 plane traces, 22 line traces and 769 dimensions include 612 changed observations. All met the limits. The largest object bounds difference was below 0.00053 mm and the largest relative surface area difference was below 0.97%. These checks include unchanged and hidden objects. They do not prove identical mesh topology.

To reproduce the length experiment, add a length named Travel with an initial value of 80 mm. Save two existing dimensions as SpanBase and SeatBase for each type. Replace the first dimension with `SpanBase + ((Travel - 100 mm) ^ 2 - (20 mm) ^ 2) / 20 mm` and the second with `SeatBase + (Travel - 80 mm)` for the bracket set. Adjust the divisors to suit the geometry. Run the variation probe with datums and parameters enabled, then run `python -m tools.validation.drag_preview viewer/webgl.html reference-folder --paired-sum=200`. The test uses the known sum to set the starting input and selects the requested counterpart through the viewer.

In the steel post experiment the two divisors were 40 mm and 5. The plane follows half the tube diameter minus the bracket correction, so complementary inputs sum to 216 mm. For the second cable lug experiment, the rotation was converted to a type parameter on a separate copy. The dimensions were `4 mm + (3 mm / 2) * sin(Rotation)` and `8 mm + 2 mm * cos(Rotation)`. The paired sum is 180° modulo 360°.

### Nested steel supports

The [adjustable support](https://userdevtec.github.io/revit-records/adjustable-support/) is a synthetic teaching model. The following measurements come from three private RFA copies. This focused test overlaps the earlier runs and includes additional combinations of dimensions. Revit 2026 regenerated the reference cases with a C# extractor. The browser solver used the source RFA alone.

| Family | States passed | Objects within limits |
|---|---:|---:|
| Plate with hidden variants and edge cuts | 25 / 25 | 75 / 75 |
| Tubular support with paired arrays | 26 / 26 | 1,530 / 1,530 |
| Equipment on a nested support | 18 / 19 | 923 / 924 |

Across 35 type selections and 35 edits, all 2,932 datum comparisons and 2,529 local visibility flags matched. No measured components were missing or extra. For regenerated IDs, the validator pairs a unique symbol and world origin before checking geometry. All 170 tested caps agreed on opening count and extents. Twenty earlier plate snapshots have compact metrics only. Counts include hidden and unchanged parts. One insulator exceeded the 0.1 mm bound limit by about 0.40 mm. Its positive Y extent differed by 0.501 mm and its surface area differed by 0.081%, within the 1% area limit.

The solver recognizes a specific Dutch support convention using named associations, saved dimensions, section orientation and repeated pitch. It rebuilds tube and plate sections, moves rail hardware, and adjusts straight cable legs around a fixed bend. Alternate equipment and special plate profiles use stored symbol surfaces. The reader also composes rigid transforms for two levels of shared occurrences in supported empty containers. These checks do not prove identical mesh topology, inherited view visibility or regeneration of arbitrary family constraints.

### Extended Revit 2026 checks

The independent C# export regenerated 846 stored type states and 62 edits on 222 additional RFA copies. Each transaction was rolled back. The viewer received only the source file. The validator used the exports separately. Of the 222 files, 188 had a single reference state. Among the 34 files with multiple states, 24 offered interactive controls and 16 of those passed every tested state. A static match only checks the saved shape.

| Selected family group | Families | States passed | Object comparisons within limits |
|---|---:|---:|---:|
| Plates with switched cutters | 4 | 38 / 39 | 88 / 89 |
| Circular, hollow and rolled sections | 7 | 460 / 460 | 460 / 460 |
| Nested basket, brackets and fastener assembly | 4 | 90 / 90 | 1,034 / 1,034 |
| Selected groups combined | 15 | 588 / 589 | 1,582 / 1,583 |

These are selected groups from an earlier run. Across all 222 files, 793 of 908 states passed, including single-state comparisons. A state requires matching membership, all six bounding coordinates within 0.1 mm, relative surface area error at most 1%, and agreement on available visibility flags and checked cap openings. Comparisons include repeated members, unchanged parts and hidden variants. Construction operands are excluded from final solids. One family had no measurable geometry in the exported classes. Some larger assemblies still have unmatched placements and extra or missing members.

For 549 fully exported section meshes the validator cancels interior edges on the planar top cap, traces the remaining loops and compares the opening count and the four planar limits of each opening. All 630 opening comparisons passed, including 371 in the four plates. A hidden disc with four edge cuts differed by 0.834 mm at one outer extremum due to tessellation. The failure is included above. These checks cannot establish exact surface or topology equivalence. The [public plate demo](https://userdevtec.github.io/revit-records/parametric-plate/) is a separate synthetic teaching example.

### Earlier regression set

The Revit 2026 validation used the public Bay sample and ten private RFA copies, including two earlier revisions. Tests covered 191 stored type selections and 28 sets of edits. All 2,885 element comparisons met both limits. The largest difference across the six bounding coordinates was 0.061 mm. The largest relative surface area difference was 0.284%. Counts include unchanged parts and repeated elements across states. The checks do not prove identical mesh topology. The local visibility flag was also compared, independently of inherited parent visibility and view settings.

To reproduce a check, place a disposable copy named `Sample.rfa`, the built `RevitRecords.dll` and a UTF-8 `cases.json` in a fresh directory. Set `REVIT_FLEX` to that directory. The following example uses the sample's depth ID. Substitute a parameter ID from your report for other models. The `edits_mm` field accepts lengths in millimetres and raw integer controls, including 0 or 1 for switches. Set `"compact": true` on a case for smaller C# measurements without individual triangles or cap checks.

```json
[{"key":"Sample","datums":true,"edits_mm":[{"2936":835}]}]
```

```powershell
python reader.py "$env:REVIT_FLEX/Sample.rfa" output/sample
pyrevit run "$PWD/tools/revit/probe_family_variations.py" --revit=2026
node tools/validation/family_preview.js output/sample/webgl.html "$env:REVIT_FLEX/Sample"
node --test tests/family_preview.test.js
```

With `datums` enabled, each state has a companion JSON file with C# reference measurements. The `edits_mm` field uses degrees for angle inputs. The calculation engine stores angles in radians. To regenerate the line-based fixture, set `REVIT_FLEX` to a fresh folder containing the built DLL and run `pyrevit run tools/revit/generate_reference_rail.py --revit=2026`. The generator also runs the variation probe.

The pyRevit harness changes each type or input in a temporary transaction, regenerates, calls the C# extractor and rolls back. The collector reads all family instances and extrusions after each change. Generated array members are paired by symbol and position because their new Revit IDs are unavailable in the original file. The Node checker uses the same solver as the browser and reads the C# results only for comparison. Keep these snapshots local.

## Profile tests

Run `python -m unittest tests.test_profiles tests.test_surfaces` to check the Hermite interpolation, panel selection, geometry estimates and truncated input. See [the layout notes](FORMAT.md) for the limits of each method. The offline output includes both decoded fields and estimates. In builtins.csv, fields beginning with estimated_ are derived from geometry. A missing value means the mapping exists but the reader could not supply a value. An unmapped value still needs a decoding rule.
