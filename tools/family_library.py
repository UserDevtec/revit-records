"""Build a standalone search page for a directory of offline family reports."""

import json
from pathlib import Path
import sys
from urllib.parse import quote


def display(v):
    if "boolean" in v:
        return "Yes" if v["boolean"] else "No"
    if "degrees" in v:
        return f'{v["degrees"]}°'
    if "value_mm" in v:
        return f'{v["value_mm"]} mm'
    if v.get("target_name"):
        return " · ".join(filter(None, (v.get("target_family"), v["target_name"])))
    return str(v["value"]) if v["value"] is not None else ""


def build(root, names):
    families = []
    for key, name in sorted(names.items(), key=lambda pair: pair[1].casefold()):
        if not key or Path(key).name != key or key in (".", ".."):
            raise ValueError("Expected a single folder name")
        folder = root / key
        if not (folder / "webgl.html").is_file():
            raise FileNotFoundError(folder / "webgl.html")
        data = json.loads((folder / "family_structure.json").read_text(encoding="utf8"))
        params = data["parameters"]
        families.append(
            dict(
                name=name,
                url=quote(key, safe="") + "/webgl.html",
                refs=len(data["planes"]) + len(data["lines"]),
                dimensions=len(data.get("dimensions", [])),
                locked=sum(d.get("locked") is True for d in data.get("dimensions", [])),
                types=sorted({v["type"] for a in params for v in a["values"]}),
                params=[
                    dict(
                        id=a["id"],
                        name=a["name"],
                        formula=a["formula"],
                        links=len(a["links"]),
                        instance=a["instance"],
                        guid=a.get("guid"),
                        description=a.get("description"),
                        reporting=a.get("reporting"),
                        dimensions=len(a.get("dimension_ids", [])),
                        varies=len({v["value"] for v in a["values"]}) > 1,
                        values=list(
                            dict.fromkeys(display(v) for v in a["values"] if display(v))
                        ),
                    )
                    for a in params
                ],
            )
        )
    page = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    (root / "index.html").write_text(
        page.replace("__FAMILIES__", json.dumps(families).replace("<", r"\u003c")),
        encoding="utf8",
    )


if __name__ == "__main__":
    build(
        Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8-sig"))
    )
