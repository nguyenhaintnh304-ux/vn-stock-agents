# Run yourself in PowerShell. Enter the API key only at the hidden official CLI prompt.
# Market-data Tier 1 does not need the API Secret. Never paste either value into this file.
. (Join-Path $PSScriptRoot 'runtime.ps1')
$vnstockCli = Join-Path $PSScriptRoot '.venv\Scripts\vnstock.exe'
if (-not (Test-Path -LiteralPath $vnstockCli)) {
    throw 'Vnstock CLI chua duoc cai trong moi truong du an.'
}
Write-Output 'Nguon: FHSC / Finhay. Chi nhap API key, KHONG nhap Secret key.'
Write-Output 'Key duoc nhap an va luu vao Windows keyring boi CLI chinh thuc.'
& $vnstockCli keys set fhsc
if ($LASTEXITCODE -ne 0) {
    Write-Output 'Buoc luu/kiem tra key chua thanh cong. Chi gui thong bao loi da che thong tin nhay cam.'
    exit $LASTEXITCODE
}
Write-Output 'Dang thu doc du lieu FPT; khong doc tai khoan va khong dat lenh.'
& (Join-Path $PSScriptRoot '.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'check_vnstock_access.py')
exit $LASTEXITCODE
