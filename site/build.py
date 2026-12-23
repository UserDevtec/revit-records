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
# Include only the offline reader, never desktop code or local reports.
package = Path("revit_records")
modules = {
    "": "__init__ reader",
    "decode": "__init__ builtin_fields family_structure parameters project_info relations semantics settings systems view_filters",
    "geometry": "__init__ analytical flights measure mesh primitives ruled stair_profiles surface",
    "reports": "__init__ model steel webgl",
}
with ZipFile(out / "reader.zip", "w", ZIP_DEFLATED) as archive:
    for folder, names in modules.items():
        for name in names.split():
            archive.write(package / folder / (name + ".py"))
    for name in ("webgl.html", "viewer.html"):
        archive.write(package / "reports/templates" / name)
    archive.write("reader.py")
    with ZipFile(tools / "olefile-0.47-py2.py3-none-any.whl") as wheel:
        for name in wheel.namelist():
            if name.startswith("olefile/") or "LICENSE" in name:
                archive.writestr(wheel.getinfo(name), wheel.read(name))
for name in ("index.html", "worker.js", "app.js", "house.html"):
    if (Path("site") / name).exists():
        copyfile(Path("site") / name, out / name)
for name in ("Nested", "Bay"):
    copyfile(Path("examples/webgl") / (name + ".html"), out / (name + ".html"))
copyfile(Path("examples/filters/Filters.html"), out / "Filters.html")
copyfile(Path("examples/atlas/Atlas.html"), out / "Atlas.html")
for name in ("Steel.html", "Systems.html"):
    copyfile(Path("examples/systems") / name, out / name)
