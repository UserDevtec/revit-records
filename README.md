# Revit Records

Read an experimental subset of Revit 2026 files with Python. Open the resulting HTML report locally, examine element candidates in JSON, or trace an ID back to its binary records. Reading works without Revit or Ghidra.

**[Browse 24 generated Revit projects](examples/README.md)** with reference drawings, JSON and downloadable reports. The gallery covers setbacks, varying heights, rotated walls and eight unresolved floor profiles.

[Four-storey example data](examples/block.json) Â· [Download the example report](examples/block.html) Â· [Binary format notes](FORMAT.md)

## Read a trusted local file

Use Python 3.11 and a fresh output directory.

~~~sh
python -m pip install -r requirements.txt
python reader.py building.rvt output/building
~~~

Open **output/building/index.html** in a browser. Each detected storey shows wall centre lines, estimated floor bounds and dimensions in millimetres. An empty plan means no supported shapes matched. For families, run the same command with an RFA file and look for parameters.csv when PartAtom is available.

- **model.json** contains tentative classifications and coordinates. Treat these as research results. Check all quantities in Revit.
- **elements.csv** lists global IDs. These include internal objects. A matched ID says nothing about whether its geometry was decoded.
- **records.csv** gives byte offsets into the corresponding p{partition}_{group}_{kind}.bin files. **blocks.csv** connects the extracted records to layout.bin.
- **streams.csv** lists container streams and hashes. The output folder may contain private model information, history and previews. Keep it local.

Use trusted files only. The reader decompresses data in memory and writes raw streams to disk. Unsupported layouts can fail or yield incomplete results. It does not write or repair Revit files.

## Evidence and limits

Four fresh metric projects generated with Revit 2026 passed the reference checks below. Each storey adds one level, four straight walls and a rectangular floor. A default level is also present. The fourth design was tested after choosing the offsets.

| Project | Storeys | Footprint (mm) | Height per storey (mm) | Global IDs matched | Created elements checked |
|---|---:|---|---:|---:|---:|
| Studio | 1 | 6200 Ã— 4300 | 2850 | 2443 / 2443 | 6 |
| Duplex | 2 | 9500 Ã— 7200 | 3200 | 2460 / 2460 | 12 |
| Tower | 3 | 12800 Ã— 8100 | 3650 | 2477 / 2477 | 18 |
| Block | 4 | 7375 Ã— 5160 | 3075 | 2494 / 2494 | 24 |

The reference checks compare IDs from the creation API and intended design dimensions with decoded level links, elevations, wall endpoints, heights and rectangular areas. All four buildings share a construction pattern. Expect unrelated layouts, openings, curved walls, moved origins, complex slabs, different templates or versions to break these assumptions. Floor bounds do not establish the floor profile or net area. There is no general decoder for doors, windows, MEP, constraints or arbitrary solids.

## Reproduce the checks

On Windows with Revit 2026 and pyRevit installed, run the generator in a separate pyRevit batch session. Choose a new directory. The generator creates and saves four projects and their JSON reference lists. The Python reader never consumes those lists.

~~~powershell
$env:REVIT_FIXTURES = "$PWD\fixtures"
pyrevit run "$PWD\generate.py" --revit=2026
python validate.py fixtures
~~~

To contribute evidence, vary one feature at a time and report the Revit build, intended dimensions, observed record tags and failed checks. Avoid posting raw client files or unsanitized extraction folders.
