"""Generate real directory indexes for GitHub Pages, including project subpaths."""

import hashlib
from pathlib import Path
from runpy import run_path
from html import escape
import json
import re
import unicodedata

DEMOS = {
    "house": "four-storey-house",
    "Finishes": "material-finishes",
    "DetailLevels": "family-detail-levels",
    "Steel": "steel-joints",
    "Systems": "systems",
    "Atlas": "atlas",
    "Details": "construction-details",
    "DrawingSet": "drawing-set",
    "Filters": "view-filters",
    "Stages": "phases-worksets",
    "Coordination": "coordination",
    "Nested": "nested-families",
    "Bay": "reference-planes",
    "Plate": "parametric-plate",
    "Rail": "reference-dimensions",
    "Pivot": "rotating-reference-line",
    "Reach": "multiple-solutions",
    "Support": "adjustable-support",
}


def slug(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    result = re.sub("[^a-z0-9]+", "-", text.lower()).strip("-")
    if not result:
        raise ValueError(name)
    return result


def build_routes(out):
    index = (out / "index.html").read_text(encoding="utf8")
    routes = {}
    notes = {}

    def add(path, demo, section="", title=""):
        if path in routes:
            raise ValueError(f"Duplicate URL {path}")
        routes[path] = [demo, section, title]

    for demo, path in DEMOS.items():
        add(path, demo)
        index = index.replace(
            f'<a data-demo="{demo}">', f'<a data-demo="{demo}" href="{path}/">'
        )
        file = out / (demo + ".html")
        page = file.read_text(encoding="utf8")
        info = json.loads(page.split('id="info">', 1)[1].split("</script>", 1)[0])
        if demo == "Atlas":
            sections = ["All", *dict.fromkeys(c["section"] for c in info["catalog"])]
            for section in sections:
                add(path + "/" + slug(section), demo, section)
            for card in info["catalog"]:
                section, title = card["section"], card["title"]
                notes[path + "/" + slug(section) + "/" + slug(title)] = card.get(
                    "note", ""
                )
                add(
                    path + "/" + slug(section) + "/" + slug(title), demo, section, title
                )
        if demo == "DrawingSet":
            for section in ("Views", "Sheets", "Schedules"):
                add(path + "/" + slug(section), demo, section)
            for sheet in info["project"]["sheets"]:
                add(
                    path + "/sheets/" + slug(sheet["number"]),
                    demo,
                    "Sheets",
                    sheet["number"],
                )
            for view in info["project"]["views"]:
                if view.get("record_kind") in (
                    "Plan",
                    "Drafting",
                    "Section",
                    "3D",
                    "Legend",
                ):
                    title = view["name"] + " · " + str(view["id"])
                    add(path + "/views/" + slug(title), demo, "Views", title)
            for table in info["project"]["schedules"]:
                add(
                    path + "/schedules/" + slug(table["name"]),
                    demo,
                    "Schedules",
                    table["name"],
                )
        if demo == "Details":
            links = "".join(
                f'<a data-detail href="{path}/{slug(title)}/">{escape(title)}</a>'
                for title in info.get("study", {})
            )
            index = index.replace("<!-- detail links -->", links)
        for title in info.get("study", {}):
            add(path + "/" + slug(title), demo, "", title)
            study = info["study"][title]
            if isinstance(study, dict):
                notes[path + "/" + slug(title)] = study.get("note", "")
        if demo in ("Filters", "Coordination"):
            add(path + "/all-geometry", demo, "", "all")
            for view in info["project"]["views"]:
                if view.get("visibility"):
                    name = re.sub(r"^\d+\s+", "", view["name"])
                    add(path + "/" + slug(name), demo, "", str(view["id"]))
        # A legacy direct URL goes to the same shell. Offline downloads stay standalone.
        redirect = f'<script data-legacy>if(self===top && /^https?:$/.test(location.protocol))location.replace("{path}/"+location.search)</script>'
        file.write_text(
            page.replace(
                "</title>",
                '</title><meta name="robots" content="noindex">' + redirect,
                1,
            ),
            encoding="utf8",
        )

    (out / "routes.js").write_text(
        "const routes="
        + json.dumps(routes, ensure_ascii=True, separators=(",", ":"))
        + ";\n",
        encoding="utf8",
    )
    # Version the shell scripts and sample fetches together. A cached app.js
    # from a previous deployment may otherwise ignore the new URL entirely.
    digest = hashlib.sha256()
    for name in ["app.js", "routes.js", *(demo + ".html" for demo in DEMOS)]:
        digest.update((out / name).read_bytes())
    version = digest.hexdigest()[:12]
    for script in ("routes.js", "app.js"):
        index = index.replace(f'src="{script}"', f'src="{script}?v={version}"')
    run_path(str(Path(__file__).with_name("discovery.py")))["render"](
        out, index, routes, notes
    )
    # Preserve bookmarks to the retired plumbing probes in the two test grids.
    for old, grid in [
        ("plumbing-equipment-frame", "families"),
        ("plumbing-equipment-directshape", "directshape"),
    ]:
        folder = out / "atlas/tests" / old
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(
            f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=../{grid}/"><title>Category tests</title><a href="../{grid}/">Open category tests</a>',
            encoding="utf8",
        )
    print(len(routes), "public model routes")
