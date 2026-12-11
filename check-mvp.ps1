# Non-spending acceptance gate. Run after setting up WSL and the new database/wallets.
# Stops on the first failed command. No contracts are deployed or funded here.
param([switch]$Demo,[string]$Distro='Ubuntu',[string]$MidnightDir='~/cleantender/midnight-hello')
$ErrorActionPreference = 'Stop'
$Root=$PSScriptRoot
$Python="$Root\backend\.venv\Scripts\python.exe"
if ($Demo) { $env:APP_ENV='development'; $env:ENABLE_DEMO_ACCOUNTS='true' }
function Check([scriptblock]$Command) { & $Command; if ($LASTEXITCODE -ne 0) { throw "Check failed (exit $LASTEXITCODE). Fix the error above and rerun." } }
Push-Location "$Root\blockchain\escrow-v2"
try { if (Get-Command aiken -ErrorAction SilentlyContinue) { Check { aiken check }; if (-not (Test-Path 'plutus.json')) { Check { aiken build } } } } finally { Pop-Location }
Push-Location "$Root\backend"
try { Check { & $Python apply_migrations.py }; Check { & $Python doctor.py } } finally { Pop-Location }
Push-Location "$Root\blockchain\scripts"
try { Check { node --experimental-wasm-modules wallet-status.mjs --check } } finally { Pop-Location }
# Only simple relative or absolute WSL directory names; never interpolate a shell fragment.
if ($MidnightDir -notmatch '^(~/|/)[A-Za-z0-9_./-]+$') { throw 'Use a WSL path without spaces, e.g. ~/cleantender/midnight-hello.' }
Check { wsl -d $Distro -- bash -ic "cd $MidnightDir && yarn compile && yarn env:up && yarn wait:dust && yarn test:unit" }
Push-Location "$Root\frontend"
try { Check { npm.cmd run build } } finally { Pop-Location }
Write-Host 'Preflight passed. Run the live acceptance checklist in README.md; this did not submit any transactions.' -ForegroundColor Green
