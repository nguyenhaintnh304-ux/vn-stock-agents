# User opens a TCBS market-data session by entering their own Smart OTP.
. (Join-Path $PSScriptRoot 'runtime.ps1')
$vnstockCli = Join-Path $PSScriptRoot '.venv\Scripts\vnstock.exe'
& $vnstockCli auth tcbs
exit $LASTEXITCODE
