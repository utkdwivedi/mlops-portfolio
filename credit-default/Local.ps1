param(
    [ValidateSet('report','score','test','replay','rebuild-report')]
    [string]$Task='report'
)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($Task -eq 'report') {
        Invoke-Item -LiteralPath (Join-Path $PSScriptRoot 'Credit-study.html')
        return
    }
    $python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        $python = Join-Path $PSScriptRoot '../../work/c5/Scripts/python.exe'
    }
    if (-not (Test-Path -LiteralPath $python)) {
        throw 'Python environment missing. See the fresh installation instructions in README.md.'
    }
    switch ($Task) {
        'score' { & $python src/score.py }
        'test' { & $python -m pytest }
        'replay' { & $python src/replay.py }
        'rebuild-report' { & $python src/report.py }
    }
    if ($LASTEXITCODE -ne 0) { throw "Task $Task failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}
