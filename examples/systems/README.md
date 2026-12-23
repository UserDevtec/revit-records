# Steel joints and building systems

[Steel joints in 3D](https://userdevtec.github.io/revit-records/Steel.html) · [Systems and reinforcement](https://userdevtec.github.io/revit-records/Systems.html) · [All 38 category results](categories.md)

## Native steel connections

Open a single **Joint.rvt** for the assembled connection or **Steel.rvt** for individually selectable plates and bolt groups. The demos and offline reader use the RVT alone. The gallery builder reads only native reports. C# is used independently to validate these fixtures.

| Case | Plates (mm) | Bolt grid (mm) | C# triangles |
| --- | --- | --- | ---: |
| Six bolts | 500 × 320 × 16 and 500 × 320 × 12 | 3 × 2 at 160 × 180 | 3,120 |
| Four bolts | 420 × 280 × 12 and 420 × 280 × 10 | 2 × 2 at 240 × 150 | 2,088 |
| Twelve bolts | 620 × 410 × 18 and 620 × 410 × 14 | 4 × 3 at 155 × 135 | 6,216 |

The decoder reads the compressed object pages in the embedded AC1032 drawing in Global/Latest. It checks plate levels, grip, shank and head dimensions, hole clearance and two independent hole grids before creating the mesh. It reads assembly, grade and standard strings. In the loose stage, plate positions are checked against the element bounds. In the nested stage, component parameters are grouped under the connection. The twelve-bolt demo namespaces its display IDs to avoid collisions between separate projects.

The tests cover a single centred horizontal splice with two stacked rectangular plates and a regular rectangular bolt grid in Revit 2026. Other orientations, multiple connections, arbitrary cut profiles and other fastener types are unverified. These synthetic specimens have no engineering approval. Connection metadata, component fields and exposed dimensions are partial. For example, weight, coating and all fabrication rules are not decoded. For other steel layouts an optional matching Fine-view JSONL can supply missing reference meshes. The viewer identifies that source.

The C# comparison checked all 24 triangle-bearing records across the six files by extent and surface area. For the individual components the maximum C# vertex distance to a reconstructed vertex was 0.00106 mm for the plates and 0.000077 mm for the bolts. The small plate discrepancy is on the hole contours. Plane triangulation can differ. The validator also compares 23 component parameter values per connection against C# and verifies the nested values against the loose components. The reference export uses a Fine 3D view.


## Systems and categories

The [initial atlas](../atlas/README.md) left 38 model categories without a separate drawing. Systems.rvt and Outline.rfa supply API records in 26 of these categories, including types and metadata. The import belongs to the standalone family. The conduit type without fittings creates a run. The same test with fittings left the run ID invalid. The reader measures the run through its member.

The project comparison matched all 7,661 category IDs, 3,052 non-null custom family parameter values and 10 triangle-bearing records. Two API records reported errors, a detail arc and a Copy/Monitor settings element. The validator also checks 89 names, 40 reinforcement boundary segments, the CAD polyline, area, wire endpoints and selected parameters including reinforcement volume, bar spacing and circuit load name. Reinforcement lines represent boundaries. Individual swept bars were not verified. The wire is drawn as a control polygon.

## Additional category checks

The updated table has 29 of 38 categories with independent API records. The remaining nine include routing preferences, which are stored on their owning types.

- Point Clouds. The reader decodes the cloud type, scale and instance transform. One local RCS link was checked against C#. Scanned points live in the external file and are excluded from the gallery.
- Routing Preferences. The ordered part IDs in 126 rules on 15 pipe and duct types match the C# routing manager. Rule criteria and arbitrary group layouts remain unverified.
- Switch System. A read-only local copy of Golden Nugget building services provided 52 systems, 165 member links, 47 switch links and five systems without a controlling switch. Names, switch IDs, equipment and member sets were checked against C#. The merged file required indexing by the current element ID, the fifth entry in each element-table row.
- Filled region. Three Snowdon Towers annotation regions match C# mesh extents and surface areas. Curved edges use the saved tessellation points. These regions appear under Local annotations in their own coordinates.
- Masking regions and curtain grids were classified under Detail Items and Curtain Wall Grids respectively in the generated project. The analysis samples produced no independent Analysis Results records.
- There was no installed fabrication configuration for containment, pipework, ductwork or hangers. No Data Exchanges fixture was available.

## Reproduce

Use the [native extractor](../../native/README.md), Revit 2026 with Steel Connections, pyRevit and English metric content. Use fresh directories in the repository root. Set SAMPLE_RCS to a local sample RCS path to include the point cloud test. For the optional installed sample tests place copies of Golden Nugget building services and Snowdon Towers Architectural at output/extra/switch.rvt and output/extra/fill.rvt respectively.

~~~powershell
& ./native/build.ps1
foreach ($variant in "six","four","twelve") {
    $env:STEEL_VARIANT = $variant
    $env:REVIT_FIXTURES = "$PWD/output/$variant"
    New-Item -ItemType Directory $env:REVIT_FIXTURES
    pyrevit run "$PWD/tools/revit/generate_steel.py" --revit=2026
    python reader.py "$env:REVIT_FIXTURES/Joint.rvt" "$env:REVIT_FIXTURES/final"
    python reader.py "$env:REVIT_FIXTURES/Steel.rvt" "$env:REVIT_FIXTURES/loose"
}
foreach ($case in "systems","additional") {
    $env:REVIT_FIXTURES = "$PWD/output/$case"
    New-Item -ItemType Directory $env:REVIT_FIXTURES
    pyrevit run "$PWD/tools/revit/generate_$case.py" --revit=2026
    python reader.py "$env:REVIT_FIXTURES/$case.rvt" "$env:REVIT_FIXTURES/final"
}
python reader.py output/systems/Outline.rfa output/systems/rfa2
$env:REVIT_FIXTURES = "$PWD/output/extra"
pyrevit run "$PWD/tools/revit/probe_samples.py" --revit=2026
foreach ($case in "switch","fill") {
    python reader.py "output/extra/$case.rvt" "output/extra/$case-native"
}
python -m tools.validation.validate_systems output/six output/four output/systems output/twelve output/additional output/extra
python -m tools.gallery.build_systems output/six output/four output/systems output/twelve output/additional
~~~

Omit the last argument to the validator when skipping installed samples. Review the generated category table before publishing. Raw files and exports stay local.
