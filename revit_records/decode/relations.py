"""Resolve record references only inside a single input document."""

from collections import defaultdict, ChainMap
from revit_records.decode import project_parameters
from revit_records.decode import builtin_fields, family_styles
import re, struct
from revit_records.decode.semantics import interpret, metadata, read_text
from revit_records.geometry.primitives import mm, transform_marker
from revit_records.decode.parameters import (
    definition,
    entries,
    project_text,
    project_definition,
    instance_entries,
)
from revit_records.geometry.surface import (
    surface_mesh,
    indexed_mesh,
    profile_references,
)

CATEGORIES = {
    # Standard category labels from the Revit 2026 project category table.
    -2010001: "Point Clouds",
    -2009060: "Structural Rebar Couplers",
    -2009038: "Plates",
    -2009041: "Bolts",
    -2000079: "Area Boundaries",
    -2000321: "Curtain Wall Grids",
    -2009030: "Structural Connections",
    -2009017: "Structural Fabric Areas",
    -2009016: "Structural Fabric Reinforcement",
    -2009013: "Rebar Shape",
    -2009009: "Structural Path Reinforcement",
    -2009003: "Structural Area Reinforcement",
    -2009000: "Structural Rebar",
    -2008234: "Plumbing Equipment",
    -2008232: "Mechanical Control Devices",
    -2008231: "MEP Ancillary Framing",
    -2008228: "MEP Fabrication Ductwork Stiffeners",
    -2008212: "MEP Fabrication Containment",
    -2008208: "MEP Fabrication Pipework",
    -2008203: "MEP Fabrication Hangers",
    -2008193: "MEP Fabrication Ductwork",
    -2008163: "Pipe Segments",
    -2008161: "Pipe Placeholders",
    -2008160: "Duct Placeholders",
    -2008150: "Cable Tray Runs",
    -2008149: "Conduit Runs",
    -2008128: "Conduit Fittings",
    -2008126: "Cable Tray Fittings",
    -2008125: "Routing Preferences",
    -2008124: "Duct Linings",
    -2008123: "Duct Insulations",
    -2008122: "Pipe Insulations",
    -2008107: "HVAC Zones",
    -2008101: "Switch System",
    -2008099: "Sprinklers",
    -2008087: "Lighting Devices",
    -2008085: "Fire Alarm Devices",
    -2008083: "Data Devices",
    -2008081: "Communication Devices",
    -2008079: "Security Devices",
    -2008077: "Nurse Call Devices",
    -2008075: "Telephone Devices",
    -2008055: "Pipe Accessories",
    -2008050: "Flex Pipes",
    -2008049: "Pipe Fittings",
    -2008043: "Piping Systems",
    -2008039: "Wires",
    -2008037: "Electrical Circuits",
    -2008020: "Flex Ducts",
    -2008016: "Duct Accessories",
    -2008015: "Duct Systems",
    -2008013: "Air Terminals",
    -2008010: "Duct Fittings",
    -2006274: "Structural Tendons",
    -2006271: "Expansion Joints",
    -2006261: "Vibration Management",
    -2006241: "Bridge Framing",
    -2006138: "Bearings",
    -2006135: "Bridge Decks",
    -2006133: "Bridge Cables",
    -2006131: "Piers",
    -2006130: "Abutments",
    -2003200: "Areas",
    -2003101: "Project Information",
    -2003100: "Sheets",
    -2001354: "Structural Stiffeners",
    -2001352: "RVT Links",
    -2001340: "Topography",
    -2001336: "Structural Trusses",
    -2001330: "Structural Columns",
    -2001327: "Structural Beam Systems",
    -2001320: "Structural Framing",
    -2001300: "Structural Foundations",
    -2001220: "Roads",
    -2001180: "Parking",
    -2001112: "Sheet Collections",
    -2001107: "Data Exchanges",
    -2001100: "Furniture Systems",
    -2001098: "Electrical Analytical Load Set",
    -2001079: "Toposolid",
    -2001077: "Electrical Analytical Transformer",
    -2001060: "Electrical Fixtures",
    -2001058: "Signage",
    -2001055: "Audio Visual Devices",
    -2001052: "Vertical Circulation",
    -2001049: "Fire Protection",
    -2001046: "Medical Equipment",
    -2001039: "Temporary Structures",
    -2001036: "Hardscape",
    -2001026: "Electrical Analytical Power Source",
    -2001023: "Electrical Analytical Transfer Switch",
    -2001021: "Electrical Analytical Bus",
    -2001012: "Alignments",
    -2001010: "Zone Equipment",
    -2001009: "Water Loops",
    -2001008: "Air Systems",
    -2000996: "Shaft Openings",
    -2001020: "Electrical Analytical Loads",
    -2000985: "Mechanical Equipment Sets",
    -2000982: "Coordination Model",
    -2000700: "Materials",
    -2000560: "Raster Images",
    -2000340: "Curtain Systems",
    -2000304: "Analysis Display Style",
    -2000303: "Analysis Results",
    -2000196: "Imports in Families",
    -2000194: "Masking Region",
    -2000190: "Filled region",
    -2000173: "Curtain Grids",
    -2000150: "Generic Annotations",
    # Standard hidden categories and subcategories from a blank 2026 plan.
    -2009662: "Analytical Members",
    -2009664: "Analytical Panels",
    -2009665: "Analytical Openings",
    -2009645: "Analytical Nodes",
    -2009609: "Sun Path",
    -2009007: "Lower Value Prefix",
    -2008227: "Reference Lines",
    -2008118: "Reference Lines",
    -2008117: "Interior Fill",
    -2008073: "Insulation",
    -2008070: "Insulation",
    -2008068: "Lining",
    -2008067: "Insulation",
    -2008064: "Lining",
    -2008063: "Insulation",
    -2003602: "Reference",
    -2003601: "Interior",
    -2003400: "Mass",
    -2001357: "Location Lines",
    -2001356: "Location Lines",
    -2001341: "Triangulation Edges",
    -2001272: "Survey Point",
    -2001271: "Project Base Point",
    -2001121: "Light Source",
    -2001115: "Analytical Duct Segments",
    -2001113: "Analytical Pipe Segments",
    -2001083: "Folding Lines",
    -2000977: "Internal Origin",
    -2000976: "Local Coordinate System",
    -2000975: "Local Coordinate System",
    -2000974: "Local Coordinate System",
    -2000973: "Local Coordinate System",
    -2000972: "Local Coordinate System",
    -2000971: "Local Coordinate System",
    -2000939: "<Above> Up Arrows",
    -2000520: "Lights",
    -2000261: "Automatic Sketch Dimensions",
    -2000164: "Reference",
    -2000163: "Interior Fill",
    -2000162: "Reference",
    -2000161: "Interior Fill",
    -2000181: "Wall Sweeps",
    -2001392: "Slab Edges",
    -2000160: "Rooms",
    -2003600: "Spaces",
    -2008185: "Analytical Spaces",
    -2000269: "Parts",
    -2000947: "Handrails",
    -2000946: "Top Rails",
    -2001260: "Site",
    -2002000: "Detail Items",
    -2001370: "Entourage",
    -2000575: "Legend Components",
    -2000180: "Ramps",
    -2000107: "Guide Grid",
    -2001043: "Food Service Equipment",
    -2000530: "Reference Planes",
    -2000083: "Reference Lines",
    -2000014: "Windows",
    -2000023: "Doors",
    -2000120: "Stairs",
    -2000170: "Curtain Panels",
    -2000171: "Curtain Wall Mullions",
    -2001120: "Lighting Fixtures",
    -2001160: "Plumbing Fixtures",
    -2000948: "Rail Supports",
    -2001350: "Specialty Equipment",
    -2000127: "Balusters",
    -2000100: "Columns",
    -2001360: "Planting",
    -2008186: "Analytical Surfaces",
    -2000920: "Stair Landings",
    -2000919: "Stair Runs",
    -2000123: "Stair Supports",
    -2000126: "Railings",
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
    for i in range(110, min(1200, len(v) - 12)):
        n = struct.unpack_from("<I", v, i)[0]
        if not 0 < n <= 255:
            continue
        j = i + 4 + 2 * n
        # In-place copies can have an empty source directory. Verify the
        # following family metadata marker before accepting a pathless name.
        if v[j + 6 : j + 10] == b":\0\\\0" or v.startswith(
            bytes(24) + bytes.fromhex("ffffffffeb0701000000"), j
        ):
            name = read_text(v, i)
            if name and name.isprintable():
                return name
    return None


def family_record_links(v, ident):
    """Return the group definition and owner view from a family record header."""
    header = v.find(bytes.fromhex("fd0201000000") + struct.pack("<q", ident), 30, 82)
    if header >= 0 and header + 46 <= len(v):
        return struct.unpack_from("<qq", v, header + 30)
    return -1, -1


def reference(v, valid, begin, end):
    hits = []
    for match in re.finditer(rb"(?=(.{8}\xff{8}))", v[begin:end], re.S):
        key = struct.unpack_from("<q", match[1])[0]
        if key in valid:
            hits.append((key, begin + match.start()))
    return hits[0] if len(hits) == 1 else (None, None)


def independent_operands(v):
    """Third list in a family combination identifies separately drawn cutters."""
    offset = 111
    groups = []
    for _ in range(3):
        if offset + 4 > len(v):
            return set()
        count = struct.unpack_from("<I", v, offset)[0]
        offset += 4
        if count > 4096 or offset + 8 * count > len(v):
            return set()
        groups.append(set(struct.unpack_from(f"<{count}q", v, offset)))
        offset += 8 * count
    return groups[2] if groups[2] <= groups[1] else set()


class Document:
    def __init__(self, project=False):
        self.project_fields = {} if project else None
        self.items = {}
        self.project_defs = {}
        self.definitions = {}
        self.symbol_rows = {}
        self.headers = {}
        self.lifecycle = {}
        self.builtins = {}
        self.view_proxies = {}
        self.view_levels = {}
        self.style_records = {}
        self.cached = {}
        self.record_tags = {}
        self.form_records = {}
        self.symbols = {}
        self.instances = {}
        self.families = {}
        self.names = {}
        self.wall_symbols = set()
        self.options = {}
        self.option_sets = {}
        self.cad_instances = {}
        self.shaft_links = defaultdict(list)
        self.stair_records = {}
        self.widths = {}
        self.assemblies = {}
        self.appearances = {}
        self.groups = {}
        self.forms = defaultdict(list)
        self.form_parents = {}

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
        if (
            kind == 103
            and tag == "9e08"
            and (
                b"\x04\x82\x08\x00" in v
                or self.record_tags.get(ident)
                in (
                    "ac0f",
                    "f010",
                    "3009",
                    "b303",
                    "c70f",
                    "b10f",
                    "e60f",
                    "450d",
                    "500d",
                    "0404",
                    "590e",
                    "930c",
                    "9906",
                    "a806",
                    "ee04",
                    "0808",
                    "8e0d",
                    "910d",
                )
                or b"\x02" + bytes(15) in v
                or (b"\xe4\x82\x08\x00" in v and b"\x04\x00\x08\x01" in v)
            )
        ):
            self.cached[ident] = v
        if kind != 102:
            return
        from revit_records.decode.lifecycle import lifecycle

        self.record_tags[ident] = tag
        if self.project_fields is None:
            if (tag in family_styles.STYLES or tag in family_styles.LINKS
                    or tag in family_styles.DIMENSION_RECORDS or tag == "e709"):
                self.style_records[ident] = v
            if tag == "750e":
                self.builtins[ident] = family_styles.plane_slots(v, ident)
            if tag in ("180a", "1e0a"):
                pid = -1015250 if tag == "180a" else -1015254
                offset = v.find(struct.pack("<q", pid), 100)
                name = read_text(v, offset + 8) if offset >= 0 else None
                if name:
                    self.builtins[ident] = {pid: name}
        if self.project_fields is not None:
            values = project_parameters.direct(v, tag, ident)
            if values or ident in self.project_fields:
                self.project_fields[ident] = values
        self.lifecycle[ident] = lifecycle(v, ident) or (None, None)
        if tag == "7a09":
            self.cad_instances[ident] = v
        if tag in ("a30a", "6e08", "c507"):
            from revit_records.decode.builtin_fields import stored

            self.builtins[ident] = stored(v, ident)
            if tag == "a30a":
                from revit_records.decode.builtin_fields import appearance

                self.appearances[ident] = appearance(v)
        if tag in builtin_fields.TYPE_END or tag in builtin_fields.TYPE_UNIT:
            label = builtin_fields.style_name(v, tag)
            if label is not None:
                self.builtins[ident] = {-1002001: label}
                if tag in family_styles.SYSTEM_TYPES:
                    self.builtins[ident][-1002002] = family_styles.SYSTEM_TYPES[tag]
                if tag == "0f10":
                    self.builtins[ident][-1018850] = label
        if tag in ("7804", "8204", "6504", "7c04", "6f0d"):
            slots, proxy = builtin_fields.view_slots(v, tag, ident)
            if tag == "7804":
                from revit_records.decode.project_info import view_header

                header = view_header(v)
                if header:
                    self.view_levels[ident] = struct.unpack_from("<q", v, header[-1] + 54)[0]
            self.builtins[ident] = slots
            if proxy and proxy > 0:
                self.view_proxies[proxy] = ident
        if tag in ("d402", "7b11", "180f"):
            marker = v.find(bytes.fromhex("ffffffff7111"), 230, 512)
            if marker >= 0:
                flags = v[marker - 6]
                self.builtins[ident] = {-1005090: int(bool(flags & 1)), -1005091: int(bool(flags & 4))}
            pos = v.find(struct.pack("<q", -1012202), 100)
            if pos >= 0 and pos + 16 <= len(v):
                self.builtins.setdefault(ident, {})[-1012202] = struct.unpack_from("<q", v, pos + 8)[0]
        if tag in ("9006", "bc07"):
            self.form_records[ident] = v
        if tag == "6e08":
            self.form_parents[ident] = {
                struct.unpack("<q", m[1])[0]
                for m in re.finditer(rb"\x7d\x9f\x0b\x00\x02\x00{7}(.{8})", v, re.S)
            }
        if tag == "e102":
            marker = v.find(bytes.fromhex("ffffffffde02"), 90, 150)
            if marker >= 0 and marker + 10 <= len(v):
                count = struct.unpack_from("<I", v, marker + 6)[0]
                name = read_text(v, marker + 10 + 8 * count)
                if name and name.isprintable():
                    self.names[ident] = name
            return
        if tag == "1507" and self.headers.get(ident, {}).get("category_id") == -2000011:
            self.items[ident] = dict(id=ident, partition=part, kind="WallByFace")
            return
        if tag == "be04":
            name = read_text(v, 109)
            if name:
                off = 113 + len(name.encode("utf-16le"))
                if off + 8 <= len(v):
                    self.options[ident] = (name, struct.unpack_from("<q", v, off)[0])
        if tag == "c204" and len(v) > 108:
            n = struct.unpack_from("<I", v, 105)[0]
            self.option_sets[ident] = read_text(v, 113 + 8 * n)
        if tag == "f70a":
            self.wall_symbols.add(ident)
        if tag in (
            "b10f",
            "bc0f",
            "ac0f",
            "e90f",
            "d10f",
            "c70f",
            "da0f",
            "4302",
            "c40f",
            "e30f",
        ):
            self.stair_records[ident] = v
            return
        if tag == "520c":
            info = project_definition(v)
            if info:
                self.project_defs[ident] = info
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
            if tag == "5b02":
                self.wall_symbols.add(ident)
                pos = v.find(bytes.fromhex("ffffffffbe10"), 150, 550)
                if pos >= 0:
                    offset = pos + 6
            elif tag == "4108":
                marker = v.find(bytes.fromhex("ffffffff6401"), 140, 550)
                if marker >= 0:
                    offset = marker + 6
            label = read_text(v, offset)
            if label and label.isprintable():
                self.names[ident] = label
                pos = offset + (12 if tag == "4108" else 14) + len(label.encode("utf-16le"))
                if tag in ("5b02", "4108") and len(v) >= pos + 8:
                    n = struct.unpack_from("<I", v, pos - 4)[0]
                    if not (1 <= n <= 128 and pos + 41 * n <= len(v)):
                        return
                    layers = [
                        struct.unpack_from("<d", v, pos + j * 41)[0] for j in range(n)
                    ]
                    if all(0 <= d < 50 for d in layers) and 0.001 < sum(layers) < 50:
                        if tag == "5b02":
                            self.widths[ident] = mm(sum(layers))
                        assembly = dict(layers=[
                            dict(width_mm=mm(d), material_id=struct.unpack_from("<q", v, pos + j * 41 + 8)[0])
                            for j, d in enumerate(layers)
                        ])
                        end = pos + n * 41
                        if end + 12 <= len(v):
                            pattern, color = struct.unpack_from("<qI", v, end)
                            if pattern > 0 and color < 1 << 24:
                                assembly.update(coarse_pattern_id=pattern, coarse_color="#" + v[end+8:end+11].hex())
                        self.assemblies[ident] = assembly
            return
        if (
            tag in ("2706", "1a06")
            and self.headers.get(ident, {}).get("category_id") == -2008186
        ):
            from revit_records.geometry.analytical import read_surface

            obj = read_surface(v)
        elif tag in ("3101", "0901", "5b01"):
            from revit_records.geometry.analytical import structural

            obj = structural(v, self.headers.get(ident, {}).get("category_id"))
        else:
            obj = interpret(v, ident)
        if obj:
            if tag in ("c507", "ba03"):
                group_type, view = family_record_links(v, ident)
                if group_type > 0 or view > 0:
                    obj["_record_links"] = group_type, view
            if obj["kind"] == "Level":
                h = v.find(struct.pack("<q", ident), 36, 60)
                if h >= 0 and struct.unpack_from("<q", v, h + 56)[0] == -4:
                    obj["nested_datum"] = True
            if obj["kind"] == "Floor":
                # A cut floor references the shaft sketch and the opening element.
                for m in re.finditer(
                    rb"\x7d\x9f\x0b\x00\x02\x00{7}.{8}(.{8})\x01\x01", v, re.S
                ):
                    self.shaft_links[struct.unpack("<q", m[1])[0]].append(ident)
            if obj["kind"] == "Wall":
                anchor = v.find(bytes.fromhex("fd0201000000"), 30, 70)
                obj["_wall_data"] = v
                obj["_type_candidates"] = {
                    struct.unpack_from("<q", v, j)[0]: struct.unpack_from(
                        "<q", v, j + 8
                    )[0]
                    for j in range(anchor + 150, anchor + 215, 2)
                }
            self.items[ident] = dict(id=ident, partition=part, **obj)
            if tag == "c507":
                self.instances[ident] = v

    def resolve(self, family_document=False, current_ids=None):
        if family_document:
            family_styles.resolve(self.style_records, self.builtins)
            for key, record in self.style_records.items():
                tag = self.record_tags.get(key)
                if tag == "e709":
                    slots, typ = family_styles.level_slots(record, key, self.record_tags)
                    self.builtins[key] = slots
                elif tag in family_styles.DIMENSION_RECORDS:
                    typ = family_styles.dimension_type(record, self.record_tags)
                else:
                    continue
                if typ is not None:
                    self.builtins.setdefault(key, {}).update(dict.fromkeys(builtin_fields.TYPE_IDS, typ))
            self.style_records.clear()
        # A view and its graphical proxy expose the same view settings.
        for proxy, ident in self.view_proxies.items():
            if self.record_tags.get(proxy) in ("d402", "7b11", "180f"):
                slots = self.builtins[ident]
                if self.record_tags.get(ident) == "7804":
                    level = self.builtins.get(self.view_levels.get(ident), {})
                    if -1008000 in level:
                        slots[-1005166] = level[-1008000]
                other = self.builtins.setdefault(proxy, {})
                slots.update(other)
                header = self.headers.get(ident, {})
                if "category_id" in header:
                    other[-1140362] = other[-1140363] = header["category_id"] or -1
                typ = self.builtins.get(slots.get(-1002000), {})
                family, name = typ.get(-1002002), typ.get(-1002001)
                if family and name:
                    group = family + "s"
                    slots.update({
                        -1139999: family, -1139997: name, -1139998: f"{family}: {name}",
                        -1012109: group, -1012106: group if family == name else f"{group} ({name})",
                    })
                other.update({k: v for k, v in slots.items() if k != -1005199})
        for ident, obj in list(self.items.items()):
            group_type, view = obj.pop("_record_links", (-1, -1))
            if not family_document:
                continue
            if obj["kind"] == "FamilyInstance":
                # Incremental saves can leave retired placements in a stream.
                if current_ids and ident not in current_ids:
                    self.items.pop(ident)
                    self.instances.pop(ident, None)
                    continue
                if self.record_tags.get(group_type) == "de05":
                    obj["group_definition_id"] = group_type
            elif (
                obj["kind"] == "ModelLine"
                and self.headers.get(ident, {}).get("category_id") == -2000051
                and self.record_tags.get(view) == "6e04"
            ):
                obj.update(kind="DetailLine", owner_view_id=view)
        definitions = (
            self.definitions
            if self.project_fields is None
            else ChainMap(self.definitions, project_parameters.SLOTS)
        )
        symbols = {}
        symbol_defs = ChainMap(definitions, builtin_fields.SYMBOL_SLOTS) if family_document else definitions
        for ident, v in self.symbols.items():
            native_slots = {}
            family, _ = reference(v, self.families, 100, len(v))
            pos = v.find(bytes.fromhex("ffffffffe807"))
            if pos < 0:
                pos = v.find(bytes.fromhex("ffffffff6401"), 100)
            if pos >= 0:
                name = read_text(v, pos + 6)
                if name and name.isprintable():
                    self.names[ident] = name
            if pos >= 0 and name is not None:
                start = pos + 10 + len(name.encode("utf-16le"))
                if v[start : start + 5] == bytes.fromhex("0004000000") and all(
                    v[j : j + 2] == b"\x8b\x07" for j in range(start + 9, start + 29, 6)
                ):
                    start += 29
                slots = entries(v, start, symbol_defs)
                if family_document:
                    native_slots = {
                        p["id"]: p["value"] for p in slots
                        if p["id"] in builtin_fields.SYMBOL_SLOTS and not p["instance_slot"]
                    }
                    # The override block precedes the name. Prefer explicit
                    # text over the corresponding entry in the type array.
                    for pid, row in project_parameters.direct(v[:pos], "e607", ident).items():
                        native_slots[pid] = row["value"]
                    slots = [p for p in slots if p["id"] not in builtin_fields.SYMBOL_SLOTS]
                if self.project_fields is not None:
                    slots = project_parameters.split_slots(
                        ident, slots, self.project_fields, True
                    )
                self.symbol_rows[ident] = slots
            # A symbol may also carry counted text and thumbnail overrides
            # before its typed slot array. Require the exact definition ID.
            extra = []
            known = {p["id"] for p in self.symbol_rows.get(ident, [])}
            for hit in re.finditer(
                rb"(?=\x01\x00\x00\x00(....\x00{4}))",
                v[: pos if pos > 0 else 8192],
                re.S,
            ):
                key = struct.unpack("<q", hit[1])[0]
                spec = self.definitions.get(key)
                off = hit.start() + 12
                if not spec or key in known or off + 8 > len(v):
                    continue
                if spec["storage"] == "String":
                    val = read_text(v, off)
                    if not val or not val.isprintable():
                        continue
                elif (
                    spec["storage"] == "ElementId"
                    and spec["name"] == "Family Thumbnail"
                ):
                    val = struct.unpack_from("<q", v, off)[0]
                    if val not in self.headers:
                        continue
                else:
                    continue
                extra.append(dict(id=key, **spec, value=val, instance_slot=False))
                known.add(key)
            if extra:
                self.symbol_rows.setdefault(ident, []).extend(extra)
            if family_document and ident in self.names:
                self.builtins[ident] = {-1002001: self.names[ident], **native_slots}
                if family is not None:
                    label = family_name(self.families[family])
                    if label:
                        self.builtins[ident][-1002002] = label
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
        lights = {}
        shapes = {}
        repairs = {}
        for ident, v in self.instances.items():
            obj = self.items[ident]
            marker = transform_marker(v)
            if family_document and obj.get("level") == -1:
                # The level reference immediately precedes the instance
                # graphics mask. The transform offset varies by host layout.
                visible = v.find(struct.pack("<q", -1006205), 100, marker)
                if visible >= 138 and -1001808 in self.builtins.get(ident, {}):
                    ref = struct.unpack_from("<q", v, visible - 38)[0]
                    if (
                        self.record_tags.get(ref) == "e709"
                        and self.headers.get(ref, {}).get("category_id") == -2000240
                    ):
                        obj["level"] = ref
            geometry_id = None
            if marker >= 0 and marker + 110 <= len(v):
                geometry_id = struct.unpack_from("<q", v, marker + 102)[0]
                obj["geometry_id"] = geometry_id
                if geometry_id in self.cached and "group_definition_id" not in obj:
                    mullion = self.headers.get(ident, {}).get("category_id") == -2000171
                    category = self.headers.get(ident, {}).get("category_id")
                    shape_key = (geometry_id, category)
                    if shape_key not in shapes:
                        detail = not family_document and CATEGORIES.get(category) in {
                            "Mechanical Equipment",
                            "Lighting Fixtures",
                            "Lighting Devices",
                            "Site",
                            "Furniture",
                            "Specialty Equipment",
                            "Plumbing Equipment",
                            "Plumbing Fixtures",
                            "Fire Alarm Devices",
                        }
                        shapes[shape_key] = (
                            surface_mesh(
                                self.cached[geometry_id],
                                wall=True,
                                repair=True,
                                recover_tapers=True,
                                family_symbol=True,
                                symbol_details=True,
                            )
                            if detail
                            else None
                        ) or surface_mesh(
                            self.cached[geometry_id],
                            mullion=mullion,
                            family_symbol=family_document,
                            plumbing=category == -2001160,
                        )
                        if family_document:
                            from revit_records.geometry.surface import recover_symbol

                            repair = recover_symbol(
                                self.cached[geometry_id], shapes[shape_key]
                            )
                            if repair:
                                shapes[shape_key], total, drawn = repair
                                repairs[shape_key] = total, drawn
                    if shape_key in repairs:
                        obj["symbol_faces"], obj["symbol_faces_drawn"] = repairs[
                            shape_key
                        ]
                        if obj["symbol_faces_drawn"] < obj["symbol_faces"]:
                            obj["partial_geometry"] = True
                    if self.headers.get(ident, {}).get("category_id") == -2001120:
                        if geometry_id not in lights:
                            lights[geometry_id] = indexed_mesh(self.cached[geometry_id])
                        if lights[geometry_id]:
                            obj["_photometric"] = lights[geometry_id]
                    if not shapes[shape_key] and self.headers.get(ident, {}).get(
                        "category_id"
                    ) in (-2001360, -2001260, -2001370):
                        triangles = indexed_mesh(self.cached[geometry_id])
                        if triangles:
                            shapes[shape_key] = [triangles]
                    if (
                        category == -2001140
                        and not family_document
                        and len(shapes[shape_key]) > 1
                        and profile_references(self.cached[geometry_id])
                    ):
                        # Separate revolved pump bodies may occupy the same envelope.
                        obj["_profile_bodies"] = True
                    if shapes[shape_key]:
                        obj["_faces"] = shapes[shape_key]
            values = instance_entries(v, marker + 118, definitions)
            if self.project_fields is not None:
                values = project_parameters.split_slots(
                    ident, values, self.project_fields, False
                )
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
            cat = self.headers.get(ident, {}).get("category_id")
            if cat == -2000023:
                for pid, key in [(-1001210, "frame_material"), (-1001208, "finish")]:
                    pos = v.find(struct.pack("<q", pid), 100)
                    text = read_text(v, pos + 8) if pos >= 0 else None
                    if text and text.isprintable():
                        obj[key] = text
                for pid, key in [
                    (-1001305, "rough_width_mm"),
                    (-1001304, "rough_height_mm"),
                ]:
                    pos = v.find(struct.pack("<q", pid), 100)
                    if pos >= 0 and v[pos - 8 : pos] == b"\xff" * 8:
                        value = struct.unpack_from("<d", v, pos - 16)[0]
                        if 0.01 < value < 100:
                            obj[key] = mm(value)
            if cat in (-2000014, -2000023) and type_id in self.symbols:
                hosted(obj, v, self.symbols[type_id], self.items, cat)
            if self.project_defs:
                values.extend(project_text(v, self.project_defs))
            if geometry_id in self.symbol_rows:
                direct = {p["id"] for p in values}
                values.extend(
                    p
                    for p in self.symbol_rows[geometry_id]
                    if p["id"] not in direct and p["instance_slot"]
                )
            if values:
                obj["instance_parameters"] = values
        self.definitions.update(self.project_defs)
        from revit_records.geometry.flights import resolve_stairs

        resolve_stairs(self.stair_records, self.items, self.headers)
        from revit_records.geometry.stair_profiles import resolve_profiles

        resolve_profiles(self.stair_records, self.items, self.headers)
        if not family_document:
            from revit_records.geometry.placements import resolve_placements

            resolve_placements(self.cached, self.record_tags, self.headers, self.items)

        # Native host and spatial caches already use project coordinates.
        # Check both category and record class to avoid drawing symbol definitions.
        hosts = {
            "b50d": (-2008122, "PipeInsulation"),
            "760d": (-2008123, "DuctInsulation"),
            "7c0d": (-2008124, "DuctLining"),
            "8e0d": (-2008020, "FlexDuct"),
            "910d": (-2008050, "FlexPipe"),
            "2f0f": (-2000996, "ShaftOpening"),
            "0808": (-2002000, "FilledRegion"),
            "a811": (-2000181, "WallSweep"),
            "8310": (-2001392, "SlabEdge"),
            "da0f": (-2000123, "StairSupport"),
            "2306": (-2008185, "AnalyticalSpace"),
            "8b04": (-2000269, "Part"),
            "eb02": (-2000038, "Ceiling"),
            "0c0d": (-2000035, "FootPrintRoof"),
        }
        forms = {
            "6e08": "FreeFormElement",
            "ee04": "DirectShape",
            "bc07": "GeomCombination",
            "9006": "Extrusion",
            "b00e": "Revolution",
        }
        # Construction forms belong to a definition or a combined result.
        # Keep their records but avoid drawing a second, uncut solid.
        excluded = set()
        cutters = set()
        if family_document:
            combinations = {
                k: v
                for k, v in self.form_records.items()
                if self.record_tags[k] == "bc07" and k in self.cached
            }
            separate = {k: independent_operands(v) for k, v in combinations.items()}
            for k, parents in self.form_parents.items():
                # The combined solid replaces the original positive operand.
                for parent in parents.intersection(combinations):
                    v = combinations[parent]
                    if len(v) < 115:
                        continue
                    count = struct.unpack_from("<I", v, 111)[0]
                    if count <= (len(v) - 115) // 8 and k in struct.unpack_from(
                        f"<{count}q", v, 115
                    ):
                        excluded.add(k)
                        self.builtins[k].pop(-1001807, None)
                        break
            for k, v in self.form_records.items():
                if self.record_tags[k] != "9006":
                    continue
                key = struct.pack("<q", k)
                offset = v.find(key, 36, 64)
                if (
                    offset >= 0
                    and offset + 32 <= len(v)
                    and self.record_tags.get(
                        struct.unpack_from("<q", v, offset + 24)[0]
                    )
                    == "de05"
                ):
                    excluded.add(k)
                else:
                    parents = [
                        parent
                        for parent, other in combinations.items()
                        if key in other and struct.pack("<q", parent) in v
                    ]
                    if parents and all(k in separate[parent] for parent in parents):
                        cutters.add(k)
                    elif parents:
                        excluded.add(k)
            for k in excluded:
                self.items.pop(k, None)
        for ident, cache in self.cached.items():
            if ident in excluded:
                continue
            tag = self.record_tags.get(ident)
            meta = self.headers.get(ident, {})
            cat = meta.get("category_id")
            box = meta.get("bounds_3d_mm")
            if not box:
                continue
            native = (family_document and tag in forms) or tag == "ee04"
            if native:
                kind = forms[tag]
            elif tag == "c80e" and cat in (-2000160, -2003600):
                kind = "Room" if cat == -2000160 else "Space"
            elif tag in hosts and hosts[tag][0] == cat:
                kind = hosts[tag][1]
            else:
                continue
            if ident in self.items and not native:
                continue
            # A partial cylinder can close even while the outer Hermite
            # shell is missing. Resolve the whole grid before the fallback.
            groups = []
            if kind == "Revolution":
                groups = surface_mesh(
                    cache,
                    wall=True,
                    repair=True,
                    recover_tapers=True,
                    family_symbol=True,
                    freeform=True,
                )
            if native and b"\x01\x00\x00\x01" in cache:
                from revit_records.geometry.surface import hermite_patches

                if hermite_patches(cache):
                    groups = surface_mesh(
                        cache, wall=True, repair=True, recover_tapers=True
                    )
            groups = (
                groups
                or surface_mesh(cache, wall=True)
                or surface_mesh(cache, wall=True, repair=True, recover_tapers=native)
            )
            if not groups and tag in ("da0f", "8310"):
                groups = surface_mesh(cache, wall=True, symbol_details=True)
            if not groups and tag in ("b50d", "0c0d"):
                groups = surface_mesh(cache, wall=True, extra_edges=True)
            if not groups and tag == "ee04":
                groups = surface_mesh(cache, wall=True, direct_shape=True)
            if tag == "2f0f":
                groups = surface_mesh(cache, wall=True, shaft=True)
            if tag == "0808":
                from revit_records.geometry.surface import filled_region

                groups = [filled_region(cache)]
            faces = [face for group in groups for face in group]

            def inside_bounds():
                return all(
                    lo - 0.1 <= x <= hi + 0.1
                    for face in faces
                    for pt in face
                    for x, lo, hi in zip(pt, *box)
                )

            # A curved tube may extend beyond the box of its sampled edges.
            # Check this against all six trim limits before falling back.
            recovered = False
            if native and faces and not inside_bounds():
                if kind == "FreeFormElement" and cache.count(b"\x04\x00\x08\x01") == 2:
                    from revit_records.geometry.surface import recover_freeform

                    patch_counts = {}
                    replacement = recover_freeform(cache, [], box, patch_counts)
                    if replacement:
                        recovered = True
                        faces = replacement
                if not recovered:
                    groups = surface_mesh(
                        cache,
                        wall=True,
                        repair=True,
                        recover_tapers=True,
                        trim_chords=True,
                    )
                    faces = [face for group in groups for face in group]
            if (
                not recovered
                and kind == "FreeFormElement"
                and (b"\x04\x00\x08\x01" in cache or b"\x04\x86\x08\x00" in cache)
            ):
                from revit_records.geometry.surface import recover_freeform

                patch_counts = {}
                replacement = recover_freeform(cache, faces, box, patch_counts)
                if replacement:
                    recovered = True
                    faces = replacement
            if recovered or (faces and inside_bounds()):
                item = self.items.setdefault(ident, dict(id=ident, kind=kind))
                item.update(
                    geometry_source=(
                        "linked family faces"
                        if native and family_document
                        else "linked project faces"
                    ),
                    _faces=faces,
                )
                if recovered:
                    item.update(patch_counts)
                    item.update(
                        geometry_source="RFA curved surfaces (partial)",
                        partial_geometry=True,
                    )
                if kind == "ShaftOpening":
                    # Draw the boundary of the void without filling it back in.
                    edges = {
                        tuple(
                            sorted(
                                (
                                    tuple(round(x, 3) for x in a),
                                    tuple(round(x, 3) for x in b),
                                )
                            )
                        )
                        for face in faces
                        for a, b in zip(face, face[1:] + face[:1])
                    }
                    item.update(
                        _faces=sorted(edges),
                        cut_floor_ids=self.shaft_links.get(ident, []),
                    )
                    for floor in item["cut_floor_ids"]:
                        self.items[floor].setdefault("shaft_ids", []).append(ident)
                if ident in cutters:
                    item["construction_operand"] = True
                if native and cat in self.names:
                    item["category"] = self.names[cat]
        for ident, obj in self.items.items():
            if obj.get("opening_ids") and obj["kind"] == "AnalyticalPanel":
                holes = [self.items.get(k, {}) for k in obj["opening_ids"]]
                if all(h.get("kind") == "AnalyticalOpening" for h in holes):
                    obj["opening_boundaries_mm"] = [h["boundary_mm"] for h in holes]
                    for hole in holes:
                        hole["host"] = ident
            if obj.get("opening_ids") and obj["kind"] == "EnergyAnalysisSurface":
                children = [self.items.get(k, {}) for k in obj["opening_ids"]]
                if all(c.get("kind") == "EnergyAnalysisOpening" for c in children):
                    obj["opening_boundaries_mm"] = [c["boundary_mm"] for c in children]
            obj.update(self.headers.get(ident, {}))
            if obj.get("category_id") in CATEGORIES:
                obj["category"] = CATEGORIES[obj["category_id"]]
            if obj["kind"] == "FamilyInstance":
                obj["children"] = [
                    k
                    for k in obj["children"]
                    if self.items.get(k, {}).get("parent") == ident
                ]
            if obj["kind"] == "WallByFace" and ident in self.cached:
                from revit_records.geometry.ruled import ruled_panel

                faces = ruled_panel(self.cached[ident], obj.get("bounds_3d_mm"))
                if faces:
                    obj["_faces"] = faces
                    obj["geometry_source"] = "paired Hermite boundaries"
            option = obj.get("design_option_id")
            if option == -1:
                obj["design_option"] = "Main Model"
            elif option in self.options:
                title, parent = self.options[option]
                if self.option_sets.get(parent):
                    obj["design_option"] = self.option_sets[parent] + " : " + title
            if (
                obj.get("category") == "Doors"
                and obj.get("sill_mm") is not None
                and obj.get("height_mm") is not None
            ):
                obj["head_height_mm"] = round(obj["sill_mm"] + obj["height_mm"], 3)
            if obj["kind"] in ("Wall", "Floor") and ident in self.cached:
                finish_ids = []
                faces = [
                    face
                    for group in (
                        surface_mesh(self.cached[ident], wall=True, finish_ids=finish_ids)
                        or surface_mesh(self.cached[ident], wall=True, extra_edges=True, finish_ids=finish_ids)
                        or surface_mesh(self.cached[ident], finish_ids=finish_ids)
                        or surface_mesh(self.cached[ident], wall=True, repair=True, finish_ids=finish_ids)
                    )
                    for face in group
                ]
                box = obj.get("bounds_3d_mm")
                if (
                    faces
                    and box
                    and all(
                        a - 0.1 <= x <= b + 0.1
                        for face in faces
                        for pt in face
                        for x, a, b in zip(pt, *box)
                    )
                ):
                    obj["_faces"] = faces
                    if len(finish_ids) == len(faces):
                        obj["_finish_ids"] = [
                            k if -1002550 in self.builtins.get(k, {}) else None for k in finish_ids
                        ]
                    obj["geometry_source"] = "linked " + obj["kind"].lower() + " faces"
            if obj["kind"] == "Wall":
                wall_data = obj.pop("_wall_data", b"")
                links = obj.pop("_type_candidates", {})
                candidates = self.wall_symbols.intersection(links)
                if len(candidates) == 1:
                    obj["type_id"] = candidates.pop()
                    top = links[obj["type_id"]]
                    anchor = wall_data.find(bytes.fromhex("fd0201000000"), 30, 70)
                    if wall_data[anchor + 73 : anchor + 79] == bytes.fromhex(
                        "ffffffff4e09"
                    ) and wall_data[anchor + 83] in (0, 1):
                        obj["room_bounding"] = wall_data[anchor + 83]
                    # Wall attachment descriptors follow the dimension array.
                    hpos = wall_data.find(struct.pack("<q", -1001101), 150, 650)
                    if hpos >= 0:
                        region = wall_data[hpos + 8 : hpos + 150]
                        if bytes.fromhex("ffffffff6411") in region:
                            attached = (
                                bytes.fromhex("ffffffffb609ffffffff6411") in region
                            )
                            if not attached:
                                obj["top_attached"] = obj["base_attached"] = 0
                            else:
                                obj["attachment_present"] = True
                    j = wall_data.find(
                        struct.pack("<qq", obj["type_id"], top), 150, 320
                    )
                    if j >= 0 and j + 72 <= len(wall_data):
                        loc, section = struct.unpack_from("<ii", wall_data, j + 64)
                        if 0 <= loc <= 5:
                            obj["location_line"] = loc
                        if 0 <= section <= 2:
                            obj["cross_section"] = section
                    if top == -1:
                        h = wall_data.find(struct.pack("<q", -1001105), 150, 650)
                        if h >= 8:
                            value = struct.unpack_from("<d", wall_data, h - 8)[0]
                            if 0 < value < 1e5:
                                obj["unconnected_height_mm"] = mm(value)
                    if top == -1 or self.items.get(top, {}).get("kind") == "Level":
                        obj["top_constraint_id"] = top
                        bottom = self.items.get(obj.get("level"), {}).get(
                            "elevation_mm"
                        )
                        upper = self.items.get(top, {}).get("elevation_mm")
                        if None not in (
                            bottom,
                            upper,
                            obj.get("base_offset_mm"),
                            obj.get("top_offset_mm"),
                        ):
                            height = (
                                upper
                                + obj["top_offset_mm"]
                                - bottom
                                - obj["base_offset_mm"]
                            )
                            if height > 0:
                                obj["unconnected_height_mm"] = round(height, 3)
                elif obj.get("type_id") not in self.wall_symbols:
                    obj.pop("type_id", None)
            if obj["kind"] == "Wall" and obj.get("type_id") in self.widths:
                obj["width_mm"] = self.widths[obj["type_id"]]
                from revit_records.geometry.mesh import wall_quantities

                wall_quantities(obj)
            if obj.get("type_id") in self.names:
                obj["type_name"] = self.names[obj["type_id"]]
            if obj["kind"] in ("Wall", "Floor") and obj.get("type_id") in self.assemblies:
                obj.update(self.assemblies[obj["type_id"]])
        if self.cad_instances:
            from revit_records.decode.systems import cad_lines

            for key, v in self.cad_instances.items():
                meta = self.headers.get(key, {})
                if key not in self.items and meta.get("category_id") == -2000196:
                    obj = cad_lines(v, self.cached)
                    if obj:
                        self.items[key] = dict(
                            id=key, category=CATEGORIES[-2000196], **meta, **obj
                        )
        return [
            r
            for r in self.items.values()
            if r["kind"] != "ModelLine" or r.get("category_id") == -2000051
        ]


def hosted(obj, v, symbol, items, cat):
    anchor = v.find(bytes.fromhex("fd0201000000"), 30, 70)
    if (
        anchor < 0
        or anchor + 107 > len(v)
        or v[anchor + 77 : anchor + 79] != bytes.fromhex("9f09")
    ):
        return
    host = struct.unpack_from("<q", v, anchor + 99)[0]
    if items.get(host, {}).get("kind") != "Wall":
        return
    obj["host"] = host
    sill = struct.unpack_from("<d", v, anchor + 83)[0]
    if abs(sill) < 10000:
        obj["sill_mm"] = mm(sill)
    for key, pid in [("width_mm", -1001301), ("height_mm", -1001300)]:
        pos = symbol.find(b"\xff" * 8 + struct.pack("<q", pid))
        if pos >= 8:
            value = struct.unpack_from("<d", symbol, pos - 8)[0]
            if 0.01 < value < 100:
                obj[key] = mm(value)
        if cat == -2000023:
            # Explicit dimensions on a placed door override symbol defaults.
            override = v.find(b"\xff" * 8 + struct.pack("<q", pid), 100)
            if override >= 8:
                value = struct.unpack_from("<d", v, override - 8)[0]
                if 0 < value < 100:
                    obj[key] = mm(value)
            if (
                key == "height_mm"
                and key not in obj
                and pos >= 8
                and struct.unpack_from("<d", symbol, pos - 8)[0] == 0
                and "sill_mm" in obj
            ):
                obj["head_height_mm"] = obj["sill_mm"]
    if cat == -2000023 and not obj.get("mark"):
        for m in re.finditer(rb"\x02\x00\x00\x00", v[max(0, len(v) - 540) :]):
            pos = max(0, len(v) - 540) + m.end()
            label = read_text(v, pos)
            if (
                label
                and label.isprintable()
                and pos + 4 + len(label.encode("utf-16le")) in (len(v) - 9, len(v) - 17)
            ):
                obj["mark"] = label
