; Use a private ProgID for Windows Default Apps. Never write HKCR, HKLM or UserChoice.
#define ProgID "Randopolis.DEV.Archipelago"
#define Capabilities "Software\Randopolis\DEV\Capabilities"
#define Scheme "Software\Classes\archipelago"
#define RegisteredApplications "Software\RegisteredApplications"
#define AppNameUri StringChange(AppName, " ", "%20")

[Registry]
Root: HKCU; Subkey: "Software\Classes\{#ProgID}"; ValueType: string; ValueData: "URL:{#AppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\{#ProgID}"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\{#ProgID}\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{#AppName}"
Root: HKCU; Subkey: "Software\Classes\{#ProgID}\DefaultIcon"; ValueType: string; ValueData: """{app}\{#Launcher}"",0"
Root: HKCU; Subkey: "Software\Classes\{#ProgID}\shell\open\command"; ValueType: string; ValueData: "{code:OpenCommand}"
Root: HKCU; Subkey: "Software\Randopolis"; Flags: uninsdeletekeyifempty
Root: HKCU; Subkey: "Software\Randopolis\DEV"; Flags: uninsdeletekeyifempty
Root: HKCU; Subkey: "{#Capabilities}"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{#AppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "{#Capabilities}"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Rejoindre une partie Archipelago avec Randopolis."
Root: HKCU; Subkey: "{#Capabilities}"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: """{app}\{#Launcher}"",0"
Root: HKCU; Subkey: "{#Capabilities}\URLAssociations"; ValueType: string; ValueName: "archipelago"; ValueData: "{#ProgID}"
Root: HKCU; Subkey: "{#RegisteredApplications}"; ValueType: string; ValueName: "{#AppName}"; ValueData: "{#Capabilities}"; Check: CanRegisterApplication

; The shared protocol key is only created when free. It may have a different owner by uninstall time.
Root: HKCU; Subkey: "{#Scheme}"; ValueType: string; ValueData: "URL:{#AppName}"; Check: RegisterScheme
Root: HKCU; Subkey: "{#Scheme}"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""; Check: RegisterScheme
Root: HKCU; Subkey: "{#Scheme}\DefaultIcon"; ValueType: string; ValueData: """{app}\{#Launcher}"",0"; Check: RegisterScheme
Root: HKCU; Subkey: "{#Scheme}\shell\open\command"; ValueType: string; ValueData: "{code:OpenCommand}"; Check: RegisterScheme

[Code]
const
  SchemeKey = '{#Scheme}';
  CommandKey = '{#Scheme}\shell\open\command';
  RegisteredApplicationsKey = '{#RegisteredApplications}';
  ChoiceKey = 'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\archipelago\UserChoice';

var
  CanRegisterScheme: Boolean;

function RegisterScheme: Boolean;
begin
  Result := CanRegisterScheme;
end;

function OpenCommand(Param: String): String;
begin
  Result := ExpandConstant('"{app}\{#Launcher}" --open-uri "%1"');
end;

function MatchesValue(const Key, Name, Expected: String): Boolean;
var
  Value: String;
begin
  Result := RegQueryStringValue(HKCU, Key, Name, Value) and (CompareText(Value, Expected) = 0);
end;

function CanRegisterApplication: Boolean;
begin
  Result := not RegValueExists(HKCU, RegisteredApplicationsKey, '{#AppName}') or
    MatchesValue(RegisteredApplicationsKey, '{#AppName}', '{#Capabilities}');
end;

function OwnsScheme: Boolean;
begin
  { PrepareToInstall keeps upgrades in the same folder. Match the entire
    command so that a different Archipelago installation remains untouched. }
  Result := MatchesValue(CommandKey, '', OpenCommand('')) or
    MatchesValue(CommandKey, '', ExpandConstant('"{app}\{#PreviousLauncher}" --open-uri "%1"')) or
    MatchesValue(CommandKey, '', ExpandConstant('"{app}\{#LegacyLauncher}" --open-uri "%1"'));
end;

function OtherChoice: Boolean;
begin
  Result := RegKeyExists(HKCU, ChoiceKey) and not MatchesValue(ChoiceKey, 'ProgId', '{#ProgID}');
end;

function NeedsChoice: Boolean;
begin
  Result := WizardIsTaskSelected('protocol') and (OtherChoice or
    (not OwnsScheme and not MatchesValue(ChoiceKey, 'ProgId', '{#ProgID}')));
end;

function DefaultAppsUri(Param: String): String;
var
  Version: TWindowsVersion;
begin
  GetWindowsVersionEx(Version);
  Result := 'ms-settings:defaultapps';
  if (Version.Build >= 22000) and
     MatchesValue(RegisteredApplicationsKey, '{#AppName}', '{#Capabilities}') then
    Result := Result + '?registeredAppUser={#AppNameUri}';
end;

function IsOurSchemeDescription: Boolean;
begin
  Result := MatchesValue(SchemeKey, '', 'URL:{#AppName}') or
    MatchesValue(SchemeKey, '', 'URL:{#PreviousAppName}') or
    MatchesValue(SchemeKey, '', 'URL:{#LegacyAppName}');
end;

procedure RemoveOwnedRegisteredApplication(const Name: String);
begin
  if MatchesValue(RegisteredApplicationsKey, Name, '{#Capabilities}') then
    RegDeleteValue(HKCU, RegisteredApplicationsKey, Name);
end;

procedure ReleaseScheme;
begin
  if not OwnsScheme then
    Exit;
  RegDeleteValue(HKCU, CommandKey, '');
  RegDeleteKeyIfEmpty(HKCU, CommandKey);
  RegDeleteKeyIfEmpty(HKCU, SchemeKey + '\shell\open');
  RegDeleteKeyIfEmpty(HKCU, SchemeKey + '\shell');
  if MatchesValue(SchemeKey + '\DefaultIcon', '', ExpandConstant('"{app}\{#Launcher}",0')) or
     MatchesValue(SchemeKey + '\DefaultIcon', '', ExpandConstant('"{app}\{#PreviousLauncher}",0')) or
     MatchesValue(SchemeKey + '\DefaultIcon', '', ExpandConstant('"{app}\{#LegacyLauncher}",0')) then
  begin
    RegDeleteValue(HKCU, SchemeKey + '\DefaultIcon', '');
    RegDeleteKeyIfEmpty(HKCU, SchemeKey + '\DefaultIcon');
  end;
  if IsOurSchemeDescription then
  begin
    RegDeleteValue(HKCU, SchemeKey, '');
    if MatchesValue(SchemeKey, 'URL Protocol', '') then
      RegDeleteValue(HKCU, SchemeKey, 'URL Protocol');
  end;
  RegDeleteKeyIfEmpty(HKCU, SchemeKey);
end;

procedure CurStepChanged(Step: TSetupStep);
begin
  if Step = ssInstall then
    CanRegisterScheme := WizardIsTaskSelected('protocol') and
      (OwnsScheme or (not OtherChoice and not RegKeyExists(HKCU, SchemeKey)));
  if Step = ssPostInstall then
  begin
    { Retire only old labels that still point at this install's capabilities. }
    if CompareText('{#LegacyAppName}', '{#AppName}') <> 0 then
      RemoveOwnedRegisteredApplication('{#LegacyAppName}');
    if CompareText('{#PreviousAppName}', '{#AppName}') <> 0 then
      RemoveOwnedRegisteredApplication('{#PreviousAppName}');
    if not WizardIsTaskSelected('protocol') then
      ReleaseScheme;
  end;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if Step = usUninstall then
  begin
    ReleaseScheme;
    RemoveOwnedRegisteredApplication('{#AppName}');
    RemoveOwnedRegisteredApplication('{#LegacyAppName}');
    RemoveOwnedRegisteredApplication('{#PreviousAppName}');
  end;
end;
