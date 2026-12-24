param([string]$RevitDir = "$env:ProgramFiles\Autodesk\Revit 2026")
$ErrorActionPreference = 'Stop'
$root = Split-Path (Get-Command dotnet).Source
$compiler = Join-Path $root "sdk\$(dotnet --version)\Roslyn\bincore\csc.dll"
$api = Join-Path $RevitDir "RevitAPI.dll"
$runtime = Get-ChildItem "$root\shared\Microsoft.NETCore.App" -Directory |
    Where-Object Name -Like '10.*' | Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
if (!$runtime) {throw 'Install .NET 10 runtime for Revit 2026.5'}
$refs = foreach ($assembly in 'System.Private.CoreLib','System.Runtime','System.Collections','System.Linq','System.Text.Json','System.Runtime.InteropServices','System.ObjectModel','System.Memory') {
    "/reference:$($runtime.FullName)\$assembly.dll"
}
dotnet $compiler /nologo /target:library /nullable:enable /optimize+ /nostdlib $refs "/reference:$api" "/out:$PSScriptRoot\RevitRecords.dll" "$PSScriptRoot\Extractor.cs" "$PSScriptRoot\ViewFilters.cs" "$PSScriptRoot\DetailReference.cs" "$PSScriptRoot\ProjectBrowser.cs" "$PSScriptRoot\Coordination.cs"
if ($LASTEXITCODE) {throw 'Compilation failed'}
