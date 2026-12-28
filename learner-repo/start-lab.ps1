# One-command startup for the local on-call lab (faulted baseline).
# Starts app + Postgres + Prometheus + Grafana, verifies health and k6 readiness,
# then starts the localhost-only lab control server on 127.0.0.1:8099.
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -Path $root

function Fail([string]$msg) { throw $msg }

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Fail 'Docker is not on PATH. Install Docker Desktop and start it, then re-run .\start-lab.ps1'
}
docker info --format '{{.ServerVersion}}' | Out-Null
if ($LASTEXITCODE -ne 0) { Fail 'Docker daemon is not running. Start Docker Desktop, then re-run .\start-lab.ps1' }

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Fail 'Python is not on PATH (needed for lab-server.py on port 8099).'
}

Write-Host '[1/4] Starting app + db + prometheus + grafana (k6 traffic is profile-gated, not started yet)...'
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { Fail 'docker compose up failed. Check the output above.' }

Write-Host '[2/4] Waiting for http://127.0.0.1:8080/actuator/health = UP ...'
$health = $null
$deadline = (Get-Date).AddSeconds(240)
while ((Get-Date) -lt $deadline) {
    try {
        $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8080/actuator/health' -TimeoutSec 2
        if ($health.status -eq 'UP') { break }
    } catch { }
    Start-Sleep -Seconds 3
}
if (-not $health -or $health.status -ne 'UP') {
    Fail 'App did not become healthy in 240s. Run: docker compose logs --tail=80 app'
}

Write-Host '[3/4] Checking k6 traffic readiness...'
if (-not (Test-Path -Path (Join-Path $root 'load\traffic.js'))) {
    Fail 'load\traffic.js is missing; incident traffic cannot run.'
}
$k6 = docker image inspect grafana/k6:0.57.0 --format '{{.Id}}' 2>$null
if ($LASTEXITCODE -ne 0 -or -not $k6) {
    Write-Host '      k6 image not cached locally; pulling grafana/k6:0.57.0 ...'
    docker pull grafana/k6:0.57.0
    if ($LASTEXITCODE -ne 0) { Fail 'Could not pull the k6 image. Check internet/Docker Hub access.' }
}

Write-Host '[4/4] Starting lab control server on 127.0.0.1:8099 (if not already listening)...'
$listener = Get-NetTCPConnection -LocalPort 8099 -State Listen -ErrorAction SilentlyContinue
if (-not $listener) {
    $python = (Get-Command python).Source
    Start-Process -FilePath $python -ArgumentList ('"{0}"' -f (Join-Path $root 'lab-server.py')) -WorkingDirectory $root -WindowStyle Hidden
}
$status = $null
$deadline = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $deadline) {
    try {
        $status = Invoke-RestMethod -Uri 'http://127.0.0.1:8099/lab/status' -TimeoutSec 2
        break
    } catch { }
    Start-Sleep -Seconds 1
}
if (-not $status) { Fail 'lab-server.py did not respond on 127.0.0.1:8099. Run it manually to see the error.' }

Write-Host ''
Write-Host 'READY - faulted baseline is running.'
Write-Host '  Shop + live lab:  http://127.0.0.1:8099/#oncall   (guide: #explain)'
Write-Host '  Grafana:          http://127.0.0.1:3000  (Dashboards -> Shop operations)'
Write-Host '  Prometheus:       http://127.0.0.1:9090'
Write-Host ('  Health: {0} | Traffic: {1} | Speed: {2}x' -f $status.health, $status.traffic, $status.speed)
Write-Host '  Verify: .\check-lab.ps1      Trigger a real incident: .\check-lab.ps1 -TriggerIncident'
Write-Host '  Stop:   docker compose --profile calm --profile incident down'
