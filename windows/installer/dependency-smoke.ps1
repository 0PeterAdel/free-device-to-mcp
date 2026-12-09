# Disposable hosted runner: exercise the compiled installer, not a script that
# silently updates ngrok before Setup can test its own dependency repair.
param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][ValidateSet('win-x64','win-x86')][string]$Rid
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
function Note([string]$Message) {
    Write-Host $Message
    if ($env:GITHUB_STEP_SUMMARY) { Add-Content -LiteralPath $env:GITHUB_STEP_SUMMARY -Value $Message }
}
function AgentState {
    $raw = & python -c 'import start,json; p=start.ngrok_binary(); v=start.ngrok_version(p) if p else None; print(json.dumps(dict(path=p,version=".".join(map(str,v)) if v else None,ready=bool(v and v>=start.MIN_NGROK_FREE_VERSION))))'
    if ($LASTEXITCODE -ne 0) { throw 'ngrok probe failed.' }
    return $raw | ConvertFrom-Json
}
$setup = (Resolve-Path -LiteralPath $Installer).Path
$before = AgentState
if ($Rid -eq 'win-x86' -and -not $before.path) {
    # Reproduce the actual older package on the independent x64 hosted runner
    # executing the x86 installer. No real account, no tunnel, no downgrade of
    # existing software. WinGet verifies the official package archive hash.
    $winget = Join-Path $env:LOCALAPPDATA 'Microsoft/WindowsApps/winget.exe'
    if (-not (Test-Path -LiteralPath $winget)) { throw 'Cannot seed obsolete ngrok fixture: WinGet missing.' }
    & $winget install --id Ngrok.Ngrok --version 3.3.1 --exact --source winget --scope user --silent --accept-source-agreements --accept-package-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0) { throw 'Failed to seed obsolete ngrok fixture.' }
    $before = AgentState
    if ($before.version -ne '3.3.1') { throw 'Expected obsolete ngrok 3.3.1 fixture.' }
}
if ($Rid -eq 'win-x86' -and $before.ready) { throw 'Outdated-agent regression cannot be exercised: runner already has a compatible ngrok. No downgrade performed.' }
Note "BEFORE INSTALLER: ngrok $($before.version) (ready=$($before.ready))"
$dir = Join-Path $env:RUNNER_TEMP ('FreeMCP dependencies ' + [Guid]::NewGuid().ToString('N'))
$log = Join-Path $env:RUNNER_TEMP ('freemcp-dependencies-' + [Guid]::NewGuid().ToString('N') + '.log')
if (-not $before.ready) {
    $denied = Start-Process -FilePath $setup -ArgumentList ('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="' + $dir + '"') -PassThru
    if (-not $denied.WaitForExit(60000)) { Stop-Process -Id $denied.Id -Force; throw 'Consent-denial test timed out.' }
    if ($denied.ExitCode -eq 0 -or (Test-Path -LiteralPath (Join-Path $dir 'FreeMCP.Desktop.exe'))) { throw 'Unattended dependency installation lacked explicit consent.' }
    $unchanged = AgentState
    if ($unchanged.version -ne $before.version -or $unchanged.ready) { throw 'Setup modified ngrok without consent.' }
    Note 'UNATTENDED CONSENT GUARD PASS'
}
$p = Start-Process -FilePath $setup -ArgumentList ('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ACCEPTDEPENDENCIES=yes /DIR="' + $dir + '" /LOG="' + $log + '"') -PassThru
if (-not $p.WaitForExit(240000)) { Stop-Process -Id $p.Id -Force; throw 'Installer dependency preparation timed out.' }
if ($p.ExitCode -ne 0) { Get-Content -LiteralPath $log -Tail 80 | Write-Host; throw "Installer dependency preparation failed ($($p.ExitCode))." }
$after = AgentState
if (-not $after.ready) { throw 'Installer accepted incompatible ngrok.' }
Note "AFTER INSTALLER: ngrok $($after.version)"
if ($before.path -and -not $before.ready) {
    if (-not (Select-String -LiteralPath $log -SimpleMatch 'FreeMCP ngrok self-update verified compatible agent.' -Quiet)) { throw 'Installer-owned self-update path was not verified.' }
    Note 'INSTALLER-OWNED OUTDATED NGROK REPAIR PASS'
}
if (-not $before.path) { Note 'INSTALLER-OWNED MISSING NGROK PREPARATION PASS' }
if ($before.ready) { Note 'PREINSTALLED COMPATIBLE NGROK: missing-agent preparation not exercised.' }
if (-not (Test-Path -LiteralPath (Join-Path $dir 'FreeMCP.Desktop.exe'))) { throw 'Installer failed to install application after preparing dependencies.' }
$u = Start-Process -FilePath (Join-Path $dir 'unins000.exe') -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
if ($u.ExitCode -ne 0) { throw 'Dependency-test uninstall failed.' }
Note 'INSTALLER DEPENDENCY SMOKE PASS (no live account or tunnel)'
exit 0
