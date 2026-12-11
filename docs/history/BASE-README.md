# CleanTender — Horosyx | Hackathon MVP

**Team Horous · Project credit: Achintha Sewmina Gamage**

CleanTender is a dual-chain procurement prototype. Midnight provides sealed-bid commitments and verifiable selection of the lowest valid revealed bid. Cardano holds testnet ADA in escrow and enforces milestone settlement. FastAPI coordinates the process, PostgreSQL indexes application state, and Next.js provides four role-specific workspaces.

**Release status: MVP candidate, not live-certified.** The project is supplied as complete source with dependency lockfiles, automated setup and offline tests. Aiken/Compact compilation, Next.js build and actual blockchain operations must pass on the demonstration machine. Midnight defaults to a local Docker development chain; Cardano uses preprod testnet. Do not represent this as a deployed public Midnight network or use mainnet funds.

## Quick start (Windows + Ubuntu WSL)

### 0. Preserve your previous installation

Stop the API, worker and website. Extract the ZIP into an empty folder, e.g. `D:\Workspace\CleanTender-MVP` (the archive contains project files at its root). If upgrading `D:\Workspace\CleanTender`, first back up the entire folder and PostgreSQL database. Keep `.git`, private configuration, wallet files, compiled legacy blueprints, Midnight generated assets and `.cleantender-open` journals safely. **Use a fresh PostgreSQL database and new wallet files for this MVP.** Never reset or repurpose a database/chain with unresolved escrows. Do not copy old opening journals into a new database with overlapping tender IDs. Avoid merging obsolete source files into the new release.

Prerequisites: Windows PowerShell, Python 3.12/3.13 (not 3.14 for the pinned Psycopg wheel), Node.js 22+, PostgreSQL, a Cardano preprod Blockfrost project ID, Docker Desktop with WSL integration, Ubuntu WSL, Yarn 1.22.22, Compact compiler compatible with `contracts/tender.compact`, and Aiken matching `blockchain/escrow-v2/aiken.toml`. Internet is required for dependency installation and testnet queries. The scripts do not install system packages or require sudo. No live credentials or dependencies are bundled.

### 1. Install Windows components

```powershell
cd D:\Workspace\CleanTender-MVP
powershell -ExecutionPolicy Bypass -File .\install-windows.ps1
```

This prepares a Python virtual environment and dependencies, installs Cardano and frontend dependencies using their lockfiles, runs settlement tests, builds Next.js and attempts Aiken checks/build when available. It creates `backend/.env` with random secrets only if it does not exist. Use `-SkipFrontendBuild` while debugging; run the production build before the hackathon.

If Aiken is installed in Ubuntu instead of Windows, run:

```bash
cd /mnt/d/Workspace/CleanTender-MVP/blockchain/escrow-v2
aiken check && aiken build
```

A new `blockchain/escrow-v2/plutus.json` must be generated. The included `blockchain/escrow/plutus.json` is the **legacy V1** blueprint, not a substitute. Keep both separately. If the validator fails to compile, stop; do not lock ADA. Do not change a compiled validator after funding an escrow.

### 2. Start Midnight in Ubuntu

Start Docker Desktop. In Ubuntu:

```bash
cd /mnt/d/Workspace/CleanTender-MVP
bash install-ubuntu.sh
```

The installer copies Midnight source into `~/cleantender/midnight-hello-v3`, installs packages, compiles the tender contract, runs bid tests, starts three containers and checks DUST/wallet synchronization. It refuses to overwrite an existing nonempty runtime. If you already installed the matching runtime from the preceding release, reuse it and run:

```bash
cd ~/cleantender/midnight-hello-v3
yarn install --frozen-lockfile
yarn compile
yarn env:up
yarn wait:dust
yarn test:unit
docker compose ps
```

If installing into a different empty directory, pass its path to `install-ubuntu.sh` and update all four WSL commands in `backend/.env`. Do not run another Compose project on the same ports. Do not delete volumes or reset the local chain to solve a synchronization problem until you have confirmed no active tender needs that state. Leave Docker running. For contract integration tests, `yarn test:local` takes several minutes and creates test transactions on the local Midnight chain; run it on a disposable test instance before the demonstration.

### 3. Configure the database and chain access

Create an empty PostgreSQL database (for example `cleantender_mvp`) with pgAdmin or your database provider, then edit `backend/.env`:

| Setting | Value / meaning |
|---|---|
| `DATABASE_URL` | Your new PostgreSQL connection URL, including password and database name; external URL if running Windows against a hosted database |
| `BLOCKFROST_PROJECT_ID` | Cardano preprod API project ID, starts with `preprod` |
| `BLOCKFROST_BASE_URL` | `https://cardano-preprod.blockfrost.io/api/v0` |
| `ADMIN_API_KEY`, `JWT_SECRET` | Unique generated secrets, never publish or reuse them |
| `RELAYER_WORKDIR` | Absolute path to **this** release's `blockchain/scripts` directory |
| `WINNER_SOURCE` | `midnight` |
| `AUTO_SETTLE` | `true` |
| `ALLOW_PLACEHOLDER_CHAIN_REFS` | `false` |
| `AUDITOR_USER_ID` | `0` for new tenders; original ID only for recovering legacy V2 escrows |
| `MIDNIGHT_*_COMMAND`, `RELAYER_READ_COMMAND` | Copy from `.env.example`; match WSL distro and folder. Deployment must include `{minimum}`. |
| `MIDNIGHT_CUTOFF_MINUTES` | `10` by default; leave generous time for proofs and confirmation |
| `REVEAL_FINALITY_GRACE_SECONDS` | `120` by default; keep a finality buffer |
| `APP_ENV`, `ENABLE_DEMO_ACCOUNTS` | Defaults production / false; `-Demo` launcher opts into local demo accounts |

Use `.env.example` as the authoritative full configuration template. In `frontend/.env.local`, optionally set `NEXT_PUBLIC_API_URL=http://localhost:8000` (the default). Rebuild the frontend after changing its public API URL. The five demo buttons are discovered from the backend dynamically; no frontend demo flag is needed.

### 4. Create dedicated testnet wallets and fund them

```powershell
cd D:\Workspace\CleanTender-MVP\blockchain\scripts
node create-demo-wallets.mjs
node --experimental-wasm-modules wallet-status.mjs
```

The generator uses BIP39 with secure random entropy and writes `wallet.json` (funding/relayer) and `auditor.json` (separate signer), never printing mnemonics or replacing existing files. Back up privately and restrict local file access. If old mnemonic files were shared, generate fresh ones for the new demo. Never send real funds to these files or upload them.

Use a Cardano **preprod** faucet or funded preprod wallet to send test ADA to the printed funding address. For the example 10 ADA tender, aim for at least 25–30 test ADA across multiple UTxOs: budget + 2 ADA reserve, fee margin, and a separate pure ADA UTxO of 5+ ADA for collateral. The auditor does not fund payments. The vendor chooses a real testnet payout payment key hash or connects a compatible browser wallet. Connecting a browser wallet does **not** fund the escrow in this MVP. Keep the vendor's receipt and ensure they control their payout wallet.

### 5. Preflight and launch

```powershell
cd D:\Workspace\CleanTender-MVP
powershell -ExecutionPolicy Bypass -File .\check-mvp.ps1 -Demo
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1 -Demo
```

`check-mvp.ps1` applies additive migrations, validates configuration, checks compiled blueprints, wallet funding and collateral, compiles Midnight, checks synchronization and runs the frontend build. It does not deploy a tender or send Cardano funds. The Aiken compiler check runs in Windows when installed; otherwise compile and check manually in WSL as above. If a check fails, fix it before attempting a live tender. Use `-Dev` on the start script to launch the frontend development server instead of the built app. `-Demo` applies only to that invocation's child processes. For manual startup, set `APP_ENV=development` and `ENABLE_DEMO_ACCOUNTS=true` in `backend/.env` only for the disposable local demo database.

`start-windows.ps1` applies migrations, checks local configuration, refuses busy ports, starts the API, waits for schema-aware `/ready`, then launches the worker and frontend on loopback. Keep the three terminals and Docker running. Visit **http://localhost:3000**. API docs: http://localhost:8000/docs. Readiness: http://localhost:8000/ready. Ctrl+C stops each service. A single PostgreSQL advisory lock prevents multiple workers on one database, but do not use the same signing wallet across multiple databases/workers.

## Demo accounts

Enabled only when both development mode and explicit demo opt-in are active. `-Demo` automatically creates missing accounts, preserving existing rows/passwords. All use the local-only demonstration password `CleanTender2026!`. The login screen displays one-click profiles after it reads backend configuration.

| Role | Email | Workspace |
|---|---|---|
| Buyer | `buyer@health.gov` | `/dashboard/buyer` |
| Vendor A | `vendor@apex.io` | `/dashboard/vendor` |
| Vendor B | `vendor2@example.test` | `/dashboard/vendor` |
| Auditor | `auditor@transparency.org` | `/dashboard/auditor` |
| Administrator | `admin@example.test` | `/dashboard/admin` |

Use separate browser profiles for the five roles and local bid receipts. Existing demo accounts with changed passwords are not reset by the seeder. Do not publicly expose this local installation with a predictable administrator password. Disable demos by omitting `-Demo` and setting `APP_ENV=production`, `ENABLE_DEMO_ACCOUNTS=false`; known demo account logins and their sessions are blocked. Use a separate non-demo database for a deployment. For private accounts, run `python provision_user.py admin@example.com admin 'Operator'` from the backend venv (prompts for a password), then provision buyers/auditors in the admin workspace. Public registration is vendor-only.

## User guide and end-to-end demo

1. **Buyer:** Sign in, open Create tender, click Fill example draft, review the description, 10 ADA budget, milestones 2/3/5 ADA and deadlines (45/85 minutes from now). Save as draft. Optionally upload supporting documents (hashed by the API). Select Open bidding automatically after review. For a live tender, allow ample lead time. An auditor is assigned automatically by eligible account workload, Midnight deploys, Cardano locks budget + reserve, and publication occurs only after the escrow confirmation. Inspect the timeline and transaction link. Do not retry unknown locks blindly.
2. **Vendors A/B:** Log in with separate browser profiles. Choose the published tender, connect or supply your own testnet payment key hash, seal a bid of 8 ADA and 7 ADA respectively. Download each receipt. The browser generates the secret and commitment binding tender ID, bid and payout key. The worker submits the commitment; wait for recorded state. No price is sent before reveal. The backend's local bid index is not itself a ledger confirmation.
3. **Reveal:** Wait for the bidding deadline. Open each vendor's tender page and reveal the stored receipt (import it if needed). Reveal is a deliberate user action; secrets are temporarily processed for proof submission. Online bidding/revealing closes 10 minutes before the respective deadline. Avoid submitting at the last moment. Keep receipt backups.
4. **Award:** After the reveal deadline and grace period, the worker reads the Midnight result, validates contract/tender terms and relays the winning amount and payout key to Cardano. For the example, the 7 ADA bid wins. If no valid reveal is verified, the worker requests a refund instead. A stale/unavailable ledger is not evidence of no winner.
5. **Buyer/auditor:** The buyer approves the next milestone after reviewing work. The assigned auditor independently opens their action centre/approval queue and approves the milestone. The worker automatically sends the payment using both platform signing wallets. Wait for confirmation. Repeat for each milestone. A rejected or unavailable transaction is not a completed payment.
6. **Settlement:** The effective schedule is 1.4 / 2.1 / 3.5 ADA. The final transaction returns unused 3 ADA plus the 2 ADA reserve to the funding wallet; fees are separate. Verify on Cardano preprod rather than relying on UI labels. The tender is completed after the milestones are recorded as released.
7. **Public observer:** Open `/transparency` without login. Inspect actual stored awards, budgets, winning bids and explorer links. Click individual tenders for the transaction timeline. Budget difference is not proof of funds refunded. No invented statistics are shown.
8. **Administrator:** Open the admin workspace to provision users, inspect configured services, observed worker heartbeat, failed relay jobs and transaction records. Reconcile any uncertain transaction on the chain before using retry/sync controls. Administrator does not inherit the buyer's or assigned auditor's V2 approval authority.

The in-app action centre is derived from loaded records and browser receipts, not push/email notifications. It highlights drafts, reveal actions, audit approvals and failed relay jobs. The dashboard refreshes automatically. Use prepared genuine tenders at different stages for a short judging slot; do not alter timestamps, fake chain IDs or disable proof/escrow checks to accelerate a presentation.

## Architecture and implementation

```text
Browser: Next.js / TypeScript / Framer Motion (4 role dashboards + public portal)
             | REST + JWT (localhost)
FastAPI ---- PostgreSQL (tenders, milestones, users, documents, bids, jobs, events)
             | single Python worker + durable jobs/opening journal
             +--> Midnight CLI in WSL --> Compact / proof server / node / indexer
             +--> Cardano MeshJS CLI --> Blockfrost preprod / Aiken V2 escrow
```

| Directory | Purpose |
|---|---|
| `frontend/app` | Landing page, authentication, dashboards, tender pages, transparency portal |
| `frontend/lib` | API client, auth and wallet context, permissions |
| `backend/app/routers` | Typed HTTP endpoints, authorization, errors |
| `backend/app/services` | Tender lifecycle, assignment, automation, chain state, storage and readiness |
| `backend/app/workers/run.py` | Background transitions, queues, submissions and sync |
| `backend/alembic` | Versioned schema history through 0011 |
| `backend/apply_migrations.py` | Additive migration helper, verifies all model tables/columns |
| `backend/tests` | Offline unit/HTTP regression tests |
| `blockchain/escrow` | Original compiled validator (legacy only) |
| `blockchain/escrow-v2` | V2 settlement source, compile before use |
| `blockchain/scripts` | Funding, relaying, releasing, refunding, wallet generation and checks |
| `midnight-hello` | Compact source, TS wallet/contract CLI, Docker Compose, runtime tests |
| `docs` | Trust model, implementation history and acceptance notes |

### Core rules and trust model

Tender states: `draft → open → reveal → awarded → completed` or `cancelled` (subject to escrow/winner rules). Jobs track pending/running/done/failed. Worker moves deadlines, assigns eligible auditors on opening, deploys and locks, submits queued bids/reveals, reads final result, relays, queues independently approved payments, requests refunds and observes confirmations. The browser uses testnet wallet addresses; Cardano funding and signing keys are platform-managed for this MVP. The platform must be trusted not to bypass its own account-level rules; the auditor key is separate but held by the operator. Cardano validates escrow spending, not a cryptographic cross-chain proof of Midnight. Midnight defaults to a local development network. Future non-custodial multi-party signing is documented in `docs/NON_CUSTODIAL_MIGRATION.md`. This MVP is not suitable for public funds or real procurement.

Amounts are integer lovelace (1 ADA = 1,000,000 lovelace). V2 scales the original milestone amounts by winning bid / budget, rounding down each except the last which receives the remainder. The 1 ADA minimum milestone policy imposes a minimum valid bid; actual network minimum-UTxO parameters may require more. A 2 ADA escrow reserve is included. Legacy V1 escrows cannot safely settle lower winning bids using this V2 code. Existing active Midnight tenders need their original runtime and generated artifacts. Never change an active escrow's version or original signers to bypass a failure.

## Troubleshooting

| Symptom | Action |
|---|---|
| `column tenders.escrow_version does not exist` or `assigned_auditor_id` missing | Stop API/worker, back up database, run `python apply_migrations.py` from backend venv. Verify same DATABASE_URL. Readiness now checks model columns. |
| Alembic reports an already existing table | Do not blindly stamp head or drop tables. Use the documented additive migration helper for this installation and inspect schema. For a new empty DB, `alembic upgrade head` is an alternative; do not mix migration tracking strategies without reviewing history. |
| `AUDITOR_USER_ID` required | You are likely running older code or recovering a legacy opening. New tenders auto-assign from existing auditor accounts; enable demos or provision an auditor. For a legacy opening, preserve original identity and reconcile. |
| `UTxO Balance Insufficient` | Run `wallet-status.mjs --check`, fund the *platform* preprod wallet, and ensure a separate collateral UTxO. Browser balance is not escrow funding. |
| `Escrow v2 is not compiled` | Run `aiken check` and `aiken build` in `blockchain/escrow-v2`, not `escrow`. |
| `synced=false` / no DUST | `docker compose ps`, `docker compose logs --tail=100 node indexer proof-server`, `yarn wait:dust`. Verify the configured WSL directory and local network. Do not reset active chain state. |
| Demo buttons missing | Launch with `-Demo`, check `/config/chain` reports `demo_accounts_enabled: true`, ensure API reachable. |
| Failed opening / timeout | Read the tender status and `.cleantender-open/<id>.json` journal. Verify if a transaction was sent before retry. Preserve journals and keys. |
| Worker not observed/stale | Check terminal; heartbeat may be stale during a long synchronous chain operation. Do not start a second worker blindly. |
| Port 3000/8000 already used | Stop the old Next.js / Uvicorn terminal before starting this release. |
| Frontend network error | Verify `/health` and `/ready`, API URL and CORS origins. For write timeout, refresh record before retrying. |
| `psycopg[binary]` install fails under 3.14 | Recreate the backend virtual environment with Python 3.13 or 3.12, not the old 3.14 interpreter. |
| WSL password forgotten | Existing scripts do not use sudo. Use installed Node, Yarn, Docker and Compact; system tool installation is a separate prerequisite. |

Manual launch from separate terminals (after config/migration/preflight):

```powershell
# Terminal 1: backend
cd D:\Workspace\CleanTender-MVP\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# Terminal 2: same backend directory
.\.venv\Scripts\python.exe -m app.workers.run
# Terminal 3: frontend directory
cd D:\Workspace\CleanTender-MVP\frontend
npm run dev -- --hostname 127.0.0.1
```

## Testing and acceptance gate

Offline tests are isolated; do not point them at a real database. From backend:

```powershell
$env:DATABASE_URL='sqlite://'
$env:JWT_SECRET='offline-test-only'
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:DATABASE_URL
Remove-Item Env:JWT_SECRET
```

From `blockchain`: `npm test`. From `frontend`: `npm run build`. From Midnight runtime: `yarn compile`, `yarn test:unit`, `yarn test:local` on a disposable local chain. Aiken: `aiken check && aiken build` in escrow-v2. See `docs/ACCEPTANCE.md` for the release gate and rehearsal procedure. The packaged tests do not certify cryptographic or on-chain behavior.

## License and credits

CleanTender · Horosyx · Team Horous · Achintha Sewmina Gamage. Original project and third-party package licenses remain applicable; no new redistribution license is granted by this update. See dependencies' own licenses. Never include `.env`, mnemonics, private wallet state, receipts, local journals, storage, `.git`, `node_modules`, `.venv`, `.next` or secrets in a submission archive. Keep testnet and demo credentials local.
