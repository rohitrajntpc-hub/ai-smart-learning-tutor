param([switch]$NoDocker)
. "$PSScriptRoot\common.ps1"

if (-not ((Test-Path -LiteralPath $VenvPython) -and (Test-Path -LiteralPath $EnvFile))) {
    throw 'Run setup-windows.ps1 first.'
}
if (-not $NoDocker) { Start-LocalDatabase }
Push-Location $Backend
try {
    Invoke-Checked { & $VenvPython -m app.dev_run } 'Development server stopped with an error'
}
finally { Pop-Location }
