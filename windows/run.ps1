# Run from a regular-user PowerShell. No installer, elevation or automatic dependency installation.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = (& py -3 -c 'import sys; print(sys.executable)').Trim()
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Python 3 is required. Install it using the official Python instructions.'
}
if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    throw 'The .NET 10 SDK is required for this source preview.'
}
& dotnet run --project (Join-Path $PSScriptRoot 'FreeMCP.Desktop/FreeMCP.Desktop.csproj') -- $python $root
exit $LASTEXITCODE
