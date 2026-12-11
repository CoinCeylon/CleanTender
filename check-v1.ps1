# Local acceptance gate: no database migration, wallet reset or blockchain write.
# Use before starting services. Chain rehearsal is separate.
param([switch]$SkipBuild)
$ErrorActionPreference='Stop'
$Root=$PSScriptRoot
$Python="$Root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw 'Activate/install the backend virtual environment first.' }
function Check([scriptblock]$cmd) { & $cmd; if ($LASTEXITCODE -ne 0) { throw "Check failed ($LASTEXITCODE)" } }
Check { & $Python "$Root/tests/run-offline.py" }
Push-Location "$Root\frontend"
try {
    Check { node --test tests/*.test.cjs }
    if (-not $SkipBuild) { Check { npm.cmd run build }; Check { npx.cmd --no-install tsc --noEmit } }
} finally { Pop-Location }
Push-Location "$Root\blockchain"
try { Check { npm.cmd test }; Check { node --test scripts/open-journal-guard.test.mjs } } finally { Pop-Location }
Write-Host 'Offline checks passed. Live browser, migration, and blockchain acceptance remain separate.' -ForegroundColor Green
