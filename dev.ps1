# Development commands for Windows. The Makefile offers the same ones on Linux and macOS.
param(
    [Parameter(Position = 0)][string]$Command = "help",
    [Parameter(Position = 1, ValueFromRemainingArguments = $true)][string[]]$Rest
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

function New-Secret {
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([System.BitConverter]::ToString($bytes) -replace "-", "").ToLower()
}

function Initialize-Env {
    if (Test-Path -LiteralPath ".env") { return }
    $lines = Get-Content -LiteralPath ".env.example" | ForEach-Object {
        if ($_ -match "^([A-Z0-9_]+)=change-me$") { "$($Matches[1])=$(New-Secret)" } else { $_ }
    }
    [System.IO.File]::WriteAllLines((Join-Path $PSScriptRoot ".env"), $lines)
    Write-Host "Created .env with random secrets."
}

function Invoke-Checked {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

switch ($Command) {
    "up" {
        Initialize-Env
        Invoke-Checked docker (@("compose", "up", "-d", "--build") + $Rest)
        Write-Host "App: http://localhost:5173   API docs: http://localhost:8000/docs"
    }
    "down" { Invoke-Checked docker @("compose", "down") }
    "restart" { Invoke-Checked docker (@("compose", "restart") + $(if ($Rest) { $Rest } else { @("api", "worker", "worker-blender") })) }
    "logs" { Invoke-Checked docker (@("compose", "logs", "-f", "--tail", "100") + $Rest) }
    "ps" { Invoke-Checked docker @("compose", "ps") }
    "test" { Initialize-Env; Invoke-Checked docker (@("compose", "run", "--rm", "--no-deps", "api", "pytest", "-n", "6") + $Rest) }
    "lint" { Invoke-Checked docker @("compose", "run", "--rm", "--no-deps", "api", "ruff", "check", "--no-cache", ".") }
    "e2e" { Push-Location frontend; try { Invoke-Checked npx (@("playwright", "test") + $Rest) } finally { Pop-Location } }
    "benchmark" { Invoke-Checked docker @("compose", "run", "--rm", "--no-deps", "api", "python", "-m", "scripts.evaluate_benchmarks") }
    "migrate" { Invoke-Checked docker @("compose", "run", "--rm", "migrate") }
    "check-gemini" { Invoke-Checked docker @("compose", "run", "--rm", "--no-deps", "api", "python", "-m", "scripts.check_gemini") }
    default {
        Write-Host @"
Usage: ./dev.ps1 <command>
  up             start everything (creates .env the first time)
  down           stop everything, keep the data
  restart [svc]  restart the API and workers after a code change
  logs [svc]     follow the logs
  ps             show the containers
  test [args]    run the Python tests (start the stack first for the stack tests)
  lint           check the Python code
  e2e            run the browser tests against the running stack
  benchmark      measure recognition and checking on the benchmark plans
  migrate        update the database
  check-gemini   test the Gemini key in .env
"@
    }
}
