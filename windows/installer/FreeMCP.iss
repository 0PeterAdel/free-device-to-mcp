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
Source: "dependencies.ps1"; Flags: dontcopy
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

function PrepareDependencies(): String;
var
  ExitCode: Integer;
  NeedsPython: Boolean;
  Shell: String;
begin
  Result := '';
  NeedsPython := not FindPython();
  if WizardSilent then
  begin
    if NeedsPython then Result := 'Python 3.11+ is required for unattended installation.';
    exit;
  end;
  { The dependency script checks the other prerequisites. The user confirms
    downloads inside it; silent builds never install missing prerequisites. }
  ExtractTemporaryFile('dependencies.ps1');
  Shell := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
  if not Exec(Shell, '-NoProfile -File "' + ExpandConstant('{tmp}\dependencies.ps1') +
    '" -NeedPython ' + IntToStr(Ord(NeedsPython)) + ' -SilentSetup ' + IntToStr(Ord(WizardSilent)),
    ExpandConstant('{tmp}'), SW_SHOW, ewWaitUntilTerminated, ExitCode) or (ExitCode <> 0) then
  begin
    Result := 'Required software is not ready. Retry setup after following the instructions in the dependency window.';
    exit;
  end;
  if not FindPython() then
    Result := 'Python was installed but could not be detected. Close Setup and run it again.';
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
