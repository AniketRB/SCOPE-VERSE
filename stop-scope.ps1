$runDir = Join-Path $PSScriptRoot '.run'
foreach ($name in @('django', 'vite')) {
    $pidFile = Join-Path $runDir "$name.pid"
    if (Test-Path -LiteralPath $pidFile) {
        $processId = [int](Get-Content -LiteralPath $pidFile -Raw)
        Stop-Process -Id $processId -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $pidFile -Force
    }
}
Write-Output 'SCOPE services stopped.'
