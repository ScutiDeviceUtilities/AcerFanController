; Inno Setup script. Compile after PyInstaller: ISCC installer.iss  ->  dist\AcerFanController-Setup.exe
; The engine runs as SYSTEM and holds the fans, so it is never killed: `--stop` hands the fans back first.
#define AppExe "AcerFanController.exe"
#define EngineExe "AcerFanEngine.exe"
#define EngineTask "AcerFanEngine"

[Setup]
AppName=Acer Fan Controller
AppVersion=0.1.1
DefaultDirName={autopf}\AcerFanController
; A SYSTEM program must not sit where normal users can change files, so there is no choice of folder.
DisableDirPage=yes
UsePreviousAppDir=no
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=AcerFanController-Setup
Compression=lzma
SolidCompression=yes
; Windows must not close the engine by force, see PrepareToInstall.
CloseApplications=no
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=src\acerfancontrol\assets\fan.ico

[Tasks]
Name: "startup"; Description: "Start the app with Windows, in the tray (the fan engine always starts)"
Name: "desktopicon"; Description: "Create a desktop shortcut"

[InstallDelete]
; Files of an older version would stay beside the new ones.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\AcerFanController\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Acer Fan Controller"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\Acer Fan Controller"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
; As the user who started Setup, so the Run key and the window belong to that account.
Filename: "{app}\{#AppExe}"; Parameters: "--enable-autostart"; Flags: runasoriginaluser waituntilterminated; Tasks: startup
Filename: "{app}\{#AppExe}"; Description: "Launch Acer Fan Controller"; Flags: nowait postinstall skipifsilent runasoriginaluser

[Code]
var
  EngineHeld: Boolean;  { the task is off and has to come back when Setup does not finish }

function RunHidden(const FileName, Params: String): Boolean;
var
  ExitCode: Integer;
begin
  Result := Exec(FileName, Params, '', SW_HIDE, ewWaitUntilTerminated, ExitCode) and (ExitCode = 0);
end;

function RunPowerShell(const Script: String): Boolean;
begin
  Result := RunHidden(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -NonInteractive -Command "$ErrorActionPreference = ''Stop''; ' + Script + '"');
end;

function RemoveTask(const Name: String): Boolean;
begin
  Result := RunPowerShell('if (Get-ScheduledTask -TaskName ''' + Name + ''' -ErrorAction SilentlyContinue) ' +
    '{ Unregister-ScheduledTask -TaskName ''' + Name + ''' -Confirm:$false }');
end;

function SwitchEngineTask(const Verb: String): Boolean;
begin
  Result := RunPowerShell('if (Get-ScheduledTask -TaskName ''{#EngineTask}'' -ErrorAction SilentlyContinue) ' +
    '{ ' + Verb + '-ScheduledTask -TaskName ''{#EngineTask}'' | Out-Null }');
end;

{ The task goes off first, or it would start the engine again within a minute. }
function StopEngine: Boolean;
var
  Engine: String;
begin
  Engine := ExpandConstant('{app}\{#EngineExe}');
  Result := SwitchEngineTask('Disable') and (not FileExists(Engine) or RunHidden(Engine, '--stop'));
  if not Result then
    SwitchEngineTask('Enable');
end;

{ The window holds nothing worth keeping, so it may be closed by force. }
procedure CloseWindowApp;
begin
  RunHidden(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM {#AppExe}');
end;

{ Presets, curve and logs of the engine: SYSTEM writes here, so normal users may only read. }
function LimitDataFolder: Boolean;
var
  Folder, Icacls: String;
begin
  Folder := ExpandConstant('{commonappdata}\AcerFanController');
  Icacls := ExpandConstant('{sys}\icacls.exe');
  { A link planted by a user would point the engine at another folder; RemoveDir takes the link only. }
  if not RunPowerShell('if ((Test-Path -LiteralPath ''' + Folder + ''') -and ((Get-Item -LiteralPath ''' + Folder +
    ''' -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { exit 1 }') then
    RemoveDir(Folder);
  { The owner may always change the rights, so the owner goes first. }
  Result := ForceDirectories(Folder) and
    RunHidden(Icacls, '"' + Folder + '" /setowner *S-1-5-32-544 /T /L /Q') and
    RunHidden(Icacls, '"' + Folder + '" /inheritance:r /grant:r *S-1-5-18:(OI)(CI)F *S-1-5-32-544:(OI)(CI)F *S-1-5-32-545:(OI)(CI)RX /Q') and
    RunPowerShell('Get-ChildItem -LiteralPath ''' + Folder + ''' -Force | ForEach-Object ' +
      '{ if ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) { $_.Delete(); return }; & ''' + Icacls + ''' $_.FullName /reset /T /L /Q | Out-Null; if ($LASTEXITCODE) { exit 1 } }');
end;

{ At boot, and every minute as long as no copy runs: that brings a crashed engine back. }
function StartEngineTask: Boolean;
begin
  Result := RunPowerShell(
    '$Action = New-ScheduledTaskAction -Execute ''' + ExpandConstant('{app}\{#EngineExe}') + '''; ' +
    '$Boot = New-ScheduledTaskTrigger -AtStartup; ' +
    '$Again = New-ScheduledTaskTrigger -Once -At ''2020-01-01'' -RepetitionInterval (New-TimeSpan -Minutes 1); ' +
    '$Principal = New-ScheduledTaskPrincipal -UserId ''S-1-5-18'' -LogonType ServiceAccount -RunLevel Highest; ' +
    '$Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -AllowStartIfOnBatteries ' +
    '-DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -Hidden -Priority 4; ' +
    'Register-ScheduledTask -TaskName ''{#EngineTask}'' -Action $Action -Trigger $Boot,$Again -Principal $Principal ' +
    '-Settings $Settings -Description ''Controls the fans for Acer Fan Controller.'' -Force | Out-Null; ' +
    'Start-ScheduledTask -TaskName ''{#EngineTask}''');
end;

{ -- install -- }

{ Two programs that set the fans would fight. NitroSense is not ours, so it is never closed from here. }
function InitializeSetup: Boolean;
begin
  Result := SuppressibleMsgBox('Turn NitroSense off before you continue: choose its default mode and normal GPU clocks, ' +
    'then uninstall it or stop it from starting. Two fan programs at the same time would fight over the fans.' + #13#10#13#10 +
    'Is NitroSense off?', mbConfirmation, MB_YESNO, IDYES) = IDYES;
end;

{ A text stops the install before any file changes. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if CompareText(ExpandConstant('{app}'), ExpandConstant('{autopf}\AcerFanController')) <> 0 then
    Result := 'Acer Fan Controller can only be installed in Program Files.'
  else if not StopEngine then
    Result := 'The fan engine did not stop, so this version was not installed. Restart Windows, then start Setup again.'
  else
  begin
    EngineHeld := True;
    CloseWindowApp;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then
    exit;
  if not LimitDataFolder then
    SuppressibleMsgBox('The settings folder could not be protected, so the fan engine was not started. ' +
      'Acer''s firmware controls the fans. Start Setup again.', mbError, MB_OK, IDOK)
  else if StartEngineTask then
    EngineHeld := False
  else
    SuppressibleMsgBox('The fan engine could not be started. Acer''s firmware controls the fans. Start Setup again.',
      mbError, MB_OK, IDOK);
  { From here on the task is either new or stays off on purpose. }
  EngineHeld := False;
end;

procedure DeinitializeSetup;
begin
  if EngineHeld then
    SwitchEngineTask('Enable');
end;

{ -- uninstall -- }

procedure RemoveRunEntries;
var
  Users: TArrayOfString;
  Index: Integer;
begin
  if RegGetSubkeyNames(HKEY_USERS, '', Users) then
    for Index := 0 to GetArrayLength(Users) - 1 do
      RegDeleteValue(HKEY_USERS, Users[Index] + '\Software\Microsoft\Windows\CurrentVersion\Run', 'AcerFanController');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    if not StopEngine then
    begin
      SuppressibleMsgBox('The fan engine did not stop, so nothing was removed. Restart Windows, then try again.',
        mbError, MB_OK, IDOK);
      Abort;
    end;
    RemoveTask('{#EngineTask}');
    CloseWindowApp;
    RemoveRunEntries;
  end
  else if CurUninstallStep = usPostUninstall then
    if SuppressibleMsgBox('Remove your presets, curve and settings too?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
    begin
      DelTree(ExpandConstant('{commonappdata}\AcerFanController'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\AcerFanController'), True, True, True);
    end;
end;
