# Day-to-day commands. ASCII only: Windows PowerShell 5.1 reads a file without BOM as ANSI.
#
#   run.ps1 up                      start the web and the engines
#   run.ps1 logs [service]          follow the logs
#   run.ps1 backup                  data\backup\lab-<time>.tar  (safe while running)
#   run.ps1 restore <file.tar>      replace the database with a backup (backs up the current one first)
#   run.ps1 bench <command...>      run inside the bench container, e.g. run.ps1 bench python analyze.py
#
# If scripts are blocked: powershell -ExecutionPolicy Bypass -File .\run.ps1 backup
# No param() block on purpose: with one, an argument such as -c would bind to a parameter name.

$command = $args[0]
$rest = @($args | Select-Object -Skip 1)
$backupDir = Join-Path $PSScriptRoot 'data\backup'
Push-Location $PSScriptRoot

function Invoke-Compose {
    docker compose @args
    if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
}

function Invoke-Backup {
    New-Item -ItemType Directory -Force $backupDir | Out-Null
    docker compose run --rm --no-deps -v "${backupDir}:/backup" web python backup.py save /backup
}

switch ($command) {
    'up' { Invoke-Compose up -d }
    'logs' { docker compose logs -f --tail 100 @rest }
    'backup' {
        Invoke-Backup
        if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
    }
    'restore' {
        if (-not $rest -or -not (Test-Path -LiteralPath $rest[0] -PathType Leaf)) {
            Write-Host 'usage: run.ps1 restore <file.tar>'; Pop-Location; exit 1
        }
        $file = Get-Item -LiteralPath (Resolve-Path -LiteralPath $rest[0]).Path
        Write-Host "This replaces the current database with $($file.Name). The current one is backed up first."
        if ((Read-Host 'Type RESTORE to continue') -cne 'RESTORE') { Write-Host 'cancelled'; Pop-Location; exit 1 }
        Invoke-Compose stop web
        Invoke-Backup
        if ($LASTEXITCODE -ne 0) { Write-Warning 'The current database could not be backed up; it stays in the volume as lab.db.replaced.' }
        docker compose run --rm --no-deps -v "$($file.DirectoryName):/restore:ro" web python backup.py restore "/restore/$($file.Name)"
        $failed = $LASTEXITCODE
        Invoke-Compose up -d --no-deps web    # start the web again even when the restore was refused
        if ($failed -ne 0) { Pop-Location; exit $failed }
    }
    'bench' { Invoke-Compose --profile bench run --rm bench @rest }
    default {
        Get-Content $PSCommandPath | Select-Object -First 9
        Pop-Location; exit 1
    }
}
Pop-Location
