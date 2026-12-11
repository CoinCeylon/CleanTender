# Starts the local testnet stack in separate Windows terminals.
param([switch]$Dev,[switch]$Demo,[ValidateSet("demo","test","production")][string]$Profile="demo")
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
if ($Demo) { $Profile = "demo" }
$env:CT_PROFILE = $Profile
$env:APP_ENV = if ($Profile -eq "production") { "production" } else { "development" }
$env:ENABLE_DEMO_ACCOUNTS = if ($Profile -eq "demo") { "true" } else { "false" }
$ApiPort = @{demo=8000;test=8001;production=8002}[$Profile]
$WebPort = @{demo=3000;test=3001;production=3002}[$Profile]
$env:API_URL = "http://localhost:$ApiPort"
$env:NEXT_PUBLIC_API_URL = $env:API_URL
$env:CORS_ORIGINS = "http://localhost:$WebPort,http://127.0.0.1:$WebPort"
if ($Profile -eq "production" -and $Dev) { throw "Use a production build for the production profile (omit -Dev)." }
if ($Profile -eq "demo") { Write-Warning "Demo accounts enabled on loopback only. Never expose this profile publicly." }
Write-Host "Profile: $Profile (web $WebPort / API $ApiPort)"
# Local launcher: do not run two profiles simultaneously on the same checkout / chain runtime.
foreach ($port in @(8000,8001,8002,3000,3001,3002)) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) { throw "Port $port is in use. Stop existing CleanTender processes before switching profiles." }
}
$Python = "$Root\backend\.venv\Scripts\python.exe"

if (-not (Test-Path $Python)) { throw 'Run install-windows.ps1 first.' }
if (-not (Test-Path "$Root\frontend\node_modules\three\package.json") -or -not (Test-Path "$Root\frontend\node_modules\@types\three\package.json")) { throw 'Missing Three.js dependencies. Run: node frontend/install-3d.cjs' }
Push-Location "$Root\backend"
try {
    & $Python apply_migrations.py
    if ($LASTEXITCODE -ne 0) { throw 'Database migration failed.' }
    & $Python doctor.py
    if ($LASTEXITCODE -ne 0) { throw 'Configuration preflight failed. Fix the listed issues.' }
} finally { Pop-Location }
function Start-CtWindow([string]$Folder,[string]$Command) {
    $quoted = $Folder.Replace("'", "''")
    $script = "Set-Location -LiteralPath '$quoted'; $Command"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($script))
    Start-Process powershell.exe -ArgumentList @('-NoProfile','-NoExit','-EncodedCommand',$encoded)
}
# Build with this profile's public API URL; Next.js inlines it at build time.
if (-not $Dev) {
    Push-Location "$Root\frontend"
    try { npm.cmd run build; if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' } }
    finally { Pop-Location }
}
Start-CtWindow "$Root\backend" "& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port $ApiPort"
$ready = $false
for ($i=0; $i -lt 30; $i++) {
    try { if ((Invoke-RestMethod "http://127.0.0.1:$ApiPort/ready" -TimeoutSec 2).status -eq 'ready') { $ready=$true; break } } catch {}
    Start-Sleep -Seconds 1
}
if (-not $ready) { throw 'API did not become ready. Inspect the API terminal.' }
Start-CtWindow "$Root\backend" '& .\.venv\Scripts\python.exe -m app.workers.run'
if ($Dev) { Start-CtWindow "$Root\frontend" "npm.cmd run dev -- --hostname 127.0.0.1 --port $WebPort" }
else { Start-CtWindow "$Root\frontend" "npm.cmd start -- --hostname 127.0.0.1 --port $WebPort" }
Write-Host "Open http://localhost:$WebPort. Keep the service terminals running. Test mode does not require Midnight Docker."
