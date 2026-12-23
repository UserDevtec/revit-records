"""Join verified CAD handles to offline fields and optional comparison results."""

import csv, json, sys
from pathlib import Path


def schedule(folder):
    handles = json.loads((folder / "cad-handles.json").read_text(encoding="utf8"))
    model = {
        str(r["id"]): r
        for r in json.loads((folder / "model.json").read_text(encoding="utf8"))[
            "candidates"
        ]
    }
    if len(set(handles.values())) != len(handles):
        raise ValueError("Duplicate CAD handle")
    status = {}
    if (folder / "coverage.csv").is_file():
        with (folder / "coverage.csv").open(encoding="utf-8-sig") as file:
            status = {r["id"]: r["status"] for r in csv.DictReader(file)}
    cols = "category family type_name mark level type_id host phase_created_id phase_demolished_id top_constraint_id length_mm height_mm width_mm rough_width_mm rough_height_mm sill_mm head_height_mm finish frame_material risers treads riser_height_mm tread_depth_mm thickness_mm room_bounding location_line base_extension_mm top_extension_mm estimated_net_area_ft2 estimated_volume_ft3 design_option unique_id ifc_guid geometry_source".split()
    with (folder / "CAD-schedule.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.writer(file)
        writer.writerow(["DWG handle", "Revit ID", "C# mesh comparison", *cols])
        for i, h in handles.items():
            writer.writerow(
                [
                    h,
                    i,
                    status.get(i, "no reference mesh" if status else "unchecked"),
                    *[model[i].get(k) for k in cols],
                ]
            )
    return len(handles)


if __name__ == "__main__":
    print(schedule(Path(sys.argv[1])), "CAD rows")
