Push-Location -LiteralPath $PSScriptRoot
try {
    wsl.exe -d Ubuntu -- bash scripts/labctl.sh stop
    if ($LASTEXITCODE -ne 0) {throw 'Check the lab status in Ubuntu.'}
} finally {
    Pop-Location
}
