# Open CAD Studio on Windows

Start one Open CAD Studio session. Use a fresh output directory and a new drawing name.

~~~powershell
python explorer.py --export fixtures/building3/house4.rvt output/house
python explorer.py --cad output/house output/House.dwg
~~~

The packaged RevitRecords.exe accepts the same arguments. Set OPEN_CAD_STUDIO to the executable path for a nonstandard installation. The local MCP bridge creates a new drawing with PolyfaceMesh entities in millimetres on RVT_ category layers. It skips analytical surfaces, linework and candidates without faces. Colours identify categories only. Keep the session available until the save and metadata checks finish.

The REVIT_RECORDS XDATA contains a compact selection of up to 55 text entries per object. The bridge checks the element IDs in the live drawing after saving. Use cad-handles.json to join CAD handles to element IDs and model.json or family_values.csv for the fuller data. A second export from the same directory replaces the handle map. Large individual meshes can exceed the MCP message limit. Interrupted transfers can leave an incomplete drawing open.

Generate a spreadsheet-friendly schedule after CAD export with `python -m revit_records.cad.cad_schedule output/house`. The resulting CAD-schedule.csv joins handles to element IDs and scalar properties. When coverage.csv is available it includes the offline mesh comparison for each element. The reference export is optional.
