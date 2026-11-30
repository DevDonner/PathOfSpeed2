; PathOfSpeed2 installer (Inno Setup 6). Built by packaging/build.py:
;   ISCC /DAppVersion=1.4.0 /DSourceDir=..\dist\PathOfSpeed2 /DOutputDir=..\dist installer.iss
;
; - Per-user install by default: no admin prompt; suggested folder
;   %LOCALAPPDATA%\Programs\PathOfSpeed2. The folder page is always shown and the player can
;   pick any folder (or choose "install for all users", which asks for admin).
; - Running a newer setup upgrades the same install in place.
; - Start Menu shortcut, optional desktop shortcut. NO startup entry, no services.
; - Settings are not in the install folder: they live in %APPDATA%\PathOfSpeed2 and are kept
;   on uninstall (the uninstaller asks whether to remove them).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\PathOfSpeed2"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
; /DTestBuild: a separate app (own ID, uninstall entry and shortcut names) for testing
; install/upgrade without touching a real PathOfSpeed2 install.
#ifdef TestBuild
  #define AppGuid "{{0D5E7C21-9B3A-4F1E-8C6D-2A7B9E4F1C30}"
  #define AppTitle "PathOfSpeed2 TEST"
#else
  #define AppGuid "{{6B0E8F3A-2C1D-4E7B-9A55-3F1C2D8E9B41}"
  #define AppTitle "PathOfSpeed2"
#endif

[Setup]
AppId={#AppGuid}
AppName={#AppTitle}
AppVersion={#AppVersion}
AppVerName={#AppTitle} {#AppVersion}
AppPublisher=DevDonner
AppPublisherURL=https://github.com/DevDonner/PathOfSpeed2
AppSupportURL=https://github.com/DevDonner/PathOfSpeed2/issues
AppUpdatesURL=https://github.com/DevDonner/PathOfSpeed2/releases
DefaultDirName={autopf}\PathOfSpeed2
DisableDirPage=no
UsePreviousAppDir=yes
DefaultGroupName={#AppTitle}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
AppMutex=PathOfSpeed2_SingleInstance
CloseApplications=yes
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\PathOfSpeed2.exe
UninstallDisplayName={#AppTitle}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir={#OutputDir}
#ifdef TestBuild
OutputBaseFilename=PathOfSpeed2-v{#AppVersion}-Setup-TEST
#else
OutputBaseFilename=PathOfSpeed2-v{#AppVersion}-Setup
#endif
VersionInfoVersion={#AppVersion}
VersionInfoDescription=PathOfSpeed2 Setup
LicenseFile=..\LICENSE

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
; Everything from the PyInstaller folder except a portable state folder.
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "state,state\*"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppTitle}"; Filename: "{app}\PathOfSpeed2.exe"
Name: "{autodesktop}\{#AppTitle}"; Filename: "{app}\PathOfSpeed2.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PathOfSpeed2.exe"; Description: "Start PathOfSpeed2 now"; Flags: nowait postinstall skipifsilent

[Code]
// On uninstall, offer to remove the saved settings too (kept by default answer "No").
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  SettingsDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    SettingsDir := ExpandConstant('{userappdata}\PathOfSpeed2');
    if DirExists(SettingsDir) and not UninstallSilent then
      if MsgBox('Also delete your PathOfSpeed2 settings and layout?' + #13#10 + SettingsDir,
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(SettingsDir, True, True, True);
  end;
end;
