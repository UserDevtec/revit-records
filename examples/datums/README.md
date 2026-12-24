# Grids and levels

Open the [four-storey house](https://userdevtec.github.io/revit-records/four-storey-house/). Switch **Grids** and **Levels** independently. **Plan** shows the grid curves. **Front** projects perpendicular axes vertically and shows elevation labels. Select a label for properties. **Project information → Grids & levels** lists the coordinates and elevations in millimetres. Export JSON to retain coordinates and IDs.

The original house has five levels and no grids. A separate Revit copy adds a roof level, seven straight grids and one circular grid. Level 1 and Storey 1 share zero elevation and one label. Both records remain in the register. The C# comparison checked all eight grid curves and six levels. The Snowdon Towers Architectural comparison checked 28 straight grids and 18 project levels. Fourteen nested level records remain in the decoded candidate data.

The reader resolves the horizontal axis from the two basis vectors of a vertical datum surface. The checks cover matching IDs and names, start, middle and end points, curve length, arc center and radius, and stored level elevations within 0.01 mm. Labels and extents in elevation are viewer annotations. View-specific bubble positions, leader edits and multi-segment grid groups are not reproduced.

## Reproduce

Build the native extractor. In a new directory specified by REVIT_FIXTURES, place a copy of the generated house4.rvt named house-copy.rvt. Run tools/revit/generate_datums.py with pyRevit 2026. For a fixture directory of output/datums use

```sh
python reader.py output/datums/SettingOut.rvt output/setting-out
python -m tools.validation.validate_datums output/setting-out output/datums/SettingOut.jsonl
```
