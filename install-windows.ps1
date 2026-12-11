# Run from the newly extracted folder, not your previous CleanTender installation.
# powershell -ExecutionPolicy Bypass -File .\install-windows.ps1
param([switch]$SkipFrontendBuild)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
function Run-Checked([scriptblock]$Command) { & $Command; if ($LASTEXITCODE -ne 0) { throw "Command failed with exit code $LASTEXITCODE" } }
foreach ($tool in @('py','node','npm.cmd')) { if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Missing prerequisite $tool" } }
if (-not (Test-Path "$Root\backend\.venv\Scripts\python.exe")) {
    & py -3.13 -m venv "$Root\backend\.venv"
    if ($LASTEXITCODE -ne 0) { Run-Checked { py -3.12 -m venv "$Root\backend\.venv" } }
}
$Python = "$Root\backend\.venv\Scripts\python.exe"
Run-Checked { & $Python -m pip install -r "$Root\backend\requirements.txt" }
if (-not (Test-Path "$Root\backend\.env")) {
    $envText = Get-Content "$Root\backend\.env.example" -Raw
    $envText = $envText.Replace('D:\Workspace\CleanTender\blockchain\scripts', "$Root\blockchain\scripts")
    $admin = & $Python -c "import secrets; print(secrets.token_hex(32))"
    $jwt = & $Python -c "import secrets; print(secrets.token_hex(48))"
    $envText = $envText.Replace('change-me-to-a-long-random-string', $admin).Replace('change-me-to-another-long-random-string', $jwt)
    [System.IO.File]::WriteAllText("$Root\backend\.env", $envText, [System.Text.UTF8Encoding]::new($false))
    Write-Host 'Created backend/.env. Configure DATABASE_URL and BLOCKFROST_PROJECT_ID before starting. New tenders auto-assign an auditor.' -ForegroundColor Yellow
}
Push-Location "$Root\blockchain"
try { Run-Checked { npm.cmd ci }; Run-Checked { npm.cmd test } } finally { Pop-Location }
Push-Location "$Root\frontend"
try { Run-Checked { node install-3d.cjs }; if (-not $SkipFrontendBuild) { Run-Checked { npm.cmd run build } } } finally { Pop-Location }
Push-Location "$Root\blockchain\escrow-v2"
try {
    if (Get-Command aiken -ErrorAction SilentlyContinue) {
        Run-Checked { aiken check }; Run-Checked { aiken build }
    } else {
        Write-Warning 'Aiken missing in Windows. Build escrow-v2 in WSL using aiken check && aiken build before starting. See README.'
    }
} finally { Pop-Location }
Write-Host 'Dependencies installed. Finish README configuration and run start-windows.ps1.' -ForegroundColor Green
