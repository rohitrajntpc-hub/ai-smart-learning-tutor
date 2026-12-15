param([string]$Python = 'python', [switch]$NoDocker, [switch]$PrepareOnly)
. "$PSScriptRoot\common.ps1"

foreach ($tool in @($Python, 'node', 'npm.cmd', 'git')) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Required tool missing: $tool" }
}
Invoke-Checked { & $Python -c 'import sys; sys.exit(sys.version_info < (3, 12))' } 'Install CPython 3.12 or newer'
$nodeVersion = & node --version
if ($LASTEXITCODE -ne 0 -or $nodeVersion -notmatch '^v(\d+)\.(\d+)\.\d+$') {
    throw 'Could not read the Node.js version. Run node --version to check the installation.'
}
$nodeMajor = [int]$Matches[1]
$nodeMinor = [int]$Matches[2]
if (-not (($nodeMajor -eq 20 -and $nodeMinor -ge 19) -or
          ($nodeMajor -eq 22 -and $nodeMinor -ge 12) -or $nodeMajor -ge 24)) {
    throw "Node.js $nodeVersion is unsupported. Install a supported Node.js LTS release, preferably Node 24."
}

if (-not (Test-Path -LiteralPath $VenvPython)) {
    Invoke-Checked { & $Python -m venv (Join-Path $Backend '.venv') } 'Virtual environment creation failed'
}
if (-not (Test-Path -LiteralPath $EnvFile)) {
    $template = Get-Content -Raw -LiteralPath (Join-Path $Root '.env.example')
    $dbPassword = & $VenvPython -c 'import secrets; print(secrets.token_urlsafe(32))'
    $jwtSecret = & $VenvPython -c 'import secrets; print(secrets.token_urlsafe(48))'
    $template = $template.Replace('POSTGRES_PASSWORD=generate-on-setup', "POSTGRES_PASSWORD=$dbPassword")
    $template = $template.Replace('JWT_SECRET=generate-on-setup', "JWT_SECRET=$jwtSecret")
    [IO.File]::WriteAllText($EnvFile, $template)
}
foreach ($directory in @('storage\uploads', 'logs')) {
    New-Item -ItemType Directory -Force (Join-Path $Backend $directory) | Out-Null
}
Invoke-Checked { & $VenvPython -m pip install -r (Join-Path $Backend 'requirements-dev.txt') } 'Python dependency installation failed'
Push-Location $Frontend
try {
    Invoke-Checked { npm.cmd ci } 'Frontend dependency installation failed. If npm reports a locked file, stop the development servers and rerun setup'
}
finally { Pop-Location }

if ($PrepareOnly) {
    Write-Host 'Dependencies and .env are ready. Run setup again to migrate the database.'
    return
}
if ($NoDocker) {
    Push-Location $Backend
    try {
        Invoke-Checked { & $VenvPython -c 'from app.core.config import settings; import sys; sys.exit(not (settings.database_url and settings.database_url.get_secret_value()))' } 'Set DATABASE_URL in .env for Supabase'
    }
    finally { Pop-Location }
}
else {
    Start-LocalDatabase
}
Push-Location $Backend
try {
    Invoke-Checked { & $VenvPython -m alembic upgrade head } 'Database migration failed'
}
finally { Pop-Location }
Write-Host 'Setup complete. Run .\scripts\run-dev.ps1.'
