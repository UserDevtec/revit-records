# Reading local files

## Local WebGL viewer

[Download one of 15 standalone WebGL examples](../examples/webgl/README.md), or install the dependencies below and run `python explorer.py --web`. On Windows, `./package.ps1` also builds a ZIP. Extract it and double-click `Start-WebGL.cmd`.

Drop a trusted Revit 2026 project or family onto the page. A temporary Python service on this computer reads files up to 2 GiB. Large files may require substantially more memory and temporary disk space. Choose **Save 3D page** to keep an offline HTML copy containing model data. Use **Open file** to return to the start screen and **Stop viewer** to remove temporary reports. The service also closes after an hour without requests.

Filter by category and level, cut the model by height, or select an element to inspect its decoded values and family links. Room volumes and analytical geometry have separate filters. **Bounds only** draws boxes. **Records without geometry** includes metadata for types, views and other elements. Some categories still have only numeric IDs.

Try the [four-storey house](https://userdevtec.github.io/revit-records/four-storey-house/). Search for `Construction Type Id DOOR`, select door **#9240** and expand **Built-in type parameters**. Its type is 850 mm wide and 2,100 mm high. Choose **Type #4180** to inspect the shared type, then **Show instances** to see where it is used. To look up an unused type, switch to **Records without geometry** and search for its type mark. Searches apply within the current scope.

The reader is experimental. It does not yet reproduce every mesh, built-in parameter, family constraint or Revit view. The C# reference is used for testing only.

## Try it in a minute

1. Download the [combined example HTML](../examples/advanced/combined2/index.html) with the GitHub download button. Open it locally in a browser.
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

The CLI and desktop exports automatically pack this run's binary dumps into
`raw-streams.zip` after a full report succeeds. They reopen the archive and
verify every member against its original SHA-256 digest before removing any
loose dumps. Reports, source files and older folders stay in place. Allow
space for both copies during verification. A failed verification can leave
an incomplete ZIP alongside the loose files.

Extract the ZIP into the report folder to use the offsets below. For research
workflows, run `python reader.py building.rvt output/debug --keep-raw`.
The Python API keeps loose files by default. Pass `archive_raw=True` to
`run` to enable cleanup. Temporary web sessions already discard their working
directory and skip archiving.

Open **output/building/index.html** to explore the decoded model. **geometry.obj** uses millimetres and names objects by element ID. It omits missing geometry bounds. **family_values.csv** and **parameter_definitions.csv** appear when supported definitions are present. Join owner IDs to instance or type IDs. Values are in internal units with a separate millimetre field for recognized lengths. **metadata.csv** lists categories, key candidates and bounds. **parameters.csv** is separate PartAtom data when present.

- **project_info.json** contains project properties, views, sheets, materials and other supported RVT records. Select **Project information** in **webgl.html** to inspect **View Templates**, **Visibility/Graphics** and **Project Units**. See [settings examples](../examples/settings/README.md).
- **properties.csv** lists fields by element ID, including available Mark and Comments values.
- **model.json** contains tentative classifications and coordinates. Treat these as research results. Check all quantities in Revit.
- **elements.csv** lists global IDs. These include internal objects. A matched ID says nothing about whether its geometry was decoded.
- **records.csv** gives byte offsets into the corresponding p{partition}_{group}_{kind}.bin files. **blocks.csv** connects the extracted records to layout.bin.
- **streams.csv** lists container streams and hashes. The output folder may contain private model information, history and previews. Keep it local.

Use trusted files only. The reader decompresses data in memory and writes raw streams to disk. Unsupported layouts can fail or yield incomplete results. It does not write or repair Revit files.

### Local family library

Keep each offline RFA report in its own folder under a common directory. Create a JSON file mapping each folder name to a display name, such as `{"01":"Cabinet.rfa","02":"Seat.rfa"}`. Run the following from the repository root.

```sh
python tools/family_library.py output/library names.json
python -m tools.validation.family_structure output/library/01/family_structure.json cabinet.family.json
```

The first command writes a searchable index.html in the library directory. The second compares an individual report with a separate native family export. The checks include names, instance flags, type values, formula text, owner and parameter IDs, and reference endpoints within 0.001 mm. They exclude solid geometry and built-in parameter coverage. Formula displays for whole-millimetre families use the observed tenth-millimetre precision. The viewer also shows the original expression when rounding changes it.

Keep the index, reports and exports private when working with proprietary libraries. The index embeds family names, type names, parameter names and formulas.
