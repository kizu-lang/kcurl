$ErrorActionPreference = 'Stop'
$TestRoot = Join-Path ([System.IO.Path]::GetTempPath()) ('kcurl-installer-test-' + [Guid]::NewGuid())
New-Item -ItemType Directory -Path $TestRoot | Out-Null
$OldVersion = $env:KCURL_VERSION
$OldDirectory = $env:KCURL_INSTALL_DIR
try {
    $FixtureArchive = Join-Path $TestRoot 'kcurl-v0.1.0-windows-amd64.zip'
    Compress-Archive .artifacts/kcurl.exe $FixtureArchive
    $FixtureChecksum = (Get-FileHash -Algorithm SHA256 $FixtureArchive).Hash
    function Invoke-WebRequest {
        param([string]$Uri, [string]$OutFile)
        if ($OutFile) { Copy-Item $FixtureArchive $OutFile }
        else { [pscustomobject]@{ Content = "$FixtureChecksum  kcurl-v0.1.0-windows-amd64.zip`n" } }
    }
    $env:KCURL_VERSION = 'v0.1.0'
    $env:KCURL_INSTALL_DIR = Join-Path $TestRoot 'install with spaces'
    & ./install.ps1
    $Installed = Join-Path $env:KCURL_INSTALL_DIR 'kcurl.exe'
    $InstalledDigest = (Get-FileHash -Algorithm SHA256 $Installed).Hash
    if ($InstalledDigest -ne (Get-FileHash -Algorithm SHA256 .artifacts/kcurl.exe).Hash) { throw 'Installed bytes differ' }
    & $Installed --version
    if ($LASTEXITCODE -ne 0) { throw 'Installed executable failed' }
    $FixtureChecksum = '0' * 64
    $Rejected = $false
    try { & ./install.ps1 } catch { $Rejected = $_.Exception.Message -match 'SHA-256 verification failed' }
    if (-not $Rejected) { throw 'Tampered release was accepted' }
    if ((Get-FileHash -Algorithm SHA256 $Installed).Hash -ne $InstalledDigest) { throw 'Existing install changed on failure' }
    Write-Output 'PASS Windows installer and checksum rejection'
} finally {
    $env:KCURL_VERSION = $OldVersion
    $env:KCURL_INSTALL_DIR = $OldDirectory
    Remove-Item $TestRoot -Recurse -Force
}
