[Code]
{ Windows shell links are read without resolving or executing their targets.
  Preserve the method order of IShellLinkW and IPersistFile. }
type
  IShellLinkW = interface(IUnknown)
    '{000214F9-0000-0000-C000-000000000046}'
    function GetPath(Path: String; Count: Integer; FindData: UINT_PTR; Flags: DWORD): HResult;
    procedure SkipGetIDList;
    procedure SkipSetIDList;
    procedure SkipGetDescription;
    procedure SkipSetDescription;
    function GetWorkingDirectory(Path: String; Count: Integer): HResult;
    procedure SkipSetWorkingDirectory;
    function GetArguments(Args: String; Count: Integer): HResult;
  end;

  IPersistFile = interface(IUnknown)
    '{0000010B-0000-0000-C000-000000000046}'
    procedure SkipGetClassID;
    procedure SkipIsDirty;
    function Load(FileName: String; Mode: DWORD): HResult;
  end;

function MatchesShortcutPath(const Buffer, Expected: String): Boolean;
begin
  Result := (Pos(#0, Buffer) > 0) and
    (CompareText(Copy(Buffer, 1, Pos(#0, Buffer) - 1), Expected) = 0);
end;

procedure RemoveOldShortcut(const FileName, Target, WorkingDir: String);
var
  Obj: IUnknown;
  Link: IShellLinkW;
  Persist: IPersistFile;
  Path, Args: String;
begin
  if not FileExists(FileName) then
    Exit;
  try
    Obj := CreateComObject(StringToGuid('{00021401-0000-0000-C000-000000000046}'));
    Persist := IPersistFile(Obj);
    OleCheck(Persist.Load(FileName, 0));
    Link := IShellLinkW(Obj);
    SetLength(Path, 1024);
    SetLength(Args, 1024);
    if (Link.GetPath(Path, Length(Path), 0, 0) <> 0) or
       not MatchesShortcutPath(Path, Target) or
       (Link.GetArguments(Args, Length(Args)) <> 0) or (Args[1] <> #0) then
      Exit;
    if (WorkingDir <> '') and
       ((Link.GetWorkingDirectory(Path, Length(Path)) <> 0) or
        not MatchesShortcutPath(Path, WorkingDir)) then
      Exit;
    if not DeleteFile(FileName) then
      Log('Could not remove the previous shortcut: ' + FileName);
  except
    Log('Leaving unreadable shortcut in place: ' + FileName);
  end;
end;

var
  PreviousShortcuts: String;

procedure RemoveOldLauncherShortcut(const FileName, AppDir: String);
begin
  RemoveOldShortcut(FileName, AppDir + '\{#Launcher}', AppDir);
  RemoveOldShortcut(FileName, AppDir + '\{#PreviousLauncher}', AppDir);
  RemoveOldShortcut(FileName, AppDir + '\{#LegacyLauncher}', AppDir);
end;

<event('CurStepChanged')>
procedure MigrateStartMenuAndDesktop(Step: TSetupStep);
var
  AppDir, OldGroup: String;
begin
  if (Step <> ssPostInstall) or (PreviousShortcuts = '') then
    Exit;
  AppDir := ExpandConstant('{app}');
  if PreviousShortcuts = 'legacy' then
  begin
    OldGroup := ExpandConstant('{userprograms}\{#LegacyAppName}');
    RemoveOldLauncherShortcut(OldGroup + '\{#LegacyAppName}.lnk', AppDir);
    RemoveOldShortcut(OldGroup + '\Fichiers de Randopolis.lnk', AppDir, '');
    RemoveOldLauncherShortcut(ExpandConstant('{userdesktop}\{#LegacyAppName}.lnk'), AppDir);
    RemoveDir(OldGroup);  { Only succeeds if the folder is empty. }
  end
  else if (PreviousShortcuts = 'start-and-desktop') and not WizardIsTaskSelected('desktopicon') then
    RemoveOldLauncherShortcut(ExpandConstant('{userdesktop}\{#AppName}.lnk'), AppDir);
end;
