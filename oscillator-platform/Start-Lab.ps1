$ErrorActionPreference = 'Stop'
$baseUrl='http://127.0.0.1:18514'
function Test-SpringMonitoring {
    $board = Invoke-RestMethod -Uri 'http://127.0.0.1:18515/api/dashboards/uid/spring-ops' -TimeoutSec 3
    if ($board.dashboard.panels.Count -lt 10) { return $false }
    foreach ($url in @('http://127.0.0.1:18516/-/ready','http://127.0.0.1:18517/ready','http://127.0.0.1:18518/-/ready')) {
        $null = Invoke-RestMethod -Uri $url -TimeoutSec 2
    }
    Write-Host 'Monitoring is ready at http://127.0.0.1:18515/d/spring-ops/spring-lab'
    Write-Host 'Local issues are at http://127.0.0.1:18517/'
    return $true
}
try {
    $existing = Invoke-RestMethod -Uri "$baseUrl/ready" -TimeoutSec 2
    if ($existing.sha256 -eq 'f336c229d886bb0f284c1c09951f7bd678f52d1a5038a37e93d0c847fbde3794' -and (Test-SpringMonitoring)) {
        Write-Output "Spring Lab is already running at $baseUrl"
        return
    }
} catch {}
$process = Start-Process -FilePath wsl.exe -ArgumentList @('-d','Ubuntu','--','bash','scripts/labctl.sh','start') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput "$PSScriptRoot/start.log" -RedirectStandardError "$PSScriptRoot/start-errors.log"
for ($i=0; $i -lt 150; $i++) {
    try {
        $record = Invoke-RestMethod -Uri "$baseUrl/ready" -TimeoutSec 2
        if ($record.sha256 -eq 'f336c229d886bb0f284c1c09951f7bd678f52d1a5038a37e93d0c847fbde3794' -and (Test-SpringMonitoring)) {
            Write-Output "Spring Lab is ready at $baseUrl"
            return
        }
    } catch {}
    if ($process.HasExited -and $process.ExitCode -ne 0) {break}
    Start-Sleep -Seconds 2
}
throw 'The lab did not start. Inspect start.log and start-errors.log in this folder.'
