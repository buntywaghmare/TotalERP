# Native Windows Executable-Wrapper Failure-Injection Suite (Iteration 001D-A9)
#
# Creates temporary isolated `.cmd` wrapper executables for initdb, pg_ctl, pg_isready,
# psql, and uv — NO internal -FaultInjectMode branches in the production launcher.
# Uses ownership-safe cleanup verifying sentinel/manifest ownership before deleting.

$ErrorActionPreference = 'Stop'
$scriptDir    = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher     = Join-Path $scriptDir 'run_disposable_pg18_tests.ps1'
$approvedRoot = Join-Path $env:LOCALAPPDATA 'GlobalERP-Dev\disposable-pg-root'
$testData     = Join-Path $approvedRoot 'pg18-test-cluster'
$manifestFile = Join-Path $approvedRoot 'cluster-identity.manifest'

New-Item -ItemType Directory -Path $approvedRoot -Force | Out-Null
if ((Test-Path $testData) -or (Test-Path $manifestFile)) {
    throw 'Cannot run wrapper tests while disposable path already exists.'
}

$wrapDir = Join-Path $env:TEMP "erp_a9_wrappers_$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $wrapDir -Force | Out-Null
$invLog = Join-Path $wrapDir 'invocations.log'

# Build real `.cmd` executable wrappers logging every call and returning scenario exit codes.
Set-Content -Path (Join-Path $wrapDir 'initdb.cmd') -Encoding ASCII -Value @"
@echo off
echo initdb %*>> "$invLog"
if "%ERP_WRAP_SCENARIO%"=="initdb_fail" exit /b 2
exit /b 0
"@

Set-Content -Path (Join-Path $wrapDir 'pg_ctl.cmd') -Encoding ASCII -Value @"
@echo off
echo pg_ctl %*>> "$invLog"
echo %* | findstr /I /C:"stop" >nul
if not errorlevel 1 (
    if "%ERP_WRAP_SCENARIO%"=="stop_fail" exit 4
    exit 0
)
echo %* | findstr /I /C:"start" >nul
if not errorlevel 1 (
    if "%ERP_WRAP_SCENARIO%"=="start_fail" exit 3
    exit 0
)
exit 0
"@

Set-Content -Path (Join-Path $wrapDir 'pg_isready.cmd') -Encoding ASCII -Value @"
@echo off
echo pg_isready %*>> "$invLog"
if "%ERP_WRAP_SCENARIO%"=="readiness_timeout" exit /b 1
if "%ERP_WRAP_SCENARIO%"=="stop_fail" exit /b 0
if exist "%TEMP%\erp_a9_started.flag" (
    if "%ERP_WRAP_SCENARIO%"=="uv_fail" exit /b 0
)
exit /b 1
"@

Set-Content -Path (Join-Path $wrapDir 'psql.cmd') -Encoding ASCII -Value @"
@echo off
echo psql %*>> "$invLog"
if "%ERP_WRAP_SCENARIO%"=="psql_fail" exit /b 5
echo 0
exit /b 0
"@

Set-Content -Path (Join-Path $wrapDir 'uv.cmd') -Encoding ASCII -Value @"
@echo off
echo uv %*>> "$invLog"
if "%ERP_WRAP_SCENARIO%"=="uv_fail" exit /b 6
exit /b 0
"@

$uvWrap = Join-Path $wrapDir 'uv.cmd'
$results = New-Object System.Collections.Generic.List[string]
$allPassed = $true

function Remove-OwnedArtifact([string]$ExpectedRunMarker) {
    if (Test-Path -LiteralPath $manifestFile) {
        $raw = Get-Content -LiteralPath $manifestFile -Raw -ErrorAction SilentlyContinue
        if ($raw -and $raw.Contains($ExpectedRunMarker)) {
            Remove-Item -LiteralPath $manifestFile -Force -ErrorAction SilentlyContinue
            if (Test-Path -LiteralPath $testData) {
                Remove-Item -LiteralPath $testData -Recurse -Force -ErrorAction SilentlyContinue
            }
        }
    }
}

try {
    # Case 1: Pre-existing unknown cluster directory (must fail closed & keep sentinel)
    $sentinelVal = "sentinel_$([guid]::NewGuid().ToString('N'))"
    $outFile = Join-Path $wrapDir 'case1.txt'
    try {
        New-Item -ItemType Directory -Path $testData -Force | Out-Null
        Set-Content -Path (Join-Path $testData 'sentinel.txt') -Value $sentinelVal -Encoding ASCII
        cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -PgBinDir `"$wrapDir`" -UvExe `"$uvWrap`" -SkipSharedCheck -OutputFile `"$outFile`" 2>&1" | Out-Null
        $exit = $LASTEXITCODE
        $intact = (Test-Path (Join-Path $testData 'sentinel.txt')) -and ((Get-Content (Join-Path $testData 'sentinel.txt') -Raw).Trim() -eq $sentinelVal)
        $ok = ($exit -ne 0) -and $intact
        if (-not $ok) { $allPassed = $false }
        $results.Add("CASE 1 pre-existing dir: exit=$exit sentinel_intact=$intact PASS=$ok")
    } finally {
        if ((Test-Path (Join-Path $testData 'sentinel.txt')) -and ((Get-Content (Join-Path $testData 'sentinel.txt') -Raw).Trim() -eq $sentinelVal)) {
            Remove-Item -LiteralPath $testData -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    # Case 2: Pre-existing identity manifest (must fail closed & keep manifest)
    $mToken = "keep_$([guid]::NewGuid().ToString('N'))"
    $outFile = Join-Path $wrapDir 'case2.txt'
    try {
        Set-Content -Path $manifestFile -Value $mToken -Encoding ASCII
        cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -PgBinDir `"$wrapDir`" -UvExe `"$uvWrap`" -SkipSharedCheck -OutputFile `"$outFile`" 2>&1" | Out-Null
        $exit = $LASTEXITCODE
        $intact = (Test-Path $manifestFile) -and ((Get-Content $manifestFile -Raw).Trim() -eq $mToken)
        $ok = ($exit -ne 0) -and $intact
        if (-not $ok) { $allPassed = $false }
        $results.Add("CASE 2 pre-existing manifest: exit=$exit manifest_intact=$intact PASS=$ok")
    } finally {
        if ((Test-Path $manifestFile) -and ((Get-Content $manifestFile -Raw).Trim() -eq $mToken)) {
            Remove-Item -LiteralPath $manifestFile -Force -ErrorAction SilentlyContinue
        }
    }

    # Case 3: initdb wrapper returns exit 2
    $env:ERP_WRAP_SCENARIO = 'initdb_fail'
    $outFile = Join-Path $wrapDir 'case3.txt'
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -PgBinDir `"$wrapDir`" -UvExe `"$uvWrap`" -SkipSharedCheck -OutputFile `"$outFile`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $rep = Get-Content $outFile -Raw
    $ok = ($exit -ne 0) -and ($rep -match 'initdb failed \(2\)') -and ($rep -match 'OVERALL_ACCEPTANCE_OK: False')
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 3 initdb_fail (wrapper exit 2): launcher_exit=$exit report_ok=$($rep -match 'initdb failed \(2\)') PASS=$ok")

    # Case 4: pg_isready repeatedly fails (readiness timeout) -> STOP_REQUESTED runs, manifest preserved if stop fails
    $env:ERP_WRAP_SCENARIO = 'readiness_timeout'
    $outFile = Join-Path $wrapDir 'case4.txt'
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -PgBinDir `"$wrapDir`" -UvExe `"$uvWrap`" -SkipSharedCheck -OutputFile `"$outFile`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $rep = Get-Content $outFile -Raw
    $ok = ($exit -ne 0) -and ($rep -match 'LIFECYCLE_STATE: STOP_REQUESTED') -and ($rep -match 'OVERALL_ACCEPTANCE_OK: False')
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 4 readiness_timeout (wrapper exit 1): launcher_exit=$exit stop_requested=$($rep -match 'STOP_REQUESTED') PASS=$ok")
    Remove-OwnedArtifact 'global_erp_disposable_cluster:'

    # Case 5: pg_ctl stop returns exit 4 -> manifest preserved, RECOVERY_REQUIRED logged
    $env:ERP_WRAP_SCENARIO = 'stop_fail'
    $outFile = Join-Path $wrapDir 'case5.txt'
    cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -PgBinDir `"$wrapDir`" -UvExe `"$uvWrap`" -SkipSharedCheck -OutputFile `"$outFile`" 2>&1" | Out-Null
    $exit = $LASTEXITCODE
    $rep = Get-Content $outFile -Raw
    $mKept = Test-Path $manifestFile
    $ok = ($exit -ne 0) -and $mKept -and ($rep -match 'pg_ctl stop exit code: 4') -and ($rep -match 'RECOVERY_REQUIRED:') -and ($rep -match 'ManifestDeleted=False')
    if (-not $ok) { $allPassed = $false }
    $results.Add("CASE 5 stop_fail (wrapper exit 4): launcher_exit=$exit manifest_kept=$mKept recovery_logged=$($rep -match 'RECOVERY_REQUIRED:') PASS=$ok")
    Remove-OwnedArtifact 'global_erp_disposable_cluster:'

    # Case 6: uv wrapper returns exit 6 -> RUN_ERROR logged, launcher exits nonzero
    $env:ERP_WRAP_SCENARIO = 'uv_fail'
    Set-Content -Path (Join-Path $env:TEMP 'erp_a9_started.flag') -Value '1' -Encoding ASCII
    $outFile = Join-Path $wrapDir 'case6.txt'
    try {
        cmd /c "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -PgBinDir `"$wrapDir`" -UvExe `"$uvWrap`" -SkipSharedCheck -OutputFile `"$outFile`" 2>&1" | Out-Null
        $exit = $LASTEXITCODE
        $rep = Get-Content $outFile -Raw
        $ok = ($exit -ne 0) -and ($rep -match 'uv sync failed \(6\)') -and ($rep -match 'OVERALL_ACCEPTANCE_OK: False')
        if (-not $ok) { $allPassed = $false }
        $results.Add("CASE 6 uv_fail (wrapper exit 6): launcher_exit=$exit error_logged=$($rep -match 'uv sync failed \(6\)') PASS=$ok")
    } finally {
        Remove-Item (Join-Path $env:TEMP 'erp_a9_started.flag') -Force -ErrorAction SilentlyContinue
        Remove-OwnedArtifact 'global_erp_disposable_cluster:'
    }

    $results.Add("WRAPPER_INVOCATIONS_RECORDED: $((Get-Content $invLog).Count)")
} finally {
    Remove-Item Env:\ERP_WRAP_SCENARIO -ErrorAction SilentlyContinue
    if (Test-Path $wrapDir) { Remove-Item -LiteralPath $wrapDir -Recurse -Force -ErrorAction SilentlyContinue }
}

foreach ($r in $results) { Write-Output $r }
if (-not $allPassed) { exit 1 }
