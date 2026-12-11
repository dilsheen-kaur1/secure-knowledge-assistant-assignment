# Run the API and MCP server on this PC, on the same ports as docker compose.
# Use this when Docker Desktop cannot start because firmware virtualization is off.
# Does not print environment values.

param(
    [switch]$Stop
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$state = Join-Path $env:TEMP "secure-knowledge"
$pidFile = Join-Path $state "services.pid"

function Stop-LocalServices {
    if (-not (Test-Path $pidFile)) {
        Write-Output "No local services were started by this script."
        return
    }
    foreach ($line in Get-Content $pidFile) {
        $id = $line.Trim()
        if ($id -match "^\d+$") {
            Stop-Process -Id ([int]$id) -ErrorAction SilentlyContinue
        }
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
    Write-Output "Stopped local API and MCP processes."
}

if ($Stop) {
    Stop-LocalServices
    exit 0
}

if (-not (Test-Path $python)) {
    throw "Missing $python. Create the project virtual environment before starting."
}

$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile) {
        $trimmed = $line.Trim()
        if ($trimmed.Length -eq 0 -or $trimmed.StartsWith("#") -or -not $trimmed.Contains("=")) {
            continue
        }
        $name, $value = $trimmed.Split("=", 2)
        $name = $name.Trim()
        $value = $value.Trim().Trim('"').Trim("'")
        if ($name.Length -eq 0) {
            continue
        }
        if (-not (Test-Path "Env:$name") -or [string]::IsNullOrEmpty((Get-Item "Env:$name").Value)) {
            Set-Item -Path "Env:$name" -Value $value
        }
    }
}

if ([string]::IsNullOrEmpty($env:API_KEYS)) {
    $env:API_KEYS = "hr_key:hr,finance_key:finance,general_key:general,revoked_key:revoked"
}
if ([string]::IsNullOrEmpty($env:API_KEY)) {
    $env:API_KEY = "general_key"
}
$env:MCP_TRANSPORT = "streamable-http"
$env:MCP_HOST = "127.0.0.1"
$env:MCP_PORT = "8001"

foreach ($port in 8000, 8001) {
    $busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($busy) {
        throw "Port $port is already in use. Stop that process, or run scripts\run_local.ps1 -Stop if this script started it."
    }
}

New-Item -ItemType Directory -Force -Path $state | Out-Null
$api = Start-Process -FilePath $python `
    -ArgumentList @("-m", "uvicorn", "src.api:app", "--host", "127.0.0.1", "--port", "8000") `
    -WorkingDirectory $root -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $state "api.out.log") `
    -RedirectStandardError (Join-Path $state "api.err.log")
$mcp = Start-Process -FilePath $python `
    -ArgumentList @("-m", "src.mcp_server") `
    -WorkingDirectory $root -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $state "mcp.out.log") `
    -RedirectStandardError (Join-Path $state "mcp.err.log")
Set-Content -Path $pidFile -Value @($api.Id, $mcp.Id) -Encoding ascii

Write-Output "API http://127.0.0.1:8000  pid $($api.Id)"
Write-Output "MCP http://127.0.0.1:8001/mcp  pid $($mcp.Id)"
Write-Output "Stop with: powershell -File scripts\run_local.ps1 -Stop"
