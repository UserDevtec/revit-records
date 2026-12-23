"""Send decoded physical meshes to a new drawing using Open CAD Studio MCP."""

import json, subprocess, os, sys, re, time, uuid
from pathlib import Path


class OCS:
    def __init__(self):
        self.p = subprocess.Popen(
            [
                os.environ.get(
                    "OPEN_CAD_STUDIO",
                    "C:/Program Files/Open CAD Studio/OpenCADStudio.exe",
                ),
                "--mcp",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.n = 0
        self.rpc(
            "initialize",
            dict(
                protocolVersion="2025-11-25",
                capabilities={},
                clientInfo=dict(name="Revit Records", version="1"),
            ),
        )
        self.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.p.stdin.flush()

    def rpc(self, method, params={}):
        self.n += 1
        self.p.stdin.write(
            json.dumps(dict(jsonrpc="2.0", id=self.n, method=method, params=params))
            + "\n"
        )
        self.p.stdin.flush()
        for line in self.p.stdout:
            r = json.loads(line)
            if r.get("id") == self.n:
                if "error" in r:
                    raise RuntimeError(r["error"])
                return r["result"]
        raise RuntimeError("MCP closed")

    def call(self, name, **args):
        r = self.rpc("tools/call", dict(name=name, arguments=args))
        if r.get("isError"):
            raise RuntimeError(str(r["content"])[:400])
        return r.get("structuredContent") or json.loads(r["content"][0]["text"])

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)

    def connect(self):
        s = self.call("ocs_sessions", launch_if_none=False)["result"]
        if len(s) != 1:
            raise RuntimeError("Select one Open CAD Studio session")
        self.sid = s[0]["session_id"]
        return self

    def read(self, op, **kw):
        return self.call("ocs_read", ocs_session_id=self.sid, op=op, parameters=kw)

    def execute(self, op, **kwargs):
        key = uuid.uuid4().hex
        result = self.call(
            "ocs_execute",
            ocs_session_id=self.sid,
            request=dict(op=op, request_id=key, **kwargs),
            wait_seconds=60,
        )
        deadline = time.monotonic() + 600
        while result.get("status") in ("accepted", "running"):
            if time.monotonic() > deadline:
                raise TimeoutError(key)
            time.sleep(1)
            result = self.read("operation", request_id=key)
        if result.get("status") != "completed":
            raise RuntimeError(str(result)[:400])
        return result


def geometry(folder):
    rows = {
        r["id"]: r
        for r in json.loads((folder / "model.json").read_text(encoding="utf8"))[
            "candidates"
        ]
    }
    objects = {}
    count = 0
    for line in (folder / "geometry.obj").read_text().splitlines():
        if line.startswith("o "):
            key = int(line.split("_")[-1])
            r = rows[key]
            cat = r.get("category") or r["kind"]
            offset = count + 1
            verts = []
            faces = []
            if cat in ("Analytical Surfaces", "Analytical Spaces", "Rooms", "Spaces"):
                continue
            layer = "RVT_" + re.sub("[^A-Za-z0-9_-]", "_", cat)
            color = {
                "Walls": (167, 190, 201),
                "Doors": (200, 111, 50),
                "Windows": (66, 166, 210),
                "Floors": (75, 158, 142),
                "Stair Landings": (150, 104, 197),
                "Stair Runs": (183, 139, 220),
                "Railings": (230, 164, 50),
                "Curtain Panels": (91, 151, 192),
                "Curtain Wall Mullions": (74, 90, 116),
            }.get(cat, (161, 148, 128))
            objects[key] = dict(
                type="PolyfaceMesh",
                layer=layer,
                true_color=color,
                vertices=verts,
                faces=faces,
            )
        elif line.startswith("v "):
            count += 1
            verts.append(list(map(float, line.split()[1:])))
        elif line.startswith("f "):
            face = [int(i) - offset for i in line.split()[1:]]
            if len(face) <= 4:
                faces.append(face)
            else:
                faces.extend(
                    [[face[0], face[j], face[j + 1]] for j in range(1, len(face) - 1)]
                )
    return rows, {i: o for i, o in objects.items() if o["faces"]}


def fields(r):
    info = [
        f"{k}={v}" for k, v in r.items() if isinstance(v, (str, float, int)) and v != ""
    ]
    for kind in ("instance_parameters", "type_parameters"):
        for p in r.get(kind, []):
            info.append(
                kind.split("_")[0]
                + "."
                + p["name"]
                + "="
                + str(p.get("value_mm", p["value"]))
                + (" mm" if "value_mm" in p else "")
            )
    return [
        dict(code=1000, value=x.replace("\n", " ")[:220])
        for x in info
        if len(x.encode("utf8")) <= 240
    ][:55]


def send(c, folder, doc, mapping=None):
    rows, objects = geometry(folder)
    print(
        "meshes",
        len(objects),
        "vertices",
        sum(len(o["vertices"]) for o in objects.values()),
        flush=True,
    )

    def exe(op, **kw):
        result = c.execute(op, document_id=doc, **kw)
        if op == "batch" and result.get("completed_steps") != len(kw["steps"]):
            raise ValueError("Partial batch")
        return result.get("result", {})

    mapping = mapping or {}
    pending = [k for k in objects if str(k) not in mapping]
    while pending:
        keys = []
        size = 0
        for k in pending[:120]:
            add = len(json.dumps(objects[k]))
            if size + add > 930000:
                break
            keys.append(k)
            size += add
        if not keys:
            raise ValueError("Individual mesh exceeds MCP request limit")
        del pending[: len(keys)]
        handles = exe("entities_create", entities=[objects[k] for k in keys])["handles"]
        if len(handles) != len(keys):
            raise ValueError("Unexpected object count")
        mapping.update(zip(keys, handles))
        (folder / "cad-handles.json").write_text(json.dumps(mapping))
        steps = [
            dict(op="xdata_set", handles=[h], app="REVIT_RECORDS", data=fields(rows[k]))
            for k, h in zip(keys, handles)
        ]
        for j in range(0, len(steps), 60):
            exe("batch", steps=steps[j : j + 60])
        print("Transferred", len(mapping), flush=True)
    return mapping


def save(c, doc, path, mapping):
    c.execute("run", document_id=doc, cmd="ZOOM E")
    result = c.execute("save", document_id=doc, path=str(path))["result"]
    if result.get("dropped_on_save") or not path.is_file():
        raise RuntimeError(result)
    for j in range(0, len(mapping), 100):
        pairs = list(mapping.items())[j : j + 100]
        info = c.read(
            "xdata_get",
            document_id=doc,
            handles=[h for _, h in pairs],
            app="REVIT_RECORDS",
        )
        returned = {
            item["handle"]: item["xdata"]["REVIT_RECORDS"] for item in info["items"]
        }
        if not all("id=" + str(key) in returned[h] for key, h in pairs):
            raise RuntimeError("Missing CAD metadata")
    print("Saved and checked", len(mapping), path)


def export_dwg(folder, target):
    target = target.resolve()
    if target.exists() or target.suffix.lower() != ".dwg":
        raise ValueError("Choose a new DWG path")
    c = OCS().connect()
    try:
        doc = c.execute("new")["state"]["document_id"]
        print("Drawing", doc, flush=True)
        mapping = send(c, folder, doc)
        save(c, doc, target, mapping)
    finally:
        c.close()


if __name__ == "__main__":
    export_dwg(Path(sys.argv[1]), Path(sys.argv[2]))
