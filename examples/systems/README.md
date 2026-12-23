# Steel joints and building systems

[Steel joints in 3D](https://userdevtec.github.io/revit-records/Steel.html) · [Systems and reinforcement](https://userdevtec.github.io/revit-records/Systems.html) · [All 38 category results](categories.md)

## Two steel connection tests

Each synthetic project contains two W250X49.1 framing members. Revit's steel extension creates two plates and a bolt pattern. A generic connection takes the beams as inputs. A second transaction creates a custom StructuralConnectionHandler from the committed handler and the fabrication components. The examples test file representation only. No engineering design or connection capacity was checked.

| Case | Plates (mm) | Bolt grid (mm) | C# triangles |
| --- | --- | --- | ---: |
| Six bolts | 500 × 320 × 16 and 500 × 320 × 12 | 3 × 2 at 160 × 180 | 3,120 |
| Four bolts | 420 × 280 × 12 and 420 × 280 × 10 | 2 × 2 at 240 × 150 | 2,088 |

**RVT only** shows the two reconstructed members. The reader decodes the connection name, type, member links and stored mark. It uses the member axis and W profile dimensions to reconstruct straight uncut sections in the tested orientation. The four beam meshes passed the C# comparison (extent error below 0.1 mm, surface error at most 1%). This does not cover arbitrary copes, end cuts or rotations.

**C# reference** supplies the plates, holes and bolts. The template includes an embedded AC1032 drawing. The current reader does not interpret the detailed steel drawing. Both standalone bolt patterns use 19.05 mm bolts. The C# comparison checked plate dimensions, fastener counts and the complete triangle sets before and after nesting, rounded to 0.001 mm. This comparison checks the Revit assembly, independently of RVT mesh coverage. The per-model coverage CSV still reports the connection as missing.

In the browser, open Joint.rvt alone for the offline result. To include steel detail, select Joint.rvt and JointFine.jsonl together. For the individual plates and bolt group, use Steel.rvt with Fine.jsonl. Reference meshes must match the category, element ID and unique ID. Use a fresh export after edits because unchanged identifiers do not establish revision identity. Existing decoded meshes are never replaced. The viewer identifies reference geometry and parameters. Raw files stay local.

## Systems and categories

The [initial atlas](../atlas/README.md) left 38 model categories without a separate drawing. Systems.rvt and Outline.rfa supply API records in 26 of these categories, including types and metadata. The import belongs to the standalone family. The conduit type without fittings creates a run. The same test with fittings left the run ID invalid. The reader measures the run through its member.

The project comparison matched all 7,661 category IDs, 3,052 non-null custom family parameter values and 10 triangle-bearing records. Two API records reported errors, a detail arc and a Copy/Monitor settings element. The validator also checks 89 names, 40 reinforcement boundary segments, the CAD polyline, area, wire endpoints and selected parameters including reinforcement volume, bar spacing and circuit load name. Reinforcement lines represent boundaries. Individual swept bars were not verified. The wire is drawn as a control polygon.

Twelve categories still lack a matching API record in these files.

- Revit classified masking and filled regions under Detail Items. The curtain grid line belongs to Curtain Wall Grids. Each is drawn under its actual category.
- The analysis test created a spatial field manager and two samples. The C# element collector returned no separate Analysis Results record.
- No local fabrication configuration was available for containment, pipework, ductwork or hangers.
- Point Clouds, Data Exchanges, Routing Preferences and Switch System remain unverified.

## Reproduce

Use the [native extractor](../../native/README.md), Revit 2026 with Steel Connections, pyRevit and the English metric content. Start from the repository root with fresh output directories. Both generators run in separate pyRevit sessions. The detailed geometry export uses an explicit Fine 3D view. Setting only the detail level returned empty steel geometry here.

~~~powershell
& ./native/build.ps1
foreach ($variant in "six","four") {
    $env:STEEL_VARIANT = $variant
    $env:REVIT_FIXTURES = "$PWD/output/$variant"
    New-Item -ItemType Directory $env:REVIT_FIXTURES
    pyrevit run "$PWD/tools/revit/generate_steel.py" --revit=2026
    python reader.py "$env:REVIT_FIXTURES/Joint.rvt" "$env:REVIT_FIXTURES/final"
}
$env:REVIT_FIXTURES = "$PWD/output/systems"
New-Item -ItemType Directory $env:REVIT_FIXTURES
pyrevit run "$PWD/tools/revit/generate_systems.py" --revit=2026
python reader.py output/systems/Systems.rvt output/systems/final
python reader.py output/systems/Outline.rfa output/systems/rfa2
python -m tools.validation.validate_systems output/six output/four output/systems
python -m tools.gallery.build_systems output/six output/four output/systems
~~~

Review the generated category table and examples before publishing. The gallery builder expects these specific fixtures. The model files, exported records and logs are excluded from the public demos.
