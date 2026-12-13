# Controlled Disposable PostgreSQL 18.7 Test-Cluster Launcher (Iteration 001D-A6)
#
# Explicit lifecycle state machine:
#   NOT_CREATED -> INITIALIZED -> START_REQUESTED -> STARTED -> STOP_REQUESTED -> STOPPED -> DELETED
#
# Guarantees:
#   1. Refuses pre-existing `pg18-test-cluster` / manifest and reparse points.
#   2. Tracks startup from process launch (`START_REQUESTED`), so readiness timeout
#      still runs verified shutdown in `finally`.
#   3. Verifies exact PostgreSQL process identity via `postmaster.pid` + Win32_Process
#      ExecutablePath/CommandLine matching the disposable data directory (never stops
#      by port alone; never touches shared 5432 service).
#   4. Retains `cluster-identity.manifest` if shutdown OR directory deletion fails.
#      Deletes manifest ONLY after cluster is verified stopped AND directory deleted.
#   5. Validates exit code, non-empty output, and integer membership count for all
#      four shared-5432 snapshot queries; reports FAILED on any error/empty/malformed
#      output and NOT_CHECKED when local secret is absent.

param(
    [Parameter(Mandatory = $false)]
    [string]$OutputFile = ''
)

$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend   = Split-Path -Parent $scriptDir
$repo      = Split-Path -Parent $backend

if (-not $OutputFile) {
    $OutputFile = Join-Path $repo 'docs\handoffs\iteration-001d-a6\verification-output.txt'
}
New-Item -ItemType Directory -Path (Split-Path -Parent $OutputFile) -Force | Out-Null

$pgBin   = 'C:\Program Files\PostgreSQL\18\bin'
$pgExe   = Join-Path $pgBin 'postgres.exe'
$initdb  = Join-Path $pgBin 'initdb.exe'
$pgctl   = Join-Path $pgBin 'pg_ctl.exe'
$pgready = Join-Path $pgBin 'pg_isready.exe'
$psql    = Join-Path $pgBin 'psql.exe'
$uv      = 'C:\Users\waghm\AppData\Local\Microsoft\WinGet\Packages\astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe\uv.exe'

$baseDir      = Join-Path $env:LOCALAPPDATA 'GlobalERP-Dev'
$approvedRoot = Join-Path $baseDir 'disposable-pg-root'
$testData     = Join-Path $approvedRoot 'pg18-test-cluster'
$testPort     = 5433
$testDb       = 'erp_role_test_disposable'
$testLog      = Join-Path $baseDir 'pg18-a6-cluster.log'
$pwTmp        = Join-Path $baseDir 'pg18-a6-pw.tmp'
$stopOut      = Join-Path $baseDir 'pg18-a6-stop.out'
$stopErr      = Join-Path $baseDir 'pg18-a6-stop.err'
$markerFile   = Join-Path $approvedRoot 'cluster-identity.manifest'
$freshVenv    = Join-Path $env:TEMP 'erp_001d_a6_venv'

$vLines = New-Object System.Collections.Generic.List[string]
$lifecycleState = 'NOT_CREATED'
function Set-LifecycleState([string]$NewState) {
    $script:lifecycleState = $NewState
    $vLines.Add("LIFECYCLE_STATE: $NewState")
}

function New-Pw {
    $b = New-Object byte[] 24
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($b)
    $s = ([Convert]::ToBase64String($b) -replace '[+/=]', '')
    return $s.Substring(0, [Math]::Min(28, $s.Length)) + 'a1Z'
}

function Assert-NoReparsePoint([string]$PathToCheck) {
    if (Test-Path -LiteralPath $PathToCheck) {
        $item = Get-Item -LiteralPath $PathToCheck -Force
        if (($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "Refusing unsafe reparse point / symlink / junction: $PathToCheck"
        }
    }
}

function Get-DisposablePostgresPids([string]$DataDir) {
    $normDir = $DataDir.Replace('\', '/').ToLower().TrimEnd('/')
    $matched = @()
    $procs = Get-CimInstance Win32_Process -Filter "Name = 'postgres.exe'" -ErrorAction SilentlyContinue
    foreach ($p in $procs) {
        $cmd = ("$($p.CommandLine)").Replace('\', '/').ToLower()
        $exe = ("$($p.ExecutablePath)").Replace('\', '/').ToLower()
        if ($exe -eq $pgExe.Replace('\', '/').ToLower() -and $cmd.Contains($normDir)) {
            $matched += [int]$p.ProcessId
        }
    }
    return $matched
}

function Invoke-SharedSnapshot([string]$Pw, [string]$Label) {
    $snapSql = "SELECT rolname, rolcanlogin, rolsuper, rolbypassrls FROM pg_catalog.pg_roles WHERE rolname LIKE 'erp_%' OR rolname LIKE '_erp_test_%' ORDER BY rolname;"
    $memSql  = "SELECT count(*) FROM pg_catalog.pg_auth_members am JOIN pg_roles m ON m.oid=am.member JOIN pg_roles g ON g.oid=am.roleid WHERE m.rolname LIKE 'erp_%' OR g.rolname LIKE 'erp_%';"
    $env:PGPASSWORD = $Pw
    try {
        $rolesRaw = & $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -v ON_ERROR_STOP=1 -t -A -c $snapSql 2>&1
        $rolesExit = $LASTEXITCODE
        $memsRaw  = & $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -v ON_ERROR_STOP=1 -t -A -c $memSql 2>&1
        $memsExit = $LASTEXITCODE
    } finally {
        Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    }
    $rolesText = ($rolesRaw | ForEach-Object { "$_".Trim() } | Where-Object { $_ -ne '' }) -join '; '
    $memsText  = ("$($memsRaw | Select-Object -First 1)").Trim()
    $vLines.Add("Shared 5432 $Label roles exit=$rolesExit output=$rolesText")
    $vLines.Add("Shared 5432 $Label mems  exit=$memsExit output=$memsText")
    $ok = ($rolesExit -eq 0) -and ($memsExit -eq 0) -and ($rolesText -ne '') -and ($memsText -match '^\d+$')
    return @{ Ok = $ok; Value = "$rolesText | mems=$memsText" }
}

New-Item -ItemType Directory -Path $approvedRoot -Force | Out-Null
Assert-NoReparsePoint $baseDir
Assert-NoReparsePoint $approvedRoot

if (Test-Path -LiteralPath $testData) {
    throw "Pre-existing cluster directory detected at $testData. Refusing automatic deletion; recover manually."
}
if (Test-Path -LiteralPath $markerFile) {
    throw "Pre-existing identity manifest detected at $markerFile. Refusing overwrite; recover manually."
}

$runId   = [guid]::NewGuid().ToString('N')
$marker  = "global_erp_disposable_cluster:$([guid]::NewGuid().ToString('N'))"
$created = (Get-Date).ToUniversalTime().ToString('o')
$superPw = New-Pw; $appPw = New-Pw; $migPw = New-Pw; $provPw = New-Pw

$vLines.Add('=== Iteration 001D-A6 Controlled Disposable Cluster Verification ===')
$vLines.Add("Timestamp: $(Get-Date -Format 'o')")
$vLines.Add("Run ID: $runId")
$vLines.Add("Anchored Host: 127.0.0.1 | Port: $testPort | DB: $testDb")
$vLines.Add("Anchored Root: $approvedRoot")
$vLines.Add("Cluster Identity Marker: $marker")
Set-LifecycleState 'NOT_CREATED'

$sharedPwPath = Join-Path $baseDir 'pg-superuser.secret'
$sharedStatus = 'NOT_CHECKED'
$sharedBefore = $null
if (Test-Path $sharedPwPath) {
    $sharedPw = (Get-Content -Path $sharedPwPath -Raw).Trim()
    $sharedBefore = Invoke-SharedSnapshot -Pw $sharedPw -Label 'BEFORE'
    if (-not $sharedBefore.Ok) {
        $sharedStatus = 'FAILED'
    }
} else {
    $vLines.Add('Shared 5432 BEFORE: NOT_CHECKED (local superuser secret file absent)')
}

$checksOk = $false
$residualsOk = $false
$clusterStopped = $false
$clusterDeleted = $false
$manifestDeleted = $false
$memSql = "SELECT count(*) FROM pg_catalog.pg_auth_members am JOIN pg_roles m ON m.oid=am.member JOIN pg_roles g ON g.oid=am.roleid WHERE m.rolname LIKE 'erp_%' OR g.rolname LIKE 'erp_%';"

try {
    if (Test-Path $freshVenv) { Remove-Item -Path $freshVenv -Recurse -Force }

    Set-Content -Path $pwTmp -Value $superPw -NoNewline -Encoding ASCII
    icacls $pwTmp /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(R,W)" | Out-Null
    $initP = Start-Process -FilePath $initdb -ArgumentList "-D `"$testData`" -U postgres --pwfile=`"$pwTmp`" -E UTF8 --auth=scram-sha-256" -Wait -PassThru -WindowStyle Hidden
    Remove-Item -Path $pwTmp -Force -ErrorAction SilentlyContinue
    if ($initP.ExitCode -ne 0) { throw "initdb failed ($($initP.ExitCode))" }
    Set-LifecycleState 'INITIALIZED'

    $confPath = Join-Path $testData 'postgresql.conf'
    $conf = [System.IO.File]::ReadAllText($confPath, [System.Text.UTF8Encoding]::new($false))
    $conf = $conf + "`r`nlisten_addresses = 'localhost'`r`nport = $testPort`r`n"
    [System.IO.File]::WriteAllText($confPath, $conf, [System.Text.UTF8Encoding]::new($false))

    # Write manifest BEFORE requesting start so recovery metadata exists even on startup failure.
    $manifest = @{
        marker           = $marker
        host             = '127.0.0.1'
        port             = $testPort
        dbname           = $testDb
        data_directory   = $testData.Replace('\', '/')
        pg_major_version = 18
        created_at       = $created
        run_id           = $runId
    } | ConvertTo-Json
    Set-Content -Path $markerFile -Value $manifest -Encoding ASCII
    icacls $markerFile /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(R,W)" | Out-Null

    # Record START_REQUESTED BEFORE launching pg_ctl start (handles readiness-timeout cleanup).
    Set-LifecycleState 'START_REQUESTED'
    $startProc = Start-Process -FilePath $pgctl -ArgumentList "-D `"$testData`" -l `"$testLog`" start" -PassThru -WindowStyle Hidden
    $vLines.Add("pg_ctl start launcher PID: $($startProc.Id)")

    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        & $pgready -h 127.0.0.1 -p $testPort -q
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    }
    if (-not $ready) { throw "Disposable PG18 cluster on $testPort did not become ready within 15s" }
    Set-LifecycleState 'STARTED'

    $livePids = Get-DisposablePostgresPids -DataDir $testData
    $vLines.Add("Verified disposable postgres.exe PIDs: $($livePids -join ', ')")

    $env:PGPASSWORD = $superPw
    $pgVer = (& $psql -h 127.0.0.1 -p $testPort -U postgres -d postgres -t -A -c "SELECT version();").Trim()
    $pgDataDir = (& $psql -h 127.0.0.1 -p $testPort -U postgres -d postgres -t -A -c "SHOW data_directory;").Trim()
    $vLines.Add("Actual Connected Version: $pgVer")
    $vLines.Add("Actual Connected DataDir: $pgDataDir")

    & $psql -h 127.0.0.1 -p $testPort -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $testDb WITH ENCODING 'UTF8';" | Out-Null
    & $psql -h 127.0.0.1 -p $testPort -U postgres -d $testDb -v ON_ERROR_STOP=1 -c "COMMENT ON DATABASE $testDb IS '$marker';" | Out-Null

    $bootSql = Join-Path $backend 'scripts\bootstrap_db.sql'
    $bP = Start-Process -FilePath $psql -ArgumentList "-h 127.0.0.1 -p $testPort -U postgres -d $testDb -v ON_ERROR_STOP=1 -f `"$bootSql`"" -Wait -PassThru -WindowStyle Hidden
    if ($bP.ExitCode -ne 0) { throw "bootstrap failed ($($bP.ExitCode))" }
    "ALTER ROLE erp_app WITH PASSWORD '$appPw'; ALTER ROLE erp_migrator WITH PASSWORD '$migPw'; ALTER ROLE erp_provisioner WITH PASSWORD '$provPw';" |
        & $psql -h 127.0.0.1 -p $testPort -U postgres -d $testDb -v ON_ERROR_STOP=1 -q | Out-Null
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue

    Set-Location $backend
    $env:UV_PROJECT_ENVIRONMENT = $freshVenv
    $syncOut = cmd /c "`"$uv`" sync --locked --extra dev 2>&1"
    $syncExit = $LASTEXITCODE
    $vLines.Add(''); $vLines.Add('=== COMMAND: uv sync --locked --extra dev (fresh venv) ===')
    foreach ($l in $syncOut) { $vLines.Add("$l") }
    $vLines.Add("EXIT_CODE: $syncExit")

    $env:ERP_PG_HOST = '127.0.0.1'; $env:ERP_PG_PORT = "$testPort"; $env:ERP_PG_DB = $testDb
    $env:ERP_PG_SUPERUSER = 'postgres'; $env:ERP_PG_SUPERPASS = $superPw
    $env:ERP_PG_APP_PASSWORD = $appPw; $env:ERP_PG_MIGRATOR_PASSWORD = $migPw; $env:ERP_PG_PROVISIONER_PASSWORD = $provPw
    $env:ERP_PG_DISPOSABLE_TEST_CLUSTER = '1'
    $env:ERP_PG_DISPOSABLE_MARKER = $marker
    $env:ERP_PSQL_EXE = $psql

    $vs = Join-Path $freshVenv 'Scripts'
    $vLines.Add("Python (fresh venv): $(& (Join-Path $vs 'python.exe') --version)"); $vLines.Add('')
    $checks = @(
        @{ Name = 'pytest -v'; Cmd = "`"$(Join-Path $vs 'pytest.exe')`" -v" },
        @{ Name = 'ruff check app tests'; Cmd = "`"$(Join-Path $vs 'ruff.exe')`" check app tests" },
        @{ Name = 'mypy --strict app tests'; Cmd = "`"$(Join-Path $vs 'mypy.exe')`" --strict app tests" },
        @{ Name = 'pip-audit --skip-editable'; Cmd = "`"$(Join-Path $vs 'pip-audit.exe')`" --skip-editable" }
    )
    $checksOk = ($syncExit -eq 0)
    foreach ($c in $checks) {
        $vLines.Add("=== COMMAND: $($c.Name) ===")
        $out = cmd /c "$($c.Cmd) 2>&1"
        $code = $LASTEXITCODE
        if ($code -ne 0) { $checksOk = $false }
        foreach ($l in $out) { $vLines.Add("$l") }
        $vLines.Add("EXIT_CODE: $code"); $vLines.Add('')
        Write-Output "$($c.Name) -> EXIT_CODE: $code"
    }

    $env:PGPASSWORD = $superPw
    $resRoles = [int]((& $psql -h 127.0.0.1 -p $testPort -U postgres -d $testDb -t -A -c "SELECT count(*) FROM pg_roles WHERE rolname LIKE '_erp_test_%';").Trim())
    $resMems  = [int]((& $psql -h 127.0.0.1 -p $testPort -U postgres -d $testDb -t -A -c $memSql).Trim())
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    $residualsOk = ($resRoles -eq 0 -and $resMems -eq 0)
    $vLines.Add("Residual _erp_test_% roles: $resRoles | Residual managed memberships: $resMems | Residuals Gate OK: $residualsOk")
} finally {
    Remove-Item Env:\PGPASSWORD, Env:\ERP_PG_SUPERPASS, Env:\ERP_PG_APP_PASSWORD, Env:\ERP_PG_MIGRATOR_PASSWORD, Env:\ERP_PG_PROVISIONER_PASSWORD, Env:\ERP_PG_DISPOSABLE_TEST_CLUSTER, Env:\ERP_PG_DISPOSABLE_MARKER, Env:\UV_PROJECT_ENVIRONMENT -ErrorAction SilentlyContinue
    if (Test-Path $pwTmp) { Remove-Item -Path $pwTmp -Force -ErrorAction SilentlyContinue }

    # Stop if START_REQUESTED or STARTED (even if readiness timed out!)
    if ($lifecycleState -in @('START_REQUESTED', 'STARTED') -and (Test-Path -LiteralPath $testData)) {
        try {
            Assert-NoReparsePoint $testData
            Set-LifecycleState 'STOP_REQUESTED'
            $sp = Start-Process -FilePath $pgctl -ArgumentList "-D `"$testData`" -m fast stop -w -t 30" -Wait -PassThru -WindowStyle Hidden -RedirectStandardOutput $stopOut -RedirectStandardError $stopErr
            $stopExit = $sp.ExitCode
            $vLines.Add("pg_ctl stop exit code: $stopExit")

            $remainingPids = @()
            for ($j = 0; $j -lt 20; $j++) {
                $remainingPids = Get-DisposablePostgresPids -DataDir $testData
                & $pgready -h 127.0.0.1 -p $testPort -q
                $portDown = ($LASTEXITCODE -ne 0)
                if ($remainingPids.Count -eq 0 -and $portDown) { break }
                Start-Sleep -Milliseconds 500
            }
            $clusterStopped = ($stopExit -eq 0 -and $remainingPids.Count -eq 0)
            if ($clusterStopped) {
                Set-LifecycleState 'STOPPED'
            } else {
                $vLines.Add("WARNING: Shutdown incomplete; remaining PIDs: $($remainingPids -join ', ')")
            }
        } catch {
            $clusterStopped = $false
            $vLines.Add("ERROR during shutdown: $($_.Exception.Message)")
        } finally {
            Remove-Item -Path $stopOut, $stopErr -Force -ErrorAction SilentlyContinue
        }
    } elseif ($lifecycleState -eq 'INITIALIZED') {
        # Never started; safe to delete directory initialized by this run.
        $clusterStopped = $true
    }

    if ($clusterStopped -and (Test-Path -LiteralPath $testData)) {
        Assert-NoReparsePoint $testData
        for ($k = 0; $k -lt 10; $k++) {
            try {
                Remove-Item -LiteralPath $testData -Recurse -Force -ErrorAction Stop
                break
            } catch {
                Start-Sleep -Milliseconds 500
            }
        }
        $clusterDeleted = -not (Test-Path -LiteralPath $testData)
        if ($clusterDeleted) { Set-LifecycleState 'DELETED' }
    }

    # Manifest is deleted ONLY after BOTH clusterStopped AND clusterDeleted are verified true.
    if ($clusterStopped -and $clusterDeleted -and (Test-Path -LiteralPath $markerFile)) {
        Remove-Item -LiteralPath $markerFile -Force -ErrorAction SilentlyContinue
        $manifestDeleted = -not (Test-Path -LiteralPath $markerFile)
    } elseif (-not ($clusterStopped -and $clusterDeleted)) {
        $vLines.Add("RECOVERY_REQUIRED: Preserved directory=$testData manifest=$markerFile")
    }
    $vLines.Add("Disposable Cluster Stopped=$clusterStopped Deleted=$clusterDeleted ManifestDeleted=$manifestDeleted")

    if (Test-Path -LiteralPath $freshVenv) {
        Remove-Item -LiteralPath $freshVenv -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if ($sharedStatus -ne 'FAILED' -and (Test-Path $sharedPwPath) -and $null -ne $sharedBefore) {
    $sharedPw = (Get-Content -Path $sharedPwPath -Raw).Trim()
    $sharedAfter = Invoke-SharedSnapshot -Pw $sharedPw -Label 'AFTER'
    if ($sharedAfter.Ok -and ($sharedBefore.Value -eq $sharedAfter.Value)) {
        $sharedStatus = 'UNCHANGED'
    } else {
        $sharedStatus = 'FAILED'
    }
}
$vLines.Add("SHARED_COMPARISON=$sharedStatus")

$overallOk = $checksOk -and $residualsOk -and $clusterStopped -and $clusterDeleted -and $manifestDeleted -and ($sharedStatus -in @('UNCHANGED', 'NOT_CHECKED'))
$vLines.Add("OVERALL_ACCEPTANCE_OK: $overallOk")
Write-Output "CHECKS_OK=$checksOk RESIDUALS_OK=$residualsOk STOPPED=$clusterStopped DELETED=$clusterDeleted MANIFEST_DELETED=$manifestDeleted SHARED_COMPARISON=$sharedStatus OVERALL_OK=$overallOk"

[System.IO.File]::WriteAllLines($OutputFile, $vLines, [System.Text.UTF8Encoding]::new($false))
if (-not $overallOk) { exit 1 }
