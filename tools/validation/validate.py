"""Compare the reader to reference rows created by generate.py."""

import json, sys, tempfile
from pathlib import Path
from revit_records.reader import run


def check(folder):
    for name in ("studio", "duplex", "tower", "block"):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            run(folder / (name + ".rvt"), out)
            result = json.loads((out / "model.json").read_text())
            rows = json.loads((folder / (name + ".json")).read_text())
            items = {i["id"]: i for i in result["candidates"]}
            assert result["counts"]["matched_ids"] == result["counts"]["table_ids"] > 0
            assert {k for k, v in items.items() if v["kind"] != "Level"} == {
                r[0] for r in rows if r[1] != "Level"
            }
            for i, t, *args in rows:
                obj = items[i]
                assert obj["kind"] == t, (name, i, obj)
                if t == "Level":
                    level = i
                    z = args[0]
                    assert obj["elevation_mm"] == z
                    walls = []
                elif t == "Wall":
                    assert obj["level"] == level
                    assert [obj["length_mm"], obj["height_mm"]] == args
                    assert obj["start_mm"][2] == z
                    walls.append(obj)
                else:
                    assert obj["level"] == level
                    assert abs(obj["rectangle_m2"] - args[0]) < 1e-6
                    w, d = obj["bounds_mm"]
                    corners = [[0, 0, z], [w, 0, z], [w, d, z], [0, d, z]]
                    assert [wall["start_mm"] for wall in walls] == corners
                    assert [wall["end_mm"] for wall in walls] == corners[1:] + corners[
                        :1
                    ]
            print(name, len(rows), "reference elements verified")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
