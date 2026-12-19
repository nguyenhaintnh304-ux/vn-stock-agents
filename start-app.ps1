. (Join-Path $PSScriptRoot 'runtime.ps1')
$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$ollamaExe = Join-Path (Split-Path $PSScriptRoot -Parent) '.tools\ollama\ollama.exe'
try {
    $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3
} catch {
    if (-not (Test-Path -LiteralPath $ollamaExe)) { throw 'Chua thay Ollama da cai tren o D.' }
    New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot 'logs') -Force | Out-Null
    Start-Process -FilePath $ollamaExe -ArgumentList 'serve' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $PSScriptRoot 'logs\ollama-app.stdout.log') -RedirectStandardError (Join-Path $PSScriptRoot 'logs\ollama-app.stderr.log') | Out-Null
}
Write-Output 'Mo trinh duyet tai http://127.0.0.1:8501. Giu terminal nay mo; Ctrl+C de dung giao dien.'
& $pythonExe -m streamlit run (Join-Path $PSScriptRoot 'app.py') --server.address 127.0.0.1 --server.port 8501 --server.headless true
exit $LASTEXITCODE
