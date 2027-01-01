<#
.SYNOPSIS
    Local development launcher for ezmemory.

.DESCRIPTION
    One entry point for running the app on this machine: syncs dependencies with
    uv, applies migrations, and starts the dev server on http://localhost:8888.

    By default this runs against db.sqlite3 — the real local data. Use `sandbox`
    to work against a throwaway copy instead (.sandbox/db.sqlite3), which is the
    right mode for anything experimental or destructive.

.EXAMPLE
    .\run.ps1
    Sync, migrate, and serve on http://localhost:8888.

.EXAMPLE
    .\run.ps1 sandbox -Open
    Serve a disposable copy of the database and open a browser.

.EXAMPLE
    .\run.ps1 test
    Run the Django test suite (always on its own temporary database).
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('start', 'sandbox', 'test', 'seed', 'migrate', 'makemigrations',
                 'shell', 'check', 'backup', 'static', 'help')]
    [string]$Command = 'start',

    # Extra arguments passed through to manage.py (e.g. `.\run.ps1 test notes`).
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest,

    [int]$Port = 8888,

    # Bind 0.0.0.0 so phones and other machines on the LAN can reach the site.
    [switch]$Network,

    # Open the site in the default browser once the server is up.
    [switch]$Open,

    # Skip `uv sync` — faster restarts when dependencies haven't changed.
    [switch]$NoSync,

    # Skip the migrate step before serving.
    [switch]$NoMigrate
)

$ErrorActionPreference = 'Stop'
$AppDir = $PSScriptRoot
# Splatting $null passes an empty argument, which manage.py reads as a bad app label.
$Rest = @($Rest | Where-Object { $_ })
$SandboxDb = Join-Path $AppDir '.sandbox\db.sqlite3'

function Write-Step { param([string]$Text) Write-Host "==> $Text" -ForegroundColor Cyan }
function Write-Note { param([string]$Text) Write-Host "    $Text" -ForegroundColor DarkGray }
function Write-Warn { param([string]$Text) Write-Host "!!  $Text" -ForegroundColor Yellow }

# --- Python runner -----------------------------------------------------------
# uv is the supported toolchain; the venv is a fallback for machines without it.
$UvCommand = Get-Command uv -ErrorAction SilentlyContinue
$Uv = if ($UvCommand) { $UvCommand.Source } else { $null }
$VenvPython = Join-Path $AppDir '.venv\Scripts\python.exe'

if (-not $Uv -and -not (Test-Path $VenvPython)) {
    Write-Warn "Neither uv nor .venv\Scripts\python.exe found."
    Write-Note "Install uv: https://docs.astral.sh/uv/getting-started/installation/"
    exit 1
}

function Invoke-Manage {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ManageArgs)

    $manage = Join-Path $AppDir 'manage.py'
    if ($Uv) {
        & $Uv run --project $AppDir python $manage @ManageArgs
    } else {
        & $VenvPython $manage @ManageArgs
    }
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

function Sync-Dependencies {
    if ($NoSync) { return }
    if (-not $Uv) {
        Write-Note "uv not installed — using the existing .venv as-is."
        return
    }
    Write-Step "Syncing dependencies (uv sync)"
    & $Uv sync --project $AppDir
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

function Use-SandboxDatabase {
    # A copy of the live database, safe to break. Deleted and re-copied on every
    # `sandbox` run so each session starts from the current real data.
    $sandboxDir = Split-Path $SandboxDb -Parent
    New-Item -ItemType Directory -Force -Path $sandboxDir | Out-Null

    $liveDb = Join-Path $AppDir 'db.sqlite3'
    if (Test-Path $liveDb) {
        Write-Step "Copying db.sqlite3 -> .sandbox\db.sqlite3"
        # -journal/-wal siblings are left behind on purpose: SQLite rebuilds them.
        Copy-Item $liveDb $SandboxDb -Force
    } else {
        Write-Step "No db.sqlite3 yet — the sandbox starts empty"
        Remove-Item $SandboxDb -Force -ErrorAction SilentlyContinue
    }

    $env:EZMEMORY_DB_PATH = $SandboxDb
    Write-Note "EZMEMORY_DB_PATH=$SandboxDb"
}

function Start-Server {
    param([switch]$SkipMigrate)

    if (-not $NoMigrate -and -not $SkipMigrate) {
        Write-Step "Applying migrations"
        Invoke-Manage migrate --noinput
    }

    $bindHost = if ($Network) { '0.0.0.0' } else { '127.0.0.1' }
    $url = "http://localhost:$Port"

    Write-Step "Starting dev server on $url"
    if ($Network) {
        $lan = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
                Where-Object { $_.IPAddress -notlike '127.*' -and $_.PrefixOrigin -ne 'WellKnown' } |
                Select-Object -First 1).IPAddress
        if ($lan) { Write-Note "On this network: http://${lan}:$Port" }
    }
    Write-Note 'Sign in as sethcstenzel  (run ".\run.ps1 seed" if that account is missing)'
    Write-Note "Ctrl+C to stop."

    if ($Open) { Start-Process $url }

    Invoke-Manage runserver "${bindHost}:$Port" @Rest
}

function Show-Help {
    Write-Host ""
    Write-Host "ezmemory local launcher" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "  Usage: .\run.ps1 [command] [options]" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "  Commands:" -ForegroundColor Yellow
    Write-Host "    start           Sync, migrate, and serve on http://localhost:8888  (default)"
    Write-Host "    sandbox         Same, but against a throwaway copy of the database"
    Write-Host "    test            Run the test suite (Django builds its own temp database)"
    Write-Host "    seed            Create the default user, welcome notes, tutorials, blog"
    Write-Host "    migrate         Apply migrations"
    Write-Host "    makemigrations  Generate migrations for model changes"
    Write-Host "    shell           Django shell"
    Write-Host "    check           django check, plus a check for unmade migrations"
    Write-Host "    backup          Snapshot db.sqlite3 into backups/"
    Write-Host "    static          collectstatic into staticfiles/"
    Write-Host "    help            This message"
    Write-Host ""
    Write-Host "  Options:" -ForegroundColor Yellow
    Write-Host "    -Port <n>       Serve on a different port (default 8888)"
    Write-Host "    -Network        Bind 0.0.0.0 so other devices on the LAN can connect"
    Write-Host "    -Open           Open the site in a browser"
    Write-Host "    -NoSync         Skip uv sync"
    Write-Host "    -NoMigrate      Skip migrate before serving"
    Write-Host ""
    Write-Host "  Examples:" -ForegroundColor Yellow
    Write-Host "    .\run.ps1"
    Write-Host "    .\run.ps1 sandbox -Open"
    Write-Host "    .\run.ps1 test flashcards"
    Write-Host "    .\run.ps1 -Network -Port 9000"
    Write-Host ""
    Write-Host "  db.sqlite3 holds real data. 'sandbox' runs off a copy of it — use that" -ForegroundColor DarkGray
    Write-Host "  when experimenting." -ForegroundColor DarkGray
    Write-Host ""
}

switch ($Command) {
    'help' { Show-Help }

    'start' {
        Sync-Dependencies
        Start-Server
    }

    'sandbox' {
        Sync-Dependencies
        Use-SandboxDatabase
        Write-Step "Migrating and seeding the sandbox"
        Invoke-Manage migrate --noinput
        Invoke-Manage seed
        Start-Server -SkipMigrate
    }

    'test' {
        Sync-Dependencies
        Write-Step "Running tests"
        Invoke-Manage test @Rest
        Write-Host "All tests passed." -ForegroundColor Green
    }

    'seed'           { Sync-Dependencies; Write-Step "Seeding"; Invoke-Manage seed @Rest }
    'migrate'        { Sync-Dependencies; Write-Step "Migrating"; Invoke-Manage migrate --noinput @Rest }
    'makemigrations' { Sync-Dependencies; Invoke-Manage makemigrations @Rest }
    'shell'          { Invoke-Manage shell @Rest }
    'backup'         { Write-Step "Backing up db.sqlite3"; Invoke-Manage backupdb @Rest }
    'static'         { Write-Step "Collecting static files"; Invoke-Manage collectstatic --noinput @Rest }

    'check' {
        Write-Step "django check"
        Invoke-Manage check @Rest
        Write-Step "Checking for unmade migrations"
        Invoke-Manage makemigrations --check --dry-run
        Write-Host "Checks passed." -ForegroundColor Green
    }
}
