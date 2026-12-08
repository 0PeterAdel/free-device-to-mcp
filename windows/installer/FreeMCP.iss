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
DisableDirPage=no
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
ChangesEnvironment=yes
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
Name: "{group}\Configure FreeMCP"; Filename: "{app}\FreeMCP.Desktop.exe"; Parameters: """{code:PythonExecutable}"" ""{app}"" --configure"; WorkingDir: "{app}"

[Run]
Filename: "{app}\FreeMCP.Desktop.exe"; Parameters: """{code:PythonExecutable}"" ""{app}"""; WorkingDir: "{app}"; Description: "Open FreeMCP and configure your ngrok account"; Flags: postinstall skipifsilent nowait

[Registry]
Root: HKCU; Subkey: "Software\FreeMCP\Installer"; ValueType: string; ValueName: "PythonPath"; ValueData: "{code:PythonExecutable}"; Flags: uninsdeletevalue uninsdeletekeyifempty

[Code]
var
  PythonPath: String;

function ProbePython(const Candidate, Prefix: String): Boolean;
var
  ExitCode: Integer;
  Output: TExecOutput;
  Found: String;
begin
  Result := False;
  if not FileExists(Candidate) then exit;
  if not ExecAndCaptureOutput(Candidate,
    Prefix + '-I -c "import sys; assert sys.version_info >= (3,11); print(sys.executable)"',
    ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ExitCode, Output) then exit;
  if (ExitCode <> 0) or (GetArrayLength(Output.StdOut) <> 1) then exit;
  Found := Trim(Output.StdOut[0]);
  if not FileExists(Found) then exit;
  if ExtractFileDrive(Found) = '' then exit;
  PythonPath := Found;
  Result := True;
end;

function FindPython(): Boolean;
var
  Root, Version: String;
  Minor: Integer;
begin
  PythonPath := '';
  if ProbePython(FileSearch('py.exe', GetEnv('PATH')), '-3 ') then begin Result := True; exit; end;
  if ProbePython(FileSearch('python.exe', GetEnv('PATH')), '') then begin Result := True; exit; end;
  if ProbePython(ExpandConstant('{localappdata}\Programs\Python\Launcher\py.exe'), '-3 ') then begin Result := True; exit; end;
  if ProbePython(ExpandConstant('{win}\py.exe'), '-3 ') then begin Result := True; exit; end;
  { Fresh Python installations may not have a launcher or refreshed PATH. }
  Root := ExpandConstant('{localappdata}\Programs\Python\');
  for Minor := 15 downto 11 do
  begin
    Version := 'Python3' + IntToStr(Minor);
    if ProbePython(Root + Version + '\python.exe', '') then begin Result := True; exit; end;
    if ProbePython(Root + Version + '-32\python.exe', '') then begin Result := True; exit; end;
    if ProbePython(Root + Version + '-arm64\python.exe', '') then begin Result := True; exit; end;
  end;
  Result := False;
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

function ProbeNgrok(const Candidate: String): Boolean;
var
  ExitCode: Integer;
begin
  Result := False;
  if Candidate = '' then exit;
  if not FileExists(Candidate) then exit;
  Result := Exec(Candidate, 'version', ExpandConstant('{tmp}'), SW_HIDE,
    ewWaitUntilTerminated, ExitCode) and (ExitCode = 0);
end;

function ProbeNgrokPackages(const Root: String): Boolean;
var
  Entry: TFindRec;
begin
  Result := False;
  if Root = '' then exit;
  if FindFirst(Root + '\Ngrok.Ngrok_*', Entry) then
  begin
    try
      repeat
        if (Entry.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
          Result := ProbeNgrok(Root + '\' + Entry.Name + '\ngrok.exe');
      until Result or not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
end;

function NgrokPresent(): Boolean;
var
  Profile, Local, ProgramFiles, Pf64, Pf32: String;
begin
  Profile := GetEnv('USERPROFILE');
  Local := ExpandConstant('{localappdata}');
  ProgramFiles := ExpandConstant('{commonpf}');
  Pf64 := GetEnv('ProgramW6432');
  Pf32 := GetEnv('ProgramFiles(x86)');
  Result := ProbeNgrok(FileSearch('ngrok.exe', GetEnv('PATH'))) or
    ProbeNgrok(Local + '\Microsoft\WinGet\Links\ngrok.exe') or
    ProbeNgrok(Local + '\Microsoft\WindowsApps\ngrok.exe') or
    ProbeNgrok(Local + '\ngrok\ngrok.exe') or
    ProbeNgrok(ProgramFiles + '\ngrok\ngrok.exe') or
    ProbeNgrok(ProgramFiles + '\WinGet\Links\ngrok.exe') or
    ProbeNgrokPackages(Local + '\Microsoft\WinGet\Packages') or
    ProbeNgrokPackages(ProgramFiles + '\WinGet\Packages');
  if (not Result) and (Pf64 <> '') then
    Result := ProbeNgrok(Pf64 + '\WinGet\Links\ngrok.exe') or
      ProbeNgrok(Pf64 + '\ngrok\ngrok.exe') or ProbeNgrokPackages(Pf64 + '\WinGet\Packages');
  if (not Result) and (Pf32 <> '') then
    Result := ProbeNgrok(Pf32 + '\WinGet\Links\ngrok.exe') or
      ProbeNgrok(Pf32 + '\ngrok\ngrok.exe') or ProbeNgrokPackages(Pf32 + '\WinGet\Packages');
  if (not Result) and (Profile <> '') then
    Result := ProbeNgrok(Profile + '\ngrok\ngrok.exe') or
      ProbeNgrok(Profile + '\scoop\shims\ngrok.exe');
end;

function FindWinget(): String;
var
  Candidate: String;
  ExitCode: Integer;
begin
  Result := '';
  Candidate := ExpandConstant('{localappdata}\Microsoft\WindowsApps\winget.exe');
  if not FileExists(Candidate) then Candidate := FileSearch('winget.exe', GetEnv('PATH'));
  if Candidate = '' then exit;
  if Exec(Candidate, '--version', ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ExitCode)
    and (ExitCode = 0) then Result := Candidate;
end;

function GuideWinget(): String;
var
  ErrorCode: Integer;
begin
  Result := FindWinget();
  while Result = '' do
  begin
    if MsgBox('Microsoft App Installer is missing or needs an update.' + #13#10#13#10 +
      'Click Yes to open Microsoft Store. Select Install or Update, wait for it to finish, then return here. ' +
      'No terminal commands are required.' + #13#10#13#10 +
      'Open Microsoft App Installer now?', mbConfirmation, MB_YESNO) <> IDYES then exit;
    if not ShellExec('open', 'ms-windows-store://pdp/?ProductId=9NBLGGH4NNS1', '', '',
      SW_SHOWNORMAL, ewNoWait, ErrorCode) then
      ShellExec('open', 'https://aka.ms/getwinget', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
    if MsgBox('Install or update App Installer in the window that opened. Then click Retry.' + #13#10#13#10 +
      'If Microsoft Store is unavailable, click Cancel for the official Microsoft download option.',
      mbInformation, MB_RETRYCANCEL) = IDCANCEL then
    begin
      if MsgBox('Open the official Microsoft App Installer download instead?' + #13#10 +
        'After installing it, return here and click Retry.', mbConfirmation, MB_YESNO) <> IDYES then exit;
      ShellExec('open', 'https://aka.ms/getwinget', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
      if MsgBox('When App Installer is installed, click Retry. If Windows blocks installation, contact your device administrator.',
        mbInformation, MB_RETRYCANCEL) = IDCANCEL then exit;
    end;
    Result := FindWinget();
  end;
end;

function DependencyPresent(const PackageId: String): Boolean;
begin
  if PackageId = 'Python.Python.3.13' then Result := FindPython()
  else if PackageId = 'Ngrok.Ngrok' then Result := NgrokPresent()
  else if PackageId = 'Microsoft.EdgeWebView2Runtime' then Result := WebViewPresent()
  else Result := False;
end;

function InstallPackage(const Winget, PackageId, DisplayName: String): Boolean;
var
  ExitCode: Integer;
  Started: Boolean;
  Detail: String;
  StoreOpened: Boolean;
begin
  Result := False;
  StoreOpened := False;
  repeat
    if DependencyPresent(PackageId) then begin Result := True; exit; end;
    ExitCode := -1;
    Started := Exec(Winget, 'install --id ' + PackageId +
      ' --exact --source winget --scope user --silent --accept-source-agreements --accept-package-agreements --disable-interactivity',
      ExpandConstant('{tmp}'), SW_SHOW, ewWaitUntilTerminated, ExitCode);
    if DependencyPresent(PackageId) then begin Result := True; exit; end;
    if not Started then ExitCode := -1;
    Detail := 'Check the component installation and click Retry.';
    if ExitCode = -1978335189 then
    begin
      Detail := 'Windows Package Manager reports no applicable update. The installed component could not be run.';
      if (PackageId = 'Ngrok.Ngrok') and not StoreOpened then
      begin
        if MsgBox(Detail + #13#10#13#10 +
          'Open the official ngrok download page for the Microsoft Store installation or repair option? ' +
          'After completing it, return to Setup. Existing ngrok settings are not removed.',
          mbConfirmation, MB_YESNO) = IDYES then
        begin
          StoreOpened := True;
          ShellExec('open', 'https://ngrok.com/download/windows', '', '', SW_SHOWNORMAL, ewNoWait, ExitCode);
        end;
      end;
      ExitCode := -1978335189;
    end;
    if MsgBox(DisplayName + ' is not ready yet.' + #13#10 +
      Detail + #13#10 +
      'If your organization blocks installation, ask your device administrator.' + #13#10 +
      'Setup will not install an incomplete application. Error code: ' + IntToStr(ExitCode),
      mbError, MB_RETRYCANCEL) = IDCANCEL then exit;
  until False;
end;

function PrepareDependencies(): String;
var
  NeedsPython, NeedsNgrok, NeedsWebView: Boolean;
  Winget, List: String;
begin
  Result := '';
  NeedsPython := not FindPython();
  NeedsNgrok := not NgrokPresent();
  NeedsWebView := not WebViewPresent();
  Log('FreeMCP dependency probes completed (Python, ngrok, WebView2).');
  if WizardSilent then
  begin
    if NeedsPython or NeedsNgrok or NeedsWebView then
      Result := 'Unattended Setup requires Python, ngrok and WebView2. Run interactive Setup to install missing components.';
    exit;
  end;
  if not (NeedsPython or NeedsNgrok or NeedsWebView) then exit;
  List := '';
  if NeedsPython then List := List + #13#10 + ' - Python (required runtime)';
  if NeedsNgrok then List := List + #13#10 + ' - ngrok (secure connection)';
  if NeedsWebView then List := List + #13#10 + ' - Microsoft WebView2 (desktop display)';
  if MsgBox('FreeMCP needs these free components:' + List + #13#10#13#10 +
    'Setup will download and install them for you using Windows Package Manager. ' +
    'Choose Yes to accept the publishers'' package terms. No elevation is requested.' + #13#10#13#10 +
    'Download and install now?', mbConfirmation, MB_YESNO) <> IDYES then
  begin
    Result := 'Setup paused. Run Setup again and choose Yes to install the required components.';
    exit;
  end;
  Winget := GuideWinget();
  if Winget = '' then
  begin
    Result := 'Setup needs Microsoft App Installer. Open https://aka.ms/getwinget, install or update it, then run FreeMCP Setup again.';
    exit;
  end;
  if NeedsPython and not InstallPackage(Winget, 'Python.Python.3.13', 'Python') then
    Result := 'Python is required. Run Setup again to retry; installed components will be reused.'
  else if NeedsNgrok and not InstallPackage(Winget, 'Ngrok.Ngrok', 'ngrok') then
    Result := 'ngrok is required. Run Setup again to retry; installed components will be reused.'
  else if NeedsWebView and not InstallPackage(Winget, 'Microsoft.EdgeWebView2Runtime', 'Microsoft WebView2') then
    Result := 'WebView2 is required. Run Setup again to retry; installed components will be reused.'
  else if not FindPython() or not NgrokPresent() or not WebViewPresent() then
    Result := 'A required component is not detected. Restart Windows if a component requested it, then run Setup again.';
end;

function DirectoryAllowed(const AppDir: String): Boolean;
var
  Entry: TFindRec;
  HasFiles: Boolean;
begin
  Result := not FileExists(AppDir);
  if not Result or not DirExists(AppDir) then exit;
  HasFiles := False;
  if FindFirst(AppDir + '\*', Entry) then
  begin
    try
      repeat
        if (Entry.Name <> '.') and (Entry.Name <> '..') then HasFiles := True;
      until HasFiles or not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
  Result := not HasFiles or (FileExists(AppDir + '\package-managed.txt') and
    FileExists(AppDir + '\unins000.exe'));
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Candidate, Base: String;
  Index: Integer;
begin
  Result := True;
  if CurPageID <> wpSelectDir then exit;
  if DirectoryAllowed(WizardDirValue()) then exit;
  Result := False;
  if WizardSilent then exit;
  Base := ExpandConstant('{localappdata}\Programs\FreeMCP-Recovered');
  Candidate := Base;
  Index := 1;
  while DirExists(Candidate) or FileExists(Candidate) do
  begin
    Candidate := Base + '-' + IntToStr(Index);
    Index := Index + 1;
  end;
  if MsgBox('The selected folder contains an older or unmanaged installation. ' +
    'Setup will preserve every existing file.' + #13#10#13#10 +
    'Use this new folder instead?' + #13#10 + Candidate + #13#10#13#10 +
    'Your saved account settings remain in their existing location.',
    mbConfirmation, MB_YESNO) = IDYES then
    WizardForm.DirEdit.Text := Candidate;
  { Stay on this page so the normal destination validation runs again. }
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if not DirectoryAllowed(ExpandConstant('{app}')) then
    Result := 'The target directory contains files not managed by FreeMCP Setup. No files were overwritten. Restart Setup and accept a new empty folder.'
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
