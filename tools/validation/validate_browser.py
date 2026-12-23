"""Compare drawing registers from a reader report with independent API values."""

from pathlib import Path
import math, json, sys


def validate(folder, reference):
    p = json.loads((folder / "project_info.json").read_text(encoding="utf8"))
    api = json.loads(reference.read_text(encoding="utf-8-sig"))
    allviews = {v["id"]: v for k in ("views", "templates", "sheets") for v in p[k]}
    tables = {v["id"]: v for v in p["schedules"]}
    ports = {v["id"]: v for v in p["viewports"]}
    placements = {v["id"]: v for v in p["schedule_placements"]}

    def check(value, context):
        if not value:
            raise ValueError(context)

    check(set(allviews) == {v["id"] for v in api["views"]}, "view IDs")
    check(
        set(tables) == {v["id"] for v in api["views"] if v["schedule"]}, "schedule IDs"
    )
    check(set(ports) == {v["id"] for v in api["ports"]}, "viewport IDs")
    check(set(placements) == {v["id"] for v in api["tables"]}, "schedule placement IDs")
    nrows = ncells = origins = 0
    for v in api["views"]:
        x = allviews[v["id"]]
        check(
            all(x.get(k) == v[k] for k in ("name", "scale", "number"))
            and bool(x.get("is_template")) == v["template"],
            (x["id"], x["name"]),
        )
        if not v["schedule"]:
            continue
        d = v["schedule"]
        table = tables[v["id"]]
        check(
            all(table[k] == d[k] for k in ("sorting", "category", "itemized")),
            v["name"],
        )
        check(len(d["fields"]) == len(table["fields"]), v["id"])
        for a, b in zip(table["fields"], d["fields"]):
            check(
                all(a[k] == b[k] for k in ("parameter", "id", "title", "hidden"))
                and abs(a["width"] - b["width"]) < 0.001,
                (a, b),
            )
        check(table["columns"] == d["rows"][0], table["name"])
        check(not any(d["rows"][1]), "Expected a blank separator")
        check(
            table["rows"] == d["rows"][2:],
            (table["name"], table["rows"], d["rows"][2:]),
        )
        nrows += len(table["rows"])
        ncells += sum(map(len, table["rows"]))
    for v in api["ports"]:
        x = ports[v["id"]]
        check(
            (x["sheet_id"], x["view_id"], x["detail_number"])
            == (v["sheet"], v["view"], v["number"]),
            v,
        )
        if v.get("origin"):
            check(math.dist(v["origin"], x["origin_mm"]) < 0.001, v)
            origins += 1
    for v in api["tables"]:
        x = placements[v["id"]]
        check(
            x["sheet_id"] == v["sheet"]
            and x["schedule_id"] == v["schedule"]
            and math.dist(v["point"], x["point_mm"]) < 0.001,
            v,
        )
    results = dict(
        view_records_including_sheets=len(allviews),
        sheets=len(p["sheets"]),
        viewports=len(ports),
        projection_origins=origins,
        schedules=len(tables),
        schedule_placements=len(placements),
        fields=sum(len(t["fields"]) for t in tables.values()),
        data_rows=nrows,
        data_cells=ncells,
    )
    (folder / "browser-comparison.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8"
    )
    print(results)


if __name__ == "__main__":
    validate(*map(Path, sys.argv[1:]))
