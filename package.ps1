python -m PyInstaller --clean --noconfirm --onefile --windowed --name RevitRecords --add-data "revit_records/reports/templates:revit_records/reports/templates" --specpath . --workpath output/build --distpath output explorer.py
if ($LASTEXITCODE) { throw "Packaging failed" }
Copy-Item packaging/windows/Start-WebGL.cmd output/
Compress-Archive -Path output/RevitRecords.exe,output/Start-WebGL.cmd -DestinationPath output/RevitRecords-WebGL.zip -Force
