"""Build the static site from an explicit allowlist. Run in the repo root."""

from pathlib import Path
from routes import build_routes
from plate import build_plate
from pivot import build_pivot
from support import build_support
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
    "": "__init__ reader raw_archive",
    "decode": "__init__ builtin_fields coordination drafting fabrication family_structure family_styles lifecycle parameters project_info project_parameters relations schedules semantics settings systems view_filters",
    "geometry": "__init__ analytical flights measure mesh placements primitives ruled stair_profiles surface",
    "reports": "__init__ model drafting steel webgl",
}
with ZipFile(out / "reader.zip", "w", ZIP_DEFLATED) as archive:
    for folder, names in modules.items():
        for name in names.split():
            archive.write(package / folder / (name + ".py"))
    for name in ("webgl.html", "viewer.html", "family_preview.js"):
        archive.write(package / "reports/templates" / name)
    archive.write("reader.py")
    with ZipFile(tools / "olefile-0.47-py2.py3-none-any.whl") as wheel:
        for name in wheel.namelist():
            if name.startswith("olefile/") or "LICENSE" in name:
                archive.writestr(wheel.getinfo(name), wheel.read(name))
for name in ("index.html", "worker.js", "app.js"):
    copyfile(Path("site") / name, out / name)

# Reuse the original model payloads with the same viewer as fresh imports.
template = (package / "reports/templates/webgl.html").read_text(encoding="utf8")
template = template.replace("/*__FAMILY_ENGINE__*/", (package / "reports/templates/family_preview.js").read_text(encoding="utf8"))
copyfile("examples/atlas/Atlas.html", out / "Atlas.html")
(out / "Plate.html").write_text(build_plate(template), encoding="utf8")
(out / "Pivot.html").write_text(build_pivot(template), encoding="utf8")
(out / "Reach.html").write_text(build_pivot(template, reach=True), encoding="utf8")
(out / "Support.html").write_text(build_support(template), encoding="utf8")
for source in (
    Path("site/house.html"),
    Path("examples/stages/Stages.html"),
    Path("examples/stages/Coordination.html"),
    Path("examples/finishes/Finishes.html"),
    Path("examples/finishes/DetailLevels.html"),
    Path("examples/browser/DrawingSet.html"),
    Path("examples/webgl/Nested.html"),
    Path("examples/webgl/Bay.html"),
    Path("examples/webgl/Rail.html"),
    Path("examples/filters/Filters.html"),
    Path("examples/systems/Steel.html"),
    Path("examples/systems/Systems.html"),
):
    page = source.read_text(encoding="utf8")
    result = template
    for key in ("scene", "info"):
        payload = page.split(f'id="{key}">', 1)[1].split("</script>", 1)[0]
        result = result.replace(f"__{key.upper()}__", payload, 1)
    (out / source.name).write_text(result, encoding="utf8")

copyfile("examples/details/Details.html", out / "Details.html")
build_routes(out)
