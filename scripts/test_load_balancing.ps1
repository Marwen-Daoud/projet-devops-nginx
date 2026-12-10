# Script de test de la repartition de charge et du failover.
# Usage : .\scripts\test_load_balancing.ps1 [-Count 20]

param(
    [int]$Count = 20,
    [string]$BaseUrl = "http://localhost:8089"
)

$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "=============================================" -ForegroundColor Cyan
Write-Host " TEST DE REPARTITION DE CHARGE" -ForegroundColor Cyan
Write-Host " $Count requetes sur $BaseUrl/api/whoami" -ForegroundColor Cyan
Write-Host "=============================================" -ForegroundColor Cyan
Write-Host ""

$hits = @{}
$errors = 0

for ($i = 1; $i -le $Count; $i++) {
    try {
        $r = Invoke-WebRequest -Uri "$BaseUrl/api/whoami" -UseBasicParsing -TimeoutSec 10
        $j = $r.Content | ConvertFrom-Json
        $inst = $j.instance
        if (-not $hits.ContainsKey($inst)) { $hits[$inst] = 0 }
        $hits[$inst]++
        Write-Host ("{0,3}  instance={1,-6} upstream={2}" -f $i, $inst, $r.Headers['X-Upstream-Addr'])
    }
    catch {
        $errors++
        Write-Host ("{0,3}  ERREUR : {1}" -f $i, $_.Exception.Message) -ForegroundColor Red
    }
    Start-Sleep -Milliseconds 100
}

Write-Host ""
Write-Host "---------------------------------------------" -ForegroundColor Cyan
Write-Host " REPARTITION" -ForegroundColor Cyan
Write-Host "---------------------------------------------" -ForegroundColor Cyan
foreach ($k in $hits.Keys | Sort-Object) {
    $pct = [math]::Round(($hits[$k] / $Count) * 100, 1)
    Write-Host ("  {0,-6} : {1,3} requetes ({2}%)" -f $k, $hits[$k], $pct)
}
Write-Host ("  erreurs : {0}" -f $errors)
Write-Host ""

if ($hits.Count -ge 2 -and $errors -eq 0) {
    Write-Host "RESULTAT : repartition effective sur $($hits.Count) instances, 0 erreur." -ForegroundColor Green
} elseif ($hits.Count -lt 2) {
    Write-Host "RESULTAT : une seule instance a repondu. Verifier que api1 et api2 tournent." -ForegroundColor Yellow
} else {
    Write-Host "RESULTAT : $errors erreurs detectees." -ForegroundColor Red
}
Write-Host ""
