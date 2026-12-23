# Category atlas

[Explore the atlas in 3D](https://userdevtec.github.io/revit-records/atlas/) · [Check each project category](categories.md)

The gallery combines twelve sources in 335 views with 793 drawn objects and 53 records without a mesh. The 130 category IDs include subcategories and generic probes. Views can share objects.

## Networks and installed content

**Networks** contains thirteen views of verified member geometry and three interactive diagrams. Revit returned no separate geometry for the group owners. The offline reader follows their references, keeping the original model coordinates and avoiding duplicate geometry. Select **Show members** to inspect the group in a converted project.

| Display | Category IDs | Examples |
| --- | ---: | --- |
| Direct geometry, including test shapes | 116 | Walls, fixtures, equipment and other objects |
| Member geometry | 4 | HVAC zones, conduit runs, electrical circuits and mechanical equipment sets |
| Diagrams | 9 | Power source, bus, transfer switch, transformer, zone equipment, air system, water loop, load set and the newly added analytical loads |
| Data only | 1 | Point Clouds stores a placement and scale here. The scan points live in the linked RCS file. |

Circuits show their receptacles. The three unassigned circuits returned empty paths in C#. Diagrams show verified references at schematic positions. The decoder currently checks ordered power circuit connectors and their reverse links, zone space tables, pump sets, electrical load sets, supply links and two zone equipment fields. Other layouts and system types may differ.

**Library** replaces 62 individual frame and DirectShape cards with 78 real family placements across 31 categories from installed English metric content. The original classification grids remain under **Tests** for regression checks. Only examples passing the comparison appear in Library. The underlying projects contain more cases.

| Revit 2026 fixture | Category IDs matched | Custom family values matched | Meshes matched | Different | Missing |
| --- | ---: | ---: | ---: | ---: | ---: |
| Networks.rvt | 7,619 / 7,619 | 3,422 / 3,422 | 34 | 0 | 0 |
| Content.rvt | 8,529 / 8,529 | 4,635 / 4,635 | 114 | 5 | 0 |

The exports share test cases. The counts are per file. Each export also reported an unsupported detail arc. The [comparison table](network-comparison.csv) lists every triangle-bearing reference object, including failures. Networks matched 22 member links across 13 groups and eight analytical links. All 13 groups passed geometry checks for every member, including all five pump pairs. The reader reconstructs ruled faces from paired arcs and revolves line, arc and two-knot cubic profiles. It uses geometric heuristics to choose between overlapping detail representations. The checks compare bounding coordinates and summed triangle areas, so a pass does not establish identical topology.

[Review the five differences](https://userdevtec.github.io/revit-records/atlas/review/) in the round table, sewage pump, wall pack, ceiling sensor and push button. Each is drawn, with a maximum coordinate difference below 0.84 mm. All five exceed the 0.1 mm extent threshold. The ceiling sensor also exceeds the 1% area threshold. The custom-value comparison excludes built-in parameters.


Start with **Featured**, or search by category, source element ID or example. The category selector finds views containing that category. Open a card to orbit, cut or inspect its elements. **Browse atlas** returns to the gallery. The viewer assigns local IDs to avoid collisions between models. See *source model* and *source element id* for the original reference. **Full model** shows the original Atlas.rvt fixture alone.

## Component comparison

**Components** adds 64 generated multi-solid family designs across 60 categories, including furniture, pumps, columns, lights and plumbing fixtures. **Show both placements** reveals the second instance rotated by 0.52 radians. All 128 placements matched the C# export by bounding extents and surface area. Maximum errors were 0.00459 mm and 0.00175% respectively. All 2,906 reference category IDs matched. These checks cover geometry and classification for the generated fixtures. They do not establish native system behaviour, exact topology or full parameter support.

**Tests** separates the generic shape probes from component designs. **Data** exposes properties without a mesh. **Steel** and **Engineering** include examples from the [systems studies](../systems/). Public examples contain selected display fields. Opening a generated RVT in the [browser reader](https://userdevtec.github.io/revit-records/) also gives access to project and parameter reports.

## Reading the examples

- **Walls** includes a baseline, one to three rectangular openings, a hosted window and door, gable, stepped, tapered, notched and arched profiles, a porthole, a triangular cut, curved paths, an inclined wall and a curtain wall.
- **Floors** compares sketch loops with the opening tool, circular and mixed cutouts, ring, disk, L, U, T and hexagonal outlines, an arched canopy and slab shape edits above and below the original plane.
- **Services** includes sloping, straight and flexible routes, insulation and lining. **Equipment** includes a nested family. **Stairs** shows the flight, supports and railings.
- **Families** tests 61 categories using a generated frame with a void, placed straight and rotated in each category. **DirectShape** tests a triangular prism and an L extrusion in all 91 categories accepted by Revit in this project. A prism in the plumbing category tests shape storage and classification. It cannot verify fixture connectors, flow or system behavior.
- **Shaft** isolates two floors and a twelve-edge void. The lower slab ends at the shaft base and remains intact. Only the upper slab is cut. Select the outline to follow its link to the affected floor.
- **Analysis** shows three straight members, a horizontal panel with a rectangular cutout and a vertical five-sided panel. The opening is drawn as a boundary.

## Original Atlas.rvt comparison with C#

The probe uses one new metric project in Revit 2026. All 84 named creation steps succeeded. The offline viewer draws 395 objects across 107 category IDs, including two stair subcategories. The [inventory](categories.md) covers all 387 top-level entries returned by this project. Drawn objects represent 99 of 137 model categories, 3 of 225 annotation categories, 3 of 17 analytical categories and none of the 8 internal categories. Some categories hold project settings or depend on a specific view, system or external asset. Counts include the synthetic shape and family tests. They do not measure complete category support.

| Test | Result |
| --- | --- |
| Category IDs across reference records | 3,948 / 3,948 |
| Non-null custom family parameter values | 309 / 309 |
| Triangle-bearing API records compared individually | 385 matched, 1 different, 1 stair assembly drawn through its parts |
| Stair assembly compared as one run and two supports | 0.00105 mm maximum extent error and 0.000091% surface area error |
| Straight member and analytical opening curve endpoints | All seven segments matched to 0.001 mm |

The direct comparison requires an extent error below 0.1 mm and surface area error no greater than 1%. It does not prove identical topology or validate every built-in parameter. The validator intentionally exits with a difference for W12, the reverse arc. The saved wall reaches Y = 4,600 mm. The reference triangles reach Y = 4,606.359 mm, with a surface area difference of 0.1145%. The reader keeps the saved outline. The plan, text note, sheet and viewport are not rendered as 3D geometry.

## Reproduction

Use an isolated Revit 2026 session, pyRevit, the built C# extractor and English metric content. The [complex fixture generator](../../tools/revit/generate_complex.py) supplies Drum, Locker, Panel, Unit and Carrier. Use fresh output directories. The project generator reads the default US metric door and window content. Override the paths with REVIT_LIBRARY, GENERIC_TEMPLATE and MEP_TEMPLATE if needed.

```powershell
$env:REVIT_FIXTURES = "$PWD/output/atlas-families"
pyrevit run "$PWD/tools/revit/generate_complex.py" --revit=2026
$env:ATLAS_FAMILIES = $env:REVIT_FIXTURES
$env:REVIT_FIXTURES = "$PWD/output/atlas"
pyrevit run "$PWD/tools/revit/generate_atlas.py" --revit=2026
python reader.py output/atlas/Atlas.rvt output/atlas/report
python -m tools.validation.validate_atlas output/atlas output/atlas/report
$env:REVIT_FIXTURES = "$PWD/output/showcase"
pyrevit run "$PWD/tools/revit/generate_showcase.py" --revit=2026
python reader.py output/showcase/Showcase.rvt output/showcase/report
python -m tools.validation.project_coverage output/showcase/report output/showcase/Showcase.jsonl
# Generate Outline.rfa following the systems example instructions.
python reader.py output/systems/Outline.rfa output/systems/outline
$env:REVIT_FIXTURES = "$PWD/output/networks"
New-Item -ItemType Directory $env:REVIT_FIXTURES
pyrevit run "$PWD/tools/revit/generate_networks.py" --revit=2026
python reader.py output/networks/Networks.rvt output/networks/groups
python reader.py output/networks/Content.rvt output/networks/content
python -m tools.validation.validate_networks output/networks/groups output/networks/Networks.jsonl
python -m tools.validation.project_coverage output/networks/content output/networks/Content.jsonl
python -m tools.gallery.build_atlas output/atlas/report output/showcase/report output/systems/outline output/networks/groups output/networks/content
```

The reader runs independently. The gallery builder uses the comparison status from coverage.csv for labels and validation. All displayed shapes come from reader reports. The validator uses the separate API export and generated manifests. It writes coverage.csv, coverage.json and categories.md into the report folder. Review differences before publishing. Keep the model, family files, logs and raw reference export local.

The published Content snapshot was saved before adding the pump and load-set experiments. The current generator includes the newer network in both saves. Run in an isolated session with NETWORKS_ONLY=1 to generate only Networks.rvt. The content and network report paths can be supplied independently.
