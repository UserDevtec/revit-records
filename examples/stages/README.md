# Phases and worksets

[Open the example](https://userdevtec.github.io/revit-records/phases-worksets/). The six walls come from a synthetic workshared Revit 2026 project. Select New Construction and switch between Existing, Demolished, New and Temporary to see 2, 1, 2 and 1 walls respectively. Show Previous + New leaves four walls. Selecting Interior then leaves one. Status colors are an optional viewer overlay.

The offline reader resolves phase order from the project sequence and looks up workset IDs from the element table in the partition table. The user workset selector isolates a single workset. The project information panel also lists system, view and family worksets. A default Workset1 entry alone does not establish that worksharing is enabled.

The reader writes lifecycle.csv for per-element assignments, worksets.csv for the workset list and project_info.json for phases, phase filters and design options. It does not recreate user ownership, per-view workset visibility, phase material overrides or linked-model phase mappings.

To reproduce the test, set REVIT_FIXTURES to a fresh directory, build the native extractor, then run the following in PowerShell.

```powershell
pyrevit run "$PWD\tools\revit\generate_stages.py" --revit=2026
python reader.py "$env:REVIT_FIXTURES\Stages.rvt" output/StagesCheck
python -m tools.validation.assignments output/StagesCheck "$env:REVIT_FIXTURES\Stages.jsonl"
```

The native export supplies the comparison only. All 2,413 populated workset IDs and the creation and demolition phase pairs on all six walls matched in this test.
