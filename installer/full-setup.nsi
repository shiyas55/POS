Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
Name "Offline POS Pro"
OutFile "../src-tauri/target/release/bundle/Offline_POS_Pro_1.0.0_x64-setup.exe"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 32
ShowInstDetails show
!define MUI_ICON "../src-tauri/icons/icon.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Welcome to Offline POS Pro"
!define MUI_WELCOMEPAGE_TEXT "Install your offline point of sale workspace.$\r$\n$\r$\nIncludes desktop and touch layouts, inventory, reports, and automatic silent SQL Server Express setup.$\r$\n$\r$\nNo internet connection is required during installation."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "NOTICE.txt"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "English"
Var OriginalAccount
Var OriginalData
Var SqlResult
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Offline POS Pro requires 64-bit Windows 10 or Windows 11."
    Abort
  ${EndIf}
  ReadEnvStr $0 USERDOMAIN
  ReadEnvStr $1 USERNAME
  StrCpy $OriginalAccount "$0\$1"
  StrCpy $OriginalData "$APPDATA\com.offlinepos.pro"
FunctionEnd
Section "Application (required)" Application
  SectionIn RO
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File /oname=app-setup.exe "vendor/app-setup.exe"
  DetailPrint "Installing Offline POS Pro and the offline WebView2 runtime..."
  ExecWait '"$PLUGINSDIR\app-setup.exe" /S' $0
  ${If} $0 != 0
  ${AndIf} $0 != 3010
    MessageBox MB_ICONSTOP "Application setup failed (code $0)."
    Abort
  ${EndIf}
  IfFileExists "$LOCALAPPDATA\Offline POS Pro\offline-pos-pro.exe" 0 +2
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "OfflinePOSPro" '"$LOCALAPPDATA\Offline POS Pro\offline-pos-pro.exe"'
SectionEnd
Section "SQL Server Express (automatic local database setup)" SqlServer
  SectionIn RO
  SetOutPath "$PLUGINSDIR"
  File "vendor/SQLEXPR_x64_ENU.exe"
  File "setup-sqlserver.ps1"
  File "vendor-manifest.json"
  File /oname=001_sqlserver.sql "../src-tauri/migrations/001_sqlserver.sql"
  File /oname=002_sqlserver.sql "../src-tauri/migrations/002_sqlserver.sql"
  File /oname=003_sqlserver.sql "../src-tauri/migrations/003_sqlserver.sql"
  DetailPrint "Installing and configuring SQL Server. Approve the Windows administrator prompt to continue."
  ExecShellWait "runas" "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" '-NoProfile -ExecutionPolicy Bypass -File "$PLUGINSDIR\setup-sqlserver.ps1" -MediaPath "$PLUGINSDIR\SQLEXPR_x64_ENU.exe" -AppDataDir "$OriginalData" -WindowsAccount "$OriginalAccount" -AcceptSqlLicense' SW_SHOW $SqlResult
  ${If} $SqlResult != 0
    MessageBox MB_ICONSTOP "SQL Server setup did not finish (code $SqlResult). The application is installed. See %ProgramData%\OfflinePOS\Setup\database-setup.log before launching the register."
    Abort
  ${EndIf}
SectionEnd
!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${Application} "Offline POS Pro, shortcuts, and Microsoft WebView2 offline runtime."
  !insertmacro MUI_DESCRIPTION_TEXT ${SqlServer} "Automatically installs SQL Server Express and configures the local OfflinePOS database silently."
!insertmacro MUI_FUNCTION_DESCRIPTION_END
