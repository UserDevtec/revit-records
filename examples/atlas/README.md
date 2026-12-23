# Category atlas

[Explore the atlas in 3D](https://userdevtec.github.io/revit-records/Atlas.html) · [Check each project category](categories.md)

The initial view compares native wall and floor examples at their saved coordinates. Choose **Full model** for the whole site. Select an element in the list to zoom in, or click the geometry to inspect its fields. Use **Fit** to return to the group. The public demo contains selected display fields. Opening the generated RVT in the [browser reader](https://userdevtec.github.io/revit-records/) also gives access to the project and parameter reports.

## Reading the examples

- **Walls** includes a baseline, one to three rectangular openings, a hosted window and door, gable, stepped, tapered, notched and arched profiles, a porthole, a triangular cut, curved paths, an inclined wall and a curtain wall.
- **Floors** compares sketch loops with the opening tool, circular and mixed cutouts, ring, disk, L, U, T and hexagonal outlines, an arched canopy and slab shape edits above and below the original plane.
- **Services** includes sloping, straight and flexible routes, insulation and lining. **Equipment** includes a nested family. **Stairs** shows the flight, supports and railings.
- **Families** tests 61 categories using a generated frame with a void, placed straight and rotated in each category. **DirectShape** tests a triangular prism and an L extrusion in all 91 categories accepted by Revit in this project. A prism in the plumbing category tests shape storage and classification. It cannot verify fixture connectors, flow or system behavior.
- **Shaft** isolates two floors and a twelve-edge void. The lower slab ends at the shaft base and remains intact. Only the upper slab is cut. Select the outline to follow its link to the affected floor.
- **Analysis** shows three straight members, a horizontal panel with a rectangular cutout and a vertical five-sided panel. The opening is drawn as a boundary.

## Comparison with C#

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
python -m tools.gallery.build_atlas output/atlas/report
```

The reader and demo builder use no C# reference data. The validator uses the separate API export and generated manifests. It writes coverage.csv, coverage.json and categories.md into the report folder. Review differences before publishing. Keep the model, family files, logs and raw reference export local.
