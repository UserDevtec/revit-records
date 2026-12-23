# Revit 2026 example gallery

**[Open the new multi-storey examples](../buildings/README.md)** with hosted doors, windows, stairs, railings and per-element C# comparisons.

[Explore 29 more examples in 3D, including curved walls, openings, nested families and services](../advanced/README.md)

Choose a drawing to open a project. Each preview shows the intended ground plan and front elevation at independent scales. The reports compare Python’s output with geometry supplied to Revit and IDs assigned by its API.

**24 projects · 72 storeys · 309 walls · 72 floors.** All 453 created elements matched, including the floor outline vertices, areas and elevations. The trapezoid has an area of 76 m² inside a 96 m² bounding rectangle.

[Design inputs](designs.json) · [Results by project](summary.json) · [Original four-storey report](block.html)

## Rectangular shells and setbacks

| Project | Project |
|---|---|
| [![Micro Cabin](micro-cabin/plan.svg)](micro-cabin/)<br>**[Micro Cabin](micro-cabin/)** · 6/6 matched | [![Long Gallery](long-gallery/plan.svg)](long-gallery/)<br>**[Long Gallery](long-gallery/)** · 6/6 matched |
| [![Square Pavilion](square-pavilion/plan.svg)](square-pavilion/)<br>**[Square Pavilion](square-pavilion/)** · 6/6 matched | [![Warehouse](warehouse/plan.svg)](warehouse/)<br>**[Warehouse](warehouse/)** · 6/6 matched |
| [![Narrow House](narrow-house/plan.svg)](narrow-house/)<br>**[Narrow House](narrow-house/)** · 18/18 matched | [![Double Height](double-height/plan.svg)](double-height/)<br>**[Double Height](double-height/)** · 12/12 matched |
| [![Garden Terrace](garden-terrace/plan.svg)](garden-terrace/)<br>**[Garden Terrace](garden-terrace/)** · 12/12 matched | [![Cantilever](cantilever/plan.svg)](cantilever/)<br>**[Cantilever](cantilever/)** · 12/12 matched |
| [![Stepped Pyramid](stepped-pyramid/plan.svg)](stepped-pyramid/)<br>**[Stepped Pyramid](stepped-pyramid/)** · 30/30 matched | [![Alternating Wings](alternating-wings/plan.svg)](alternating-wings/)<br>**[Alternating Wings](alternating-wings/)** · 36/36 matched |
| [![Podium Tower](podium-tower/plan.svg)](podium-tower/)<br>**[Podium Tower](podium-tower/)** · 48/48 matched | [![Slender Tower](slender-tower/plan.svg)](slender-tower/)<br>**[Slender Tower](slender-tower/)** · 72/72 matched |
| [![Split Heights](split-heights/plan.svg)](split-heights/)<br>**[Split Heights](split-heights/)** · 30/30 matched | [![Tapered Depth](tapered-depth/plan.svg)](tapered-depth/)<br>**[Tapered Depth](tapered-depth/)** · 36/36 matched |
| [![Millimetre Grid](millimetre-grid/plan.svg)](millimetre-grid/)<br>**[Millimetre Grid](millimetre-grid/)** · 12/12 matched | [![Stepped Width](stepped-width/plan.svg)](stepped-width/)<br>**[Stepped Width](stepped-width/)** · 42/42 matched |

## Polygonal and rotated floors

| Project | Project |
|---|---|
| [![L Plan](l-plan/plan.svg)](l-plan/)<br>**[L Plan](l-plan/)** · 8/8 matched | [![U Plan](u-plan/plan.svg)](u-plan/)<br>**[U Plan](u-plan/)** · 10/10 matched |
| [![T Plan](t-plan/plan.svg)](t-plan/)<br>**[T Plan](t-plan/)** · 10/10 matched | [![Cross Plan](cross-plan/plan.svg)](cross-plan/)<br>**[Cross Plan](cross-plan/)** · 14/14 matched |
| [![Trapezoid](trapezoid/plan.svg)](trapezoid/)<br>**[Trapezoid](trapezoid/)** · 6/6 matched | [![Chamfered](chamfered/plan.svg)](chamfered/)<br>**[Chamfered](chamfered/)** · 10/10 matched |
| [![Triangle](triangle/plan.svg)](triangle/)<br>**[Triangle](triangle/)** · 5/5 matched | [![Rotated Square](rotated-square/plan.svg)](rotated-square/)<br>**[Rotated Square](rotated-square/)** · 6/6 matched |

## Reading an example

Each folder includes a reference drawing, the design and created IDs in `reference.json`, the independent decoder output in `model.json` and a standalone `report.html` to download and open locally. Checks count only deliberately created elements. Revit also creates a default level. The drawings are schematic and omit wall thickness.

## Generate the actual RVT files

Run the following from the repository root in PowerShell with Python 3.11, pyRevit and Revit 2026. Choose an unused directory. The first script creates 24 native projects in a separate Revit session. The last command rewrites the individual example folders and summary. Review changes to the counts above if the reader changes.

~~~powershell
python -m pip install -r requirements.txt
$env:REVIT_FIXTURES = "$PWD\fixtures\gallery"
pyrevit run "$PWD\tools\revit\generate_examples.py" --revit=2026
python -m tools.gallery.gallery fixtures/gallery
~~~

The native files stay local because Revit embeds machine-specific paths and author metadata. The public examples contain only generated geometry, numeric IDs, reader statistics and checks.
