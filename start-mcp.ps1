. (Join-Path $PSScriptRoot 'runtime.ps1')
& (Join-Path $PSScriptRoot '.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'server.py')
