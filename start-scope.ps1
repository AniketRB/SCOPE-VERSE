$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $root '.venv\Scripts\python.exe'
$node = (Get-Command node.exe -ErrorAction Stop).Source
$vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
$viteLockDir = Join-Path $frontend 'node_modules\.vite\lock'
$runDir = Join-Path $root '.run'

function Test-ScopeBackend {
    try { return (Invoke-RestMethod 'http://127.0.0.1:8000/api/health/' -TimeoutSec 2).ok -eq $true }
    catch { return $false }
}

if (-not (Test-Path -LiteralPath $python)) { throw 'Python environment missing. Create .venv and install backend/requirements.txt first.' }
if (-not (Test-Path -LiteralPath $vite)) { throw 'Frontend dependencies missing. Run npm install in the frontend folder first.' }
New-Item -ItemType Directory -Path $runDir -Force | Out-Null
foreach ($name in @('django', 'vite')) {
    $pidFile = Join-Path $runDir "$name.pid"
    if (Test-Path -LiteralPath $pidFile) {
        $oldProcess = Get-Process -Id ([int](Get-Content -LiteralPath $pidFile -Raw)) -ErrorAction SilentlyContinue
        if (-not $oldProcess) { Remove-Item -LiteralPath $pidFile -Force }
    }
}

# Reuse an existing Vite dev server for this exact frontend instead of triggering Vite's duplicate-process lock.
$viteUrl = $null
$viteProcess = $null
$viteRecords = @()
if (Test-Path -LiteralPath $viteLockDir) {
    foreach ($lockFile in Get-ChildItem -LiteralPath $viteLockDir -Filter '*.json' -File) {
        try { $record = Get-Content -LiteralPath $lockFile.FullName -Raw | ConvertFrom-Json } catch { continue }
        $recordRoot = ([string]$record.root).Replace('/', '\').TrimEnd('\')
        if (-not [string]::Equals($recordRoot, $frontend.TrimEnd('\'), [StringComparison]::OrdinalIgnoreCase)) { continue }
        $process = Get-Process -Id ([int]$record.pid) -ErrorAction SilentlyContinue
        if ($process) {
            $viteRecords += [pscustomobject]@{ Process = $process; Url = [string]$record.urls.local[0] }
            continue
        }
        Remove-Item -LiteralPath $lockFile.FullName -Force -ErrorAction SilentlyContinue
    }
}
if ($viteRecords.Count) {
    $existingVite = $viteRecords | Sort-Object @{ Expression = { ([uri]$_.Url).Port -ne 5173 } } | Select-Object -First 1
    $viteProcess = $existingVite.Process
    # Avoid IPv6 localhost connection fallback exhausting the short readiness timeout.
    $viteUrl = $existingVite.Url.Replace('localhost', '127.0.0.1')
    Remove-Item -LiteralPath (Join-Path $runDir 'vite.pid') -Force -ErrorAction SilentlyContinue
}

# Reuse an already-listening Django server on the API port, otherwise launch our own.
$djangoListener = Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue | Select-Object -First 1
$django = $null
if (-not (Test-ScopeBackend)) {
    $django = Start-Process -FilePath $python -ArgumentList @('manage.py', 'runserver', '127.0.0.1:8000') -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runDir 'django.log') -RedirectStandardError (Join-Path $runDir 'django-error.log') -PassThru
    $django.Id | Set-Content -LiteralPath (Join-Path $runDir 'django.pid')
} else {
    Remove-Item -LiteralPath (Join-Path $runDir 'django.pid') -Force -ErrorAction SilentlyContinue
}

# If Vite is not already serving this project, start it on a predictable port for VS Code forwarding.
$startedVite = $false
if (-not $viteProcess) {
    # 5173 may already belong to another workspace/service. Probe ports and select the first free one.
    $vitePort = $null
    foreach ($candidatePort in 5173..5183) {
        $probe = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Any, $candidatePort)
        try {
            $probe.Start()
            $vitePort = $candidatePort
            break
        } catch {
            continue
        } finally {
            $probe.Stop()
        }
    }
    if (-not $vitePort) { throw 'No available Vite port found between 5173 and 5183.' }
    $viteProcess = Start-Process -FilePath $node -ArgumentList @($vite, '--host', '0.0.0.0', '--port', "$vitePort", '--strictPort') -WorkingDirectory $frontend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runDir 'vite.log') -RedirectStandardError (Join-Path $runDir 'vite-error.log') -PassThru
    $viteProcess.Id | Set-Content -LiteralPath (Join-Path $runDir 'vite.pid')
    $startedVite = $true
    $viteUrl = "http://127.0.0.1:$vitePort/"
}

$deadline = (Get-Date).AddSeconds(30)
$djangoReady = Test-ScopeBackend
$vitePort = ([uri]$viteUrl).Port
$viteReady = $false
do {
    if (-not $djangoReady) {
        $djangoReady = Test-ScopeBackend
    }
    try { $viteReady = (Invoke-WebRequest $viteUrl -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch { $viteReady = $false }
    if ($djangoReady -and $viteReady) { break }
    Start-Sleep -Seconds 1
} while ((Get-Date) -lt $deadline)

if (-not $djangoReady -or -not $viteReady) {
    Get-Content (Join-Path $runDir 'django.log'), (Join-Path $runDir 'django-error.log'), (Join-Path $runDir 'vite.log'), (Join-Path $runDir 'vite-error.log') -ErrorAction SilentlyContinue
    throw 'SCOPE did not start listening. Review the log files in the .run folder.'
}

Write-Output "SCOPE is running at $viteUrl"
Write-Output "Mission Control: $($viteUrl.TrimEnd('/'))/admin/"
if ($viteUrl -match 'localhost|127\.0\.0\.1') { Write-Output "If this browser is outside the VS Code workspace, forward Vite port $vitePort in the Ports panel and open its forwarded address." }
Write-Output 'Run .\stop-scope.ps1 to stop services started by this script.'
