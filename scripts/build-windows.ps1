param([switch]$IncludeSqlServer)
$ErrorActionPreference='Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
  npm ci
  if ($LASTEXITCODE) { throw 'Dependency installation failed' }
  cargo test --manifest-path src-tauri/Cargo.toml
  if ($LASTEXITCODE) { throw 'Backend tests failed' }
  npm run tauri -- build --features desktop,sqlserver --bundles nsis
  if ($LASTEXITCODE) { throw 'Desktop build failed' }
  if ($IncludeSqlServer) {
    New-Item -ItemType Directory -Force 'installer/vendor' | Out-Null
    $app = Get-ChildItem 'src-tauri/target/release/bundle/nsis/*-setup.exe' | Select-Object -First 1
    if (-not $app) { throw 'Tauri NSIS setup executable was not found' }
    Copy-Item $app.FullName 'installer/vendor/app-setup.exe' -Force
    if (-not (Test-Path 'installer/vendor/app-setup.exe')) { throw 'Failed to stage app-setup.exe' }
    if (-not (Test-Path 'installer/vendor/SQLEXPR_x64_ENU.exe')) {
      $manifest = Get-Content 'installer/vendor-manifest.json' -Raw | ConvertFrom-Json
      Invoke-WebRequest $manifest.sqlserver.url -OutFile 'installer/vendor/SQLEXPR_x64_ENU.exe'
    }
    $manifest = Get-Content 'installer/vendor-manifest.json' -Raw | ConvertFrom-Json
    if ((Get-FileHash 'installer/vendor/SQLEXPR_x64_ENU.exe' -Algorithm SHA256).Hash.ToLowerInvariant() -ne $manifest.sqlserver.sha256) { throw 'SQL Server media checksum mismatch' }
    Push-Location installer
    try { makensis full-setup.nsi; if ($LASTEXITCODE) { throw 'Full installer build failed' } } finally { Pop-Location }
  }
} finally { Pop-Location }
