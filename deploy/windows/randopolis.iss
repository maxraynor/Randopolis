; Inno Setup 6.7+ — see build-installer.ps1. This is separate from the upstream installer.
#ifndef PayloadDir
  #error Pass the clean launcher distribution with /DPayloadDir=<path>
#endif

#define AppName "Randopolis"
#define LegacyAppName "Randopolis DEV"
#define PreviousAppName "Randopolis Launcher V1"
#define Launcher "Randopolis.exe"
#define DebugLauncher "RandopolisLauncherDebug.exe"
#define PreviousLauncher "RandopolisLauncher.exe"
#define LegacyLauncher "ArchipelagoLauncher.exe"
#define LegacyDebugLauncher "ArchipelagoLauncherDebug.exe"
#define BuildVersion GetVersionNumbersString(PayloadDir + "\" + Launcher)
#define AppVersion GetStringFileInfo(PayloadDir + "\" + Launcher, "ProductVersion")

[Setup]
AppId={{03D0CF1C-2BC3-4D7B-9E6E-A40E36A4EE10}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} · Archipelago {#AppVersion}
AppPublisher=Randopolis
AppPublisherURL=https://randopolis.fr/
AppSupportURL=https://discord.com/invite/SM95hX9v5z
VersionInfoCompany=Randopolis
VersionInfoDescription=Installation de {#AppName}
VersionInfoVersion={#BuildVersion}
VersionInfoProductName={#AppName}
DefaultDirName={localappdata}\Programs\Randopolis
DefaultGroupName={#AppName}
; Keep user data in place on upgrades, but replace the old Start menu group.
UsePreviousAppDir=yes
UsePreviousGroup=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableDirPage=auto
DisableReadyPage=yes
UsePreviousTasks=yes
RestartApplications=no
ChangesAssociations=yes
SetupIconFile={#PayloadDir}\data\randopolis\mark.ico
UninstallDisplayIcon={app}\{#Launcher}
UninstallDisplayName={#AppName}
OutputDir=..\..\setups
OutputBaseFilename={#StringChange(AppName, " ", "-")}-Setup-win-x64
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern dark hidebevels
WizardBackColor=#1a1031
WizardImageFile=wizard.png
WizardSmallImageFile={#PayloadDir}\data\randopolis\mark.png
WizardSmallImageBackColor=none

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
WelcomeLabel1={#AppName}
WelcomeLabel2=%nPréparez vos YAML, générez une seed et rejoignez vos amis depuis le même lanceur.%n%nL’assistant installe le lanceur, les clients et le serveur Archipelago {#AppVersion} pour votre compte Windows.
WizardSelectTasks=Liens de partie et raccourcis
SelectTasksDesc=Choisissez comment ouvrir {#AppName}.
SelectTasksLabel2=Les liens de salle peuvent ouvrir le lanceur directement depuis votre navigateur. Windows peut vous demander de confirmer votre choix.
FinishedHeadingLabel=Installation terminée
FinishedLabel=%nRetrouvez [name] dans le menu Démarrer.%n%nPour rejoindre une partie, cliquez sur votre nom dans la salle Randopolis et choisissez votre client.
ConfirmUninstall=Désinstaller %1 de ce compte ?%n%nVos YAML personnels, vos seeds, vos sauvegardes et vos APWorlds ajoutés seront conservés.

[Tasks]
Name: "randopolisprotocol"; Description: "Ouvrir les liens randopolis:// avec {#AppName}"; GroupDescription: "Liens de partie"
Name: "protocol"; Description: "Ouvrir les liens archipelago:// avec {#AppName}"; GroupDescription: "Liens de partie"
Name: "desktopicon"; Description: "Créer le raccourci {#AppName} sur le Bureau"; GroupDescription: "Raccourcis"; Flags: unchecked

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#Launcher}"; WorkingDir: "{app}"
Name: "{group}\Fichiers de {#AppName}"; Filename: "{app}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#Launcher}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{code:DefaultAppsUri}"; Description: "Ouvrir les applications par défaut de Windows"; Flags: postinstall shellexec nowait skipifsilent; Check: NeedsChoice
Filename: "{app}\{#Launcher}"; WorkingDir: "{app}"; Description: "Lancer {#AppName}"; Flags: nowait postinstall skipifsilent; Check: not NeedsChoice

#include "protocol.iss"
#include "shortcuts.iss"
#include "legacy-executables.iss"

[Code]
var
  PreviousInstallDir: String;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Target, Previous: String;
begin
  Result := '';
  Target := ExpandConstant('{app}');
  Previous := GetPreviousData('InstallDir', '');
  PreviousInstallDir := Previous;
  if ((Previous <> '') and (CompareText(Previous, Target) <> 0)) or
     ((Previous = '') and (FileExists(Target + '\{#Launcher}') or
       FileExists(Target + '\{#DebugLauncher}') or
       FileExists(Target + '\{#PreviousLauncher}') or
       FileExists(Target + '\{#LegacyLauncher}') or
       FileExists(Target + '\{#LegacyDebugLauncher}') or
       FileExists(Target + '\Launcher.py') or DirExists(Target + '\lib'))) then
    Result := 'Ce dossier contient déjà une autre installation. Choisissez un dossier réservé à {#AppName}.';
  { The DEV installer recorded the directory but no shortcut selection. }
  if Previous <> '' then
    PreviousShortcuts := GetPreviousData('Shortcuts', 'legacy');
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'InstallDir', ExpandConstant('{app}'));
  if WizardIsTaskSelected('desktopicon') then
    SetPreviousData(PreviousDataKey, 'Shortcuts', 'start-and-desktop')
  else
    SetPreviousData(PreviousDataKey, 'Shortcuts', 'start');
end;

procedure StyleHeading(LabelControl: TNewStaticText);
begin
  LabelControl.StyleElements := LabelControl.StyleElements - [seFont];
  LabelControl.Font.Color := $0078D6FF;
end;

procedure InitializeWizard;
begin
  StyleHeading(WizardForm.WelcomeLabel1);
  StyleHeading(WizardForm.FinishedHeadingLabel);
  StyleHeading(WizardForm.PageNameLabel);
  WizardForm.SelectDirBitmapImage.Visible := False;
  WizardForm.SelectDirLabel.Left := WizardForm.SelectDirBrowseLabel.Left;
  WizardForm.SelectDirLabel.Width := WizardForm.SelectDirBrowseLabel.Width;
end;

procedure CurPageChanged(PageID: Integer);
var
  Schemes: String;
begin
  if PageID <> wpFinished then
    Exit;
  if not (WizardIsTaskSelected('protocol') or WizardIsTaskSelected('randopolisprotocol')) then
    WizardForm.FinishedLabel.Caption := #13#10 +
      'Retrouvez {#AppName} dans le menu Démarrer.' + #13#10#13#10 +
      'Vous pourrez activer les liens de partie dans les applications par défaut de Windows.'
  else if NeedsChoice then begin
    if NeedsRandopolisChoice and NeedsArchipelagoChoice then
      Schemes := 'RANDOPOLIS et ARCHIPELAGO'
    else if NeedsRandopolisChoice then
      Schemes := 'RANDOPOLIS'
    else
      Schemes := 'ARCHIPELAGO';
    WizardForm.FinishedLabel.Caption := #13#10 +
      'Windows vous laisse choisir comment ouvrir vos liens de partie.' + #13#10#13#10 +
      'Dans les applications par défaut, sélectionnez {#AppName} pour ' + Schemes + '.';
  end;
end;

<event('CurStepChanged')>
procedure RetireExecutablesAfterSuccessfulUpgrade(Step: TSetupStep);
var
  AppDir: String;
begin
  if (Step <> ssDone) or (PreviousInstallDir = '') then
    Exit;
  AppDir := ExpandConstant('{app}');
  if CompareText(PreviousInstallDir, AppDir) = 0 then
    RemovePreviousExecutables(AppDir);
end;
