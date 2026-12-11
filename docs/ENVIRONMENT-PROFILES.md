# Environment profiles

One codebase, three runtime configurations. Run from the project root in a fresh PowerShell; stop existing API/frontend/worker terminals first. Do not set conflicting DATABASE_URL, JWT_SECRET or chain credentials in the shell. The launcher is for local Windows use and binds to loopback. It is not a public deployment tool.

| Profile | backend settings | Web/API ports | Behavior |
|---|---|---|---|
| demo | .env (existing) | 3000/8000 | Shared demo accounts; local Midnight and Cardano Preprod integration |
| test | .env.test | 3001/8001 | Separate database, no demo credentials, database-only placeholders, external chain commands disabled |
| production | .env.production | 3002/8002 | Separate database, individually provisioned accounts, real testnet references required, production frontend build |

Production means hardened deployment configuration, NOT mainnet readiness. Cardano remains Preprod; Midnight must use a separately provisioned runtime. Do not deploy with real money. Demo retains existing storage, wallets and receipts. Different web ports isolate browser storage. Do not clear browser storage containing unrevealed receipts. The launcher will not allow another profile's ports to be in use; ensure any old worker without a listening port is also stopped.

## Demo (local installation)

```powershell
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1 -Profile demo -Dev
```

The configured .env must contain distinct random JWT_SECRET and ADMIN_API_KEY, at least 32 characters. Do not rotate working secrets unnecessarily; if rotation is needed, coordinate service scripts, and sign in again. Initialize a dedicated demo database; keep its existing records on subsequent startups. The backend demo gate supplies shortcuts including admin only in this profile. Access http://localhost:3000.

## Test (one-time setup)

Create a NEW, empty PostgreSQL database named cleantender_test (e.g. pgAdmin, run CREATE DATABASE cleantender_test; connected to postgres). Ensure the database account has privileges to create tables. Do not restore a demo database into it; its profile marker must initialize on empty database.

```powershell
Copy-Item .\backend\.env.test.example .\backend\.env.test
```

Do this only if .env.test does not yet exist. Edit DATABASE_URL with the separate database credentials and set two different random secrets. Generate them locally:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -c "import secrets; print(secrets.token_urlsafe(48)); print(secrets.token_urlsafe(48))"
```

Set the secrets in .env.test. From backend in the activated environment:

```powershell
$env:CT_PROFILE = 'test'
python apply_migrations.py
python provision_user.py admin@test.example.test admin "Test Administrator"
python provision_user.py buyer@test.example.test buyer "Test Buyer"
python provision_user.py auditor@test.example.test auditor "Test Auditor"
cd ..
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1 -Profile test -Dev
```

The provisioning script prompts privately for passwords; vendor can register through the UI. Access http://localhost:3001. No Docker or Cardano wallet is required for the database-only profile, although the vendor UI may still request a compatible payout address. Placeholder references are allowed for application checks; automatic on-chain award and payment are disabled. This profile does not provide a complete fake blockchain simulator. Use demo for actual testnet integration testing.

## Production-profile staging (one-time setup)

Create NEW, empty PostgreSQL database cleantender_production and a separate database user. Copy .env.production.example to .env.production if not already present. Fill its database URL, distinct JWT_SECRET and ADMIN_API_KEY, separate Cardano Preprod credentials, absolute WALLET_DIR, and independent Midnight runtime commands. Independently provision and fund those testnet wallets and initialize the separate WSL runtime (including distinct wallet state, Docker project/ports/volumes and keys); a profile switch does not automatically create or isolate the blockchain environment. The example commands assume ~/cleantender-production/midnight-hello; adjust to the actual independently provisioned environment. Do not copy demo wallet files or open journals. Production continues to use Cardano Preprod only and disallows placeholder chain references. Keep storage-production separate.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
$env:CT_PROFILE = 'production'
python apply_migrations.py
python provision_user.py admin@your-organization.example admin "Administrator"
python provision_user.py auditor@your-organization.example auditor "Auditor"
cd ..
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1 -Profile production
```

Replace example addresses with real individual account addresses. Use the same provisioning script for buyers; vendors self-register. Access http://localhost:3002. There is no demo login. Production builds use their own output folder and the selected public API URL at build time. No -Dev flag for production. Verify the live integration before use. For any public deployment, independently configure HTTPS, production server/reverse proxy, restricted CORS, monitoring, backups and secrets, and complete a security review. Do not treat this local launch profile as certified production readiness.

## Developer regression tests

In a disposable development checkout, do not point automated test suites at a live database. The regression suite uses SQLite fixtures and expects the legacy test context without an explicit CT_PROFILE. Use a fresh shell and test dependencies, set DATABASE_URL=sqlite://, unset CT_PROFILE, then run `python -m pytest -q` from backend. Frontend: `node --test tests/*.test.cjs` from frontend; run `npm run build` with the appropriate environment and dependencies for full type checking.
