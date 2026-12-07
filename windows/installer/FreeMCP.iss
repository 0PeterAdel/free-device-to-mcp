#ifndef Rid
  #error Rid is required
#endif
#ifndef StageDir
  #error StageDir is required
#endif
#ifndef OutputDir
  #error OutputDir is required
#endif
#ifndef Version
  #error Version is required
#endif

[Setup]
AppId={{D388D09A-E481-4F09-A5C6-3162E4C349AC}
AppName=Free Device to MCP
AppVersion={#Version}
AppPublisher=FreeMCP
AppPublisherURL=https://github.com/0PeterAdel/free-device-to-mcp
DefaultDirName={localappdata}\Programs\FreeMCP
DefaultGroupName=FreeMCP
DisableDirPage=auto
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\FreeMCP.Desktop.exe
OutputDir={#OutputDir}
OutputBaseFilename=FreeMCP-Setup-{#Rid}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
AppMutex=Local\FreeMCP.Desktop
CloseApplications=no
RestartApplications=no
UsePreviousAppDir=yes
#if Rid == "win-x64"
ArchitecturesAllowed=x64compatible
#elif Rid == "win-arm64"
ArchitecturesAllowed=arm64
#elif Rid == "win-x86"
ArchitecturesAllowed=x86compatible
#else
  #error Unsupported RID
#endif

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Free Device to MCP"; Filename: "{app}\FreeMCP.Desktop.exe"; Parameters: """{code:PythonExecutable}"" ""{app}"""; WorkingDir: "{app}"
Name: "{group}\Configure FreeMCP"; Filename: "{code:PythonExecutable}"; Parameters: """{app}\windows\first_run.py"""; WorkingDir: "{app}"; IconFilename: "{app}\FreeMCP.Desktop.exe"

[Run]
Filename: "{code:PythonExecutable}"; Parameters: """{app}\windows\first_run.py"""; WorkingDir: "{app}"; Description: "Configure your ngrok account"; Flags: postinstall skipifsilent nowait

[Registry]
Root: HKCU; Subkey: "Software\FreeMCP\Installer"; ValueType: string; ValueName: "PythonPath"; ValueData: "{code:PythonExecutable}"; Flags: uninsdeletevalue uninsdeletekeyifempty

[Code]
var
  PythonPath: String;

function FindPython(): Boolean;
var
  Launcher: String;
  ExitCode: Integer;
  Output: TExecOutput;
begin
  Result := False;
  Launcher := FileSearch('py.exe', GetEnv('PATH'));
  if Launcher = '' then
    Launcher := ExpandConstant('{localappdata}\Programs\Python\Launcher\py.exe');
  if not FileExists(Launcher) then
    Launcher := ExpandConstant('{win}\py.exe');
  if not FileExists(Launcher) then exit;
  if not ExecAndCaptureOutput(Launcher,
    '-3 -I -c "import sys; assert sys.version_info >= (3,11); print(sys.executable)"',
    ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ExitCode, Output) then exit;
  if (ExitCode <> 0) or (GetArrayLength(Output.StdOut) <> 1) then exit;
  PythonPath := Trim(Output.StdOut[0]);
  if not FileExists(PythonPath) then exit;
  if ExtractFileDrive(PythonPath) = '' then exit;
  Result := True;
end;

function PythonExecutable(Param: String): String;
begin
  Result := PythonPath;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
end;

function WebViewPresent(): Boolean;
var
  Key, Version: String;
begin
  Key := 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result :=
    (RegQueryStringValue(HKCU32, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM32, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
  if IsWin64 and not Result then
    Result :=
      (RegQueryStringValue(HKCU64, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
      (RegQueryStringValue(HKLM64, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

function NgrokPresent(): Boolean;
begin
  Result := (FileSearch('ngrok.exe', GetEnv('PATH')) <> '') or
    FileExists(ExpandConstant('{localappdata}\Microsoft\WinGet\Links\ngrok.exe')) or
    FileExists(ExpandConstant('{localappdata}\ngrok\ngrok.exe')) or
    FileExists(ExpandConstant('{userprofile}\ngrok\ngrok.exe')) or
    FileExists(ExpandConstant('{commonpf}\ngrok\ngrok.exe'));
end;

function InstallPackage(const Winget, PackageId: String): Boolean;
var
  ExitCode: Integer;
begin
  Result := Exec(Winget, 'install --id ' + PackageId +
    ' --exact --source winget --scope user --accept-source-agreements --accept-package-agreements --disable-interactivity',
    ExpandConstant('{tmp}'), SW_SHOW, ewWaitUntilTerminated, ExitCode) and (ExitCode = 0);
end;

function PrepareDependencies(): String;
var
  NeedsPython, NeedsNgrok, NeedsWebView: Boolean;
  Winget, List: String;
begin
  Result := '';
  NeedsPython := not FindPython();
  if WizardSilent then
  begin
    if NeedsPython then Result := 'Python 3.11+ is required for unattended installation.';
    exit;
  end;
  NeedsNgrok := not NgrokPresent();
  NeedsWebView := not WebViewPresent();
  if not (NeedsPython or NeedsNgrok or NeedsWebView) then exit;
  List := '';
  if NeedsPython then List := List + #13#10 + ' - Python 3.13 (Python Software Foundation)';
  if NeedsNgrok then List := List + #13#10 + ' - ngrok (ngrok)';
  if NeedsWebView then List := List + #13#10 + ' - Microsoft WebView2 Runtime (Microsoft)';
  if MsgBox('FreeMCP needs these free components:' + List + #13#10#13#10 +
    'Setup will download them through Windows Package Manager, verify packages and install for your user. ' +
    'By choosing Yes you accept the publishers'' package terms. No elevation is requested.' + #13#10#13#10 +
    'Download and install now?', mbConfirmation, MB_YESNO) <> IDYES then
  begin
    Result := 'Dependency installation declined. No FreeMCP files were installed.';
    exit;
  end;
  Winget := ExpandConstant('{localappdata}\Microsoft\WindowsApps\winget.exe');
  if not FileExists(Winget) then
  begin
    Result := 'Windows App Installer (WinGet) is missing. Install or update App Installer from Microsoft Store and retry.';
    exit;
  end;
  if NeedsPython and not InstallPackage(Winget, 'Python.Python.3.13') then
    Result := 'Python installation failed. Check the package manager message and retry.'
  else if NeedsNgrok and not InstallPackage(Winget, 'Ngrok.Ngrok') then
    Result := 'ngrok installation failed. Check the package manager message and retry.'
  else if NeedsWebView and not InstallPackage(Winget, 'Microsoft.EdgeWebView2Runtime') then
    Result := 'WebView2 installation failed. Check the package manager message and retry.'
  else if not FindPython() then
    Result := 'Python could not be detected after installation. Close Setup and run it again.'
  else if not NgrokPresent() or not WebViewPresent() then
    Result := 'A dependency could not be detected after installation. Close Setup and run it again.';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Entry: TFindRec;
  AppDir: String;
  HasFiles: Boolean;
begin
  Result := '';
  AppDir := ExpandConstant('{app}');
  if not DirExists(AppDir) then
  begin
    Result := PrepareDependencies();
    exit;
  end;
  HasFiles := False;
  if FindFirst(AppDir + '\*', Entry) then
  begin
    try
      repeat
        if (Entry.Name <> '.') and (Entry.Name <> '..') then
          HasFiles := True;
      until HasFiles or not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
  if HasFiles and not (FileExists(AppDir + '\package-managed.txt') and
    FileExists(AppDir + '\unins000.exe')) then
    Result := 'The target directory contains files not managed by FreeMCP Setup. Choose a new empty directory. No files were overwritten.'
  else
    Result := PrepareDependencies();
end;

function ManageStartup(Action: String): Boolean;
var
  ExitCode: Integer;
  Shortcut: String;
begin
  Result := True;
  Shortcut := ExpandConstant('{userstartup}\FreeMCP Desktop.lnk');
  if not FileExists(Shortcut) then exit;
  Result := RegQueryStringValue(HKCU, 'Software\FreeMCP\Installer', 'PythonPath', PythonPath)
    and FileExists(PythonPath);
  if Result then
    Result := Exec(PythonPath, '-B "' + ExpandConstant('{app}\windows_lifecycle.py') +
      '" startup-' + Action + ' "' + ExpandConstant('{app}\FreeMCP.Desktop.exe') + '"',
      ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ExitCode) and (ExitCode = 0);
end;

function InitializeUninstall(): Boolean;
begin
  { Read-only check before confirmation. A canceled uninstall must not disable
    the user's explicitly selected sign-in preference. }
  Result := ManageStartup('status');
  if not Result then
    SuppressibleMsgBox('A FreeMCP sign-in shortcut could not be verified. Disable Start at sign-in in its owning application before uninstalling. No shortcut was removed.', mbError, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    { The user has confirmed uninstall. Check exact identity again at removal. }
    if not ManageStartup('disable') then
    begin
      SuppressibleMsgBox('Could not safely remove the sign-in shortcut. Uninstall stopped.', mbError, MB_OK, IDOK);
      Abort;
    end;
  end;
end;
