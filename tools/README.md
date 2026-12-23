# Research and validation tools

Run commands from the repository root. The [offline reader](../revit_records/) runs independently of these tools.

| Directory | Purpose |
| --- | --- |
| [revit](revit/) | Create synthetic models in a separate pyRevit session. Use a fresh REVIT_FIXTURES directory. |
| [validation](validation/) | Compare reports with local reference data. See [validation](../docs/validation.md). |
| [gallery](gallery/) | Build example reports. Some commands rewrite files under [examples](../examples/README.md). |
| [ghidra](ghidra/) | Inspect layout data using [RfaLayout.java](ghidra/RfaLayout.java). See [binary format notes](../docs/FORMAT.md). |

## Project information example

On Windows with Revit 2026 and pyRevit, choose new fixture and output paths. The generation step creates Blank, Harbour and North. The reader needs only the RVT files. The final comparison uses the separate C# exports.

```powershell
./native/build.ps1
$env:REVIT_FIXTURES = "$PWD\fixtures\project-info"
New-Item -ItemType Directory -Path $env:REVIT_FIXTURES
pyrevit run "$PWD\tools\revit\generate_project_info.py" --revit=2026
foreach ($name in 'Blank','Harbour','North') {
    python reader.py "fixtures/project-info/$name.rvt" "output/project-info/$name"
}
python -m tools.validation.validate_project_info fixtures/project-info output/project-info
```

See the [family lab](../examples/family-lab/README.md) and [building examples](../examples/buildings/README.md) for additional experiments.
