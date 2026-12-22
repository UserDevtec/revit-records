"""Resolve record references only inside a single input document."""

from collections import defaultdict
import re, struct
from semantics import interpret, metadata, read_text
from geometry import mm
from parameters import definition, entries
from surface import surface_mesh

CATEGORIES = {
    -2000240: "Levels",
    -2000080: "Furniture",
    -2001000: "Casework",
    -2001040: "Electrical Equipment",
    -2001140: "Mechanical Equipment",
    -2000011: "Walls",
    -2000997: "Rectangular wall openings",
    -2000032: "Floors",
    -2000045: "Sketch",
    -2000220: "Grids",
    -2000051: "Lines",
    -2000151: "Generic Models",
    -2008044: "Pipes",
    -2008000: "Ducts",
    -2008130: "Cable Trays",
    -2008132: "Conduits",
    -2000038: "Ceilings",
    -2000035: "Roofs",
}


def family_name(v):
    # A counted UTF-16 family name precedes a counted source directory.
    # Do not copy the path into the report.
    for i in range(120, min(1200, len(v) - 12)):
        n = struct.unpack_from("<I", v, i)[0]
        if not 0 < n <= 255:
            continue
        j = i + 4 + 2 * n
        if j + 10 <= len(v) and v[j + 6 : j + 10] == b":\0\\\0":
            name = read_text(v, i)
            if name and name.isprintable():
                return name
    return None


def reference(v, valid, begin, end):
    hits = []
    for match in re.finditer(rb"(?=(.{8}\xff{8}))", v[begin:end], re.S):
        key = struct.unpack_from("<q", match[1])[0]
        if key in valid:
            hits.append((key, begin + match.start()))
    return hits[0] if len(hits) == 1 else (None, None)


class Document:
    def __init__(self):
        self.items = {}
        self.definitions = {}
        self.symbol_rows = {}
        self.headers = {}
        self.cached = {}
        self.symbols = {}
        self.instances = {}
        self.families = {}
        self.names = {}
        self.widths = {}
        self.groups = {}
        self.forms = defaultdict(list)

    def add(self, part, group, kind, ident, v):
        tag = v[:2].hex()
        if group:
            if kind == 102 and tag == "9006":
                form = interpret(v, ident)
                if form:
                    self.forms[part, group].append(dict(id=ident, **form))
            return
        if kind == 101:
            self.headers[ident] = metadata(v)
            return
        if kind == 103 and tag == "9e08" and b"\x04\x82\x08\x00" in v:
            self.cached[ident] = v
        if kind != 102:
            return
        if tag in ("500c", "4f0c"):
            spec = definition(v)
            if spec:
                self.definitions[ident] = spec
            return
        if tag == "af07":
            self.families[ident] = bytes(v)
            return
        if tag == "e607":
            self.symbols[ident] = bytes(v)
            return
        offset = {"5b02": 316, "4108": 153, "0f09": 192}.get(tag)
        if offset is not None:
            label = read_text(v, offset)
            if label and label.isprintable():
                self.names[ident] = label
                pos = offset + 14 + len(label.encode("utf-16le"))
                if tag == "5b02" and len(v) >= pos + 8:
                    width = struct.unpack_from("<d", v, pos)[0]
                    if 0.001 < width < 50:
                        self.widths[ident] = mm(width)
            return
        obj = interpret(v, ident)
        if obj:
            self.items[ident] = dict(id=ident, partition=part, **obj)
            if tag == "c507":
                self.instances[ident] = v

    def resolve(self):
        symbols = {}
        for ident, v in self.symbols.items():
            family, _ = reference(v, self.families, 100, len(v))
            pos = v.find(bytes.fromhex("ffffffffe807"))
            if pos >= 0:
                name = read_text(v, pos + 6)
                if name and name.isprintable():
                    self.names[ident] = name
            if pos >= 0 and name is not None:
                start = pos + 10 + len(name.encode("utf-16le"))
                self.symbol_rows[ident] = entries(v, start, self.definitions)
            if family is not None:
                symbols[ident] = family
        embedded = {}
        for fid, v in self.families.items():
            found = [
                key
                for key, uid in self.groups.items()
                if uid in v and key in self.forms
            ]
            if len(found) == 1:
                embedded[fid] = self.forms[found[0]]
        shapes = {}
        for ident, v in self.instances.items():
            obj = self.items[ident]
            marker = v.find(bytes.fromhex("ffffffffca07"))
            if marker + 110 <= len(v):
                geometry_id = struct.unpack_from("<q", v, marker + 102)[0]
                obj["geometry_id"] = geometry_id
                if geometry_id in self.cached:
                    if geometry_id not in shapes:
                        shapes[geometry_id] = surface_mesh(self.cached[geometry_id])
                    if shapes[geometry_id]:
                        obj["_faces"] = shapes[geometry_id]
            values = entries(v, marker + 118, self.definitions)
            if values:
                obj["instance_parameters"] = values
            type_id, pos = reference(v, self.symbols, 150, marker)
            if type_id is not None:
                obj["type_id"] = type_id
                if self.symbol_rows.get(type_id):
                    obj["type_parameters"] = self.symbol_rows[type_id]
                fid = symbols.get(type_id)
                if fid is not None:
                    obj["family_id"] = fid
                    name = family_name(self.families[fid])
                    if name:
                        obj["family"] = name
                    if fid in embedded:
                        obj["local_extrusions"] = embedded[fid]
                if pos + 48 <= len(v):
                    parent = struct.unpack_from("<q", v, pos + 40)[0]
                    if (
                        parent in self.instances
                        and ident in self.items[parent]["children"]
                    ):
                        obj["parent"] = parent
        for ident, obj in self.items.items():
            obj.update(self.headers.get(ident, {}))
            if obj.get("category_id") in CATEGORIES:
                obj["category"] = CATEGORIES[obj["category_id"]]
            if obj["kind"] == "FamilyInstance":
                obj["children"] = [
                    k
                    for k in obj["children"]
                    if self.items.get(k, {}).get("parent") == ident
                ]
            if obj["kind"] == "Wall" and obj["type_id"] in self.widths:
                obj["width_mm"] = self.widths[obj["type_id"]]
            if obj.get("type_id") in self.names:
                obj["type_name"] = self.names[obj["type_id"]]
        return [
            r
            for r in self.items.values()
            if r["kind"] != "ModelLine" or r.get("category_id") == -2000051
        ]
