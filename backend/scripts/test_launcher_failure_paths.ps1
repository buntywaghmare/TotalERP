# Native Windows PowerShell failure-injection suite for run_disposable_pg18_tests.ps1 (001D-A7)
$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher  = Join-Path $scriptDir 'run_disposable_pg18_tests.ps1'
$approvedRoot = Join-Path $env:LOCALAPPDATA 'GlobalERP-Dev\disposable-pg-root'
$testData     = Join-Path $approvedRoot 'pg18-test-cluster'
$manifestFile = Join-Path $approvedRoot 'cluster-identity.manifest'
$tmpOut       = Join-Path $env:TEMP 'a7_fi_should_not_run.txt'

New-Item -ItemType Directory -Path $approvedRoot -Force | Out-Null

$results = New-Object System.Collections.Generic.List[string]
$allPassed = $true

# Case 1: Pre-existing unknown cluster directory must fail closed and preserve sentinel.
if ((Test-Path $testData) -or (Test-Path $manifestFile)) {
    throw 'Cannot run failure-injection tests while disposable path already exists.'
}
try {
    New-Item -ItemType Directory -Path $testData -Force | Out-Null
    Set-Content -Path (Join-Path $testData 'sentinel.txt') -Value 'keep-me' -Encoding ASCII
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -OutputFile `"$tmpOut`" 2>&1" | Out-Null
    $exit1 = $LASTEXITCODE
    $ok1 = ($exit1 -ne 0) -and (Test-Path (Join-Path $testData 'sentinel.txt'))
    if (-not $ok1) { $allPassed = $false }
    $results.Add("CASE 1 pre-existing directory: exit=$exit1 sentinel_intact=$(Test-Path (Join-Path $testData 'sentinel.txt')) PASS=$ok1")
} finally {
    if (Test-Path $testData) { Remove-Item -Path $testData -Recurse -Force }
}

# Case 2: Pre-existing identity manifest must fail closed and preserve manifest.
try {
    Set-Content -Path $manifestFile -Value '{"keep":true}' -Encoding ASCII
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -OutputFile `"$tmpOut`" 2>&1" | Out-Null
    $exit2 = $LASTEXITCODE
    $ok2 = ($exit2 -ne 0) -and (Test-Path $manifestFile)
    if (-not $ok2) { $allPassed = $false }
    $results.Add("CASE 2 pre-existing manifest: exit=$exit2 manifest_intact=$(Test-Path $manifestFile) PASS=$ok2")
} finally {
    if (Test-Path $manifestFile) { Remove-Item -Path $manifestFile -Force }
    if (Test-Path $tmpOut) { Remove-Item -Path $tmpOut -Force }
}

foreach ($r in $results) { Write-Output $r }
if (-not $allPassed) { exit 1 }
