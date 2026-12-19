param([switch]$NoBrowser, [switch]$NoDialogs)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'runtime.ps1')
$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$ollamaExe = Join-Path (Split-Path $PSScriptRoot -Parent) '.tools\ollama\ollama.exe'
$logRoot = Join-Path $PSScriptRoot 'logs'
New-Item -ItemType Directory -Path $logRoot -Force | Out-Null
$runTag = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$launchLog = Join-Path $logRoot 'launcher.log'
$lock = New-Object System.Threading.Mutex($false, 'Local\VNStockAgentsLauncher8501')
$locked = $false

function Get-UiHealth {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8501/_stcore/health' -TimeoutSec 2
        return $response.StatusCode -eq 200 -and $response.Content.Trim() -eq 'ok'
    } catch { return $false }
}

function Get-OllamaModels {
    try { return Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2 }
    catch { return $null }
}

try {
    $locked = $lock.WaitOne(0)
    if (-not $locked) { exit 0 }
    if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Khong tim thay Python cua du an. Can khoi phuc moi truong .venv.' }
    $models = Get-OllamaModels
    if ($null -eq $models -and (Test-Path -LiteralPath $ollamaExe)) {
        $ollamaProcess = Start-Process -FilePath $ollamaExe -ArgumentList 'serve' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logRoot "ollama-$runTag.stdout.log") -RedirectStandardError (Join-Path $logRoot "ollama-$runTag.stderr.log")
        $deadline = (Get-Date).AddSeconds(20)
        do {
            Start-Sleep -Milliseconds 500
            $models = Get-OllamaModels
        } while ($null -eq $models -and -not $ollamaProcess.HasExited -and (Get-Date) -lt $deadline)
    }
    # Data screens remain useful even if the local AI/model is unavailable.
    if ($null -eq $models) {
        Add-Content -LiteralPath $launchLog -Value "$(Get-Date -Format s) AI unavailable; opening data interface only."
    } elseif (@($models.models | Where-Object { $_.name -eq $env:OLLAMA_MODEL }).Count -eq 0) {
        Add-Content -LiteralPath $launchLog -Value "$(Get-Date -Format s) Required AI model missing; no automatic download."
    }
    if (-not (Get-UiHealth)) {
        $appPath = Join-Path $PSScriptRoot 'app.py'
        $uiProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m','streamlit','run',('"' + $appPath + '"'),'--server.address','127.0.0.1','--server.port','8501','--server.headless','true' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logRoot "streamlit-$runTag.stdout.log") -RedirectStandardError (Join-Path $logRoot "streamlit-$runTag.stderr.log")
        $deadline = (Get-Date).AddSeconds(30)
        do {
            Start-Sleep -Milliseconds 500
            $healthy = Get-UiHealth
        } while (-not $healthy -and -not $uiProcess.HasExited -and (Get-Date) -lt $deadline)
        if (-not $healthy) { throw 'Khong mo duoc giao dien. Cong 8501 co the dang duoc ung dung khac su dung. Xem logs trong thu muc du an; khong tu dong tat ung dung khac.' }
    }
    Add-Content -LiteralPath $launchLog -Value "$(Get-Date -Format s) UI ready at http://127.0.0.1:8501; reuses an existing healthy Streamlit instance on this port."
    if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:8501/' }
    Write-Output 'READY http://127.0.0.1:8501/'
} catch {
    $message = $_.Exception.Message
    Add-Content -LiteralPath $launchLog -Value "$(Get-Date -Format s) ERROR $message"
    if (-not $NoDialogs) {
        $popup = New-Object -ComObject WScript.Shell
        $null = $popup.Popup("Khong khoi dong duoc ung dung. $message", 0, 'VN Stock Agents', 16)
    }
    Write-Error $message
    exit 1
} finally {
    if ($locked) { $lock.ReleaseMutex() }
    $lock.Dispose()
}
