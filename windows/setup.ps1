# Explicit one-time regular-user setup of the private account storage dependency.
$ErrorActionPreference = 'Stop'
$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run setup as a regular user, not Administrator.'
}
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = (& py -3 -c 'import sys; print(sys.executable)').Trim()
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Python 3.11 or newer is required.'
}
Push-Location $root
try {
    & $python -c 'import sys; from prototype.windows_private import available; sys.exit(0 if available() else 1)'
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'FreeMCP uses pywin32 for current-user DPAPI encryption and private ACLs.'
        $answer = Read-Host 'Install pywin32 into this Python environment from PyPI? [y/N]'
        if ($answer -notmatch '^(y|yes)$') { throw 'Private storage setup declined. Portable temporary sessions remain available.' }
        & $python (Join-Path $root "windows_lifecycle.py") install-storage
        if ($LASTEXITCODE -ne 0) { throw 'Private storage dependency installation failed.' }
    }
    & $python -c 'import sys; from prototype.windows_private import available; sys.exit(0 if available() else 1)'
    if ($LASTEXITCODE -ne 0) { throw 'Private storage is unavailable.' }
    & $python -c 'import PIL'
    if ($LASTEXITCODE -ne 0) {
        $answer = Read-Host 'Install Pillow for local screen capture from PyPI? [y/N]'
        if ($answer -match '^(y|yes) Existing accounts and saved Full Access are preserved; first-time pairing still requires local consent.'
} finally { Pop-Location }
) {
            & $python -m pip --isolated install --user --only-binary=:all: --index-url https://pypi.org/simple Pillow
            if ($LASTEXITCODE -ne 0) { throw 'Screen capture dependency installation failed.' }
        }
    }
    Write-Host 'Private storage is ready. Existing accounts and saved Full Access are preserved; first-time pairing still requires local consent.'
} finally { Pop-Location }
