"""Cross-check network membership separately from the geometry of each member."""

import csv
import json
import sys
from pathlib import Path
from tools.gallery.build_atlas import read
from tools.validation.project_coverage import coverage


def validate(folder, reference):
    coverage(folder, reference)
    scene = read(folder / "webgl.html")
    rows = {r["id"]: r for r in scene["candidates"]}
    with (folder / "coverage.csv").open(encoding="utf-8-sig") as file:
        matched = {
            int(r["id"]) for r in csv.DictReader(file) if r["status"] == "matched"
        }
    with reference.open(encoding="utf-8-sig") as file:
        refs = {r["id"]: r for r in map(json.loads, file)}
    groups = {}
    links = []
    for i, ref in refs.items():
        data = ref.get("membership")
        if not data:
            continue
        assert "error" not in data, (i, data)
        if "run" in data and data["run"] > 0:
            groups.setdefault(data["run"], set()).add(i)
        elif data.get("spaces") or data.get("members"):
            groups[i] = set(data.get("spaces") or data["members"])
        elif "equipment" in data:
            groups[i] = set(data["equipment"])
        elif "loads" in data:
            assert set(rows[i]["load_ids"]) == set(data["loads"])
            for child in data["loads"]:
                assert rows[child]["load_set_id"] == i
                links.append((i, child))
        elif "upstream" in data:
            assert sorted(data["upstream"]) == sorted(
                rows[i].get("upstream_ids", [])
            ), i
            for source in data["upstream"]:
                assert i in rows[source]["downstream_ids"]
                links.append((source, i))
        elif "air" in data:
            for field, key in [("air", "air_system_id"), ("hot", "hot_water_loop_id")]:
                assert data[field] == rows[i].get(key, -1)
                if data[field] > 0:
                    links.append((i, data[field]))
    complete = 0
    for i, ids in groups.items():
        assert ids == set(rows[i]["member_ids"]), i
        if ids <= matched and all(str(k) in scene["meshes"] for k in ids):
            complete += 1
        assert not refs[i]["geometry"], i
    assert len(groups) == 13 and len(links) == 8 and complete >= 9
    print(complete, "groups with all geometry matched")
    print(
        len(groups),
        "groups,",
        sum(map(len, groups.values())),
        "member links,",
        len(links),
        "analytical links",
    )


if __name__ == "__main__":
    validate(*map(Path, sys.argv[1:]))
