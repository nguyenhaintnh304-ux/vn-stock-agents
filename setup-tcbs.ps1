# User runs this in their own terminal. Never place the key or OTP in this file.
. (Join-Path $PSScriptRoot 'runtime.ps1')
$vnstockCli = Join-Path $PSScriptRoot '.venv\Scripts\vnstock.exe'
Write-Output 'Nhap API key cua TCBS iFlash, khong phai key tai khoan Vnstock.'
Write-Output 'Nhap key/OTP truc tiep o loi nhac an. Khong gui vao chat.'
& $vnstockCli keys set tcbs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output 'Da ket thuc buoc luu key. Neu chua mo phien OTP, chay .\auth-tcbs.ps1.'
