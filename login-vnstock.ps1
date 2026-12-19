# Run this yourself in PowerShell. Enter the key only at the hidden CLI prompt.
# The assistant has not executed this script or entered any API key.
. (Join-Path $PSScriptRoot 'runtime.ps1')
$vnstockCli = Join-Path $PSScriptRoot '.venv\Scripts\vnstock.exe'
if (-not (Test-Path -LiteralPath $vnstockCli)) {
    throw 'Vnstock CLI chua duoc cai trong moi truong du an.'
}
& $vnstockCli login
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output 'Da ket thuc lenh dang nhap. Khong gui API key vao chat.'
