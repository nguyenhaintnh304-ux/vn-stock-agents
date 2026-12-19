. (Join-Path $PSScriptRoot 'runtime.ps1')
$ollamaExe = Join-Path (Split-Path $PSScriptRoot -Parent) '.tools\ollama\ollama.exe'
if (-not (Test-Path -LiteralPath $ollamaExe)) {
    throw 'Chua cai Ollama vao thu muc .tools\ollama.'
}
try {
    $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3
    Write-Output 'Ollama dang chay tai http://127.0.0.1:11434'
    exit 0
} catch {
    & $ollamaExe serve
}
