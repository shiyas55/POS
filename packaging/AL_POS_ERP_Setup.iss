; Inno Setup Script for AL POS ERP — Single Offline Windows 10/11 Installer
; Preserves existing database and license state across upgrades and uninstalls.

#define MyAppName "AL POS ERP"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "AL POS Systems"
#define MyAppExeName "AL_POS_ERP.exe"

[Setup]
AppId={{8D6B4F7A-9C31-42D4-9317-A7A01E9A0101}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\AL POS ERP
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir=..\dist\installer
OutputBaseFilename=AL_POS_ERP_Setup_{#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "Launch AL POS ERP automatically when Windows starts"; GroupDescription: "Startup Options:"; Flags: unchecked

[Files]
Source: "..\dist\AL_POS_ERP\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "ALPOSERP"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  // Customer business data stays in %APPDATA%\ALPOSERP and is NEVER removed during upgrades or normal uninstall.
  if CurUninstallStep = usPostUninstall then
  begin
    MsgBox('AL POS ERP has been uninstalled. Your shop database, invoices, backups, and license files in %APPDATA%\ALPOSERP have been preserved.', mbInformation, MB_OK);
  end;
end;
