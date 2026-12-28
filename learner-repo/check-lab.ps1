# Health check for the local on-call lab, plus optional on-demand incident trigger.
#   .\check-lab.ps1                          -> verify clean, healthy faulted baseline
#   .\check-lab.ps1 -TriggerIncident          -> run real 1x k6 traffic until the leak bites, then recover
#   .\check-lab.ps1 -TriggerIncident -Speed 2 -> same at 2x (8 VUs)
#   .\check-lab.ps1 -TriggerIncident -KeepTraffic -> leave k6 running for manual investigation
[CmdletBinding()]
param(
    [switch]$TriggerIncident,
    [ValidateSet(1, 2)][int]$Speed = 1,
    [int]$TimeoutSec = 120,
    [switch]$KeepTraffic
)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -Path $root
$script:failures = 0

function Check([string]$name, [bool]$ok, [string]$detail) {
    $tag = if ($ok) { ' OK ' } else { 'FAIL' }
    if (-not $ok) { $script:failures++ }
    Write-Host ('[{0}] {1} - {2}' -f $tag, $name, $detail)
}

function Get-Json([string]$url, [int]$timeout = 4) {
    try { return Invoke-RestMethod -Uri $url -TimeoutSec $timeout }
    catch { return $null }
}

function Wait-Healthy([int]$seconds = 180) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        $h = Get-Json 'http://127.0.0.1:8080/actuator/health' 2
        if ($h -and $h.status -eq 'UP') { return $true }
        Start-Sleep -Seconds 2
    }
    return $false
}

Write-Host '=== Phase 0 baseline checks ==='

docker info --format '{{.ServerVersion}}' | Out-Null
Check 'Docker daemon' ($LASTEXITCODE -eq 0) $(if ($LASTEXITCODE -eq 0) { 'running' } else { 'not running' })

$services = @{}
$psRaw = docker compose ps --format json 2>$null
foreach ($line in ($psRaw | Where-Object { $_ -and $_.Trim().StartsWith('{') })) {
    try {
        $c = $line | ConvertFrom-Json
        $services[$c.Service] = $c.State
    } catch { }
}
foreach ($svc in @('app', 'db', 'prometheus', 'grafana')) {
    $state = if ($services.ContainsKey($svc)) { $services[$svc] } else { 'missing' }
    Check "compose $svc" ($state -eq 'running') $state
}

$h = Get-Json 'http://127.0.0.1:8080/actuator/health'
Check '/actuator/health' ($null -ne $h -and $h.status -eq 'UP') $(if ($h) { $h.status } else { 'unreachable' })

$products = $null; $productsCode = 0
try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8080/api/products' -TimeoutSec 4 -UseBasicParsing; $productsCode = $r.StatusCode } catch { if ($_.Exception.Response) { $productsCode = [int]$_.Exception.Response.StatusCode } }
Check '/api/products' ($productsCode -eq 200) "HTTP $productsCode"

$summary = $null; $summaryCode = 0
try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8080/api/summary' -TimeoutSec 4 -UseBasicParsing; $summaryCode = $r.StatusCode } catch { if ($_.Exception.Response) { $summaryCode = [int]$_.Exception.Response.StatusCode } }
Check '/api/summary' ($summaryCode -eq 200) "HTTP $summaryCode"

$lab = Get-Json 'http://127.0.0.1:8099/lab/status'
Check 'lab-server 8099' ($null -ne $lab) $(if ($lab) { ("health={0} traffic={1} speed={2}x" -f $lab.health, $lab.traffic, $lab.speed) } else { 'unreachable (run .\start-lab.ps1)' })
if ($lab) {
    Check 'starting-code backup' ([bool]$lab.backupExists) $(if ($lab.backupExists) { 'present' } else { 'missing' })
    Check 'traffic idle' ($lab.traffic -eq 'stopped') $lab.traffic
    Check 'Hikari active < 10' ([double]$lab.active -lt 10) ("{0} / 10" -f $lab.active)
    Check 'pending threads = 0' ([double]$lab.pending -eq 0) ("{0}" -f $lab.pending)
}

Check 'k6 traffic script' (Test-Path (Join-Path $root 'load\traffic.js')) 'load/traffic.js'
$k6 = docker image inspect grafana/k6:0.57.0 --format '{{.Id}}' 2>$null
Check 'k6 image cached' ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace($k6)) 'grafana/k6:0.57.0'

$sourceFile = Join-Path $root 'app\src\main\java\local\shop\DiscountService.java'
$src = if (Test-Path $sourceFile) { Get-Content -Raw $sourceFile } else { '' }
$isFaulted = $src.Contains('Connection connection = dataSource.getConnection();') -and -not $src.Contains('try (Connection connection = dataSource.getConnection())')
Check 'faulted baseline source' $isFaulted $(if ($isFaulted) { 'leak present (expected)' } else { 'source differs from faulted baseline' })

$trafficNames = docker ps --format '{{.Names}}' 2>$null | Where-Object { $_ -match 'incident-traffic|oncall-shop-traffic' }
Check 'no stray k6 containers' (-not $trafficNames) $(if ($trafficNames) { ($trafficNames -join ', ') } else { 'none' })

if ($TriggerIncident) {
    if (-not $lab) { throw 'lab-server is required for -TriggerIncident. Run .\start-lab.ps1 first.' }
    Write-Host ''
    Write-Host ("=== Triggering real {0}x incident (4 VUs per k6 container) ===" -f $Speed)
    $startFail = [double]$lab.failure
    $startSuccess = [double]$lab.success
    $startAt = Get-Date
    $null = Invoke-RestMethod -Uri 'http://127.0.0.1:8099/lab/speed' -Method Post -ContentType 'application/json' -Body ('{"speed":' + $Speed + '}') -TimeoutSec 30
    $resp = Invoke-RestMethod -Uri 'http://127.0.0.1:8099/lab/incident' -Method Post -ContentType 'application/json' -Body ('{"speed":' + $Speed + '}') -TimeoutSec 120
    Check 'k6 incident started' ([bool]$resp.ok) ("traffic=" + $resp.traffic)

    $lit = $null
    $deadline = $startAt.AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 2
        $lit = Get-Json 'http://127.0.0.1:8099/lab/status' 20
        if ($lit -and ([double]$lit.active -ge 10 -or [double]$lit.failure -gt $startFail)) { break }
    }
    $elapsed = [math]::Round(((Get-Date) - $startAt).TotalSeconds, 1)
    if ($lit) {
        Write-Host ('Measured after {0}s: health={1} active={2}/10 pending={3} failed={4} successes={5}' -f $elapsed, $lit.health, $lit.active, $lit.pending, $lit.failure, ($lit.success - $startSuccess))
        Check 'leak reproduced on demand' ([double]$lit.active -ge 10 -or [double]$lit.failure -gt $startFail) ("active={0}/10 failed={1}" -f $lit.active, $lit.failure)
    } else {
        Check 'leak reproduced on demand' $false ('no status after ' + $elapsed + 's')
    }

    if (-not $KeepTraffic) {
        Write-Host 'Stopping k6 traffic and restarting app to clear leaked connections...'
        $null = Invoke-RestMethod -Uri 'http://127.0.0.1:8099/lab/stop' -Method Post -TimeoutSec 60
        docker compose restart app | Out-Null
        $recovered = Wait-Healthy 180
        Check 'recovered after restart' $recovered $(if ($recovered) { 'health=UP' } else { 'still unhealthy' })
        $after = Get-Json 'http://127.0.0.1:8099/lab/status' 4
        if ($after) {
            Check 'pool reset after restart' ([double]$after.active -lt 10 -and [double]$after.pending -eq 0) ("active={0}/10 pending={1}" -f $after.active, $after.pending)
        }
    }
}

Write-Host ''
if ($script:failures -eq 0) {
    Write-Host 'PASS: baseline checks green.'
} else {
    Write-Host ("FAIL: {0} check(s) failed." -f $script:failures)
}
exit $script:failures
