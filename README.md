# Revit Records

**Open a Revit project or family in your browser.** Explore a building in 3D, select a wall to check its properties, or find a drawing in a set of sheets. You can start with a sample in seconds. No Revit installation, account or coding experience required.

### [Open the free viewer →](https://userdevtec.github.io/revit-records/) &nbsp; · &nbsp; [Try a four-storey house](https://userdevtec.github.io/revit-records/four-storey-house/) &nbsp; · &nbsp; [Browse all examples](https://userdevtec.github.io/revit-records/examples/)

[![Revit Records browser viewer. Open a file or try a sample.](site/preview.png)](https://userdevtec.github.io/revit-records/)

## Open your first model

1. **Choose a file.** Go to [Revit Records](https://userdevtec.github.io/revit-records/) and select **Open a file**. An **RVT** is a whole project. An **RFA** is a reusable component, such as a door or window.
2. **Look around.** Drag to rotate and scroll to zoom. Select a wall, door or floor to read its properties. Use **Fit** if you lose sight of the model.
3. **Find a drawing.** In a project, open **Project Browser** to look for floor plans, sheets and schedules. A schedule is a table of items in the project, such as a list of walls and their lengths.
4. **Compare family types.** [Open the sample family](https://userdevtec.github.io/revit-records/reference-planes/) and choose **Family explorer** in the model browser. Select **LabDepth** to see how the depth changes from 600 mm to 1,030 mm. Follow **LabDouble** to see the formula, or select **Isolate in 3D** to find the extrusion.
5. **Find a setting.** In the properties pane, open **Family structure → Built-in parameters** to search for a setting such as `Text Size`, a font name or an element ID. **View settings** includes scale, detail level and cropping. **Materials** includes transparency and IFC export settings.

### Try a different size

[Open the family preview](https://userdevtec.github.io/revit-records/reference-planes/). Under **3D preview**, select **Standard** to see the extrusion shrink. Enter **835** for **LabDepth** and select **Update 3D**. Open **Calculated values** to see **LabDouble** change to **1,670 mm**. **Restore** brings back the original shape.

Open the [mounting plate](https://userdevtec.github.io/revit-records/parametric-plate/). The dashed circle passes through the four bolt centres. Drag either end of **Bolt circle gauge** to change the diameter. Under **Drag changes**, switch from **Horizontal spacing** to **Vertical spacing**. The holes now move in the other direction. The browser solves the diagonal formula as you drag.

Select **Bolt centre line**, choose **Thickness** and pull the line upwards. Its ends stay attached to the top face. This synthetic example runs without uploading a file.

Choose **Outside span · right** in the reference menu. Select **Hole diameter** to resize the corner holes with their centres fixed, or **Horizontal spacing** to move their centres while keeping the diameter. Select the plate to inspect the resulting openings. Choose **Solid blank** to remove the holes.

### Find a second position

Open [Two arm positions](https://userdevtec.github.io/revit-records/multiple-solutions/). The pin hole sits on a blue plane at **415 mm**. Choose **150°** under **Same plane position**. The arm swings to the other side while the hole stays on the plane. Choose **Undo solution** to go back to **30°**.

Drag the plane to find a different pair of angles. Switch to **Pin Y** to hold the other coordinate fixed. On supported families the viewer checks the selected plane or line endpoint and offers alternative inputs that also fit the geometry. A bounded search can miss solutions.

### Follow a dimension through a family

Open the [line-based rail](https://userdevtec.github.io/revit-records/reference-dimensions/), a small family created in Revit. Set **Length** to **1640 mm** and click **Update 3D**. The orange reference line grows and the right plane moves. Click the blue length label to inspect the two references, the saved value and your edited value.

Turn on **Family references** and drag the blue arrow on the rail’s right plane or the end of the orange line. Watch the length, end plane and rail change together. Try a side plane to change both halves of the width. Hold **Shift** for finer steps, press **Esc** during a drag to cancel, or choose **Undo drag** afterwards. Choose **Restore** to return to the saved shape.

Use the reference menu to pick one plane or line if several overlap. References marked **◆** offer a choice of inputs. Click the edge to inspect linked values. The dashed frame fits the model. The **Reference traces** scope shows the saved trace extents. Hold **Shift** before starting a linear drag for ten times finer movement. Switch to **Plan** for a horizontal rotation or **Front** for a height.

Try the [adjustable support](https://userdevtec.github.io/revit-records/adjustable-support/). Switch from **Short** to **Tall**, then enter **3400 mm** for **Height** and select **Update 3D**. The post stretches, the top plate follows and the rail gains another pair of parts. This example uses a synthetic model. [See how the reader performed on real assemblies](docs/validation.md#nested-steel-supports).

Try the [rotating arm](https://userdevtec.github.io/revit-records/rotating-reference-line/) to see how an angular dimension drives a nested part. In this synthetic example, drag either orange arrow around the fixed pivot or use the angle slider.

The preview runs locally. Supported families can change size, rebuild curved sections and through holes, move nested parts, switch visibility and repeat components. Only recognized relationships update. Other shapes, source properties and reference traces can stay as saved. Edits are temporary and leave the RFA unchanged. See [what we compared with Revit](docs/validation.md#parametric-3d-previews).

In your own RFA, try **Different values** in **Family explorer** to compare two saved types. Use **Preview A** or **Preview B** when available. **Dimensions** shows measured references, labels and locks. Search by a shared parameter's GUID to check its identity across files. **Export JSON** saves the decoded source data locally and can include private names and values.

No file handy? [Open the house](https://userdevtec.github.io/revit-records/four-storey-house/), turn **Levels** on and off, then select a window. The original model stays unchanged.

## What would you like to check?

| Your question | Interactive example |
| --- | --- |
| Which walls are being demolished? | [Choose a phase and filter by status](https://userdevtec.github.io/revit-records/phases-worksets/) |
| Why does a wall disappear in another view? | [Switch between views with different workset settings](https://userdevtec.github.io/revit-records/coordination/) |
| What is inside this wall? | [Inspect materials and cut through the layers](https://userdevtec.github.io/revit-records/material-finishes/) |
| Where are the dimensions on this detail? | [Open a window sill drawing](https://userdevtec.github.io/revit-records/construction-details/d02-window-sill/) |
| How long are the walls? | [Read a wall schedule](https://userdevtec.github.io/revit-records/drawing-set/schedules/wall-lengths/) |
| How are components connected? | [Inspect nested families](https://userdevtec.github.io/revit-records/nested-families/) or [look at a steel joint](https://userdevtec.github.io/revit-records/steel-joints/) |

## Files, privacy and sharing

- **Your model stays on your device.** The website loads the reader into your browser and opens the file locally. Reloading the tab closes the model.
- **To share an example**, copy its web address. A link to your own local file will not give someone else access.
- **To keep a copy**, choose **Save page**. The resulting HTML file contains model data. Check for private details, including names and addresses, before sending it to anyone.

## Will my file work?

The reader is experimental and tested primarily with **Revit 2026** files. Use trusted files and a current browser with WebGL 2. A large project may need more memory than the browser has available. Try the [desktop reader](docs/usage.md) if it cannot open.

Geometry, annotations, materials and visibility can differ from Revit. Verify measurements and other critical information in the original project before relying on them.

[Report a problem](https://github.com/UserDevtec/revit-records/issues) with your browser, Revit version and a description of what you expected to see. Please leave private files and identifying screenshots out of public issues.

## Desktop tools and development

<details>
<summary>Run locally or export OBJ, CSV and JSON reports</summary>

From the repository root with Python 3.11, run

```sh
python -m pip install -r requirements.txt
python explorer.py --web
```

For a single report, run `python reader.py building.rvt output/building` with a new output directory. Open `output/building/webgl.html`. Use **Project information** to inspect sheets, views and materials, including in projects without a visible model.

On Windows, install PyInstaller and run `./package.ps1` to build the desktop ZIP. See the [usage guide](docs/usage.md) for output formats and the [Open CAD Studio guide](docs/open-cad-studio.md) for DWG export.

</details>

<details>
<summary>Project structure, testing and validation</summary>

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

</details>

Revit Records is an independent project and is unaffiliated with Autodesk.
