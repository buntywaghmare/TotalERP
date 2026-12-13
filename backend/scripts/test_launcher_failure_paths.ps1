# Native Windows PowerShell Failure-Injection Suite for run_disposable_pg18_tests.ps1 (001D-A8)
$ErrorActionPreference = 'Stop'
$scriptDir    = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher     = Join-Path $scriptDir 'run_disposable_pg18_tests.ps1'
$approvedRoot = Join-Path $env:LOCALAPPDATA 'GlobalERP-Dev\disposable-pg-root'
$testData     = Join-Path $approvedRoot 'pg18-test-cluster'
$manifestFile = Join-Path $approvedRoot 'cluster-identity.manifest'

New-Item -ItemType Directory -Path $approvedRoot -Force | Out-Null
if ((Test-Path $testData) -or (Test-Path $manifestFile)) {
    throw 'Cannot run failure-injection tests while disposable path already exists.'
}

$results = New-Object System.Collections.Generic.List[string]
$allPassed = $true

function Clear-DisposableArtifacts {
    if (Test-Path $testData) { Remove-Item -Path $testData -Recurse -Force -ErrorAction SilentlyContinue }
    if (Test-Path $manifestFile) { Remove-Item -Path $manifestFile -Force -ErrorAction SilentlyContinue }
}

# Case 1: Pre-existing unknown cluster directory must fail closed & preserve sentinel.
$tmpOut = Join-Path $env:TEMP 'a8_fi_case1.txt'
try {
    New-Item -ItemType Directory -Path $testData -Force | Out-Null
    Set-Content -Path (Join-Path $testData 'sentinel.txt') -Value 'keep-me' -Encoding ASCII
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -OutputFile `"$tmpOut`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $intact = Test-Path (Join-Path $testData 'sentinel.txt')
    $ok = ($exit -ne 0) -and $intact
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 1 pre-existing dir: exit=$exit sentinel_intact=$intact PASS=$ok")
} finally { Clear-DisposableArtifacts; Remove-Item $tmpOut -Force -ErrorAction SilentlyContinue }

# Case 2: Pre-existing identity manifest must fail closed & preserve manifest.
$tmpOut = Join-Path $env:TEMP 'a8_fi_case2.txt'
try {
    Set-Content -Path $manifestFile -Value '{"keep":true}' -Encoding ASCII
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -OutputFile `"$tmpOut`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $intact = Test-Path $manifestFile
    $ok = ($exit -ne 0) -and $intact
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 2 pre-existing manifest: exit=$exit manifest_intact=$intact PASS=$ok")
} finally { Clear-DisposableArtifacts; Remove-Item $tmpOut -Force -ErrorAction SilentlyContinue }

# Case 3: pg_ctl start failure -> nonzero exit, STOP_REQUESTED ran, report written, OVERALL_ACCEPTANCE_OK: False.
$tmpOut = Join-Path $env:TEMP 'a8_fi_case3.txt'
try {
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -FaultInjectMode start_fail -OutputFile `"$tmpOut`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $rep = Get-Content $tmpOut -Raw
    $ok = ($exit -ne 0) -and ($rep -match 'LIFECYCLE_STATE: STOP_REQUESTED') -and ($rep -match 'OVERALL_ACCEPTANCE_OK: False')
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 3 start_fail: exit=$exit stop_requested=$($rep -match 'STOP_REQUESTED') report_written=$(Test-Path $tmpOut) PASS=$ok")
} finally { Clear-DisposableArtifacts; Remove-Item $tmpOut -Force -ErrorAction SilentlyContinue }

# Case 4: readiness timeout -> nonzero exit, STOP_REQUESTED ran, report written.
$tmpOut = Join-Path $env:TEMP 'a8_fi_case4.txt'
try {
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -FaultInjectMode readiness_timeout -OutputFile `"$tmpOut`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $rep = Get-Content $tmpOut -Raw
    $ok = ($exit -ne 0) -and ($rep -match 'LIFECYCLE_STATE: STOP_REQUESTED') -and ($rep -match 'OVERALL_ACCEPTANCE_OK: False')
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 4 readiness_timeout: exit=$exit stop_requested=$($rep -match 'STOP_REQUESTED') PASS=$ok")
} finally { Clear-DisposableArtifacts; Remove-Item $tmpOut -Force -ErrorAction SilentlyContinue }

# Case 5: pg_ctl stop failure -> nonzero exit, manifest preserved, RECOVERY_REQUIRED logged.
$tmpOut = Join-Path $env:TEMP 'a8_fi_case5.txt'
try {
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -FaultInjectMode stop_fail -OutputFile `"$tmpOut`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $rep = Get-Content $tmpOut -Raw
    $mKept = Test-Path $manifestFile
    $dKept = Test-Path $testData
    $ok = ($exit -ne 0) -and $mKept -and $dKept -and ($rep -match 'RECOVERY_REQUIRED:') -and ($rep -match 'ManifestDeleted=False')
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 5 stop_fail: exit=$exit manifest_kept=$mKept dir_kept=$dKept recovery_logged=$($rep -match 'RECOVERY_REQUIRED:') PASS=$ok")
} finally { Clear-DisposableArtifacts; Remove-Item $tmpOut -Force -ErrorAction SilentlyContinue }

# Case 6: directory deletion failure -> nonzero exit, manifest preserved, RECOVERY_REQUIRED logged.
$tmpOut = Join-Path $env:TEMP 'a8_fi_case6.txt'
try {
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -FaultInjectMode delete_fail -OutputFile `"$tmpOut`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $rep = Get-Content $tmpOut -Raw
    $mKept = Test-Path $manifestFile
    $dKept = Test-Path $testData
    $ok = ($exit -ne 0) -and $mKept -and $dKept -and ($rep -match 'RECOVERY_REQUIRED:') -and ($rep -match 'Deleted=False')
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 6 delete_fail: exit=$exit manifest_kept=$mKept dir_kept=$dKept recovery_logged=$($rep -match 'RECOVERY_REQUIRED:') PASS=$ok")
} finally { Clear-DisposableArtifacts; Remove-Item $tmpOut -Force -ErrorAction SilentlyContinue }

# Case 7: exception thrown inside pg_ctl stop -> caught, manifest preserved, report written, nonzero exit.
$tmpOut = Join-Path $env:TEMP 'a8_fi_case7.txt'
try {
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -FaultInjectMode stop_throw -OutputFile `"$tmpOut`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $rep = Get-Content $tmpOut -Raw
    $mKept = Test-Path $manifestFile
    $ok = ($exit -ne 0) -and $mKept -and ($rep -match 'ERROR during shutdown:') -and ($rep -match 'RECOVERY_REQUIRED:') -and ($rep -match 'OVERALL_ACCEPTANCE_OK: False')
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 7 stop_throw: exit=$exit manifest_kept=$mKept error_logged=$($rep -match 'ERROR during shutdown:') PASS=$ok")
} finally { Clear-DisposableArtifacts; Remove-Item $tmpOut -Force -ErrorAction SilentlyContinue }

foreach ($r in $results) { Write-Output $r }
if (-not $allPassed) { exit 1 }
