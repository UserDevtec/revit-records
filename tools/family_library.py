"""Build a standalone search page for a directory of offline family reports."""

import json
from pathlib import Path
import sys
from urllib.parse import quote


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
                types=sorted({v["type"] for a in params for v in a["values"]}),
                params=[
                    [a["name"], a["formula"], len(a["links"]), a["instance"]]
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
