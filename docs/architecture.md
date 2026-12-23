# Architecture and migration

The command line, desktop app and browser worker share [one offline reader](../revit_records/reader.py). It accepts a source file and a new report directory. Revit and the C# extractor run separately to produce independent references.

```mermaid
flowchart LR
    CLI[Command line] --> Reader
    Desktop --> Reader
    Browser[Browser worker] --> Reader
    Reader --> Decode[Records and relationships]
    Decode --> Geometry
    Geometry --> Reports
    Reports --> Viewer[HTML viewer]
    Reports --> CAD[Open CAD Studio]
    Reports --> Validation
    Revit --> Extractor[C# reference]
    Extractor --> Validation
```

## Where to make changes

- [decode](../revit_records/decode/) interprets binary fields, family definitions and project information. Start in `relations.py` for element links.
- [geometry](../revit_records/geometry/) contains primitives, profiles, surfaces, stairs, meshes and shared measurements. Keep reference data out of reconstruction code.
- [reports](../revit_records/reports/) builds model data and self-contained HTML. Edit the source [templates](../revit_records/reports/templates/) here. Generated examples are snapshots.
- [desktop](../revit_records/desktop/) provides the file picker and local web server. [cad](../revit_records/cad/) consumes completed reports.
- [site/build.py](../site/build.py) bundles only the reader, decoding, geometry and report modules, their two templates, the CLI entry point and olefile. Keep development tools out of these directories.
- [tests](../tests/) contains small reproducible cases. Add a regression test with each new decoding rule. Record the observed version and unresolved cases in [FORMAT.md](FORMAT.md).

## Updating scripts

Run commands from the repository root. The public commands `python reader.py`, `python explorer.py` and `./package.ps1` retain their arguments. Internal modules now have package names.

| Previous use | Current use |
| --- | --- |
| `from reader import run` | Still supported, or use `from revit_records.reader import run` |
| `from geometry import mm` | `from revit_records.geometry.primitives import mm` |
| `python project_coverage.py` | `python -m tools.validation.project_coverage` |
| `python gallery.py` | `python -m tools.gallery.gallery` |
| `python cad_schedule.py` | `python -m revit_records.cad.cad_schedule` |
| `generate_complex.py` | [tools/revit/generate_complex.py](../tools/revit/generate_complex.py) |
| `examples/designs.json` | [examples/basic/designs.json](../examples/basic/designs.json) |

Keep generated test documents under `fixtures/` and temporary reports, site builds and binaries under `output/`. Both directories are ignored by Git. Only publish reviewed synthetic examples.
