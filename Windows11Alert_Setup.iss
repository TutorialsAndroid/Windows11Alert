#define MyAppName "Windows11Alert V3"
#define MyAppVersion "3.0.3"
#define MyAppExeName "Windows11Alert_V3.exe"

[Setup]
AppId=Windows11Alert_V3
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Windows11Alert
DefaultDirName={localappdata}\Programs\Windows11Alert_V3
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
WizardStyle=modern
OutputDir=Output
OutputBaseFilename=Windows11Alert_V3_Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
AppMutex=Local\Windows11Alert.SingleInstance
#if FileExists("icons\alert.ico")
SetupIconFile=icons\alert.ico
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "startup"; Description: "Start Windows11Alert when I sign in"; GroupDescription: "Startup"
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts"; Flags: unchecked

[Files]
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Windows11Alert_V3"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: startup
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Windows11Alert_V3"; Flags: deletevalue; Tasks: not startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Start Windows11Alert V3.0.3 now"; Flags: nowait postinstall skipifsilent; Check: SettingsReady

[UninstallDelete]
Type: files; Name: "{localappdata}\Windows11Alert_V3\settings.dat"
Type: files; Name: "{localappdata}\Windows11Alert_V3\settings.tmp"
Type: files; Name: "{localappdata}\Windows11Alert_V3\alert.log"
Type: files; Name: "{localappdata}\Windows11Alert_V3\alert.log.1"
Type: files; Name: "{localappdata}\Windows11Alert_V3\shutdown.txt"
Type: files; Name: "{localappdata}\Windows11Alert_V3\security.txt"
Type: dirifempty; Name: "{localappdata}\Windows11Alert_V3"

[Code]
var
  ConfigPage: TInputQueryWizardPage;
  SavedSettings: Boolean;

function SettingsReady: Boolean;
begin
  Result := SavedSettings;
end;

function HasSavedSettings: Boolean;
begin
  Result := FileExists(ExpandConstant('{localappdata}\Windows11Alert_V3\settings.dat'));
end;

function KeepSettings: Boolean;
begin
  Result := HasSavedSettings and (Trim(ConfigPage.Values[0]) = '') and
            (Trim(ConfigPage.Values[1]) = '');
end;

procedure InitializeWizard;
var
  Instructions: String;
begin
  if HasSavedSettings then
    Instructions := 'Leave both fields blank to keep your saved bot and chat ID.'
  else
    Instructions := 'Use a dedicated bot and your private chat ID.';
  ConfigPage := CreateInputQueryPage(wpSelectDir,
    'Connect your private Telegram chat',
    Instructions,
    'Your private chat receives PC, IP and open app names. /shutdown turns off this PC after 30 seconds unless cancelled. Unsaved work may be lost.');
  ConfigPage.Add('Telegram bot token', True);
  ConfigPage.Add('Your positive numeric Telegram chat ID', False);
end;

function IsDigits(S: String): Boolean;
var
  I: Integer;
begin
  Result := Length(S) > 0;
  for I := 1 to Length(S) do
    if Pos(Copy(S, I, 1), '0123456789') = 0 then
      Result := False;
end;

function ValidToken(S: String): Boolean;
var
  I, P: Integer;
begin
  P := Pos(':', S);
  Result := (P > 1) and (Length(S) - P >= 15);
  if not Result then Exit;
  Result := IsDigits(Copy(S, 1, P - 1));
  for I := P + 1 to Length(S) do
    if Pos(Copy(S, I, 1), '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-') = 0 then
      Result := False;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Chat: String;
begin
  Result := True;
  if CurPageID <> ConfigPage.ID then Exit;
  if KeepSettings then Exit;
  Chat := Trim(ConfigPage.Values[1]);
  if not ValidToken(Trim(ConfigPage.Values[0])) then
  begin
    MsgBox('Enter a valid Telegram bot token from BotFather.', mbError, MB_OK);
    Result := False;
  end
  else if (not IsDigits(Chat)) or (Length(Chat) > 18) or (Copy(Chat, 1, 1) = '0') then
  begin
    MsgBox('Use your private chat ID. Groups and channels cannot control V3.', mbError, MB_OK);
    Result := False;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  EnvPath, Body: String;
  Code: Integer;
begin
  if CurStep <> ssPostInstall then Exit;
  if WizardSilent or KeepSettings then
  begin
    SavedSettings := HasSavedSettings;
    if not SavedSettings then RaiseException('Run Setup interactively to configure Telegram.');
    Exit;
  end;
  EnvPath := ExpandConstant('{tmp}\Windows11Alert_V3_setup.env');
  Body := 'TELEGRAM_BOT_TOKEN=' + Trim(ConfigPage.Values[0]) + #13#10 +
          'TELEGRAM_CHAT_ID=' + Trim(ConfigPage.Values[1]) + #13#10;
  try
    if not SaveStringToFile(EnvPath, AnsiString(Body), False) then
      RaiseException('Could not prepare the Telegram settings.');
    if not Exec(ExpandConstant('{app}\{#MyAppExeName}'), '--configure "' + EnvPath + '"',
                ExpandConstant('{app}'), SW_SHOWNORMAL, ewWaitUntilTerminated, Code) then
      RaiseException('Could not run Windows11Alert to save the settings.');
    if Code <> 0 then
      RaiseException('Could not protect the settings. Check the token and private chat ID, then rerun Setup.');
    SavedSettings := True;
  finally
    DeleteFile(EnvPath);
    ConfigPage.Values[0] := '';
    Body := '';
  end;
end;
