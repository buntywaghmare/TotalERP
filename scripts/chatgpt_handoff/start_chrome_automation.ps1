# Launches a dedicated Chrome automation profile bound strictly to localhost (127.0.0.1:9222).
# Never exposes the debugging port to the network. Never reads/copies cookies or passwords.

param(
    [string]$StartUrl = "https://chatgpt.com/"
)

$chromeCandidates = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
)
$chromeExe = $chromeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $chromeExe) {
    Write-Error "Google Chrome executable not found."
    exit 1
}

$profileDir = Join-Path $env:LOCALAPPDATA "GlobalERP-Chrome-Automation"
New-Item -ItemType Directory -Force -Path $profileDir | Out-Null

# Check if already listening on 127.0.0.1:9222
$existing = Get-NetTCPConnection -LocalAddress "127.0.0.1" -LocalPort 9222 -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    Write-Output "Chrome remote debugging is already listening on 127.0.0.1:9222."
    exit 0
}

$argsList = @(
    "--remote-debugging-address=127.0.0.1",
    "--remote-debugging-port=9222",
    "--user-data-dir=$profileDir",
    "--no-first-run",
    "--no-default-browser-check",
    $StartUrl
)

Start-Process -FilePath $chromeExe -ArgumentList $argsList | Out-Null

for ($i = 0; $i -lt 15; $i++) {
    Start-Sleep -Milliseconds 500
    $listen = Get-NetTCPConnection -LocalAddress "127.0.0.1" -LocalPort 9222 -State Listen -ErrorAction SilentlyContinue
    if ($listen) {
        Write-Output "Launched dedicated Chrome profile at: $profileDir"
        Write-Output "Remote debugging bound strictly to: http://127.0.0.1:9222"
        Write-Output "Please sign into ChatGPT manually and open the existing Global ERP SaaS conversation."
        exit 0
    }
}

Write-Error "Chrome started, but 127.0.0.1:9222 did not begin listening within timeout."
exit 1
