"""Experimental, fixture-derived interpretations of type 102 payloads."""

import struct, json


def interpret(v):
    tag = v[:2].hex()

    def read(fmt, pos):
        return struct.unpack_from("<" + fmt, v, pos)[0]

    def mm(x):
        return round(x * 304.8, 3)

    if tag == "e709" and len(v) >= 704:
        z = read("d", -213)
        if z == read("d", -56) and abs(z) < 100000:
            return dict(kind="Level", elevation_mm=mm(z))
    if tag == "020f" and len(v) in (3822, 3758, 3694):
        length, x, y, z, a, b, c = struct.unpack_from("<7d", v, -1342)
        h = read("d", 356)
        if (
            0 < length < 1e5
            and 0 < h < 1e4
            and h == read("d", 372)
            and c == 0
            and abs(a * a + b * b - 1) < 1e-8
            and all(abs(k) < 1e5 for k in (x, y, z))
        ):
            return dict(
                kind="Wall",
                level=read("q", 54),
                length_mm=mm(length),
                height_mm=mm(h),
                start_mm=[mm(x), mm(y), mm(z)],
                end_mm=[mm(x + length * a), mm(y + length * b), mm(z)],
            )
    if tag == "3f08" and len(v) == 2482:
        x, y, _, w, d = struct.unpack_from("<5d", v, 1135)
        if x == y == 0 and 0 < w < 1e5 and 0 < d < 1e5:
            return dict(
                kind="Floor",
                level=read("q", 56),
                bounds_mm=[mm(w), mm(d)],
                rectangle_m2=round(w * d * 0.3048**2, 6),
            )


def report(out, items, counts):
    (out / "model.json").write_text(
        json.dumps(dict(counts=counts, candidates=items), indent=2), encoding="utf8"
    )
    page = [
        """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Revit Records | Model overview</title><style>
body{background:#f2f5f7;color:#132e42;font:16px/1.5 system-ui;max-width:980px;margin:5% auto;padding:0 4%}
section{background:white;border-radius:14px;padding:24px;margin:24px 0}
svg{width:100%;height:330px}td,th{padding:8px;text-align:left;border-bottom:1px solid #dae4eb}table{width:100%}
small{color:#106859;letter-spacing:2px}</style>
<small>REVIT RECORDS / 2026</small><h1>Model overview</h1>
<p>Experimental matches for simple rectangular buildings. Dimensions are in millimetres. Shaded rectangles show estimated floor bounds. Check quantities in Revit.</p>"""
    ]
    page.append(" · ".join("%s %s" % (v, k) for k, v in counts.items()))
    for level in sorted({i["level"] for i in items if "level" in i}):
        rows = [i for i in items if i.get("level") == level]
        points = [
            p
            for r in rows
            for p in (
                [r["start_mm"], r["end_mm"]]
                if r["kind"] == "Wall"
                else [[0, 0], r["bounds_mm"]]
            )
        ]
        xs, ys = zip(*[p[:2] for p in points])
        z = next(
            (
                str(i["elevation_mm"]) + " mm"
                for i in items
                if i["id"] == level and i["kind"] == "Level"
            ),
            "unknown elevation",
        )
        page.append(
            f'<section><h2>Level {level} · {z}</h2><svg viewBox="{min(xs)-500} {-max(ys)-500} {max(xs)-min(xs)+1000} {max(ys)-min(ys)+1000}"><g transform="scale(1,-1)">'
        )
        for r in sorted(rows, key=lambda i: i["kind"]):
            if r["kind"] == "Floor":
                w, d = r["bounds_mm"]
                page.append(f'<rect width="{w}" height="{d}" fill="#bde6dc"/>')
            else:
                x, y, _ = r["start_mm"]
                u, v, _ = r["end_mm"]
                page.append(
                    f'<path d="M{x} {y} L{u} {v}" stroke="#113c55" stroke-width="150" stroke-linecap="square"><title>Wall {r["id"]}</title></path>'
                )
        page.append(
            "</g></svg><table><tr><th>ID</th><th>Class</th><th>Length × height or floor bounds</th></tr>"
        )
        for r in rows:
            a, b = (
                r["bounds_mm"]
                if r["kind"] == "Floor"
                else (r["length_mm"], r["height_mm"])
            )
            page.append(
                f'<tr><td>{r["id"]}</td><td>{r["kind"]}</td><td>{a} × {b}</td></tr>'
            )
        page.append("</table></section>")
    (out / "index.html").write_text("".join(page), encoding="utf8")
