"""Build a self-contained WebGL page using only the offline report."""

from pathlib import Path
import csv, json, sys
from relations import CATEGORIES


def dump(data):
    return json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")


def render(folder, name, data=None):
    if data is None:
        source = (folder / "index.html").read_text(encoding="utf8")
        data = source.split('<script id="data" type="application/json">', 1)[1].split(
            "</script>", 1
        )[0]
    with (folder / "records.csv").open(encoding="utf-8-sig") as file:
        tags = {
            int(r["id"]): r["first_bytes"]
            for r in csv.DictReader(file)
            if r["group"] == "0" and r["kind"] == "102"
        }
    inventory = []
    with (folder / "metadata.csv").open(encoding="utf-8-sig") as file:
        for r in csv.DictReader(file):
            i = int(r["id"])
            inventory.append(
                [
                    i,
                    int(r["category_id"]) if r["category_id"] else None,
                    tags.get(i),
                    json.loads(r["bounds_3d_mm"] or "null"),
                ]
            )
    fam = folder / "family_structure.json"
    meta = dict(
        name=name,
        categories=CATEGORIES,
        inventory=inventory,
        family=json.loads(fam.read_text(encoding="utf8")) if fam.exists() else None,
    )
    template = Path(__file__).with_name("webgl.html").read_text(encoding="utf8")
    (folder / "webgl.html").write_text(
        template.replace("__SCENE__", data).replace("__INFO__", dump(meta), 1),
        encoding="utf8",
    )


if __name__ == "__main__":
    render(Path(sys.argv[1]), sys.argv[2])
