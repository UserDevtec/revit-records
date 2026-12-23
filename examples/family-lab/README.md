# Family lab

[Download the standalone gallery](index.html) with the GitHub download button and open it locally. Select any of the 15 examples. Family pages include an expandable structure table above the 3D view.

## What changes the geometry?

| Sample | Experiment | Observation |
| --- | --- | --- |
| Linked | Associate LabDepth with the extrusion end | Standard is 350 mm tall and Tall is 780 mm tall |
| Detached | Remove the same association before changing type | Both solids stay 350 mm tall |
| Manual | Set LabDouble to 700 and 1560 mm by hand | Values equal the calculated pair in Linked, with no formula marker |
| Triple, Half, Sum, Difference | Change the operator and operand | The decoder reads a binary expression from the family record |
| Seat, Cabinet, Pump | Use furniture, casework and mechanical equipment templates | Each includes a reference plane, a reference line and independent text and length parameters |
| Rack, Bay | Associate one nested text field and leave another local | The nested link identifies its owner and child parameter |
| Baseline, Rotated | Place two types per component with individual values | The second project changes elevation and rotates the instances by 30 degrees |
| Nested | Place two Bay types | LabCode passes from Bay through Rack to Seat. Linked retains its local value |

The synthetic tests use a field called LabDouble across all formula experiments so that changing the field name cannot reveal the operation.

## Reproduce the checks

Use a fresh destination with local Revit 2026, the English metric family templates, pyRevit and the [C# exporter build tools](../../native/README.md).

~~~powershell
./native/build.ps1
$env:REVIT_FIXTURES = "$PWD\fixtures\family-lab"
pyrevit run "$PWD\tools\revit\generate_lab.py" --revit=2026
python -m tools.gallery.build_lab fixtures/family-lab output/lab
python -m tools.gallery.lab_gallery output/lab output/gallery.html
~~~

The generator creates new documents and closes them after saving. Only the generation and independent C# export need Revit. The reader runs offline. See [the recorded totals](totals.json). The 46 reference meshes met the project thresholds for bounding coordinates and summed area. The 184 populated family instance and symbol values use a different denominator from the 102 FamilyManager type values. Do not add them together.

Family checks compare parameter IDs and names, instance or type scope, formulas, links, raw values, and the endpoints of straight reference lines and reference planes. They do not compare plane normals or solve constraints. Unknown expressions and unsupported associations may be missing. A missing link cannot establish whether an association previously existed.
