"""Experimental reader for one origin-centred two-plate splice in Revit 2026."""

import math
import re
import struct
from revit_records.geometry.mesh import extrude


def require(condition):
    if not condition:
        raise ValueError("Unsupported fabrication layout")


def page(src, p):
    buf = bytearray()

    def extended(n, mask):
        nonlocal p
        n &= mask
        if n:
            return n
        while src[p] == 0:
            n += 255
            p += 1
        p += 1
        return n + mask + src[p - 1]

    def literals(n):
        nonlocal p
        require(n + len(buf) <= 29696 and p + n <= len(src))
        buf.extend(src[p : p + n])
        p += n

    if src[p] < 16:
        op = src[p]
        p += 1
        literals(extended(op, 15) + 3)
    while len(buf) <= 0x7400:
        op = src[p]
        p += 1
        if op == 17:
            return bytes(buf), p
        if op >= 64:
            size = (op >> 4) - 1
            dist = ((op >> 2) & 3) + 4 * src[p] + 1
            p += 1
        elif op >= 16:
            size = extended(op, 31 if op >= 32 else 7) + 2
            dist = (
                (src[p] >> 2)
                + (src[p + 1] << 6)
                + (1 if op >= 32 else 16384 + ((op & 8) << 11))
            )
            op = src[p]
            p += 2
        else:
            raise ValueError("op", p, len(buf))
        if dist > len(buf) or size + len(buf) > 29696:
            raise ValueError("dist", p, dist, len(buf))
        for _ in range(size):
            buf.append(buf[-dist])
        n = op & 3
        if not n and src[p] < 16:
            op = src[p]
            p += 1
            n = extended(op, 15) + 3
        literals(n)
    raise ValueError("size")


def object_bits(data):
    # The small Revit 2026 drawings have one or two consecutive object pages.
    start = data.index(b"AC1032")
    size = struct.unpack_from("<I", data, start - 4)[0]
    require(2624 < size <= 1000000 and start + size <= len(data))
    src = data[start : start + size]
    marker = b"\xca\r\x00\x00\r\x00\x3d\x0c"
    pos = src.index(marker) - 2
    require(pos % 32 == 0 and src[pos] == 0)
    first, end = page(src, pos)
    require(len(first) == 29696 and first.startswith(marker))
    second, _ = page(src, ((end + 33) // 32) * 32 + 32)
    require(len(second) == 29696)
    return "".join(format(x, "08b") for x in first + second)


def decode(data):
    bits = object_bits(data)

    def number(q):
        require(q >= 2 and q + 64 <= len(bits) and bits[q - 2 : q] == "00")
        value = struct.unpack("<d", int(bits[q : q + 64], 2).to_bytes(8, "big"))[0]
        require(math.isfinite(value) and abs(value) < 100000)
        return value

    def small(q):
        require(bits[q : q + 2] == "01")
        return int(bits[q + 2 : q + 10], 2)

    def text(q):
        n = small(q - 10)
        require(0 < n <= 32)
        s = bytes(int(bits[j : j + 8], 2) for j in range(q, q + n * 16, 8)).decode(
            "utf-16le"
        )
        require(s.isprintable())
        return s

    # Fixed feature flags before three bit doubles in ASTPLATEFIL.
    plates = []
    for match in re.finditer(
        "00000100000111010000000101000101011010101010100110101001101010011000", bits
    ):
        q = match.end()
        width, length, t = [number(q + i) for i in [0, 66, 132]]
        require(0 < t < min(length, width))
        z = 0 if bits[q + 290 : q + 292] == "10" else number(q + 292)
        require(bits[q + 284 : q + 290] == "101010")
        plates.append((z, t, length, width))
    require(len(plates) == 2)
    (bottom, lower, L, W), (z, upper, l, w) = sorted(plates)
    require(bottom == -lower and z == 0 and (l, w) == (L, W))
    # InfinitMidScrewBoltPattern. Dimensions are already in millimetres.
    markers = list(re.finditer("101010101010010000011110010001010100", bits))
    require(len(markers) == 1)
    q = markers[0].end()
    (
        dy,
        dx,
        nut_d,
        nut_h,
        washer_d,
        washer_h,
        head_h,
        head_d,
        clearance,
        grip,
        diameter,
        length,
        top,
    ) = [
        number(q + i)
        for i in (0, 66, 132, 198, 264, 330, 594, 660, 926, 994, 1060, 1126, 1284)
    ]
    require(
        grip == lower + upper
        and abs(top - upper) < 1e-6
        and length > grip + washer_h + nut_h
    )
    require(
        0 < diameter < head_d < washer_d
        and nut_d == head_d
        and min(head_h, nut_h, washer_h, clearance) > 0
    )
    require(bits[q + 1276 : q + 1282] == "101010")
    # Two independent ASTCONNHOLEPLATE records must agree with the pattern.
    holes = []
    for m in re.finditer(bits[q : q + 130], bits):
        pos = m.start()
        if pos == q:
            continue
        require(pos > 588 and abs(number(pos - 66) - diameter - clearance) < 1e-6)
        holes.append((small(pos - 578), small(pos - 588)))
    require(len(holes) == 2 and holes[0] == holes[1])
    nx, ny = holes[0]
    require(2 <= nx <= 16 and 2 <= ny <= 16 and min(dx, dy) > washer_d)
    require((nx - 1) * dx + washer_d < L and (ny - 1) * dy + washer_d < W)
    assembly, standard, grade = [text(q + i) for i in [1740, 1798, 1952]]
    return dict(
        length=L,
        width=W,
        lower=lower,
        upper=upper,
        nx=nx,
        ny=ny,
        dx=dx,
        dy=dy,
        grip=grip,
        diameter=diameter,
        hole=diameter + clearance,
        bolt_length=length,
        head_d=head_d,
        head_h=head_h,
        nut_h=nut_h,
        washer_d=washer_d,
        washer_h=washer_h,
        assembly=assembly,
        standard=standard,
        grade=grade,
    )


def ring(x, y, r, n=24):
    offset = math.pi / 6 if n == 6 else 0
    return [
        (
            round(x + r * math.cos(offset + i * math.tau / n), 8),
            round(y + r * math.sin(offset + i * math.tau / n), 8),
        )
        for i in range(n)
    ]


def fastener(x, y, s):
    # Revit exports separate capped solids, including both contact faces.
    top = s["upper"]
    bottom = -s["lower"]
    washer = bottom - s["washer_h"]
    nut = washer - s["nut_h"]
    shaft = ring(x, y, s["diameter"] / 2)
    hexagon = ring(x, y, s["head_d"] / 2, 6)
    disk = ring(x, y, s["washer_d"] / 2)
    levels = [
        (top - s["bolt_length"], shaft),
        (nut, shaft),
        (nut, hexagon),
        (washer, hexagon),
        (washer, disk),
        (bottom, disk),
        (bottom, shaft),
        (top, shaft),
        (top, hexagon),
        (top + s["head_h"], hexagon),
    ]
    for i in range(0, len(levels), 2):
        low, points = levels[i]
        high, _ = levels[i + 1]
        a = [(u, v, low) for u, v in points]
        b = [(u, v, high) for u, v in points]
        yield a[::-1]
        for j in range(len(points)):
            yield [a[j - 1], a[j], b[j], b[j - 1]]
        yield b


def param(key, name, value, mm=False):
    result = dict(id=key, name=name, value=value / 304.8 if mm else value)
    if mm:
        result["value_mm"] = round(value, 6)
    return result


def parts(s):
    x, y = s["length"] / 2, s["width"] / 2
    nx, ny = s["nx"], s["ny"]
    dx, dy = s["dx"], s["dy"]
    centers = [
        ((i - (nx - 1) / 2) * dx, (j - (ny - 1) / 2) * dy)
        for i in range(nx)
        for j in range(ny)
    ]
    loops = [[(-x, -y), (x, -y), (x, y), (-x, y)]] + [
        ring(a, b, s["hole"] / 2) for a, b in centers
    ]
    for low, high in [(-s["lower"], 0), (0, s["upper"])]:
        yield extrude(loops, low, high), [
            param(-1155137, "Length", 2 * x, True),
            param(-1155138, "Width", 2 * y, True),
            param(-1155003, "Thickness", high - low, True),
            param(-1155139, "Area", 4 * x * y / 304.8**2),
            param(-1155140, "Volume", 4 * x * y * (high - low) / 304.8**3),
        ]
    yield [face for a, b in centers for face in fastener(a, b, s)], [
        param(-1155060, "Number", nx * ny),
        param(-1155051, "Number on side 1", nx),
        param(-1155052, "Number on side 2", ny),
        param(-1155055, "Intermediate distance on side 1", dx, True),
        param(-1155056, "Intermediate distance on side 2", dy, True),
        param(-1155053, "Length on side 1", dx * (nx - 1), True),
        param(-1155054, "Length on side 2", dy * (ny - 1), True),
        param(-1155117, "Bolt Length", s["bolt_length"], True),
        param(-1155118, "Grip Length", s["grip"], True),
        param(-1155008, "Diameter", str(s["diameter"])),
        param(-1155007, "Assembly", s["assembly"]),
        param(-1155006, "Grade", s["grade"]),
        param(-1155005, "Standard", s["standard"]),
    ]


def attach(out, items, document):
    joints = [r for r in items if r["kind"] == "StructuralConnectionHandler"]
    plates = [r for r in items if r["kind"] == "SteelPlate"]
    bolts = [r for r in items if r["kind"] == "SteelBolts"]
    if (len(joints), len(plates), len(bolts)) not in [(1, 0, 0), (0, 2, 1)]:
        return
    path = out / "Global_Latest.bin"
    if not path.exists():
        return
    try:
        s = decode(path.read_bytes())
        if plates:
            plates.sort(key=lambda r: r["bounds_3d_mm"][0][2])
            for plate, z in zip(plates, [-s["lower"], 0]):
                a, b = plate["bounds_3d_mm"]
                require(
                    max(
                        abs(v - w)
                        for v, w in zip(
                            a + b[:2],
                            [
                                -s["length"] / 2,
                                -s["width"] / 2,
                                z,
                                s["length"] / 2,
                                s["width"] / 2,
                            ],
                        )
                    )
                    < 0.01
                )
        groups = list(parts(s))
    except (ValueError, IndexError, KeyError, struct.error, OverflowError):
        return
    source = "RVT · embedded steel drawing (centred splice)"
    if plates:
        from revit_records.decode.systems import rolled_beam

        for row in items:
            if (
                row["kind"] == "FamilyInstance"
                and row.get("category_id") == -2001320
                and row.get("bounds_3d_mm")
            ):
                rolled_beam(row, document.instances.get(row["id"], b""), check_box=True)
    if joints:
        joint = joints[0]
        joint.update(
            _faces=[f for faces, _ in groups for f in faces], geometry_source=source
        )
        joint["steel_parameters"] = [
            dict(p, name=label + " · " + p["name"])
            for label, (_, fields) in zip(
                ["Lower plate", "Upper plate", "Bolts"], groups
            )
            for p in fields
        ]
    else:
        for r, (faces, fields) in zip(plates + bolts, groups):
            r.update(_faces=faces, builtin_parameters=fields, geometry_source=source)
    (joints or bolts)[0].update(
        hole_diameter_mm=s["hole"],
        washer_thickness_mm=s["washer_h"],
        washer_diameter_mm=s["washer_d"],
        head_height_mm=s["head_h"],
        nut_height_mm=s["nut_h"],
    )
