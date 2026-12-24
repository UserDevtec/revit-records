# Phases and worksets

[Open the example](https://userdevtec.github.io/revit-records/phases-worksets/). The six walls come from a synthetic workshared Revit 2026 project. Select New Construction and switch between Existing, Demolished, New and Temporary to see 2, 1, 2 and 1 walls respectively. Show Previous + New leaves four walls. Selecting Interior then leaves one. Status colors are an optional viewer overlay.

The offline reader resolves phase order from the project sequence and looks up workset IDs from the element table in the partition table. The user workset selector isolates a single workset. The project information panel also lists system, view and family worksets. A default Workset1 entry alone does not establish that worksharing is enabled.

The reader writes lifecycle.csv for per-element assignments, worksets.csv for the workset list and project_info.json for phases, phase filters and design options.

To reproduce the test, set REVIT_FIXTURES to a fresh directory, build the native extractor, then run the following in PowerShell.

```powershell
pyrevit run "$PWD\tools\revit\generate_stages.py" --revit=2026
python reader.py "$env:REVIT_FIXTURES\Stages.rvt" output/StagesCheck
python -m tools.validation.assignments output/StagesCheck "$env:REVIT_FIXTURES\Stages.jsonl"
```

The native export supplies the comparison only. All 2,413 populated workset IDs and the creation and demolition phase pairs on all six walls matched in this test.

## Coordination

[Open the linked example](https://userdevtec.github.io/revit-records/coordination/). Study 1 explicitly enables the globally hidden workset. Study 3 also hides a second workset. In Project information, open Phases & worksets for projection and cut graphics, linked phase IDs, explicit visibility overrides and global defaults.

The 3D preview uses the projection material color for overridden statuses. The optional status palette takes precedence. The line pattern, color and weight are exposed as properties. Exact linework, cut fills and rendering of linked geometry remain outside this preview. A link mapping preserves its raw target ID. Treat zero as unresolved until the link can be verified.

The new per-view and mapping tables are view_worksets.csv and phase_mappings.csv. The C# reference is only needed for validation.

### Local ownership data

Select a trusted RVT with users.dat and worksetperms.dat from the same backup folder, or add `--ownership path/to/Model_backup` to the desktop reader command. Only the single-user backup layout is supported. Workset GUIDs are checked against the model. The saved workset owner is separate from individual borrowers, creators, last editors and live permissions. Names appear in reports and downloaded HTML. Omit these files before sharing a report. The online example contains no owner data.

### Reproduce

Run native/build.ps1. Set REVIT_FIXTURES to a fresh folder and optionally set REVIT_PARTNER_TEMPLATE to a local project template with different phase names. Run these commands in PowerShell.

```powershell
pyrevit run "$PWD\tools\revit\generate_coordination.py" --revit=2026
foreach ($name in 'Interior','Temporary') {
    python reader.py "$env:REVIT_FIXTURES/$name.rvt" "output/$name-report" --ownership "$env:REVIT_FIXTURES/${name}_backup"
    python -m tools.validation.coordination "output/$name-report" "$env:REVIT_FIXTURES/$name.json"
}
```

Four synthetic hosts across two partner configurations matched all 80 per-view settings, 16 global defaults, 16 workset owner snapshots, 32 projection and cut styles, 12 phase material colors, 96 status rules and eight linked phase pairs. All 20 wall visibility sets also matched the C# collector in Chrome.
