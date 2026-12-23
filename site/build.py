"""Build the static site from an explicit allowlist. Run in the repo root."""

from pathlib import Path
from shutil import copyfile
from zipfile import ZipFile, ZIP_DEFLATED

out = Path("output/pages")
out.mkdir(parents=True, exist_ok=True)
tools = Path("output/site-tools")
(out / ".nojekyll").touch()
for (
    name
) in "pyodide.js pyodide.asm.js pyodide.asm.wasm pyodide-lock.json python_stdlib.zip".split():
    copyfile(tools / "node_modules/pyodide" / name, out / name)
copyfile(tools / "LICENSE-pyodide.txt", out / "LICENSE-pyodide.txt")
modules = "analytical audit_surfaces builtin_fields family_structure flights geometry mesh model parameters project_info reader relations ruled semantics stair_profiles surface webgl"
with ZipFile(out / "reader.zip", "w", ZIP_DEFLATED) as archive:
    for name in modules.split():
        archive.write(name + ".py")
    for name in ("webgl.html", "viewer.html"):
        archive.write(name)
    with ZipFile(tools / "olefile-0.47-py2.py3-none-any.whl") as wheel:
        for name in wheel.namelist():
            if name.startswith("olefile/") or "LICENSE" in name:
                archive.writestr(name, wheel.read(name))
for name in ("index.html", "worker.js", "app.js", "house.html"):
    if (Path("site") / name).exists():
        copyfile(Path("site") / name, out / name)
for name in ("Nested", "Bay"):
    copyfile(Path("examples/webgl") / (name + ".html"), out / (name + ".html"))
