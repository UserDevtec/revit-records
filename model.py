"""Experimental, fixture-derived interpretations of type 102 payloads."""

import struct, json, math


def read_text(v, pos):
    if pos < 0 or pos + 4 > len(v):
        return None
    size = struct.unpack_from("<I", v, pos)[0] * 2
    if size > 65536 or pos + 4 + size > len(v):
        return None
    try:
        return v[pos + 4 : pos + 4 + size].decode("utf-16le")
    except UnicodeError:
        return None


def interpret(v, ident=None):
    tag = v[:2].hex()

    def read(fmt, pos):
        return struct.unpack_from("<" + fmt, v, pos)[0]

    def mm(x):
        return round(x * 304.8, 3)

    if tag == "e709" and len(v) >= 704:
        z = read("d", -213)
        if z == read("d", -56) and abs(z) < 100000:
            n = read("I", 111)
            if n <= 256 and 115 + n * 2 <= len(v):
                return dict(
                    kind="Level",
                    elevation_mm=mm(z),
                    name=v[115 : 115 + n * 2].decode("utf-16le", errors="replace"),
                )
    if tag not in ("020f", "3f08") or len(v) < 500:
        return
    anchor = v.find(bytes.fromhex("fd0201000000"), 30, 70)
    if anchor < 0 or (ident is not None and read("q", anchor + 6) != ident):
        return
    level = read("q", anchor + 14)
    type_id = read("q", anchor + (150 if tag == "020f" else 122))
    common = dict(level=level, type_id=type_id)
    for pid, key in [(-1001203, "mark"), (-1010106, "comments")]:
        pos = v.find(struct.pack("<q", pid), anchor + 150, min(len(v), 65536))
        if pos != -1:
            val = read_text(v, pos + 8)
            if val is not None:
                common[key] = val

    def dimension(pid):
        pos = v.find(struct.pack("<q", pid), anchor + 150, min(len(v), 650))
        if pos != -1:
            value = read("d", pos - 8)
            if abs(value) < 1e5:
                return mm(value)
        return None

    if tag == "020f" and len(v) > 1342:

        length, x, y, z, a, b, c = struct.unpack_from("<7d", v, -1342)
        h = dimension(-1001105)
        if (
            0 < length < 1e5
            and h is not None
            and 0 < h < 3048000
            and h == dimension(-1001101)
            and c == 0
            and abs(a * a + b * b - 1) < 1e-8
            and all(abs(k) < 1e5 for k in (x, y, z))
        ):
            return dict(
                kind="Wall",
                **common,
                base_offset_mm=dimension(-1001108),
                top_offset_mm=dimension(-1001109),
                length_mm=mm(length),
                height_mm=h,
                start_mm=[mm(x), mm(y), mm(z)],
                end_mm=[mm(x + length * a), mm(y + length * b), mm(z)],
            )
    if tag == "3f08" and len(v) >= 500:
        n = read("I", -142) - 8
        if not 3 <= n <= (len(v) - 166) // 84:
            return
        edges = {}
        for i in range(n):
            pos = len(v) - 250 - i * 84
            key, marker, length, zero, x, y, z, a, b, c = struct.unpack_from(
                "<QI8d", v, pos
            )
            if (
                marker != 0x01080004
                or key >= n
                or key in edges
                or c != 0
                or not -100000 < length < 0
                or abs(zero) > 1e-8
                or not abs(a * a + b * b - 1) < 1e-8
                or not all(abs(k) < 100000 for k in (x, y, z))
            ):
                return
            edges[key] = (x, y, z, x + length * a, y + length * b)
        outline = []
        for i in range(n):
            x, y, z, u, w = edges[i]
            if math.dist((u, w, z), edges[(i + 1) % n][:3]) > 1e-6:
                return
            outline.append([mm(x), mm(y)])
        xs, ys = zip(*outline)
        bounds = [round(max(q) - min(q), 3) for q in (xs, ys)]
        area = (
            abs(
                sum(
                    a[0] * b[1] - a[1] * b[0]
                    for a, b in zip(outline, outline[1:] + outline[:1])
                )
            )
            / 2e6
        )
        if not area:
            return
        result = dict(
            kind="Floor",
            **common,
            offset_mm=dimension(-1001951),
            outline_mm=outline,
            bounds_mm=bounds,
            elevation_mm=mm(z),
            area_m2=round(area, 6),
            perimeter_mm=round(
                sum(
                    math.dist(a, b) for a, b in zip(outline, outline[1:] + outline[:1])
                ),
                3,
            ),
        )
        bottom = read("d", anchor + 114)
        top = read("d", anchor + 138)
        if (
            abs(top - z) < 100
            and 0 < top - bottom < 100
            and mm(top - z) == result["offset_mm"]
        ):
            result["thickness_mm"] = mm(top - bottom)
            result["top_mm"] = mm(top)
        flag = v.find(struct.pack("<q", -1001954), anchor + 150, 400)
        if flag >= 0 and read("i", flag + 8) in (0, 1):
            result["structural"] = bool(read("i", flag + 8))
        if n == 4 and abs(area - bounds[0] * bounds[1] / 1e6) < 1e-6:
            result["rectangle_m2"] = result["area_m2"]
        return result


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
<p>Experimental matches for straight walls and polygonal floors. Dimensions are in millimetres. Shading shows decoded floor outlines. Check quantities in Revit.</p>"""
    ]
    page.append(" · ".join("%s %s" % (v, k) for k, v in counts.items()))
    for level in sorted({i["level"] for i in items if "level" in i}):
        rows = [i for i in items if i.get("level") == level]
        points = [
            p
            for r in rows
            for p in (
                [r["start_mm"], r["end_mm"]] if r["kind"] == "Wall" else r["outline_mm"]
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
                polygon = " ".join(f"{x},{y}" for x, y in r["outline_mm"])
                page.append(
                    f'<polygon points="{polygon}" fill="#bde6dc"><title>{r["area_m2"]} m²</title></polygon>'
                )
            else:
                x, y, _ = r["start_mm"]
                u, v, _ = r["end_mm"]
                page.append(
                    f'<path d="M{x} {y} L{u} {v}" stroke="#113c55" stroke-width="150" stroke-linecap="square"><title>Wall {r["id"]}</title></path>'
                )
        page.append(
            "</g></svg><table><tr><th>ID</th><th>Class</th><th>Length × height or floor bounds</th><th>Area</th></tr>"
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
