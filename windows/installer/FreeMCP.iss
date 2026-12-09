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
DisableDirPage=yes
DisableWelcomePage=yes
DirExistsWarning=no
DisableReadyMemo=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
SetupIconFile={#StageDir}\FreeMCP-app.ico
UninstallDisplayIcon={app}\FreeMCP-app.ico
VersionInfoProductName=Free Device to MCP
VersionInfoCompany=FreeMCP
VersionInfoDescription=FreeMCP Setup
VersionInfoVersion={#Version}
OutputDir={#OutputDir}
OutputBaseFilename=FreeMCP-Setup-{#Rid}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern dynamic
WizardSmallImageFile={#StageDir}\FreeMCP-brand.png
WizardSmallImageFileDynamicDark={#StageDir}\FreeMCP-brand.png
WizardImageFile={#StageDir}\wizard-light.png
WizardImageFileDynamicDark={#StageDir}\wizard-dark.png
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

[InstallDelete]
; Remove only regenerable Python bytecode within the application's own cache folders.
Type: files; Name: "{app}\__pycache__\*.pyc"
Type: files; Name: "{app}\prototype\__pycache__\*.pyc"
Type: files; Name: "{app}\windows\__pycache__\*.pyc"

[Icons]
Name: "{group}\Free Device to MCP"; Filename: "{app}\FreeMCP.Desktop.exe"; Parameters: """{code:PythonExecutable}"" ""{app}"""; WorkingDir: "{app}"; IconFilename: "{app}\FreeMCP-app.ico"; IconIndex: 0
Name: "{group}\Configure FreeMCP"; Filename: "{app}\FreeMCP.Desktop.exe"; Parameters: """{code:PythonExecutable}"" ""{app}"" --configure"; WorkingDir: "{app}"; IconFilename: "{app}\FreeMCP-app.ico"; IconIndex: 0

[Run]
Filename: "{app}\FreeMCP.Desktop.exe"; Parameters: """{code:PythonExecutable}"" ""{app}"""; WorkingDir: "{app}"; Description: "Open FreeMCP and configure your ngrok account"; Flags: postinstall skipifsilent nowait

[Registry]
Root: HKCU; Subkey: "Software\FreeMCP\Installer"; ValueType: string; ValueName: "PythonPath"; ValueData: "{code:PythonExecutable}"; Flags: uninsdeletevalue uninsdeletekeyifempty

[Code]
var
  PythonPath, OutdatedNgrokPath: String;

procedure SetupStatus(const Text: String);
begin
  if not WizardSilent then
  begin
    WizardForm.PreparingLabel.Caption := Text;
    WizardForm.PreparingLabel.Update;
  end;
end;

procedure InitializeWizard();
begin
  WizardForm.Caption := 'FreeMCP | Setup';
  WizardForm.PageNameLabel.Font.Style := [fsBold];
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpReady then
  begin
    WizardForm.PageNameLabel.Caption := 'Install FreeMCP';
    WizardForm.PageDescriptionLabel.Caption := 'Your AI assistant. Your computer.';
    WizardForm.ReadyLabel.Caption := 'Install or update FreeMCP in one step.' + #13#10#13#10 +
      'Setup will prepare your device, replace old application files and keep your saved accounts.';
    WizardForm.ReadyLabel.AutoSize := False;
    WizardForm.ReadyLabel.WordWrap := True;
    WizardForm.ReadyLabel.Height := ScaleY(92);
  end
  else if CurPageID = wpPreparing then
  begin
    WizardForm.PageNameLabel.Caption := 'Preparing your device';
    WizardForm.PageDescriptionLabel.Caption := 'Step 1 of 3 | Check and prepare';
  end
  else if CurPageID = wpInstalling then
  begin
    WizardForm.PageNameLabel.Caption := 'Installing FreeMCP';
    WizardForm.PageDescriptionLabel.Caption := 'Step 2 of 3 | Install or update';
    WizardForm.FilenameLabel.Visible := False;
  end
  else if CurPageID = wpFinished then
  begin
    WizardForm.FinishedHeadingLabel.Caption := 'FreeMCP is installed';
    WizardForm.FinishedLabel.Caption := 'Step 3 of 3 | Connect your AI' + #13#10#13#10 +
      'Open FreeMCP to configure ngrok or reuse your saved account.';
  end;
end;

{ Before WebView2 is available, use an accessible native dialog with the same
  light/dark wizard style. Keep Windows security dialogs untouched. }
function SetupPrompt(const Text: String; Kind: TMsgBoxType; Buttons: Integer): Integer;
var
  F: TSetupForm;
  Heading, Body: TNewStaticText;
  Accept, Cancel: TNewButton;
begin
  if WizardSilent or ((Buttons <> MB_YESNO) and (Buttons <> MB_RETRYCANCEL)) then
  begin
    Result := MsgBox(Text, Kind, Buttons);
    exit;
  end;
  F := CreateCustomForm(440, 280, True, True);
  try
    F.Caption := 'FreeMCP | Setup';
    F.BorderStyle := bsDialog;
    F.CenterOnShow := True;
    Heading := TNewStaticText.Create(F);
    Heading.Parent := F;
    Heading.SetBounds(ScaleX(20), ScaleY(18), ScaleX(400), ScaleY(25));
    Heading.Font.Size := 15;
    Heading.Font.Style := [fsBold];
    if Kind = mbError then Heading.Caption := 'Let us fix this'
    else Heading.Caption := 'Prepare your device';
    Body := TNewStaticText.Create(F);
    Body.Parent := F;
    Body.AutoSize := False;
    Body.WordWrap := True;
    Body.SetBounds(ScaleX(20), ScaleY(57), ScaleX(400), ScaleY(174));
    Body.Caption := Text;
    Accept := TNewButton.Create(F);
    Accept.Parent := F;
    Accept.SetBounds(ScaleX(204), ScaleY(239), ScaleX(102), ScaleY(30));
    Cancel := TNewButton.Create(F);
    Cancel.Parent := F;
    Cancel.SetBounds(ScaleX(316), ScaleY(239), ScaleX(104), ScaleY(30));
    if Buttons = MB_YESNO then
    begin
      Accept.Caption := 'Continue';
      Accept.ModalResult := IDYES;
      Cancel.Caption := 'Not now';
      Cancel.ModalResult := IDNO;
    end
    else
    begin
      Accept.Caption := 'Retry';
      Accept.ModalResult := IDRETRY;
      Cancel.Caption := 'Cancel';
      Cancel.ModalResult := IDCANCEL;
    end;
    Cancel.Cancel := True;
    Cancel.Default := True;
    F.ActiveControl := Cancel;
    Result := F.ShowModal;
    if (Result <> IDYES) and (Result <> IDRETRY) then
    begin
      if Buttons = MB_YESNO then Result := IDNO else Result := IDCANCEL;
    end;
  finally
    F.Free;
  end;
end;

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

function ParseNgrokVersion(const Line: String; var Major, Minor: Integer): Boolean;
var
  P, Dot, I: Integer;
  Rest, MinorDigits: String;
begin
  Result := False;
  P := Pos('ngrok version ', Line);
  if P = 0 then exit;
  Rest := Trim(Copy(Line, P + Length('ngrok version '), Length(Line)));
  Dot := Pos('.', Rest);
  if Dot <= 1 then exit;
  Major := StrToIntDef(Copy(Rest, 1, Dot - 1), -1);
  Rest := Copy(Rest, Dot + 1, Length(Rest));
  MinorDigits := '';
  for I := 1 to Length(Rest) do
  begin
    if (Rest[I] >= '0') and (Rest[I] <= '9') then
      MinorDigits := MinorDigits + Rest[I]
    else
      break;
  end;
  Minor := StrToIntDef(MinorDigits, -1);
  Result := (Major >= 0) and (Minor >= 0);
end;

function ProbeNgrok(const Candidate: String): Boolean;
var
  ExitCode, I, Major, Minor: Integer;
  Output: TExecOutput;
begin
  Result := False;
  if Candidate = '' then exit;
  if not FileExists(Candidate) then exit;
  if not ExecAndCaptureOutput(Candidate, 'version', ExpandConstant('{tmp}'), SW_HIDE,
    ewWaitUntilTerminated, ExitCode, Output) then exit;
  if ExitCode <> 0 then exit;
  for I := 0 to GetArrayLength(Output.StdOut) - 1 do
  begin
    if ParseNgrokVersion(Output.StdOut[I], Major, Minor) then
    begin
      if (Major > 3) or ((Major = 3) and (Minor >= 30)) then
        Result := True
      else if OutdatedNgrokPath = '' then
        OutdatedNgrokPath := Candidate;
      exit;
    end;
  end;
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
  OutdatedNgrokPath := '';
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
  if WizardSilent then exit;
  while Result = '' do
  begin
    if SetupPrompt('Microsoft App Installer is missing or needs an update.' + #13#10#13#10 +
      'Click Yes to open Microsoft Store. Select Install or Update, wait for it to finish, then return here. ' +
      'No terminal commands are required.' + #13#10#13#10 +
      'Open Microsoft App Installer now?', mbConfirmation, MB_YESNO) <> IDYES then exit;
    if not ShellExec('open', 'ms-windows-store://pdp/?ProductId=9NBLGGH4NNS1', '', '',
      SW_SHOWNORMAL, ewNoWait, ErrorCode) then
      ShellExec('open', 'https://aka.ms/getwinget', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
    if SetupPrompt('Install or update App Installer in the window that opened. Then click Retry.' + #13#10#13#10 +
      'If Microsoft Store is unavailable, click Cancel for the official Microsoft download option.',
      mbInformation, MB_RETRYCANCEL) = IDCANCEL then
    begin
      if SetupPrompt('Open the official Microsoft App Installer download instead?' + #13#10 +
        'After installing it, return here and click Retry.', mbConfirmation, MB_YESNO) <> IDYES then exit;
      ShellExec('open', 'https://aka.ms/getwinget', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
      if SetupPrompt('When App Installer is installed, click Retry. If Windows blocks installation, contact your device administrator.',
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

function TryUpdateOutdatedNgrok(): Boolean;
var
  ExitCode: Integer;
  Target: String;
begin
  Result := NgrokPresent();
  if Result then exit;
  Target := OutdatedNgrokPath;
  if Target = '' then exit;
  SetupStatus('Updating ngrok automatically...');
  Log('Running ngrok built-in self-updater for outdated agent.');
  if Exec(Target, 'update', ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ExitCode) then
    Result := NgrokPresent();
  if Result then Log('FreeMCP ngrok self-update verified compatible agent.');
end;

function InstallPackage(const Winget, PackageId, DisplayName: String): Boolean;
var
  ExitCode: Integer;
  Started: Boolean;
  Detail: String;
  StoreOpened, SelfUpdateTried, UpgradeTried, RepairTried: Boolean;
begin
  Result := False;
  StoreOpened := False;
  SelfUpdateTried := False;
  UpgradeTried := False;
  RepairTried := False;
  repeat
    if DependencyPresent(PackageId) then begin Result := True; exit; end;
    if (PackageId = 'Ngrok.Ngrok') and not SelfUpdateTried and (OutdatedNgrokPath <> '') then
    begin
      SelfUpdateTried := True;
      if TryUpdateOutdatedNgrok() then begin Result := True; exit; end;
    end;
    ExitCode := -1;
    SetupStatus('Installing ' + DisplayName + ' automatically...');
    Started := Exec(Winget, 'install --id ' + PackageId +
      ' --exact --source winget --scope user --silent --accept-source-agreements --accept-package-agreements --disable-interactivity',
      ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ExitCode);
    if DependencyPresent(PackageId) then begin Result := True; exit; end;
    if (PackageId = 'Ngrok.Ngrok') and not SelfUpdateTried and (OutdatedNgrokPath <> '') then
    begin
      SelfUpdateTried := True;
      if TryUpdateOutdatedNgrok() then begin Result := True; exit; end;
    end;
    if not Started then ExitCode := -1;
    if (PackageId = 'Ngrok.Ngrok') and not UpgradeTried then
    begin
      UpgradeTried := True;
      SetupStatus('Updating ngrok automatically...');
      Log('Trying official WinGet upgrade for the existing ngrok package.');
      Exec(Winget, 'upgrade --id Ngrok.Ngrok --exact --source winget --scope user --silent --accept-source-agreements --accept-package-agreements --disable-interactivity',
        ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ExitCode);
      if DependencyPresent(PackageId) then begin Result := True; exit; end;
    end;
    if (ExitCode = -1978335189) and (PackageId = 'Ngrok.Ngrok') and not RepairTried then
    begin
      RepairTried := True;
      SetupStatus('Repairing ngrok automatically...');
      Log('Trying official WinGet repair for the existing ngrok package.');
      Exec(Winget, 'repair --id Ngrok.Ngrok --exact --source winget --scope user --silent --accept-source-agreements --accept-package-agreements --disable-interactivity',
        ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ExitCode);
      if DependencyPresent(PackageId) then begin Result := True; exit; end;
      if (OutdatedNgrokPath <> '') and TryUpdateOutdatedNgrok() then begin Result := True; exit; end;
      ExitCode := -1978335189;
    end;
    if WizardSilent then exit;
    Detail := 'Check the component installation and click Retry.';
    if ExitCode = -1978335189 then
    begin
      Detail := 'Windows Package Manager reports no applicable update. The installed component could not be run.';
      if (PackageId = 'Ngrok.Ngrok') and not StoreOpened then
      begin
        if SetupPrompt(Detail + #13#10#13#10 +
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
    if SetupPrompt(DisplayName + ' is not ready yet.' + #13#10 +
      Detail + #13#10 +
      'If your organization blocks installation, ask your device administrator.' + #13#10 +
      'Setup will not install an incomplete application. Error code: ' + IntToStr(ExitCode),
      mbError, MB_RETRYCANCEL) = IDCANCEL then exit;
  until False;
end;

function PrepareDependencies(): String;
var
  NeedsPython, NeedsNgrok, NeedsWebView, Consent: Boolean;
  Winget, List: String;
begin
  Result := '';
  SetupStatus('Checking installed components and existing FreeMCP files...');
  NeedsPython := not FindPython();
  NeedsNgrok := not NgrokPresent();
  NeedsWebView := not WebViewPresent();
  Log('FreeMCP dependency probes completed (Python, ngrok, WebView2).');
  if not (NeedsPython or NeedsNgrok or NeedsWebView) then exit;
  Consent := WizardSilent and (CompareText(ExpandConstant('{param:ACCEPTDEPENDENCIES|no}'), 'yes') = 0);
  if WizardSilent and not Consent then
  begin
    Result := 'Unattended Setup requires Python, ngrok and WebView2. Run interactive Setup or explicitly accept dependency installation with /ACCEPTDEPENDENCIES=yes.';
    exit;
  end;
  List := '';
  if NeedsPython then List := List + #13#10 + ' - Python (required runtime)';
  if NeedsNgrok then List := List + #13#10 + ' - ngrok (secure connection)';
  if NeedsWebView then List := List + #13#10 + ' - Microsoft WebView2 (desktop display)';
  if not Consent then Consent := SetupPrompt('FreeMCP needs these free components:' + List + #13#10#13#10 +
    'FreeMCP will install everything needed automatically. ' +
    'Choose Yes to accept the component publishers'' terms.' + #13#10#13#10 +
    'Continue?', mbConfirmation, MB_YESNO) = IDYES;
  if not Consent then
  begin
    Result := 'Setup paused. Run Setup again and choose Yes to install the required components.';
    exit;
  end;
  { An existing agent can update itself without WinGet. Only ask for WinGet if needed. }
  if NeedsNgrok and (OutdatedNgrokPath <> '') then
    NeedsNgrok := not TryUpdateOutdatedNgrok();
  if not (NeedsPython or NeedsNgrok or NeedsWebView) then exit;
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

{ The installer owns only its packaged files. Never remove a whole app folder,
  execute an old uninstaller, or overwrite a checkout to recover a partial install. }
function PlainPath(const Path: String): Boolean;
var
  Entry: TFindRec;
  Current, Parent: String;
begin
  Result := False;
  Current := Path;
  while Current <> '' do
  begin
    if FindFirst(Current, Entry) then
    begin
      try
        if (Entry.Attributes and FILE_ATTRIBUTE_REPARSE_POINT) <> 0 then exit;
      finally
        FindClose(Entry);
      end;
    end;
    Parent := ExtractFileDir(Current);
    if CompareText(Current, Parent) = 0 then break;
    Current := Parent;
  end;
  Result := True;
end;

function PlainEntries(const Path: String): Boolean;
var
  Entry: TFindRec;
begin
  Result := False;
  if not PlainPath(Path) or FileExists(Path) then exit;
  if FindFirst(Path + '\*', Entry) then
  begin
    try
      repeat
        if (Entry.Name <> '.') and (Entry.Name <> '..') and
          ((Entry.Attributes and FILE_ATTRIBUTE_REPARSE_POINT) <> 0) then exit;
      until not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
  Result := True;
end;

function CacheResidueOnly(const Path: String; InCache: Boolean): Boolean;
var
  Entry: TFindRec;
begin
  Result := False;
  if not PlainEntries(Path) then exit;
  if FindFirst(Path + '\*', Entry) then
  begin
    try
      repeat
        if (Entry.Name <> '.') and (Entry.Name <> '..') then
        begin
          if (Entry.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
          begin
            if InCache then exit;
            if CompareText(Entry.Name, '__pycache__') = 0 then
            begin
              if not CacheResidueOnly(Path + '\' + Entry.Name, True) then exit;
            end
            else if (CompareText(Entry.Name, 'prototype') = 0) or
              (CompareText(Entry.Name, 'windows') = 0) or
              (CompareText(Entry.Name, 'docs') = 0) then
            begin
              if not CacheResidueOnly(Path + '\' + Entry.Name, False) then exit;
            end
            else exit;
          end
          else if not InCache or (CompareText(ExtractFileExt(Entry.Name), '.pyc') <> 0) then exit;
        end;
      until not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
  Result := True;
end;

function KnownSource(const FileName, Signature: String): Boolean;
var
  Lines: TArrayOfString;
begin
  Result := False;
  if not FileExists(FileName) then exit;
  if LoadStringsFromFile(FileName, Lines) and (GetArrayLength(Lines) >= 2) then
    Result := Pos(Signature, Lines[1]) > 0;
end;

function DirectoryAllowed(const AppDir: String): Boolean;
var
  Entry: TFindRec;
  HasFiles: Boolean;
  Marker: TArrayOfString;
  Registered, DisplayName, Key: String;
begin
  Result := False;
  if not PlainEntries(AppDir) or not PlainEntries(AppDir + '\prototype') or
    not PlainEntries(AppDir + '\windows') or not PlainEntries(AppDir + '\docs') or
    not PlainEntries(AppDir + '\__pycache__') or
    not PlainEntries(AppDir + '\prototype\__pycache__') or
    not PlainEntries(AppDir + '\windows\__pycache__') then exit;
  if DirExists(AppDir + '\.git') or FileExists(AppDir + '\.git') then exit;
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
  if not HasFiles then begin Result := True; exit; end;
  { Interrupted Setup may have written its identity but no uninstaller. }
  if LoadStringsFromFile(AppDir + '\package-managed.txt', Marker) and
    (GetArrayLength(Marker) = 1) then
  begin
    if Pos('FreeMCP installer-managed ', Marker[0]) = 1 then
    begin
      Log('Repairing existing FreeMCP package in place.');
      Result := True;
      exit;
    end;
  end;
  { The exact same AppId can also identify a damaged registered installation. }
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{D388D09A-E481-4F09-A5C6-3162E4C349AC}_is1';
  if RegQueryStringValue(HKCU, Key, 'InstallLocation', Registered) and
    RegQueryStringValue(HKCU, Key, 'DisplayName', DisplayName) then
  begin
    if (CompareText(RemoveBackslashUnlessRoot(Registered), RemoveBackslashUnlessRoot(AppDir)) = 0) and
      (Pos('Free Device to MCP', DisplayName) = 1) then
    begin
      Log('Repairing registered FreeMCP installation in place.');
      Result := True;
      exit;
    end;
  end;
  { A previous incomplete install may have no marker. Recognize the known
    launcher and bridge, not a random file named start.py. }
  if KnownSource(AppDir + '\start.py', 'One-command foreground launcher for an existing authenticated ngrok account.') and
    KnownSource(AppDir + '\prototype\free_device_to_mcp.py', 'M03 authenticated diagnostics and locally approved commands') then
  begin
    Log('Repairing recognizable legacy FreeMCP files in place.');
    Result := True;
    exit;
  end;
  { After uninstall, Python's generated caches can be left behind. Only accept
    this markerless residue in the exact application-owned default directory. }
  if CompareText(AppDir, ExpandConstant('{localappdata}\Programs\FreeMCP')) = 0 then
    Result := CacheResidueOnly(AppDir, False);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if not DirectoryAllowed(ExpandConstant('{app}')) then
    Result := 'Setup cannot verify that the existing folder belongs to FreeMCP. Your files were not changed. Contact FreeMCP support for recovery.'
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
