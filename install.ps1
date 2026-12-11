$ErrorActionPreference = 'Stop'
$Base = 'https://github.com/kizu-lang/kcurl'
if ([System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'kcurl Windows releases require x86_64.'
}
$Version = $env:KCURL_VERSION
if (-not $Version) {
    $Version = (Invoke-RestMethod 'https://api.github.com/repos/kizu-lang/kcurl/releases/latest').tag_name
}
if ($Version -match '^\d') { $Version = 'v' + $Version }
if ($Version -notmatch '^v\d[0-9A-Za-z._-]*$') { throw 'Invalid KCURL_VERSION.' }
$Destination = $env:KCURL_INSTALL_DIR
if (-not $Destination) { $Destination = Join-Path $env:LOCALAPPDATA 'Programs\kcurl\bin' }
$Temporary = Join-Path ([System.IO.Path]::GetTempPath()) ('kcurl-' + [Guid]::NewGuid())
New-Item -ItemType Directory -Path $Temporary | Out-Null
try {
    $Archive = "kcurl-$Version-windows-amd64.zip"
    $Release = "$Base/releases/download/$Version"
    $ArchivePath = Join-Path $Temporary $Archive
    Invoke-WebRequest "$Release/$Archive" -OutFile $ArchivePath
    $Checksums = (Invoke-WebRequest "$Release/SHA256SUMS.txt").Content
    $MatchesFound = @($Checksums -split "`n" | Where-Object { $_ -match ('^[a-fA-F0-9]{64}\s+\*?' + [regex]::Escape($Archive) + '\s*$') })
    if ($MatchesFound.Count -ne 1) { throw 'Missing or duplicate release checksum.' }
    $Expected = ($MatchesFound[0] -split '\s+')[0]
    $Actual = (Get-FileHash -Algorithm SHA256 $ArchivePath).Hash
    if ($Actual -ne $Expected) { throw 'SHA-256 verification failed.' }
    Expand-Archive $ArchivePath -DestinationPath (Join-Path $Temporary 'unpacked')
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    Copy-Item (Join-Path $Temporary 'unpacked\kcurl.exe') (Join-Path $Destination 'kcurl.exe') -Force
    Write-Output "Installed $Version to $Destination\kcurl.exe"
    if (($env:PATH -split ';') -notcontains $Destination) {
        Write-Output "Add this directory to your user PATH: $Destination"
    }
} finally {
    Remove-Item $Temporary -Recurse -Force
}
