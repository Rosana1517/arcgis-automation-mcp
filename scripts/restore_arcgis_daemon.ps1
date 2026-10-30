#Requires -RunAsAdministrator
<#
Restore the genuine Esri ARCGIS.exe (FLEXlm vendor daemon) from the local
License Manager install media, replacing the modified copy currently installed.

Why: the installed ARCGIS.exe has Authenticode status HashMismatch while the copy
extracted from the original installer media is Valid. Same byte length, different
SHA256 -> the installed file was modified in place after signing.

This script does NOT bypass any signature or license check. It restores the
vendor-signed original so the normal Esri license verification can run.

Steps: preflight -> stop service -> kill strays -> backup -> replace -> verify
signature -> start service -> probe arcpy. Rolls back automatically if the
replaced file does not verify as Valid.

Exit codes: 0 success, 1 preflight/rollback failure.
#>

$ErrorActionPreference = "Stop"

$RepoRoot  = "C:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控"
$BinDir    = "C:/Program Files (x86)/ArcGIS/License10.4/bin"
$Target    = Join-Path $BinDir "ARCGIS.exe"
$Source    = Join-Path $RepoRoot ".tmp_lm_orig\arcgis.exe.311EEB98_8700_4B81_97E1_340A4F31ADC4"
$BackupDir = Join-Path $RepoRoot ".tmp_lm_backup"
$Service   = "ArcGIS License Manager"
$Py27      = "C:/Python27/ArcGIS10.4/python.exe"

function Write-Step($text) { Write-Output ""; Write-Output ("=== " + $text + " ===") }

Write-Step "0. Preflight"
if (-not (Test-Path $Source)) { Write-Output ("FAIL: source binary missing: " + $Source); exit 1 }
if (-not (Test-Path $Target)) { Write-Output ("FAIL: installed binary missing: " + $Target); exit 1 }
$srcSig = (Get-AuthenticodeSignature $Source).Status
Write-Output ("source           : " + $Source)
Write-Output ("source signature : " + $srcSig)
Write-Output ("source sha256    : " + (Get-FileHash $Source -Algorithm SHA256).Hash)
if ($srcSig -ne "Valid") {
    Write-Output "FAIL: source binary is not validly signed. Aborting, nothing changed."
    exit 1
}

Write-Step "1. Stop license service"
Stop-Service $Service -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
Get-Process ARCGIS, lmgrd -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Output ("killing stray: " + $_.Name + " pid=" + $_.Id)
    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
}
Start-Sleep -Seconds 2
Write-Output ("service status: " + (Get-Service $Service).Status)

Write-Step "2. Backup current binary"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$Stamp  = Get-Date -Format "yyyyMMdd_HHmmss"
$Backup = Join-Path $BackupDir ("ARCGIS.exe.patched." + $Stamp)
Copy-Item $Target $Backup -Force
Write-Output ("backup        : " + $Backup)
Write-Output ("backup sha256 : " + (Get-FileHash $Backup -Algorithm SHA256).Hash)

Write-Step "3. Replace with genuine binary"
Copy-Item $Source $Target -Force
$newSig = (Get-AuthenticodeSignature $Target).Status
Write-Output ("installed signature : " + $newSig)
Write-Output ("installed sha256    : " + (Get-FileHash $Target -Algorithm SHA256).Hash)
if ($newSig -ne "Valid") {
    Write-Output "FAIL: replaced file does not verify as Valid -> ROLLBACK"
    Copy-Item $Backup $Target -Force
    Start-Service $Service -ErrorAction SilentlyContinue
    Write-Output "rolled back to previous binary; service restart attempted."
    exit 1
}

Write-Step "4. Start license service"
$startOk = $true
try { Start-Service $Service } catch { $startOk = $false; Write-Output ("Start-Service failed: " + $_.Exception.Message) }
Start-Sleep -Seconds 4
Get-Service $Service | Select-Object Name, Status | Format-Table -AutoSize
if (-not $startOk) {
    Write-Output "NOTE: service did not start. The vendor daemon may reject the current"
    Write-Output "      license file (service.txt). See log tail below."
}

Write-Step "5. Probe arcpy (Py2.7)"
$probe = Join-Path $env:TEMP "arcpy_probe_restore.py"
@"
import arcgisscripting as a
g = a.create()
print("ProductInfo=" + repr(g.ProductInfo()))
print("CheckArcInfo=" + repr(g.CheckProduct("ArcInfo")))
print("CheckArcEditor=" + repr(g.CheckProduct("ArcEditor")))
"@ | Set-Content -Path $probe -Encoding ASCII
if (Test-Path $Py27) {
    & $Py27 $probe
    Write-Output ("probe exit: " + $LASTEXITCODE)
} else {
    Write-Output ("Py2.7 not found at " + $Py27)
}

Write-Step "6. License daemon log tail"
$log = Join-Path $BinDir "lmgrd9.log"
if (Test-Path $log) { Get-Content $log -Tail 15 } else { Write-Output "no log" }

Write-Step "Done"
Write-Output "Interpretation:"
Write-Output "  ProductInfo / CheckArcInfo returning a product name means the license"
Write-Output "  verified against the genuine daemon - arcpy is usable again."
Write-Output "  'NotLicensed' means the license file itself is not a genuine Esri"
Write-Output "  issue; no binary change can fix that."
