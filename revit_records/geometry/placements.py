"""Resolve placed rail and stair geometry from native 103 caches."""

import math
import re
import struct

from .surface import surface_mesh

# Host class, category and definition class must agree. Family instances
# (e.g. balusters) have their own IDs and are drawn independently.
HOSTS = {
    "f010": (-2000946, "TopRail", "b303"),
    "3009": (-2000947, "Handrail", "b303"),
    "c70f": (-2000919, "StairsRun", "e60f"),
    "b10f": (-2000920, "StairsLanding", "e60f"),
    "450d": (-2000180, "Ramp", "500d"),
}


def placements(data, tags, expected):
    """Read three basis vectors, origin (feet), definition ID and flags."""
    seen = set()
    for match in re.finditer(rb"(?=\x00{4}\x01\x00{3})", data):
        start = match.start() - 104
        if start < 0:
            continue
        *matrix, key = struct.unpack_from("<12dq", data, start)
        if tags.get(key) != expected or not all(map(math.isfinite, matrix)):
            continue
        token = key, tuple(matrix)
        if token in seen:
            continue
        axes = [matrix[j : j + 3] for j in (0, 3, 6)]
        if any(
            abs(sum(a * b for a, b in zip(u, v)) - (i == j)) > 1e-7
            for i, u in enumerate(axes)
            for j, v in enumerate(axes)
        ):
            continue
        seen.add(token)
        yield token


def transform(point, matrix):
    x, y, z = point
    return tuple(
        x * matrix[k] + y * matrix[k + 3] + z * matrix[k + 6] + 304.8 * matrix[k + 9]
        for k in range(3)
    )


def resolve_placements(caches, tags, headers, items):
    definitions = {}
    for ident, data in caches.items():
        tag = tags.get(ident)
        if tag == "ac0f" and items.get(ident, {}).get("kind") == "Stairs":
            attach_members(items[ident], data, tags, ("c70f", "da0f", "b10f"))
        if tag not in HOSTS or ident in items:
            continue
        category, kind, expected = HOSTS[tag]
        header = headers.get(ident, {})
        box = header.get("bounds_3d_mm")
        if not box or header.get("category_id") != category:
            continue
        faces = []
        ids = []
        for key, matrix in placements(data, tags, expected):
            if key not in caches:
                break
            if key not in definitions:
                groups = surface_mesh(caches[key], wall=True, symbol_details=True)
                definitions[key] = [f for group in groups for f in group]
            if not definitions[key]:
                break
            ids.append(key)
            faces.extend([[transform(p, matrix) for p in f] for f in definitions[key]])
        else:
            if faces and all(
                lo - 0.1 <= x <= hi + 0.1
                for face in faces
                for p in face
                for x, lo, hi in zip(p, *box)
            ):
                items[ident] = dict(
                    id=ident,
                    kind=kind,
                    _faces=faces,
                    geometry_source="placed project faces",
                    geometry_definition_ids=ids,
                )

                if tag == "3009":
                    attach_members(items[ident], data, tags, ("c507",))


def attach_members(item, data, tags, classes):
    """Keep member links separate so the viewer doesn't redraw child meshes."""
    members = []
    for expected in classes:
        for key, matrix in placements(data, tags, expected):
            members.append(
                dict(
                    id=key, basis=matrix[:9], origin_mm=[x * 304.8 for x in matrix[9:]]
                )
            )
    if members:
        item["geometry_members"] = members
