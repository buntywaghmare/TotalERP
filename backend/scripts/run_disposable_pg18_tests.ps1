# Controlled Disposable PostgreSQL 18.7 Test-Cluster Launcher (Iteration 001D-A4)
#
# Responsibilities:
#   1. Creates a fresh disposable PG18 cluster strictly under the fixed anchored root:
#      %LOCALAPPDATA%\GlobalERP-Dev\disposable-pg-root\pg18-test-cluster
#   2. Binds strictly to loopback 127.0.0.1:5433 (never touches shared service on 5432).
#   3. Creates DB `erp_role_test_disposable` (UTF8) and stamps a unique UUID identity
#      marker onto `pg_catalog.shobj_description` via COMMENT ON DATABASE.
#   4. Runs `uv sync --locked --extra dev` in a fresh temporary virtualenv, then executes
#      pytest, ruff, mypy --strict, and pip-audit --skip-editable.
#   5. Verifies zero residual test roles and zero residual managed memberships.
#   6. Stops and deletes the disposable cluster and temp venv in `finally`.
#   7. Records non-secret before/after catalog verification for shared 5432 if secret exists.

param(
    [Parameter(Mandatory = $false)]
    [string]$OutputFile = ''
)

$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend   = Split-Path -Parent $scriptDir
$repo      = Split-Path -Parent $backend

if (-not $OutputFile) {
    $OutputFile = Join-Path $repo 'docs\handoffs\iteration-001d-a4\verification-output.txt'
}
New-Item -ItemType Directory -Path (Split-Path -Parent $OutputFile) -Force | Out-Null

$pgBin   = 'C:\Program Files\PostgreSQL\18\bin'
$initdb  = Join-Path $pgBin 'initdb.exe'
$pgctl   = Join-Path $pgBin 'pg_ctl.exe'
$pgready = Join-Path $pgBin 'pg_isready.exe'
$psql    = Join-Path $pgBin 'psql.exe'
$uv      = 'C:\Users\waghm\AppData\Local\Microsoft\WinGet\Packages\astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe\uv.exe'

# Independently anchored disposable cluster constants (must match test_pg_roles_bootstrap.py)
$baseDir      = Join-Path $env:LOCALAPPDATA 'GlobalERP-Dev'
$approvedRoot = Join-Path $baseDir 'disposable-pg-root'
$testData     = Join-Path $approvedRoot 'pg18-test-cluster'
$testPort     = 5433
$testDb       = 'erp_role_test_disposable'
$testLog      = Join-Path $baseDir 'pg18-a4-cluster.log'
$pwTmp        = Join-Path $baseDir 'pg18-a4-pw.tmp'
$markerFile   = Join-Path $approvedRoot 'cluster-identity.manifest'
$freshVenv    = Join-Path $env:TEMP 'erp_001d_a4_venv'

function New-Pw {
    $b = New-Object byte[] 24
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($b)
    $s = ([Convert]::ToBase64String($b) -replace '[+/=]', '')
    return $s.Substring(0, [Math]::Min(28, $s.Length)) + 'a1Z'
}

New-Item -ItemType Directory -Path $approvedRoot -Force | Out-Null
$marker = "global_erp_disposable_cluster:$([guid]::NewGuid().ToString('N'))"
$superPw = New-Pw; $appPw = New-Pw; $migPw = New-Pw; $provPw = New-Pw

$vLines = New-Object System.Collections.Generic.List[string]
$vLines.Add('=== Iteration 001D-A4 Controlled Disposable Cluster Verification ===')
$vLines.Add("Timestamp: $(Get-Date -Format 'o')")
$vLines.Add("Anchored Expected Host: 127.0.0.1 (loopback only)")
$vLines.Add("Anchored Expected Port: $testPort")
$vLines.Add("Anchored Expected DB: $testDb")
$vLines.Add("Anchored Expected Root: $approvedRoot")
$vLines.Add("Cluster Identity Marker: $marker")

# Read-only before snapshot of shared 5432 (if local superuser secret exists)
$sharedPwPath = Join-Path $baseDir 'pg-superuser.secret'
$sharedBefore = ''
$snapSql = "SELECT rolname, rolcanlogin, rolsuper, rolbypassrls FROM pg_catalog.pg_roles WHERE rolname LIKE 'erp_%' OR rolname LIKE '_erp_test_%' ORDER BY rolname;"
$memSql  = "SELECT count(*) FROM pg_catalog.pg_auth_members am JOIN pg_roles m ON m.oid=am.member JOIN pg_roles g ON g.oid=am.roleid WHERE m.rolname LIKE 'erp_%' OR g.rolname LIKE 'erp_%';"
if (Test-Path $sharedPwPath) {
    $env:PGPASSWORD = (Get-Content -Path $sharedPwPath -Raw).Trim()
    $sbRoles = (& $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -t -A -c $snapSql) -join '; '
    $sbMems  = (& $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -t -A -c $memSql).Trim()
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    $sharedBefore = "$sbRoles | mems=$sbMems"
    $vLines.Add("Shared 5432 BEFORE: $sharedBefore")
}

$allOk = $false
try {
    if (Test-Path $testData) {
        Start-Process -FilePath $pgctl -ArgumentList "-D `"$testData`" stop -m immediate" -WindowStyle Hidden | Out-Null
        Start-Sleep -Seconds 2
        Remove-Item -Path $testData -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path $freshVenv) { Remove-Item -Path $freshVenv -Recurse -Force -ErrorAction SilentlyContinue }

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

    $env:PGPASSWORD = $superPw
    $pgVer = (& $psql -h 127.0.0.1 -p $testPort -U postgres -d postgres -t -A -c "SELECT version();").Trim()
    $pgDataDir = (& $psql -h 127.0.0.1 -p $testPort -U postgres -d postgres -t -A -c "SHOW data_directory;").Trim()
    $vLines.Add("Actual Connected Version: $pgVer")
    $vLines.Add("Actual Connected DataDir: $pgDataDir")

    & $psql -h 127.0.0.1 -p $testPort -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $testDb WITH ENCODING 'UTF8';" | Out-Null
    & $psql -h 127.0.0.1 -p $testPort -U postgres -d $testDb -v ON_ERROR_STOP=1 -c "COMMENT ON DATABASE $testDb IS '$marker';" | Out-Null

    # Write local launcher identity manifest (restricted ACL, deleted on teardown)
    $manifest = @{ host = '127.0.0.1'; port = $testPort; dbname = $testDb; data_directory = $pgDataDir; marker = $marker } | ConvertTo-Json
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
    $allOk = ($syncExit -eq 0)
    foreach ($c in $checks) {
        $vLines.Add("=== COMMAND: $($c.Name) ===")
        $out = cmd /c "$($c.Cmd) 2>&1"
        $code = $LASTEXITCODE
        if ($code -ne 0) { $allOk = $false }
        foreach ($l in $out) { $vLines.Add("$l") }
        $vLines.Add("EXIT_CODE: $code"); $vLines.Add('')
        Write-Output "$($c.Name) -> EXIT_CODE: $code"
    }

    $env:PGPASSWORD = $superPw
    $resRoles = (& $psql -h 127.0.0.1 -p $testPort -U postgres -d $testDb -t -A -c "SELECT count(*) FROM pg_roles WHERE rolname LIKE '_erp_test_%';").Trim()
    $resMems  = (& $psql -h 127.0.0.1 -p $testPort -U postgres -d $testDb -t -A -c $memSql).Trim()
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    $vLines.Add("=== POST-SUITE CLEANUP VERIFICATION (DISPOSABLE $testPort) ===")
    $vLines.Add("Residual _erp_test_% roles: $resRoles")
    $vLines.Add("Residual managed memberships: $resMems")
    Write-Output "ALL_OK: $allOk  DISP_RESIDUAL_ROLES: $resRoles  DISP_RESIDUAL_MEMS: $resMems"
} finally {
    Remove-Item Env:\PGPASSWORD, Env:\ERP_PG_SUPERPASS, Env:\ERP_PG_APP_PASSWORD, Env:\ERP_PG_MIGRATOR_PASSWORD, Env:\ERP_PG_PROVISIONER_PASSWORD, Env:\ERP_PG_DISPOSABLE_TEST_CLUSTER, Env:\ERP_PG_DISPOSABLE_MARKER, Env:\UV_PROJECT_ENVIRONMENT -ErrorAction SilentlyContinue
    if (Test-Path $pwTmp) { Remove-Item -Path $pwTmp -Force -ErrorAction SilentlyContinue }
    if (Test-Path $markerFile) { Remove-Item -Path $markerFile -Force -ErrorAction SilentlyContinue }
    if (Test-Path $testData) {
        Start-Process -FilePath $pgctl -ArgumentList "-D `"$testData`" stop -m fast" -WindowStyle Hidden | Out-Null
        Start-Sleep -Seconds 2
        Remove-Item -Path $testData -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path $freshVenv) { Remove-Item -Path $freshVenv -Recurse -Force -ErrorAction SilentlyContinue }
    $vLines.Add("Disposable Cluster Stopped & Deleted: $(-not (Test-Path $testData))")
}

if (Test-Path $sharedPwPath) {
    $env:PGPASSWORD = (Get-Content -Path $sharedPwPath -Raw).Trim()
    $saRoles = (& $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -t -A -c $snapSql) -join '; '
    $saMems  = (& $psql -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -t -A -c $memSql).Trim()
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    $sharedAfter = "$saRoles | mems=$saMems"
    $vLines.Add("Shared 5432 AFTER: $sharedAfter")
    $vLines.Add("Shared 5432 UNCHANGED: $($sharedBefore -eq $sharedAfter)")
    Write-Output "SHARED_5432_UNCHANGED: $($sharedBefore -eq $sharedAfter)"
}

[System.IO.File]::WriteAllLines($OutputFile, $vLines, [System.Text.UTF8Encoding]::new($false))
if (-not $allOk) { exit 1 }
