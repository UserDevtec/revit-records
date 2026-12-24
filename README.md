# Revit Records

Read geometry, parameters and project information from trusted Revit 2026 RVT and RFA files. The offline reader runs without Revit and produces interactive HTML, OBJ, CSV and JSON reports.

**[Open the browser viewer](https://userdevtec.github.io/revit-records/)** · [Steel joints](https://userdevtec.github.io/revit-records/steel-joints/) · [3D category atlas](https://userdevtec.github.io/revit-records/atlas/) · [Explore sample models](examples/README.md) · [Read a file locally](docs/usage.md)

The browser processes files on your device. Large models may exceed browser memory. Exported reports can contain project addresses, author names and other private data.

Try [wall materials](https://userdevtec.github.io/revit-records/material-finishes/) and [family detail levels](https://userdevtec.github.io/revit-records/family-detail-levels/). The [material study](examples/finishes/README.md) explains the display modes and validation limits.

![Curved wall, rectangular wall opening, slab voids and a rotated nested family](examples/advanced/preview.png)

## Quick start

From the repository root with Python 3.11, run

```sh
python -m pip install -r requirements.txt
python explorer.py --web
```

For a single report, run `python reader.py building.rvt output/building` with a new output directory. Open `output/building/webgl.html`. Use **Project information** to inspect sheets, views and materials, including in projects without a visible model.

On Windows, install PyInstaller and run `./package.ps1` to build the desktop ZIP. See the [usage guide](docs/usage.md) for output formats and the [Open CAD Studio guide](docs/open-cad-studio.md) for DWG export.

Try [the four-view example](https://userdevtec.github.io/revit-records/view-filters/). Switch **View graphics** to compare category, filter and individual overrides. [Reproduce the C# checks](examples/filters/README.md).

## Repository map

| Directory | Contents |
| --- | --- |
| [revit_records](revit_records/) | Offline reader, geometry, HTML reports, desktop viewer and CAD integration |
| [site](site/README.md) | Browser worker, site assets and GitHub Pages build |
| [examples](examples/README.md) | Synthetic models grouped by the features they demonstrate |
| [docs](docs/README.md) | Usage, architecture, [binary format notes](docs/FORMAT.md) and validation |
| [tests](tests/) | Automated tests that run without Revit |
| [native](native/README.md) | Optional C# reference extractor and pyRevit bridge |
| [tools](tools/README.md) | Revit generators, comparisons, gallery builders and Ghidra scripts |
| [packaging/windows](packaging/windows/) | Windows launcher bundled with the desktop app |

## Development

Run `python -m unittest discover` from the repository root. See the [architecture guide](docs/architecture.md) for module boundaries and the [validation guide](docs/validation.md) for comparisons against C#.

This is an experimental reader. Geometry, visibility, parameters and constraints can be incomplete. Compare critical values with Revit. Keep private models, exports and generated reports outside version control.
