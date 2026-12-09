# Installation Guide — Offline POS Pro

## System Requirements
- **Operating System**: 64-bit Windows 10 or Windows 11
- **Disk Space**: ~1.5 GB free (including SQL Server Express offline installation)
- **Network**: None required during installation or operation (100% offline)

## Installing on Windows (Single Installer EXE)
1. Run `Offline_POS_Pro_1.0.0_x64-setup.exe`.
2. Accept the licence terms and click **Install**.
3. The installer automatically performs two silent steps:
   - Installs **Offline POS Pro** and the offline **Microsoft WebView2** runtime, creating Start Menu and Desktop shortcuts.
   - Verifies the Authenticode signature and SHA-256 hash of `SQLEXPR_x64_ENU.exe`, installs **SQL Server Express** instance `OFFLINEPOS` bound strictly to loopback `127.0.0.1:14335`, creates database `OfflinePOS`, executes migrations `001_sqlserver.sql` and `002_sqlserver.sql`, and writes `%APPDATA%\com.offlinepos.pro\database.json` using Windows Integrated Authentication.
4. Approve the Windows UAC administrator prompt when prompted for SQL Server setup.
5. Setup logs are recorded at `%ProgramData%\OfflinePOS\Setup\database-setup.log`.

## Building the Windows Installer from Source
Run on a Windows 10/11 machine with Node.js, Rust, and NSIS (`makensis`) installed (or use `.github/workflows/windows.yml`):

```powershell
# Embedded SQLite NSIS installer only
npm run desktop:build

# Full installer bundling silent SQL Server Express auto-setup
./scripts/build-windows.ps1 -IncludeSqlServer
```

## First Launch & Activation
1. Launch **Offline POS Pro** from the Desktop or Start Menu shortcut.
2. Create the initial **Administrator** account and business name. Optionally load the evaluation demo catalogue (no sample sales are created).
3. Open **Settings → Activation** (as Administrator or Technician) to copy your hardware **System ID** and apply a signed `TK1-` key from your Textile ERP Licence Generator.

## Upgrades & Data Preservation
- Application data (`pos.db` or `database.json`, `license.json`, and `backups/`) lives in `%APPDATA%\com.offlinepos.pro` — never inside the program installation folder.
- Re-running the installer preserves existing databases and configuration automatically.
