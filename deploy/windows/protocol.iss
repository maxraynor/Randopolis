; Use private ProgIDs for Windows Default Apps. Never write HKCR, HKLM or UserChoice.
#define ProgID "Randopolis.DEV.Archipelago"
#define RandopolisProgID "Randopolis.DEV.Randopolis"
#define Capabilities "Software\Randopolis\DEV\Capabilities"
#define Scheme "Software\Classes\archipelago"
#define RandopolisScheme "Software\Classes\randopolis"
#define RegisteredApplications "Software\RegisteredApplications"
#define AppNameUri StringChange(AppName, " ", "%20")

[Registry]
Root: HKCU; Subkey: "Software\Classes\{#ProgID}"; ValueType: string; ValueData: "URL:{#AppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\{#ProgID}"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\{#ProgID}\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{#AppName}"
Root: HKCU; Subkey: "Software\Classes\{#ProgID}\DefaultIcon"; ValueType: string; ValueData: """{app}\{#Launcher}"",0"
Root: HKCU; Subkey: "Software\Classes\{#ProgID}\shell\open\command"; ValueType: string; ValueData: "{code:OpenCommand}"
Root: HKCU; Subkey: "Software\Classes\{#RandopolisProgID}"; ValueType: string; ValueData: "URL:{#AppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\{#RandopolisProgID}"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\{#RandopolisProgID}\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{#AppName}"
Root: HKCU; Subkey: "Software\Classes\{#RandopolisProgID}\DefaultIcon"; ValueType: string; ValueData: """{app}\{#Launcher}"",0"
Root: HKCU; Subkey: "Software\Classes\{#RandopolisProgID}\shell\open\command"; ValueType: string; ValueData: "{code:OpenCommand}"
Root: HKCU; Subkey: "Software\Randopolis"; Flags: uninsdeletekeyifempty
Root: HKCU; Subkey: "Software\Randopolis\DEV"; Flags: uninsdeletekeyifempty
Root: HKCU; Subkey: "{#Capabilities}"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{#AppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "{#Capabilities}"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Rejoindre une partie Archipelago avec Randopolis."
Root: HKCU; Subkey: "{#Capabilities}"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: """{app}\{#Launcher}"",0"
Root: HKCU; Subkey: "{#Capabilities}\URLAssociations"; ValueType: string; ValueName: "archipelago"; ValueData: "{#ProgID}"
Root: HKCU; Subkey: "{#Capabilities}\URLAssociations"; ValueType: string; ValueName: "randopolis"; ValueData: "{#RandopolisProgID}"
Root: HKCU; Subkey: "{#RegisteredApplications}"; ValueType: string; ValueName: "{#AppName}"; ValueData: "{#Capabilities}"; Check: CanRegisterApplication

; Each shared protocol key is only created when free or already owned by this install.
; A different UserChoice and any key belonging to another app are left untouched.
Root: HKCU; Subkey: "{#Scheme}"; ValueType: string; ValueData: "URL:{#AppName}"; Check: RegisterArchipelagoScheme
Root: HKCU; Subkey: "{#Scheme}"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""; Check: RegisterArchipelagoScheme
Root: HKCU; Subkey: "{#Scheme}\DefaultIcon"; ValueType: string; ValueData: """{app}\{#Launcher}"",0"; Check: RegisterArchipelagoScheme
Root: HKCU; Subkey: "{#Scheme}\shell\open\command"; ValueType: string; ValueData: "{code:OpenCommand}"; Check: RegisterArchipelagoScheme
Root: HKCU; Subkey: "{#RandopolisScheme}"; ValueType: string; ValueData: "URL:{#AppName}"; Check: RegisterRandopolisScheme
Root: HKCU; Subkey: "{#RandopolisScheme}"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""; Check: RegisterRandopolisScheme
Root: HKCU; Subkey: "{#RandopolisScheme}\DefaultIcon"; ValueType: string; ValueData: """{app}\{#Launcher}"",0"; Check: RegisterRandopolisScheme
Root: HKCU; Subkey: "{#RandopolisScheme}\shell\open\command"; ValueType: string; ValueData: "{code:OpenCommand}"; Check: RegisterRandopolisScheme

[Code]
const
  RegisteredApplicationsKey = '{#RegisteredApplications}';

var
  CanRegisterArchipelago: Boolean;
  CanRegisterRandopolis: Boolean;

function RegisterArchipelagoScheme: Boolean;
begin
  Result := CanRegisterArchipelago;
end;

function RegisterRandopolisScheme: Boolean;
begin
  Result := CanRegisterRandopolis;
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

function SchemeRegistryKey(const SchemeName: String): String;
begin
  Result := 'Software\Classes\' + SchemeName;
end;

function SchemeCommandKey(const SchemeName: String): String;
begin
  Result := SchemeRegistryKey(SchemeName) + '\shell\open\command';
end;

function SchemeChoiceKey(const SchemeName: String): String;
begin
  Result := 'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\' + SchemeName + '\UserChoice';
end;

function OwnsScheme(const SchemeName: String): Boolean;
var
  CommandKey: String;
begin
  CommandKey := SchemeCommandKey(SchemeName);
  { PrepareToInstall keeps upgrades in the same folder. Match the entire
    command so that a different installation remains untouched. }
  Result := MatchesValue(CommandKey, '', OpenCommand('')) or
    MatchesValue(CommandKey, '', ExpandConstant('"{app}\{#PreviousLauncher}" --open-uri "%1"')) or
    MatchesValue(CommandKey, '', ExpandConstant('"{app}\{#LegacyLauncher}" --open-uri "%1"'));
end;

function HasOtherChoice(const SchemeName, ProgIDValue: String): Boolean;
var
  ChoiceKey: String;
begin
  ChoiceKey := SchemeChoiceKey(SchemeName);
  Result := RegKeyExists(HKCU, ChoiceKey) and not MatchesValue(ChoiceKey, 'ProgId', ProgIDValue);
end;

function CanRegisterSchemeFor(const SchemeName, ProgIDValue, TaskName: String): Boolean;
var
  Key: String;
begin
  Key := SchemeRegistryKey(SchemeName);
  Result := WizardIsTaskSelected(TaskName) and
    (OwnsScheme(SchemeName) or
      (not HasOtherChoice(SchemeName, ProgIDValue) and not RegKeyExists(HKCU, Key)));
end;

function NeedsChoiceForScheme(const SchemeName, ProgIDValue, TaskName: String): Boolean;
var
  ChoiceKey: String;
begin
  ChoiceKey := SchemeChoiceKey(SchemeName);
  Result := WizardIsTaskSelected(TaskName) and
    (HasOtherChoice(SchemeName, ProgIDValue) or
      (not OwnsScheme(SchemeName) and not MatchesValue(ChoiceKey, 'ProgId', ProgIDValue)));
end;

function NeedsArchipelagoChoice: Boolean;
begin
  Result := NeedsChoiceForScheme('archipelago', '{#ProgID}', 'protocol');
end;

function NeedsRandopolisChoice: Boolean;
begin
  Result := NeedsChoiceForScheme('randopolis', '{#RandopolisProgID}', 'randopolisprotocol');
end;

function NeedsChoice: Boolean;
begin
  Result := NeedsArchipelagoChoice or NeedsRandopolisChoice;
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

function IsOurSchemeDescription(const SchemeName: String): Boolean;
var
  Key: String;
begin
  Key := SchemeRegistryKey(SchemeName);
  Result := MatchesValue(Key, '', 'URL:{#AppName}') or
    MatchesValue(Key, '', 'URL:{#PreviousAppName}') or
    MatchesValue(Key, '', 'URL:{#LegacyAppName}');
end;

procedure RemoveOwnedRegisteredApplication(const Name: String);
begin
  if MatchesValue(RegisteredApplicationsKey, Name, '{#Capabilities}') then
    RegDeleteValue(HKCU, RegisteredApplicationsKey, Name);
end;

procedure ReleaseScheme(const SchemeName: String);
var
  Key, CommandKey, IconKey: String;
begin
  if not OwnsScheme(SchemeName) then
    Exit;
  Key := SchemeRegistryKey(SchemeName);
  CommandKey := SchemeCommandKey(SchemeName);
  IconKey := Key + '\DefaultIcon';
  RegDeleteValue(HKCU, CommandKey, '');
  RegDeleteKeyIfEmpty(HKCU, CommandKey);
  RegDeleteKeyIfEmpty(HKCU, Key + '\shell\open');
  RegDeleteKeyIfEmpty(HKCU, Key + '\shell');
  if MatchesValue(IconKey, '', ExpandConstant('"{app}\{#Launcher}",0')) or
     MatchesValue(IconKey, '', ExpandConstant('"{app}\{#PreviousLauncher}",0')) or
     MatchesValue(IconKey, '', ExpandConstant('"{app}\{#LegacyLauncher}",0')) then
  begin
    RegDeleteValue(HKCU, IconKey, '');
    RegDeleteKeyIfEmpty(HKCU, IconKey);
  end;
  if IsOurSchemeDescription(SchemeName) then
  begin
    RegDeleteValue(HKCU, Key, '');
    if MatchesValue(Key, 'URL Protocol', '') then
      RegDeleteValue(HKCU, Key, 'URL Protocol');
  end;
  RegDeleteKeyIfEmpty(HKCU, Key);
end;

procedure CurStepChanged(Step: TSetupStep);
begin
  if Step = ssInstall then
  begin
    CanRegisterArchipelago := CanRegisterSchemeFor('archipelago', '{#ProgID}', 'protocol');
    CanRegisterRandopolis := CanRegisterSchemeFor('randopolis', '{#RandopolisProgID}', 'randopolisprotocol');
  end;
  if Step = ssPostInstall then
  begin
    { Retire only old labels that still point at this install's capabilities. }
    if CompareText('{#LegacyAppName}', '{#AppName}') <> 0 then
      RemoveOwnedRegisteredApplication('{#LegacyAppName}');
    if CompareText('{#PreviousAppName}', '{#AppName}') <> 0 then
      RemoveOwnedRegisteredApplication('{#PreviousAppName}');
    if not WizardIsTaskSelected('protocol') then
      ReleaseScheme('archipelago');
    if not WizardIsTaskSelected('randopolisprotocol') then
      ReleaseScheme('randopolis');
  end;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if Step = usUninstall then
  begin
    ReleaseScheme('archipelago');
    ReleaseScheme('randopolis');
    RemoveOwnedRegisteredApplication('{#AppName}');
    RemoveOwnedRegisteredApplication('{#LegacyAppName}');
    RemoveOwnedRegisteredApplication('{#PreviousAppName}');
  end;
end;
