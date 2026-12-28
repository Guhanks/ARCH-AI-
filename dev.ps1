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
    param([string]$File = ".env")
    if (Test-Path -LiteralPath $File) { return }
    $lines = Get-Content -LiteralPath "$File.example" | ForEach-Object {
        if ($_ -match "^([A-Z0-9_]+)=change-me$") { "$($Matches[1])=$(New-Secret)" } else { $_ }
    }
    [System.IO.File]::WriteAllLines((Join-Path $PSScriptRoot $File), $lines)
    Write-Host "Created $File with random secrets."
}

function Invoke-Checked {
    param([string]$Exe, [string[]]$Arguments)
    # Docker reports progress on the error stream; that is not a failure. The exit code decides.
    $ErrorActionPreference = "Continue"
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

function Invoke-Production {
    param([string]$Action, [string[]]$More)
    Initialize-Env ".env.prod"
    $stack = @("compose", "-f", "docker-compose.prod.yml", "--env-file", ".env.prod")
    switch ($Action) {
        "up" {
            Invoke-Checked docker ($stack + @("up", "-d", "--build", "--wait") + $More)
            Write-Host "Site: http://$((Get-Content .env.prod | Select-String '^WEB_ADDRESS=(.+)$').Matches[0].Groups[1].Value)"
            Write-Host "Make the first account with: ./dev.ps1 prod user someone@example.com"
        }
        "down" { Invoke-Checked docker ($stack + @("--profile", "monitoring", "down")) }
        "ps" { Invoke-Checked docker ($stack + "ps") }
        "logs" { Invoke-Checked docker ($stack + @("logs", "-f", "--tail", "100") + $More) }
        "user" { Invoke-Checked docker ($stack + @("exec", "api", "python", "-m", "scripts.create_user") + $More) }
        "backup" {
            $target = Join-Path $(if ($More) { $More[0] } else { "backups" }) (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss")
            New-Item -ItemType Directory -Force -Path $target | Out-Null
            # The database first: every file it refers to already exists by then, and files are never changed.
            Invoke-Checked docker ($stack + @("exec", "-T", "db", "sh", "-c", 'pg_dump -U $POSTGRES_USER -Fc -f /tmp/database.dump $POSTGRES_DB && pg_restore --list /tmp/database.dump > /dev/null'))
            Invoke-Checked docker ($stack + @("cp", "db:/tmp/database.dump", "$target/database.dump"))
            Invoke-Checked docker ($stack + @("exec", "-T", "storage", "sh", "-c", 'tar -C /data -cf /tmp/files.tar . && tar -tf /tmp/files.tar > /dev/null'))
            Invoke-Checked docker ($stack + @("cp", "storage:/tmp/files.tar", "$target/files.tar"))
            Invoke-Checked docker ($stack + @("exec", "-T", "db", "rm", "/tmp/database.dump"))
            Invoke-Checked docker ($stack + @("exec", "-T", "storage", "rm", "/tmp/files.tar"))
            Write-Host "Saved in $target. Keep a copy of .env.prod somewhere safe too: it holds the secrets."
        }
        default { Write-Host "Usage: ./dev.ps1 prod up | down | ps | logs [service] | user <email> [--name `"Name`"] | backup [folder]" }
    }
}

switch ($Command) {
    "up" {
        Initialize-Env
        Invoke-Checked docker (@("compose", "up", "-d", "--build", "--wait") + $Rest)
        Write-Host "App: http://localhost:5173   API docs: http://localhost:8000/docs"
    }
    "down" { Invoke-Checked docker @("compose", "down") }
    "restart" { Invoke-Checked docker (@("compose", "restart") + $(if ($Rest) { $Rest } else { @("api", "worker", "worker-blender") })) }
    "logs" { Invoke-Checked docker (@("compose", "logs", "-f", "--tail", "100") + $Rest) }
    "ps" { Invoke-Checked docker @("compose", "ps") }
    "test" { Initialize-Env; Invoke-Checked docker (@("compose", "run", "--rm", "--no-deps", "-e", "API_URL=http://api:8000", "api", "pytest", "-n", "6") + $Rest) }
    "lint" { Invoke-Checked docker @("compose", "run", "--rm", "--no-deps", "api", "ruff", "check", "--no-cache", ".") }
    "e2e" { Push-Location frontend; try { Invoke-Checked npx (@("playwright", "test") + $Rest) } finally { Pop-Location } }
    "benchmark" { Invoke-Checked docker @("compose", "run", "--rm", "--no-deps", "api", "python", "-m", "scripts.evaluate_benchmarks") }
    "migrate" { Invoke-Checked docker @("compose", "run", "--rm", "migrate") }
    "check-gemini" { Invoke-Checked docker @("compose", "run", "--rm", "--no-deps", "api", "python", "-m", "scripts.check_gemini") }
    "sample" { Invoke-Checked docker (@("compose", "run", "--rm", "--no-deps", "api", "python", "-m", "scripts.seed_database") + $Rest) }
    "prod" { Invoke-Production $(if ($Rest) { $Rest[0] } else { "" }) @($Rest | Select-Object -Skip 1) }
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
  sample         add a finished sample project under a new account
  check-gemini   test the Gemini key in .env
  prod <action>  the production stack: up, down, ps, logs, user, backup
"@
    }
}
