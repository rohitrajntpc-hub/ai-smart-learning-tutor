$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$VenvPython = Join-Path $Backend '.venv\Scripts\python.exe'
$EnvFile = Join-Path $Root '.env'

function Invoke-Checked {
    param([scriptblock]$Command, [string]$Failure)
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$Failure (exit code $LASTEXITCODE)." }
}

function Start-LocalDatabase {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker Desktop is required for the local database. Use -NoDocker with Supabase.'
    }
    Invoke-Checked { docker compose version } 'Docker Compose is unavailable'
    Invoke-Checked { docker info --format '{{.ServerVersion}}' } 'Start Docker Desktop and wait for the Linux engine'
    New-Item -ItemType Directory -Force (Join-Path $Root 'data\postgres') | Out-Null
    Invoke-Checked {
        docker compose --project-directory $Root --env-file $EnvFile up -d --wait
    } 'PostgreSQL or Mailpit could not start'
}
