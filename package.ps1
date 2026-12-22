python -m PyInstaller --clean --noconfirm --onefile --windowed --name RevitRecords --add-data "viewer.html:." --specpath . --workpath output/build --distpath output explorer.py
if ($LASTEXITCODE) { throw "Packaging failed" }
