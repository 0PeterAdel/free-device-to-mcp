# Hosted runner capability check, not a clean physical Windows installation.
# Download/install only missing prerequisites on the disposable runner.
# Never uninstall existing runner components or use real ngrok credentials.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
function Note([string]$Message) {
    Write-Host $Message
    if ($env:GITHUB_STEP_SUMMARY) { Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY -Value "$Message" }
}
$winget = Join-Path $env:LOCALAPPDATA 'Microsoft/WindowsApps/winget.exe'
if (-not (Test-Path -LiteralPath $winget)) {
    Note 'SKIPPED live dependency installation: Windows App Installer/WinGet is not available to the hosted runner user.'
    exit 0
}
& $winget --version
if ($LASTEXITCODE -ne 0) {
    Note 'SKIPPED live dependency installation: WinGet cannot run in this hosted session.'
    exit 0
}
$packages = @(
    @{Id='Python.Python.3.13'; Present={ & py -3 -I -c 'import sys; assert sys.version_info >= (3,11)' 2>$null; $LASTEXITCODE -eq 0 }},
    @{Id='Ngrok.Ngrok'; Present={ & python -c 'import start,sys; p=start.ngrok_binary(); v=start.ngrok_version(p) if p else None; sys.exit(0 if p and v is not None and v >= start.MIN_NGROK_FREE_VERSION else 1)'; $LASTEXITCODE -eq 0 }},
    @{Id='Microsoft.EdgeWebView2Runtime'; Present={ & python -c 'from prototype.windows_desktop import runtime_present; import sys; sys.exit(0 if runtime_present() else 1)'; $LASTEXITCODE -eq 0 }}
)
foreach ($package in $packages) {
    # Probe exact IDs from the same source and flags used by native setup.
    & $winget show --id $package.Id --exact --source winget --accept-source-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0) { throw "WinGet source lookup failed: $($package.Id)" }
    if (& $package.Present) {
        Note "PREINSTALLED: $($package.Id) (download/install not exercised)"
        continue
    }
    & $winget install --id $package.Id --exact --source winget --scope user --silent --accept-source-agreements --accept-package-agreements --disable-interactivity
    $code = $LASTEXITCODE
    if ($code -ne 0 -and $code -ne -1978335189) { throw "WinGet install failed: $($package.Id) ($code)" }
    if ($package.Id -eq 'Ngrok.Ngrok' -and -not (& $package.Present)) {
        # WinGet x64/x86 currently falls back to Ngrok.Ngrok 3.3.1 because 3.39.13
        # only publishes an arm64 manifest; exercise the same self-updater as Setup.
        $ngrokPath = & python -c 'import start; print(start.ngrok_binary() or "")'
        if ($ngrokPath) {
            & $ngrokPath update
            if ($LASTEXITCODE -ne 0) { throw "ngrok self-update failed ($LASTEXITCODE)" }
        }
    }
    # The existing process PATH is deliberately not refreshed.
    if (-not (& $package.Present)) { throw "Installed component not detectable: $($package.Id)" }
    Note "INSTALLED AND DETECTED: $($package.Id)"
}
Note 'Hosted WinGet checks complete; no real account authentication or provider connection was attempted.'
exit 0
