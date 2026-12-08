# Hosted Windows runner smoke test only. No account pairing, bridge launch,
# provider access, dependency installation, or automatic sign-in.
param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][ValidateSet('win-x64','win-x86')][string]$Rid
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$setup = (Resolve-Path -LiteralPath $Installer).Path
$root = Join-Path $env:RUNNER_TEMP ('FreeMCP install smoke ' + [Guid]::NewGuid().ToString('N'))
$markerRoot = Join-Path $env:APPDATA 'free-device-to-mcp'
New-Item -ItemType Directory -Force -Path $markerRoot | Out-Null
$marker = Join-Path $markerRoot ('installer-smoke-' + [Guid]::NewGuid().ToString('N') + '.txt')
Set-Content -LiteralPath $marker -Value 'must survive uninstall' -Encoding ascii
$startup = Join-Path ([Environment]::GetFolderPath('Startup')) 'FreeMCP Desktop.lnk'
$startupBefore = Test-Path -LiteralPath $startup
if ($startupBefore) { throw 'Unexpected pre-existing FreeMCP startup shortcut on test runner.' }
try {
    # A nonempty unmanaged directory must survive a refused install unchanged.
    $foreign = Join-Path $env:RUNNER_TEMP ('FreeMCP unmanaged ' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $foreign | Out-Null
    $foreignMarker = Join-Path $foreign 'start.py'
    Set-Content -LiteralPath $foreignMarker -Value 'unmanaged' -Encoding ascii
    $p = Start-Process -FilePath $setup -ArgumentList ('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="' + $foreign + '"') -Wait -PassThru
    if ($p.ExitCode -eq 0 -or (Get-Content -LiteralPath $foreignMarker -Raw).Trim() -ne 'unmanaged' -or (Test-Path -LiteralPath (Join-Path $foreign 'FreeMCP.Desktop.exe'))) { throw 'Unmanaged directory protection failed.' }
    Remove-Item -LiteralPath $foreignMarker -Force
    Remove-Item -LiteralPath $foreign
    # Reproduce an interrupted install: valid package marker, stale application
    # files and user-owned data, but no uninstaller.
    New-Item -ItemType Directory -Force -Path $root | Out-Null
    Set-Content -LiteralPath (Join-Path $root 'package-managed.txt') -Value "FreeMCP installer-managed 0.3.5 $Rid" -Encoding ascii
    Set-Content -LiteralPath (Join-Path $root 'start.py') -Value '# stale FreeMCP launcher' -Encoding ascii
    $retained = Join-Path $root 'personal-note.txt'
    Set-Content -LiteralPath $retained -Value 'keep me' -Encoding ascii
    $log = Join-Path $env:RUNNER_TEMP ("freemcp-install-" + [Guid]::NewGuid().ToString("N") + ".log")
    $p = Start-Process -FilePath $setup -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$root`" /LOG=`"$log`"" -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "Installer exited $($p.ExitCode)" }
    if (-not (Select-String -LiteralPath $log -SimpleMatch "FreeMCP dependency probes completed" -Quiet)) { throw "Dependency probes were skipped" }
    foreach ($file in @('FreeMCP.Desktop.exe','start.py','setup_wizard.py','windows/first_run.py','windows_lifecycle.py','prototype/free_device_to_mcp.py','package-managed.txt','unins000.exe')) {
        if (-not (Test-Path -LiteralPath (Join-Path $root $file) -PathType Leaf)) { throw "Missing installed file: $file" }
    }
    if ((Get-FileHash -LiteralPath (Join-Path $root 'start.py')).Hash -ne (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot '../../start.py')).Hash) { throw 'Old launcher was not replaced in place.' }
    if ((Get-Content -LiteralPath $retained -Raw).Trim() -ne 'keep me') { throw 'Unrelated file was modified.' }
    if (-not (Select-String -LiteralPath $log -SimpleMatch 'Repairing existing FreeMCP package in place' -Quiet)) { throw 'Interrupted installation recovery was not exercised.' }
    # Repeat with no marker: actual known launcher and bridge remain. This also
    # proves that the same directory can be repaired without a second install.
    Remove-Item -LiteralPath (Join-Path $root 'package-managed.txt')
    $repairLog = Join-Path $env:RUNNER_TEMP ("freemcp-repair-" + [Guid]::NewGuid().ToString("N") + ".log")
    $p = Start-Process -FilePath $setup -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$root`" /LOG=`"$repairLog`"" -Wait -PassThru
    if ($p.ExitCode -ne 0 -or -not (Select-String -LiteralPath $repairLog -SimpleMatch 'Repairing recognizable legacy FreeMCP files in place' -Quiet)) { throw 'Markerless legacy repair failed.' }
    if ((Get-Content -LiteralPath $retained -Raw).Trim() -ne 'keep me') { throw 'Legacy repair lost unrelated data.' }
    Write-Host 'IN-PLACE INTERRUPTED AND LEGACY INSTALL REPAIR PASS'
    if (Test-Path -LiteralPath (Join-Path $root '.git')) { throw 'Installer must not include a Git checkout.' }
    if (Test-Path -LiteralPath $startup) { throw 'Setup enabled sign-in unexpectedly.' }
    $group = Join-Path ([Environment]::GetFolderPath('Programs')) 'FreeMCP'
    $shell = New-Object -ComObject WScript.Shell
    $desktop = $shell.CreateShortcut((Join-Path $group 'Free Device to MCP.lnk'))
    $wizard = $shell.CreateShortcut((Join-Path $group 'Configure FreeMCP.lnk'))
    if ($desktop.TargetPath -ne (Join-Path $root 'FreeMCP.Desktop.exe') -or
        $desktop.WorkingDirectory -ne $root -or
        $desktop.Arguments -notlike "*$root*") { throw 'Incorrect desktop shortcut.' }
    if ($wizard.TargetPath -ne (Join-Path $root 'FreeMCP.Desktop.exe') -or $wizard.Arguments -notlike '*--configure*' -or $wizard.WorkingDirectory -ne $root) { throw 'Incorrect graphical wizard shortcut.' }
    $python = (Get-ItemProperty -LiteralPath 'HKCU:\Software\FreeMCP\Installer' -Name PythonPath).PythonPath
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Wizard Python not found.' }
    $p = Start-Process -FilePath (Join-Path $root 'FreeMCP.Desktop.exe') -ArgumentList '--self-test' -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw 'Installed executable self-test failed.' }
    $p = Start-Process -FilePath (Join-Path $root 'FreeMCP.Desktop.exe') -ArgumentList '--setup-ui-self-test' -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw 'Installed graphical setup self-test failed.' }
    $offline = & $python -X utf8 -B (Join-Path $root 'windows/first_run.py') --offline-html
    if ($LASTEXITCODE -ne 0 -or ($offline -join "`n") -notmatch 'Bridge offline' -or ($offline -join "`n") -notmatch 'Local device bridge') { throw 'Installed shared offline HTML is missing.' }
    Write-Host 'GRAPHICAL SETUP AND SHARED OFFLINE DOCUMENT PASS'
    # Read-only check may legitimately report blocked ngrok/regular-user
    # prerequisites on the hosted runner. Assert valid JSON, not readiness.
    $assessmentJson = & $python -B (Join-Path $root 'setup_wizard.py') --json
    $assessmentCode = $LASTEXITCODE
    if ($assessmentCode -notin @(0,1)) { throw "Unexpected wizard exit $assessmentCode" }
    $assessment = $assessmentJson | ConvertFrom-Json
    if ($assessment.platform -ne 'Windows' -or -not $assessment.checks) { throw 'Installed wizard assessment failed.' }
    $uninstaller = Join-Path $root 'unins000.exe'
    # A foreign same-named startup link must not be removed or allow teardown.
    $foreignLink = $shell.CreateShortcut($startup)
    $foreignLink.TargetPath = $python
    $foreignLink.Arguments = '--version'
    $foreignLink.WorkingDirectory = $root
    $foreignLink.Save()
    $foreignHash = (Get-FileHash -LiteralPath $startup).Hash
    $p = Start-Process -FilePath $uninstaller -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
    if (-not (Test-Path -LiteralPath (Join-Path $root 'FreeMCP.Desktop.exe')) -or
        -not (Test-Path -LiteralPath $startup) -or
        (Get-FileHash -LiteralPath $startup).Hash -ne $foreignHash) { throw 'Foreign sign-in shortcut was not protected.' }
    Remove-Item -LiteralPath $startup -Force
    # Simulate an exact owner-enabled startup registration without starting it.
    $owned = $shell.CreateShortcut($startup)
    $owned.TargetPath = Join-Path $root 'FreeMCP.Desktop.exe'
    $owned.Arguments = '"' + $python + '" "' + $root + '" --sign-in'
    $owned.WorkingDirectory = $root
    $owned.Save()
    $p = Start-Process -FilePath $uninstaller -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "Uninstaller exited $($p.ExitCode)" }
    if (Test-Path -LiteralPath (Join-Path $root 'FreeMCP.Desktop.exe')) { throw 'Installed executable retained.' }
    if (Test-Path -LiteralPath (Join-Path $group 'Free Device to MCP.lnk')) { throw 'Desktop shortcut retained.' }
    if (-not (Test-Path -LiteralPath $marker)) { throw 'Uninstall deleted retained user state.' }
    if (Test-Path -LiteralPath $startup) { throw 'Unexpected sign-in shortcut.' }
    if (-not (Test-Path -LiteralPath $retained)) { throw 'Uninstall deleted unrelated file.' }
    Remove-Item -LiteralPath $retained -Force
    Write-Host "INSTALLER SMOKE PASS $Rid"
} finally {
    Remove-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue
}

# The wizard can validly return 1 for a blocked prerequisite. All assertions passed.
exit 0
