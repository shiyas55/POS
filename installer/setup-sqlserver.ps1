#Requires -RunAsAdministrator
[CmdletBinding()]
param(
  [Parameter(Mandatory=$true)][string]$MediaPath,
  [Parameter(Mandatory=$true)][string]$AppDataDir,
  [Parameter(Mandatory=$true)][string]$WindowsAccount,
  [string]$StatusFile = '',
  [switch]$AcceptSqlLicense
)
$ErrorActionPreference = 'Stop'
if (-not [Environment]::Is64BitProcess) {
  $nativePs = Join-Path $env:WINDIR 'Sysnative\WindowsPowerShell\v1.0\powershell.exe'
  if (Test-Path $nativePs) {
    $q = { param([string]$s) '"' + ($s -replace '"', '\"') + '"' }
    $fwd = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (& $q $PSCommandPath), '-MediaPath', (& $q $MediaPath), '-AppDataDir', (& $q $AppDataDir), '-WindowsAccount', (& $q $WindowsAccount))
    if (-not [string]::IsNullOrWhiteSpace($StatusFile)) { $fwd += @('-StatusFile', (& $q $StatusFile)) }
    if ($AcceptSqlLicense) { $fwd += '-AcceptSqlLicense' }
    $relaunch = Start-Process -FilePath $nativePs -ArgumentList $fwd -Wait -PassThru -NoNewWindow
    exit $relaunch.ExitCode
  }
}
$instance = 'OFFLINEPOS'
$database = 'OfflinePOS'
$port = 14335
$serviceName = 'MSSQL$OFFLINEPOS'
$logDir = Join-Path $env:ProgramData 'OfflinePOS\Setup'
New-Item -ItemType Directory -Force $logDir | Out-Null
if ([string]::IsNullOrWhiteSpace($StatusFile)) {
  $StatusFile = Join-Path $logDir 'sql-status.txt'
}
Remove-Item -LiteralPath $StatusFile -Force -ErrorAction SilentlyContinue
Start-Transcript -Path (Join-Path $logDir 'database-setup.log') -Append

function Write-Status([string]$Text) {
  $dir = Split-Path $StatusFile -Parent
  if ($dir) { New-Item -ItemType Directory -Force $dir | Out-Null }
  [IO.File]::WriteAllText($StatusFile, $Text, (New-Object Text.UTF8Encoding($false)))
}

try {
  if (-not $AcceptSqlLicense) { throw 'SQL Server licence terms must be accepted in setup.' }
  if ($WindowsAccount -match '[\x00-\x1f\[\]\x27\x22]') { throw 'Invalid Windows account name.' }
  $existingConfig = Join-Path $AppDataDir 'database.json'
  if (Test-Path $existingConfig) {
    $existing = Get-Content $existingConfig -Raw | ConvertFrom-Json
    if ($existing.provider -eq 'sqlserver') {
      Write-Host 'SQL Server configuration already exists. Preserving the existing database connection.'
      Write-Status 'OK'
      exit 0
    }
  }
  if (Test-Path (Join-Path $AppDataDir 'pos.db')) {
    throw 'An embedded POS database already exists. Back it up and follow the migration procedure before switching providers. No data was changed.'
  }
  if (-not (Get-Service -Name $serviceName -ErrorAction SilentlyContinue)) {
    if (-not (Test-Path $MediaPath)) { throw 'The SQL Server offline installation media is missing.' }
    $signature = Get-AuthenticodeSignature -FilePath $MediaPath
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Microsoft Corporation') {
      throw 'SQL Server media does not have a valid Microsoft Authenticode signature.'
    }
    $manifest = Get-Content (Join-Path $PSScriptRoot 'vendor-manifest.json') -Raw | ConvertFrom-Json
    if ((Get-FileHash $MediaPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $manifest.sqlserver.sha256) {
      throw 'SQL Server installation media checksum does not match the bundled manifest.'
    }
    $extract = Join-Path $env:TEMP ('OfflinePOS-SQL-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory $extract | Out-Null
    try {
      $unpack = Start-Process -FilePath $MediaPath -ArgumentList @('/Q',('/X:"' + $extract + '"')) -Wait -PassThru
      if ($unpack.ExitCode -ne 0) { throw "SQL Server extraction failed: $($unpack.ExitCode)" }
      $arguments = @('/Q','/ACTION=Install','/FEATURES=SQLEngine',"/INSTANCENAME=$instance",'/SQLSVCACCOUNT="NT Service\MSSQL$OFFLINEPOS"',('/SQLSYSADMINACCOUNTS="' + $WindowsAccount + '"'),'/ADDCURRENTUSERASSQLADMIN=True','/SQLSVCSTARTUPTYPE=Automatic','/TCPENABLED=1','/NPENABLED=0','/UpdateEnabled=False','/IACCEPTSQLSERVERLICENSETERMS')
      $install = Start-Process -FilePath (Join-Path $extract 'setup.exe') -ArgumentList $arguments -Wait -PassThru
      if ($install.ExitCode -notin @(0,3010)) { throw "SQL Server setup failed: $($install.ExitCode). Check SQL Server setup logs." }
      if ($install.ExitCode -eq 3010) { Write-Host 'Windows may require a restart after setup.' }
    } finally { Remove-Item -LiteralPath $extract -Recurse -Force -ErrorAction SilentlyContinue }
  }
  # Bind this dedicated instance to loopback only using the native 64-bit registry view; no firewall rule or network exposure is created.
  $baseKey = [Microsoft.Win32.RegistryKey]::OpenBaseKey(
    [Microsoft.Win32.RegistryHive]::LocalMachine,
    [Microsoft.Win32.RegistryView]::Registry64
  )
  try {
    $instNamesKey = $baseKey.OpenSubKey('SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL', $false)
    if (-not $instNamesKey) {
      throw 'SQL Server instance registry key was not found after setup. Check database-setup.log and SQL Server setup logs.'
    }
    try {
      $instanceId = $instNamesKey.GetValue($instance)
    } finally {
      $instNamesKey.Dispose()
    }
    if (-not $instanceId) { throw 'Could not locate the dedicated SQL Server instance.' }
    $tcpSubPath = "SOFTWARE\Microsoft\Microsoft SQL Server\$instanceId\MSSQLServer\SuperSocketNetLib\Tcp"
    $tcpKey = $baseKey.OpenSubKey($tcpSubPath, $true)
    if (-not $tcpKey) { throw "Could not open SQL Server TCP configuration key: $tcpSubPath" }
    try {
      $tcpKey.SetValue('Enabled', 1, [Microsoft.Win32.RegistryValueKind]::DWord)
      $tcpKey.SetValue('ListenOnAllIPs', 0, [Microsoft.Win32.RegistryValueKind]::DWord)
      $foundLoopback = $false
      foreach ($childName in $tcpKey.GetSubKeyNames()) {
        if ($childName -eq 'IPAll') { continue }
        $ipKey = $tcpKey.OpenSubKey($childName, $true)
        if (-not $ipKey) { continue }
        try {
          $ipAddr = [string]$ipKey.GetValue('IpAddress')
          if ($ipAddr -eq '127.0.0.1') {
            $ipKey.SetValue('Enabled', 1, [Microsoft.Win32.RegistryValueKind]::DWord)
            $ipKey.SetValue('TcpDynamicPorts', '', [Microsoft.Win32.RegistryValueKind]::String)
            $ipKey.SetValue('TcpPort', "$port", [Microsoft.Win32.RegistryValueKind]::String)
            $foundLoopback = $true
          } else {
            $ipKey.SetValue('Enabled', 0, [Microsoft.Win32.RegistryValueKind]::DWord)
          }
        } finally {
          $ipKey.Dispose()
        }
      }
      if (-not $foundLoopback) { throw 'SQL Server loopback address configuration was not found.' }
    } finally {
      $tcpKey.Dispose()
    }
  } finally {
    $baseKey.Dispose()
  }
  Restart-Service -Name $serviceName -Force
  $connection = New-Object System.Data.SqlClient.SqlConnection("Server=tcp:127.0.0.1,$port;Database=master;Integrated Security=True;TrustServerCertificate=True;Connect Timeout=10")
  $connected = $false
  for ($attempt=0; $attempt -lt 12; $attempt++) {
    try { $connection.Open(); $connected=$true; break } catch { Start-Sleep -Seconds 5 }
  }
  if (-not $connected) { throw 'SQL Server did not become ready. See database-setup.log.' }
  try {
    $cmd = $connection.CreateCommand()
    $cmd.CommandText = "IF DB_ID(N'$database') IS NULL CREATE DATABASE [$database];"
    [void]$cmd.ExecuteNonQuery()
    $cmd.CommandText = "IF NOT EXISTS(SELECT 1 FROM sys.server_principals WHERE name=N'$WindowsAccount') CREATE LOGIN [$WindowsAccount] FROM WINDOWS;"
    [void]$cmd.ExecuteNonQuery()
    $connection.ChangeDatabase($database)
    $cmd.CommandText = "IF NOT EXISTS(SELECT 1 FROM sys.database_principals WHERE sid=SUSER_SID(N'$WindowsAccount')) CREATE USER [$WindowsAccount] FOR LOGIN [$WindowsAccount]; DECLARE @u sysname = (SELECT TOP 1 name FROM sys.database_principals WHERE sid=SUSER_SID(N'$WindowsAccount')); IF @u IS NOT NULL AND @u <> N'dbo' AND ISNULL(IS_ROLEMEMBER(N'db_owner', @u), 0) = 0 EXEC sp_addrolemember N'db_owner', @u;"
    [void]$cmd.ExecuteNonQuery()
    foreach ($mig in @('001_sqlserver.sql', '002_sqlserver.sql', '003_sqlserver.sql')) {
      $migPath = Join-Path $PSScriptRoot $mig
      if (Test-Path $migPath) {
        $cmd.CommandText = Get-Content $migPath -Raw
        [void]$cmd.ExecuteNonQuery()
      }
    }
  } finally { $connection.Dispose() }
  New-Item -ItemType Directory -Force $AppDataDir | Out-Null
  $backupDir = Join-Path $AppDataDir 'backups'
  New-Item -ItemType Directory -Force $backupDir | Out-Null
  $acl = Get-Acl $backupDir
  $rule = New-Object System.Security.AccessControl.FileSystemAccessRule('NT SERVICE\MSSQL$OFFLINEPOS','Modify','ContainerInherit,ObjectInherit','None','Allow')
  $acl.AddAccessRule($rule)
  Set-Acl -Path $backupDir -AclObject $acl
  # Windows authentication keeps SQL passwords out of config files and installer command lines.
  $config = @{ provider='sqlserver'; connection_string="Server=tcp:127.0.0.1,$port;Database=$database;Integrated Security=true;TrustServerCertificate=true;Encrypt=true" }
  $json = $config | ConvertTo-Json
  [IO.File]::WriteAllText($existingConfig,$json,(New-Object Text.UTF8Encoding($false)))
  Write-Host 'SQL Server is ready. Offline POS Pro will use the new local database.'
  Write-Status 'OK'
} catch {
  Write-Error $_ -ErrorAction Continue
  Write-Status ("ERR: " + $_.Exception.Message)
  exit 1
} finally { Stop-Transcript }
