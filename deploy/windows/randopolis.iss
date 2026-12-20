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

[Code]
var
  PreviousInstallDir: String;

{ Restrict retirement to the launchers shipped in the earlier DEV, V1 and Randopolis installers. }
function IsKnownLegacyLauncherHash(const FileName, Digest: String): Boolean;
begin
  Result := False;
  if CompareText(FileName, '{#PreviousLauncher}') = 0 then
    Result := (CompareText(Digest, 'f8120cdb7af513e998996a429ec8e43f80ac157a4c19758d57cb0766e0de1e27') = 0) or
      (CompareText(Digest, '554a37228d5da03bb7b242749aa2296c7595eb0b96b4d4f82d1151a2e203cf88') = 0)
  else if CompareText(FileName, '{#LegacyLauncher}') = 0 then
    Result := (CompareText(Digest, 'e8b3d1041c76e1f6e11b3749dd0c17b57c40471c07ba64df1026443df115ed5c') = 0) or
      (CompareText(Digest, '7678a5d09e5784c5c4341ff739a3fcaa371beb3fc00d98da1f40eb6827ef817f') = 0) or
      (CompareText(Digest, '981aff0802ed8751077084d2ea4aeed7d550f9b484ca98e061619926556468fd') = 0)
  else if CompareText(FileName, '{#LegacyDebugLauncher}') = 0 then
    Result := (CompareText(Digest, '89c83844c680b4ba3e5a62e76cee59cfd016d5cbebaa201827f788cd206cfb54') = 0) or
      (CompareText(Digest, 'fbfc890262a288e6495ec397ea43f5df87cff390e03bda0f83f983c9260d710f') = 0) or
      (CompareText(Digest, '420bd516abc489a7ecb33c4715b991aa0e94892d5d9bfd4e0a2186640d129647') = 0);
end;

procedure RemoveRecognizedLegacyLauncher(const AppDir, FileName: String);
var
  Path, Digest: String;
begin
  Path := AddBackslash(AppDir) + FileName;
  if not FileExists(Path) then
    Exit;
  try
    Digest := GetSHA256OfFile(Path);
  except
    Log('Could not hash legacy-name file, preserving it: ' + FileName);
    Exit;
  end;
  if not IsKnownLegacyLauncherHash(FileName, Digest) then begin
    Log('Preserving unrecognized file with retired launcher name: ' + FileName);
    Exit;
  end;
  if DeleteFile(Path) then
    Log('Removed recognized previous Randopolis launcher: ' + FileName)
  else
    Log('Could not remove recognized previous Randopolis launcher: ' + FileName);
end;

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
begin
  if PageID <> wpFinished then
    Exit;
  if not WizardIsTaskSelected('protocol') then
    WizardForm.FinishedLabel.Caption := #13#10 +
      'Retrouvez {#AppName} dans le menu Démarrer.' + #13#10#13#10 +
      'Vous pourrez activer les liens de partie dans les applications par défaut de Windows.'
  else if NeedsChoice then
    WizardForm.FinishedLabel.Caption := #13#10 +
      'Une application est déjà associée aux liens archipelago://.' + #13#10#13#10 +
      'Dans les paramètres Windows, sélectionnez {#AppName} pour le protocole ARCHIPELAGO.';
end;

<event('CurStepChanged')>
procedure RemoveOldLaunchersAfterSuccessfulUpgrade(Step: TSetupStep);
var
  AppDir: String;
begin
  if (Step <> ssDone) or (PreviousInstallDir = '') then
    Exit;
  AppDir := ExpandConstant('{app}');
  if CompareText(PreviousInstallDir, AppDir) <> 0 then
    Exit;
  RemoveRecognizedLegacyLauncher(AppDir, '{#PreviousLauncher}');
  RemoveRecognizedLegacyLauncher(AppDir, '{#LegacyLauncher}');
  RemoveRecognizedLegacyLauncher(AppDir, '{#LegacyDebugLauncher}');
end;
