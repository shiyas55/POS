#Requires -RunAsAdministrator
param([Parameter(Mandatory=$true)][string]$BackupPath,[Parameter(Mandatory=$true)][ValidateSet('RESTORE')][string]$Confirmation)
$ErrorActionPreference='Stop'
if (Get-Process 'offline-pos-pro' -ErrorAction SilentlyContinue) { throw 'Close Offline POS Pro before restoring.' }
if (-not (Test-Path $BackupPath)) { throw 'Backup file not found.' }
$c=New-Object System.Data.SqlClient.SqlConnection('Server=tcp:127.0.0.1,14335;Database=master;Integrated Security=True;TrustServerCertificate=True')
$c.Open()
try {
  $cmd=$c.CreateCommand();$cmd.CommandTimeout=600
  [void]$cmd.Parameters.Add('@path',[Data.SqlDbType]::NVarChar,4000);$cmd.Parameters['@path'].Value=(Resolve-Path $BackupPath).Path
  $cmd.CommandText='RESTORE VERIFYONLY FROM DISK=@path WITH CHECKSUM';[void]$cmd.ExecuteNonQuery()
  $backupDir=$cmd.Connection.CreateCommand();$backupDir.CommandText="SELECT CAST(SERVERPROPERTY('InstanceDefaultBackupPath') AS NVARCHAR(4000))"
  $safe=Join-Path ([string]$backupDir.ExecuteScalar()) ('OfflinePOS-before-restore-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.bak')
  [void]$cmd.Parameters.Add('@safe',[Data.SqlDbType]::NVarChar,4000);$cmd.Parameters['@safe'].Value=$safe
  $cmd.CommandText='BACKUP DATABASE [OfflinePOS] TO DISK=@safe WITH COPY_ONLY,CHECKSUM';[void]$cmd.ExecuteNonQuery()
  $cmd.CommandText='ALTER DATABASE [OfflinePOS] SET SINGLE_USER WITH ROLLBACK IMMEDIATE';[void]$cmd.ExecuteNonQuery()
  try {$cmd.CommandText='RESTORE DATABASE [OfflinePOS] FROM DISK=@path WITH REPLACE,CHECKSUM';[void]$cmd.ExecuteNonQuery()}
  finally {$cmd.CommandText='ALTER DATABASE [OfflinePOS] SET MULTI_USER';[void]$cmd.ExecuteNonQuery()}
  Write-Host "Database restored. Safety backup: $safe"
} finally {$c.Dispose()}
