"""Build a self-contained WebGL page using only the offline report."""

from pathlib import Path
from revit_records.reports import TEMPLATE_DIR
import csv, json, sys
from revit_records.decode.relations import CATEGORIES


def dump(data):
    return json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")


def family_properties(folder, tags):
    """Keep non-material fields available for owners without a display mesh."""
    path = folder / "builtin_values.csv"
    if not path.exists():
        return [], []
    views = {}
    owners = {}
    kinds = {
        "750e": "Reference plane",
        "8604": "View type",
        "be00": "Dimension",
        "e709": "Level",
        "ae00": "Dimension",
        "0c0a": "Linear dimension",
        "360d": "Radial dimension",
        "bd00": "Spot dimension",
        "180a": "Load case",
        "1e0a": "Load nature",
        "0f10": "Structural connection",
        "e607": "Family type",
        "6e08": "Free form",
        "c507": "Family instance",
    }
    with path.open(encoding="utf-8-sig", newline="") as src:
        for r in csv.DictReader(src):
            key = int(r["owner_id"])
            if tags.get(key) in ("a30a", "d402", "7b11", "180f"):
                continue
            pid = int(r["parameter_id"])
            if pid in (-1140362, -1140363, -1013201):
                continue
            owners.setdefault(key, {})[pid] = (r["name"], r["value_internal"])
    records = []
    for key, entries in owners.items():
        values = {pid: val for pid, (_, val) in entries.items()}
        if -1005199 in values:
            views[key] = values
        title = next(
            (
                values[p]
                for p in (-1005112, -1002001, -1008000, -1015250, -1015254)
                if values.get(p)
            ),
            None,
        )
        kind = values.get(-1002002) or kinds.get(tags.get(key))
        if title == "???" or not (title or kind):
            continue
        name = " · ".join(dict.fromkeys(t for t in (kind, title) if t))
        records.append(
            dict(
                id=key,
                name=name,
                fields=[[pid, *item] for pid, item in entries.items()],
            )
        )
    return records, [
        dict(
            id=k,
            name=v[-1005112],
            title=v.get(-1005114),
            scale=v.get(-1005151),
            detail=v.get(-1011002),
            template=v[-1005199],
            scope=v.get(-1012202),
            type=v.get(-1002000),
            crop=v.get(-1005090),
            crop_visible=v.get(-1005091),
            hidden_lines=v.get(-1154613),
            display_model=v.get(-1005161),
        )
        for k, v in views.items()
        if -1005199 in v and -1005112 in v and v[-1005112] != "???"
    ]


def catalog_page(folder, name):
    """Offer the embedded type catalog when the binary layout is unsupported."""
    from html import escape
    from base64 import b64encode

    with (folder / "parameters.csv").open(encoding="utf-8-sig") as file:
        rows = list(csv.reader(file))
    if len(rows) < 2:
        return False
    html = [
        "<!doctype html><html lang=en><meta charset=utf-8><title>Family catalog</title>",
        "<style>body{font:16px system-ui;color:#153646;margin:4vw}table{border-collapse:collapse}td,th{padding:8px;text-align:left;border-bottom:1px solid #ccd}th{background:#e2f5ef;position:sticky;top:0}img{max-width:320px}</style>",
        "<h1>"
        + escape(name)
        + "</h1><p>Family catalog only. This file layout has no supported 3D geometry. Values come from the embedded PartAtom catalog.</p>",
    ]
    preview = folder / "preview.png"
    if preview.exists():
        html.append(
            '<img alt="Embedded preview" src="data:image/png;base64,'
            + b64encode(preview.read_bytes()).decode()
            + '">'
        )
    html.append("<table>")
    for n, row in enumerate(rows):
        tag = "th" if n == 0 else "td"
        html.append(
            "<tr>" + "".join(f"<{tag}>{escape(x)}</{tag}>" for x in row) + "</tr>"
        )
    html.append("</table></html>")
    for page in ("index.html", "webgl.html"):
        (folder / page).write_text("".join(html), encoding="utf8")
    return True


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
    stages = {}
    if (folder / "lifecycle.csv").exists():
        with (folder / "lifecycle.csv").open(encoding="utf-8-sig", newline="") as file:
            for r in csv.DictReader(file):
                stages[int(r["id"])] = [
                    int(r[k]) if r[k] else None for k in
                    ("workset_id", "phase_created_id", "phase_demolished_id", "design_option_id")
                ]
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
                    *stages.get(i, []),
                ]
            )
    fam = folder / "family_structure.json"
    project = folder / "project_info.json"
    drafting = folder / "drafting.json"
    drawings = {}
    if drafting.exists():
        from revit_records.reports.drafting import drawing

        for view in json.loads(drafting.read_text(encoding="utf8")):
            drawings[view["id"]] = dict(
                svg=drawing(view), unsupported=len(view["unsupported"])
            )
    records, views = family_properties(folder, tags) if fam.exists() else ([], [])
    meta = dict(
        family_views=views,
        family_records=records,
        materials=json.loads((folder / "materials.json").read_text(encoding="utf8"))
        if (folder / "materials.json").exists() else [],
        drawings=drawings,
        project=(
            json.loads(project.read_text(encoding="utf8")) if project.exists() else None
        ),
        name=name,
        categories=CATEGORIES,
        inventory=inventory,
        family=json.loads(fam.read_text(encoding="utf8")) if fam.exists() else None,
    )
    template = (TEMPLATE_DIR / "webgl.html").read_text(encoding="utf8")
    if meta["family"]:
        template = template.replace(
            "/*__FAMILY_ENGINE__*/",
            (TEMPLATE_DIR / "family_preview.js").read_text(encoding="utf8"),
        )
    (folder / "webgl.html").write_text(
        template.replace("__SCENE__", data).replace("__INFO__", dump(meta), 1),
        encoding="utf8",
    )


if __name__ == "__main__":
    render(Path(sys.argv[1]), sys.argv[2])
