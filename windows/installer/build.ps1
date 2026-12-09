# Build from the exact reviewed checkout and an already published single-file
# desktop executable. No network downloads or release publication are performed.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('win-x64','win-x86','win-arm64')][string]$Rid,
    [Parameter(Mandatory)][string]$DesktopExe,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+(\.\d+)?$')][string]$Version
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$desktop = (Resolve-Path -LiteralPath $DesktopExe).Path
$out = [IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Force -Path $out | Out-Null
$command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
$iscc = if ($command) { $command.Source } else { Join-Path "${env:ProgramFiles(x86)}" 'Inno Setup 6/ISCC.exe' }
if (-not (Test-Path -LiteralPath $iscc -PathType Leaf)) { throw 'Inno Setup 6.4 or newer is required on the build machine.' }
$stage = Join-Path ([IO.Path]::GetTempPath()) ('freemcp-installer-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
try {
    # Deliberate allowlist: never include .git, developer settings, test data,
    # cached credentials, local configuration or other working-tree content.
    $files = @('start.py','setup_wizard.py','windows_lifecycle.py','stable_update.py',
        'freemcp.py','desktop_app.py','native_screen.py','portable_screen.py',
        'LICENSE','README.md','windows/setup.ps1','windows/first_run.py','windows/desktop-packages.json',
        'docs/installation.md','docs/clients.md','docs/execution.md','docs/validation.md',
        'docs/device-workspaces.md')
    $files += @(
        'prototype/client_registry.py','prototype/file_scopes.py',
        'prototype/free_device_to_mcp.py','prototype/job_archive.py',
        'prototype/oauth_sessions.py','prototype/platform_diagnostics.py',
        'prototype/screen_access.py','prototype/windows_desktop.py',
        'prototype/windows_private.py'
    )
    foreach ($file in $files) {
        $source = Join-Path $root $file
        $dest = Join-Path $stage $file
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "Missing package file: $file" }
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
        Copy-Item -LiteralPath $source -Destination $dest
    }
    # Reuse the actual shared dashboard logo, rather than a generic Setup icon.
    $source = Get-Content -LiteralPath (Join-Path $root 'prototype/free_device_to_mcp.py') -Raw
    $match = [regex]::Match($source, "ICON_PNG=base64\.b64decode\('([A-Za-z0-9+/=]+)'\)")
    if (-not $match.Success) { throw 'Shared FreeMCP logo not found' }
    [IO.File]::WriteAllBytes((Join-Path $stage 'FreeMCP-brand.png'), [Convert]::FromBase64String($match.Groups[1].Value))
    # Inno's tall illustration is not a square icon. Create proportionate
    # artwork with a centered, unscaled brand mark and matching light/dark canvas.
    Add-Type -AssemblyName System.Drawing
    $logo = [System.Drawing.Image]::FromFile((Join-Path $stage 'FreeMCP-brand.png'))
    try {
        foreach ($mode in @('light','dark')) {
            $image = [System.Drawing.Bitmap]::new(164,314)
            $graphics = [System.Drawing.Graphics]::FromImage($image)
            try {
                $graphics.Clear([System.Drawing.Color]::FromArgb($(if ($mode -eq 'dark') { 16 } else { 216 }),$(if ($mode -eq 'dark') { 17 } else { 216 }),$(if ($mode -eq 'dark') { 22 } else { 213 })))
                $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                $graphics.DrawImage($logo,38,105,88,88)
                $image.Save((Join-Path $stage "wizard-$mode.png"),[System.Drawing.Imaging.ImageFormat]::Png)
            } finally { $graphics.Dispose(); $image.Dispose() }
        }
    } finally { $logo.Dispose() }
    Copy-Item -LiteralPath (Join-Path $root 'windows/FreeMCP.Desktop/FreeMCP.ico') -Destination (Join-Path $stage 'FreeMCP-app.ico')
    Copy-Item -LiteralPath $desktop -Destination (Join-Path $stage 'FreeMCP.Desktop.exe')
    Set-Content -LiteralPath (Join-Path $stage 'package-managed.txt') -Value "FreeMCP installer-managed $Version $Rid" -Encoding ascii
    & $iscc "/DRid=$Rid" "/DStageDir=$stage" "/DOutputDir=$out" "/DVersion=$Version" (Join-Path $PSScriptRoot 'FreeMCP.iss')
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed ($LASTEXITCODE)" }
    $asset = Get-Item -LiteralPath (Join-Path $out "FreeMCP-Setup-$Rid.exe")
    $hash = (Get-FileHash -LiteralPath $asset.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    @{rid=$Rid;version=$Version;size=$asset.Length;sha256=$hash} |
        ConvertTo-Json -Compress | Set-Content -LiteralPath (Join-Path $out "FreeMCP-Setup-$Rid.json") -Encoding utf8
    Write-Host "INSTALLER $Rid $($asset.Length) $hash"
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force
}
