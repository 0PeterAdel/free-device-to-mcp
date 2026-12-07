# Runs locally from the native installer, before app files are installed.
# No elevation, global PATH changes, source overrides or hash bypasses.
param([ValidateSet(0,1)][int]$NeedPython=0,[ValidateSet(0,1)][int]$SilentSetup=0)
$ErrorActionPreference='Stop'
function Has-WebView {
    $id='{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
    foreach($h in @('HKCU:','HKLM:')) {
        foreach($k in @("SOFTWARE\Microsoft\EdgeUpdate\Clients\$id","SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\$id")) {
            $v=(Get-ItemProperty -LiteralPath "$h\$k" -Name pv -ErrorAction SilentlyContinue).pv
            if($v -match '^\d+\.\d+\.\d+\.\d+$' -and $v -ne '0.0.0.0') {return $true}
        }
    }
    return $false
}
function Has-Ngrok {
    if(Get-Command ngrok.exe -CommandType Application -ErrorAction SilentlyContinue){return $true}
    foreach($p in @("$env:LOCALAPPDATA\Microsoft\WinGet\Links\ngrok.exe","$env:LOCALAPPDATA\ngrok\ngrok.exe","$env:USERPROFILE\ngrok\ngrok.exe","$env:ProgramFiles\ngrok\ngrok.exe")) {
        if(Test-Path -LiteralPath $p -PathType Leaf){return $true}
    }
    return $false
}
try {
    # Silent installer smoke/deployment may stage the app with an existing
    # Python; the explicit first-run wizard handles other missing components.
    if($SilentSetup){if($NeedPython){exit 1};exit 0}
    $missing=@()
    if($NeedPython){$missing+='Python.Python.3.13'}
    if(-not (Has-Ngrok)){$missing+='Ngrok.Ngrok'}
    if(-not (Has-WebView)){$missing+='Microsoft.EdgeWebView2Runtime'}
    if(-not $missing.Count){exit 0}
    Write-Host 'FreeMCP needs the following free software:'
    $missing | ForEach-Object {Write-Host "  $_"}
    Write-Host 'Windows Package Manager will download verified packages from their publishers for this user.'
    Write-Host 'Terms: https://www.python.org/psf/license/ | https://ngrok.com/tos | https://developer.microsoft.com/microsoft-edge/webview2/'
    if((Read-Host 'Download and install the missing software? [y/N]') -notmatch '^(y|yes)$'){exit 1}
    $winget=Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue
    if(-not $winget){throw 'Windows App Installer (WinGet) is unavailable. Install or update App Installer from Microsoft Store, then retry FreeMCP Setup.'}
    foreach($package in $missing){
        Write-Host "Installing $package..."
        & $winget.Source install --id $package --exact --source winget --scope user --accept-source-agreements --accept-package-agreements --disable-interactivity
        if($LASTEXITCODE -ne 0){throw "Installation of $package failed ($LASTEXITCODE). Retry setup after checking the message above."}
    }
    if(-not (Has-Ngrok)){throw 'ngrok could not be detected after installation. Reopen Setup.'}
    if(-not (Has-WebView)){throw 'WebView2 Runtime could not be detected after installation. Reopen Setup.'}
    Write-Host 'Required software is ready.'
    exit 0
}catch{
    Write-Host $_.Exception.Message -ForegroundColor Red
    if(-not $SilentSetup){Read-Host 'Press Enter to close' | Out-Null}
    exit 1
}
