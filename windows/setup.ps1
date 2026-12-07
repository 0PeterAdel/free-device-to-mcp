# Regular-user prerequisite setup. Private storage uses native Windows APIs.
param([string]$PythonExecutable)
$ErrorActionPreference = 'Stop'
$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run setup as a regular user, not Administrator.'
}
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($PythonExecutable) {
    if (-not [IO.Path]::IsPathRooted($PythonExecutable) -or -not (Test-Path -LiteralPath $PythonExecutable -PathType Leaf)) {
        throw 'The supplied Python interpreter must be an existing absolute path.'
    }
    $python = (& $PythonExecutable -I -c 'import sys; assert sys.version_info >= (3, 11); print(sys.executable)')
} else {
    $python = (& py -3 -I -c 'import sys; assert sys.version_info >= (3, 11); print(sys.executable)')
}
if ($LASTEXITCODE -ne 0 -or -not $python -or -not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Python 3.11 or newer is required.'
}
Push-Location $root
try {
    & $python -c 'import sys; from prototype.windows_private import available; sys.exit(0 if available() else 1)'
    if ($LASTEXITCODE -ne 0) { throw 'Native private storage is unavailable. No plaintext fallback.' }
    Write-Host 'Native private storage is ready; no pywin32 installation required.'
    & $python -c 'import PIL'
    if ($LASTEXITCODE -ne 0) {
        $answer = Read-Host 'Install Pillow for local screen capture from PyPI? [y/N]'
        if ($answer -match '^(y|yes)$') {
            $pipArgs = @('-m', 'pip', '--isolated', 'install', '--only-binary=:all:', '--index-url', 'https://pypi.org/simple', 'Pillow')
            & $python -c 'import sys; sys.exit(0 if sys.prefix == sys.base_prefix else 1)'
            if ($LASTEXITCODE -eq 0) { $pipArgs += '--user' }
            & $python @pipArgs
            if ($LASTEXITCODE -ne 0) { throw 'Screen capture dependency installation failed.' }
            & $python -c 'import PIL'
            if ($LASTEXITCODE -ne 0) { throw 'Pillow verification failed.' }
        }
    }
    Write-Host 'Setup complete. Existing accounts and saved Full Access are preserved; first-time pairing still requires local consent.'
} finally { Pop-Location }
