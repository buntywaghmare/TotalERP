# Controlled Disposable PostgreSQL 18.7 Test-Cluster Launcher (Iteration 001D-A5)
#
# Strict fail-closed lifecycle guarantees:
#   1. Refuses to overwrite/delete ANY pre-existing `pg18-test-cluster` directory
#      and rejects symlinks / junctions / reparse points.
#   2. Initializes fresh PG18.7 cluster strictly inside the fixed anchored root:
#      %LOCALAPPDATA%\GlobalERP-Dev\disposable-pg-root\pg18-test-cluster
#   3. Binds strictly to loopback 127.0.0.1:5433 (never touches shared service on 5432).
#   4. Creates DB `erp_role_test_disposable` (UTF8), stamps unique UUID marker onto
#      `pg_database` comment AND writes restricted-ACL `cluster-identity.manifest`.
#   5. Runs fresh venv `uv sync --locked --extra dev`, `pytest -v`, `ruff`,
#      `mypy --strict`, and `pip-audit --skip-editable`.
#   6. Verifies 0 residual `_erp_test_%` roles and 0 residual managed memberships.
#   7. Performs synchronous `pg_ctl stop -w -t 30`, verifies server is no longer
#      accepting connections via `pg_isready`, retries directory deletion cleanly.
#   8. Fails with non-zero exit code if ANY check, residual gate, shutdown, deletion,
#      or shared-5432 unchanged comparison fails.

param(
    [Parameter(Mandatory = $false)]
    [string]$OutputFile = ''
)

$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend   = Split-Path -Parent $scriptDir
$repo      = Split-Path -Parent $backend

if (-not $OutputFile) {
    $OutputFile = Join-Path $repo 'docs\handoffs\iteration-001d-a5\verification-output.txt'
}
New-Item -ItemType Directory -Path (Split-Path -Parent $OutputFile) -Force | Out-Null

$pgBin   = 'C:\Program Files\PostgreSQL\18\bin'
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
$testLog      = Join-Path $baseDir 'pg18-a5-cluster.log'
$pwTmp        = Join-Path $baseDir 'pg18-a5-pw.tmp'
$stopOut      = Join-Path $baseDir 'pg18-a5-stop.out'
$stopErr      = Join-Path $baseDir 'pg18-a5-stop.err'
$markerFile   = Join-Path $approvedRoot 'cluster-identity.manifest'
$freshVenv    = Join-Path $env:TEMP 'erp_001d_a5_venv'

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

New-Item -ItemType Directory -Path $approvedRoot -Force | Out-Null
Assert-NoReparsePoint $baseDir
Assert-NoReparsePoint $approvedRoot

# FAIL CLOSED: never delete or overwrite a pre-existing cluster directory.
if (Test-Path -LiteralPath $testData) {
    throw "Pre-existing cluster directory detected at $testData. Refusing automatic deletion; follow manual recovery procedure."
}
if (Test-Path -LiteralPath $markerFile) {
    throw "Pre-existing identity manifest detected at $markerFile. Refusing overwrite; inspect and recover manually."
}

$runId   = [guid]::NewGuid().ToString('N')
$marker  = "global_erp_disposable_cluster:$([guid]::NewGuid().ToString('N'))"
$created = (Get-Date).ToUniversalTime().ToString('o')
$superPw = New-Pw; $appPw = New-Pw; $migPw = New-Pw; $provPw = New-Pw

$vLines = New-Object System.Collections.Generic.List[string]
$vLines.Add('=== Iteration 001D-A5 Controlled Disposable Cluster Verification ===')
$vLines.Add("Timestamp: $(Get-Date -Format 'o')")
$vLines.Add("Run ID: $runId")
$vLines.Add("Anchored Expected Host: 127.0.0.1 (loopback only)")
$vLines.Add("Anchored Expected Port: $testPort")
$vLines.Add("Anchored Expected DB: $testDb")
$vLines.Add("Anchored Expected Root: $approvedRoot")
$vLines.Add("Cluster Identity Marker: $marker")

$sharedPwPath = Join-Path $baseDir 'pg-superuser.secret'
$sharedChecked = $false
$sharedBefore = ''
$sharedUnchanged = $false
$snapSql = "SELECT rolname, rolcanlogin, rolsuper, rolbypassrls FROM pg_catalog.pg_roles WHERE rolname LIKE 'erp_%' OR rolname LIKE '_erp_test_%' ORDER BY rolname;"
$memSql  = "SELECT count(*) FROM pg_catalog.pg_auth_members am JOIN pg_roles m ON m.oid=am.member JOIN pg_roles g ON g.oid=am.roleid WHERE m.rolname LIKE 'erp_%' OR g.rolname LIKE 'erp_%';"
if (Test-Path $sharedPwPath) {
    $env:PGPASSWORD = (Get-Content -Path $sharedPwPath -Raw).Trim()
    $sbRoles = (& $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -t -A -c $snapSql) -join '; '
    $sbMems  = (& $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -t -A -c $memSql).Trim()
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    $sharedBefore = "$sbRoles | mems=$sbMems"
    $sharedChecked = $true
    $vLines.Add("Shared 5432 BEFORE: $sharedBefore")
} else {
    $vLines.Add('Shared 5432 BEFORE: NOT_CHECKED (local superuser secret file absent)')
}

$checksOk = $false
$residualsOk = $false
$clusterStarted = $false
$clusterStopped = $false
$clusterDeleted = $false
$manifestDeleted = $false

try {
    if (Test-Path $freshVenv) { Remove-Item -Path $freshVenv -Recurse -Force }

    Set-Content -Path $pwTmp -Value $superPw -NoNewline -Encoding ASCII
    icacls $pwTmp /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(R,W)" | Out-Null
    $initP = Start-Process -FilePath $initdb -ArgumentList "-D `"$testData`" -U postgres --pwfile=`"$pwTmp`" -E UTF8 --auth=scram-sha-256" -Wait -PassThru -WindowStyle Hidden
    Remove-Item -Path $pwTmp -Force -ErrorAction SilentlyContinue
    if ($initP.ExitCode -ne 0) { throw "initdb failed ($($initP.ExitCode))" }

    $confPath = Join-Path $testData 'postgresql.conf'
    $conf = [System.IO.File]::ReadAllText($confPath, [System.Text.UTF8Encoding]::new($false))
    $conf = $conf + "`r`nlisten_addresses = 'localhost'`r`nport = $testPort`r`n"
    [System.IO.File]::WriteAllText($confPath, $conf, [System.Text.UTF8Encoding]::new($false))

    Start-Process -FilePath $pgctl -ArgumentList "-D `"$testData`" -l `"$testLog`" start" -WindowStyle Hidden | Out-Null
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        & $pgready -h 127.0.0.1 -p $testPort -q
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    }
    if (-not $ready) { throw "Disposable PG18 cluster on $testPort did not become ready" }
    $clusterStarted = $true

    $env:PGPASSWORD = $superPw
    $pgVer = (& $psql -h 127.0.0.1 -p $testPort -U postgres -d postgres -t -A -c "SELECT version();").Trim()
    $pgDataDir = (& $psql -h 127.0.0.1 -p $testPort -U postgres -d postgres -t -A -c "SHOW data_directory;").Trim()
    $vLines.Add("Actual Connected Version: $pgVer")
    $vLines.Add("Actual Connected DataDir: $pgDataDir")

    & $psql -h 127.0.0.1 -p $testPort -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $testDb WITH ENCODING 'UTF8';" | Out-Null
    & $psql -h 127.0.0.1 -p $testPort -U postgres -d $testDb -v ON_ERROR_STOP=1 -c "COMMENT ON DATABASE $testDb IS '$marker';" | Out-Null

    # Protected manifest ACTUALLY LOADED & VALIDATED by test_pg_roles_bootstrap.py
    $manifest = @{
        marker           = $marker
        host             = '127.0.0.1'
        port             = $testPort
        dbname           = $testDb
        data_directory   = $pgDataDir
        pg_major_version = 18
        created_at       = $created
        run_id           = $runId
    } | ConvertTo-Json
    Set-Content -Path $markerFile -Value $manifest -Encoding ASCII
    icacls $markerFile /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(R,W)" | Out-Null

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
    $vLines.Add("=== POST-SUITE CLEANUP VERIFICATION (DISPOSABLE $testPort) ===")
    $vLines.Add("Residual _erp_test_% roles: $resRoles")
    $vLines.Add("Residual managed memberships: $resMems")
    $vLines.Add("Residuals Gate OK: $residualsOk")
} finally {
    Remove-Item Env:\PGPASSWORD, Env:\ERP_PG_SUPERPASS, Env:\ERP_PG_APP_PASSWORD, Env:\ERP_PG_MIGRATOR_PASSWORD, Env:\ERP_PG_PROVISIONER_PASSWORD, Env:\ERP_PG_DISPOSABLE_TEST_CLUSTER, Env:\ERP_PG_DISPOSABLE_MARKER, Env:\UV_PROJECT_ENVIRONMENT -ErrorAction SilentlyContinue
    if (Test-Path $pwTmp) { Remove-Item -Path $pwTmp -Force -ErrorAction SilentlyContinue }

    if ($clusterStarted -and (Test-Path -LiteralPath $testData)) {
        Assert-NoReparsePoint $testData
        $sp = Start-Process -FilePath $pgctl -ArgumentList "-D `"$testData`" -m fast stop -w -t 30" -Wait -PassThru -WindowStyle Hidden -RedirectStandardOutput $stopOut -RedirectStandardError $stopErr
        $stopExit = $sp.ExitCode
        $vLines.Add("pg_ctl stop exit code: $stopExit")
        # Wait until pg_isready confirms server is no longer accepting connections
        $down = $false
        for ($j = 0; $j -lt 20; $j++) {
            & $pgready -h 127.0.0.1 -p $testPort -q
            if ($LASTEXITCODE -ne 0) { $down = $true; break }
            Start-Sleep -Milliseconds 500
        }
        $clusterStopped = ($stopExit -eq 0 -and $down)
        $vLines.Add("Disposable Cluster Stopped (verified down): $clusterStopped")

        if ($clusterStopped) {
            # Retry deletion briefly for Windows file-handle release
            for ($k = 0; $k -lt 10; $k++) {
                try {
                    Remove-Item -LiteralPath $testData -Recurse -Force -ErrorAction Stop
                    break
                } catch {
                    Start-Sleep -Milliseconds 500
                }
            }
            $clusterDeleted = -not (Test-Path -LiteralPath $testData)
        }
        $vLines.Add("Disposable Cluster Deleted: $clusterDeleted")
        Remove-Item -Path $stopOut, $stopErr -Force -ErrorAction SilentlyContinue
    }

    if (Test-Path -LiteralPath $markerFile) {
        Remove-Item -LiteralPath $markerFile -Force -ErrorAction SilentlyContinue
    }
    $manifestDeleted = -not (Test-Path -LiteralPath $markerFile)
    $vLines.Add("Identity Manifest Deleted: $manifestDeleted")

    if (Test-Path -LiteralPath $freshVenv) {
        Remove-Item -LiteralPath $freshVenv -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if ($sharedChecked) {
    $env:PGPASSWORD = (Get-Content -Path $sharedPwPath -Raw).Trim()
    $saRoles = (& $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -t -A -c $snapSql) -join '; '
    $saMems  = (& $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -t -A -c $memSql).Trim()
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    $sharedAfter = "$saRoles | mems=$saMems"
    $sharedUnchanged = ($sharedBefore -eq $sharedAfter)
    $vLines.Add("Shared 5432 AFTER: $sharedAfter")
    $vLines.Add("Shared 5432 UNCHANGED: $sharedUnchanged")
} else {
    $vLines.Add('Shared 5432 AFTER: NOT_CHECKED')
    $vLines.Add('Shared 5432 UNCHANGED: NOT_CHECKED')
}

$overallOk = $checksOk -and $residualsOk -and $clusterStopped -and $clusterDeleted -and $manifestDeleted -and ((-not $sharedChecked) -or $sharedUnchanged)
$vLines.Add("OVERALL_ACCEPTANCE_OK: $overallOk")
Write-Output "CHECKS_OK=$checksOk RESIDUALS_OK=$residualsOk STOPPED=$clusterStopped DELETED=$clusterDeleted MANIFEST_DELETED=$manifestDeleted SHARED_UNCHANGED=$sharedUnchanged OVERALL_OK=$overallOk"

[System.IO.File]::WriteAllLines($OutputFile, $vLines, [System.Text.UTF8Encoding]::new($false))
if (-not $overallOk) { exit 1 }
