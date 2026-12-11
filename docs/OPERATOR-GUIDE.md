# CleanTender — User and operator guide

[← Project README](../README.md)

This guide covers fresh installation, daily operation, integration, role workflows and troubleshooting for the first public distribution. Use dedicated testnet credentials and wallets. Never expose shared demo accounts or use mainnet funds. The `production` profile is restricted testnet staging only.

## Contents

| Understand the product | Run and develop it | Operate and present it |
| --- | --- | --- |
| [1. Overview](#1-overview) | [8. Installation](#8-installation) | [15. Testing and release acceptance](#15-testing-and-release-acceptance) |
| [2. Problem and solution](#2-problem-and-solution) | [9. Configuration and profiles](#9-configuration-and-profiles) | [16. Hackathon demonstration](#16-hackathon-demonstration) |
| [3. Capabilities and roles](#3-capabilities-and-roles) | [10. Startup and health checks](#10-startup-and-health-checks) | [17. Deployment](#17-deployment) |
| [4. Architecture](#4-architecture) | [11. User guide](#11-user-guide) | [18. Troubleshooting](#18-troubleshooting) |
| [5. Lifecycle](#5-procurement-lifecycle) | [12. Data and API](#12-data-and-api) | [19. Backups and operations](#19-backups-and-operations) |
| [6. Blockchain design](#6-blockchain-design) | [13. Repository and frontend design](#13-repository-and-frontend-design) | [20. Limitations and roadmap](#20-limitations-and-roadmap) |
| [7. Security and privacy](#7-security-and-privacy) | [14. Development workflow](#14-development-workflow) | [21. Documentation, credits and references](#21-documentation-credits-and-references) |

## 1. Overview

CleanTender manages procurement from publication to final settlement. A buyer describes an opportunity and allocates a budget; suppliers compete by submitting sealed commitments and subsequently reveal their original bids; Midnight validates eligibility and tracks the lowest valid revealed bid; a trusted application relay records the award in a Cardano escrow. The winning supplier submits delivery evidence, the buyer reviews it, and an assigned auditor independently authorizes eligible milestone payments. Public visitors can inspect published outcomes and an evidence-oriented Trust Report.

| Layer | Contribution |
| --- | --- |
| **Midnight** | Commitment/reveal rules, deadline enforcement, bid bounds and lowest valid revealed price |
| **Cardano** | Testnet ADA escrow, authorized sequential milestone releases and final surplus return |
| **CleanTender application** | Accounts, access control, tender administration, supplier identity association, evidence, coordination, notification and reporting |

The system separates competition, delivery review and payment authorization. It deliberately does not claim that blockchain determines the quality of physical work or eliminates all procurement corruption.

## 2. Problem and solution

Conventional procurement can suffer from early price disclosure, unclear award decisions, fragmented communication and difficulty reconciling delivery approvals with payments. CleanTender explores complementary controls rather than replacing procurement institutions.

| Problem | CleanTender mechanism | Boundary |
| --- | --- | --- |
| Early disclosure of prices | Random-secret commitments | Prices and opening data become public at reveal |
| Unclear award rules | Contract-enforced eligibility and lowest valid revealed price | Trusted relay conveys outcome to Cardano |
| Disconnected payment approvals | Evidence, buyer acceptance and assigned auditor authorization | Humans assess delivery; platform holds signing keys |
| Hard-to-follow outcomes | Public record and Trust Report | Indexed evidence is not an independent audit |
| Fragmented participant history | Account-scoped workspaces and next actions | Anonymous historical bids may not be attributable |

The project's research notes cite OECD procurement integrity work and describe a proposed pilot. User adoption, measured time savings and real-world corruption reduction have not been established. See [research notes](hackathon/RESEARCH.md).

## 3. Capabilities and roles

### Feature coverage

| Area | Current feature scope |
| --- | --- |
| Public experience | Homepage, marketplace search/filter/pagination, categories, grid/list views, tender details, public records, role guides, help, about, privacy and accessibility information |
| Tender management | Draft creation/editing, qualification requirements, documents, budget, deadlines, milestones, publication and cancellation workflows |
| Competition | Account-scoped sealed bids, qualification and conflict declarations, private receipts, queued Midnight writes, bid/reveal status, clarification questions and buyer responses, result association |
| Personal workspace | Account-scoped participation, bookmarks, recent visits, action centre, notifications, analytics, bid outcomes and contracts |
| Contract execution | Private participant workspace, evidence uploads, attachments, messages, issues, milestone schedules, review and correction, formal dispute holds, next-step guidance |
| Settlement | V2 proportional milestone amounts, sequential release, automatic eligible payments, escrow synchronization, no-winner refund safeguards |
| Verification | Indexed public activity, Trust Report, JSON export and browser print/save-to-PDF, matching recorded transaction links |
| Administration | User directory, role assignment, suspension, password reset, session revocation, audit history, job monitoring, health probes, controlled reconciliation |
| Experience | Royal crest branding, responsive design, light/dark/system appearance, scroll-linked motion and optional Three.js artwork with fallback |
| Engineering | Three environment profiles, regression checks, public browser smoke test, CI configuration, migration and launch scripts |

### Role responsibilities

| Role | Main actions | Workspace |
| --- | --- | --- |
| Public visitor | Discover published tenders, inspect public records, read guides | `/tenders`, `/transparency` |
| Buyer | Create and publish owned tenders; answer questions; review delivery; manage owned contracts | `/dashboard/buyer` |
| Vendor | Register, discover, save, ask questions, submit/reveal bids, track participation, deliver awarded work | `/dashboard/vendor` |
| Auditor | Review assigned contracts and evidence, request corrections, authorize eligible V2 payments | `/dashboard/auditor` |
| Administrator | Manage users, investigate jobs, inspect system health, perform controlled reconciliation | `/dashboard/admin` |

Public registration is vendor-only. Buyer, auditor and administrator accounts are provisioned through controlled administrative flows. The UI is not an authorization boundary: the API checks roles and resource ownership/assignment. Admin oversight is not equivalent to independent delivery certification.

## 4. Architecture

```mermaid
flowchart TB
    subgraph Actors[Participants]
        B[Buyer]
        V[Vendor]
        A[Auditor]
        O[Administrator]
        P[Public visitor]
    end
    B --> UI
    V --> UI
    A --> UI
    O --> UI
    P --> UI
    UI[Next.js · React · TypeScript] -->|HTTP REST / JWT| API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> FILES[Restricted tender document storage]
    DB <--> WORKER[Python worker · trusted relay]
    WORKER <-->|WSL command / ledger reader| MID[Midnight local chain]
    WORKER <-->|Node.js / MeshJS / Blockfrost| CARD[Cardano Preprod]
    subgraph Midnight[Midnight runtime]
        MID --- NODE[Node]
        MID --- INDEX[Indexer]
        MID --- PROOF[Proof server]
    end
    API --> REPORT[Public evidence snapshot]
    REPORT --> UI
    classDef chain fill:#25325e,color:#fff,stroke:#6366f1
    class MID,CARD chain
```

**Control plane:** FastAPI validates requests and stores business state. **Execution plane:** one worker per database claims durable jobs and invokes blockchain scripts. **Evidence plane:** public chain data is indexed and combined with allowed application records. PostgreSQL is neither the Midnight ledger nor the Cardano ledger; on-chain outcomes can lead indexed state while synchronization catches up.

### Technology stack

| Component | Shipped technology / version |
| --- | --- |
| Web | Next.js 15, React 19, TypeScript 5.x, CSS, Framer Motion 12 |
| 3D | Three.js 0.180.0 and matching `@types/three` installed by helper |
| API | Python, FastAPI 0.115.12, Uvicorn 0.34.2, Pydantic Settings 2.9.1 |
| Data | PostgreSQL, SQLAlchemy 2.0.41, Psycopg 3.2.10; additive migration script, Alembic dependency |
| Midnight | Compact contract, Midnight JS protocol/providers 5.0.0, Node 22+, Yarn 1.22.22, Docker Compose |
| Cardano | Aiken v1.1.24 (V2 project uses Plutus V3), MeshJS 1.9.x, Blockfrost Preprod |
| Verification | Pytest, Node test runner, Vitest, optional Playwright Chromium, GitHub Actions |

Versions reflect the supplied manifest or compiler configuration, not a promise of installed versions on another machine. Use lockfiles and compatible compiler/runtime artifacts. The FastAPI app and project `VERSION` both advertise `1.0.3`.

### Worker and reconciliation

The worker runs approximately every 30 seconds (a cycle can take longer). It advances open tenders to reveal, queues eligible award jobs, executes bid/reveal and opening operations, observes chain events, synchronizes milestones, processes refunds/payments and generates notifications. Routine Midnight polling uses a background reader in the standard WSL setup with backoff and stale-snapshot protection; write operations remain serialized. A PostgreSQL advisory lock prevents two workers on the same database. It does not protect a shared wallet used by separate databases.

Jobs are `pending`, `running`, `done` or `failed`. Transient reads can retry with backoff. Interrupted or uncertain writes need reconciliation before resubmission. Opening journals preserve known contract/escrow references. Blockfrost authentication preflight uses a read-only request; an auth rejection triggers a 120-second routine-read cooldown. It does not prove wallet balance or transaction finality.

## 5. Procurement lifecycle

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> open: Publish / deploy / lock
    draft --> cancelled: Cancel unpublished draft
    open --> reveal: Bidding deadline
    open --> cancelled: Eligible cancellation and refund
    reveal --> awarded: Final valid winner / relay
    reveal --> cancelled: Verified no winner / refund
    awarded --> completed: All releases and final settlement recorded
    completed --> [*]
    cancelled --> [*]
```

| Stored status | Meaning | Next responsibility |
| --- | --- | --- |
| `draft` | Private editable tender | Buyer finalizes plan |
| `open` | Published; sealed competition | Vendor submits commitment |
| `reveal` | Bidding closed; original bid openings accepted during window | Vendor reveals; system verifies final result after close |
| `awarded` | Winning result recorded; contract execution | Supplier, buyer and auditor act on milestones |
| `completed` | Application records completion | Participants inspect settlement and report |
| `cancelled` | Closed without completion; inspect actual refund evidence where applicable | Operator verifies settlement if escrow existed |

`Contract execution`, `buyer review`, `auditor review` and `settlement` are derived presentation/workflow stages, not additional tender enum values. Failed opening is an operation failure, not a new tender status. A cancelled unpublished draft remains private. Deadlines are UTC in application storage and Unix seconds on Midnight; local displays may differ. The website normally closes submissions 10 minutes early to allow proof generation and indexing, and waits a 120-second finality grace before award/no-winner handling. Never edit chain deadlines in SQL.

### Publication sequence

```mermaid
sequenceDiagram
    participant B as Buyer
    participant API as FastAPI
    participant W as Worker / scripts
    participant M as Midnight
    participant C as Cardano
    B->>API: Create draft, plan, deadlines
    B->>API: Request automatic opening
    API-->>B: Opening queued
    W->>C: Read-only authentication preflight
    W->>M: Deploy tender contract
    W->>C: Lock budget and reserve
    W->>API: Record verified opening references
    API-->>B: Published tender
```

This depicts the normal successful path; the opening script journals intermediate progress, and preflight / deadline / external-service failures can stop it. The application assigns an eligible auditor for new tenders. Do not treat a queued opening as confirmed publication.

## 6. Blockchain design

### 6.1 Midnight — commit and reveal

The deployed contract (`midnight-hello/contracts/tender.compact`) has fixed tender ID, maximum budget, minimum feasible bid, bidding deadline and reveal deadline. It stores public commitments, revealed bids and current winner information. A vendor generates a random 32-byte secret in the browser, derives a bidder key and seals the tender ID, amount and payout key together. The current Midnight-mode byte representation is documented in `backend/app/services/bid_commitments.py` and implemented in the browser/runtime.

```text
bidderKey  = SHA-256(secret)
commitment = SHA-256(le64(tenderId) || secret || le64(amountLovelace) || payoutKey)
```

`le64` is an eight-byte little-endian unsigned integer, `||` is byte concatenation, and the payout payment key hash is 28 bytes. Database mode also supports compatibility commitment schemes and the current tender-bound receipt format; legacy receipts differ. Use the appropriate original receipt; do not interchange schemes.

- `placeBid`: before bidding deadline; one commitment per bidder key.
- `revealBid`: at or after bidding deadline and before reveal deadline; checks commitment, bidder, duplicate reveal and price bounds.
- `hasWinner`, `lowestBid`, `winnerKey`, `winnerPayout`: updated for the lowest valid revealed bid. Equal prices retain the first valid reveal. Unrevealed bids are not eligible.
- Browser receipt is private during bidding; retain the original receipt for reveal. At reveal the contract deliberately discloses secret, amount and payout. The application maps verified bidder key to registered vendor privately where possible.

```mermaid
sequenceDiagram
    participant V as Vendor browser
    participant A as FastAPI
    participant W as Worker
    participant M as Midnight
    V->>V: Generate secret and commitment; save receipt
    V->>A: Bidder key + commitment
    A->>W: Queue bid
    W->>M: placeBid
    M-->>W: Ledger result
    Note over V,M: Bidding deadline passes
    V->>A: Original receipt opening
    A->>W: Queue reveal
    W->>M: revealBid
    M-->>W: Validated public reveal
    Note over W,M: Reveal deadline + finality buffer
    W->>M: Read final state
    W->>W: Verify tender terms and award provenance
```

**Privacy scope:** sealed prices are protected before reveal. During reveal, amounts and opening data are deliberately public on-chain. Selective non-revelation and multiple bidder keys are not cryptographically eliminated. Account association and pending reveal payloads are visible to the operator; job payload cleanup is not a guarantee of erasure from historical backups/logs. Legacy anonymous receipts cannot automatically establish vendor identity.

### 6.2 Cardano — milestone escrow

The V2 validator is `blockchain/escrow-v2/validators/escrow.ak`. Its datum contains buyer and auditor payment key hashes, optional vendor key, milestone values and paid index. The project also retains a legacy V1 validator; the V1 blueprint is not interchangeable with V2.

| Redeemer | Conditions / effect (V2) |
| --- | --- |
| `SetWinner` | Buyer signature; vendor not previously set; valid winning price; distinct buyer/auditor; scale milestone plan; preserve continuing escrow value |
| `Release` | Buyer and auditor signatures; awarded vendor; next milestone; required vendor payout; correct continuing datum/value or final refund |
| `Cancel` | Buyer signature; no vendor assigned; return locked value to buyer |

The application relays the Midnight winner using platform-managed signing keys. Cardano does **not** independently verify the Midnight ledger or its proofs. The V2 validator's release checks enforce signatures and outputs, not whether a shipment really arrived. No-winner/finality conditions for automatic refunds are application-level safeguards, beyond the validator's pre-award cancellation checks.

### 6.3 Settlement calculation

All on-chain amounts are integer lovelace (1 ADA = 1,000,000 lovelace). Each V2 milestone must be at least 1 ADA. For initial plan `m[i]`, budget `B = sum(m[i])`, winning bid `W`:

- Minimum feasible bid: `max(ceil(1,000,000 * B / m[i]))`.
- Scale each non-final milestone using integer floor of `m[i] * W / B`.
- Assign the last milestone the remaining winning amount, so the total is exactly `W`.
- Initial V2 lock includes a 2 ADA reserve; final release returns unused budget and reserve to the funding/buyer wallet under the script's output rules. Actual fees and minimum UTxO constraints must be verified.

**Illustrative scenario (not a measured transaction):**

| Item | Original | Awarded / expected |
| --- | ---: | ---: |
| Delivery | 2 ADA | 1.4 ADA |
| Installation | 3 ADA | 2.1 ADA |
| Inspection | 5 ADA | 3.5 ADA |
| Total | 10 ADA | 7 ADA |
| Unused budget | — | 3 ADA |
| Reserve | 2 ADA | 2 ADA returned on final release |
| Initial lock / expected final refund | 12 ADA | 5 ADA (excluding fees) |

A 7 ADA bid beats an 8 ADA bid. The example has a 5 ADA minimum feasible bid and 30% budget difference. These are example inputs and arithmetic, not claimed savings from a real procurement. Inspect actual transaction outputs and datum before asserting settlement.

### 6.4 Network boundaries

| Service | Local demo endpoint / network |
| --- | --- |
| Midnight node | `127.0.0.1:9944` (WS / HTTP) |
| Midnight indexer | `http://127.0.0.1:8088/api/v4/graphql` and corresponding `/ws` |
| Midnight proof server | `http://127.0.0.1:6300` |
| Cardano | `https://cardano-preprod.blockfrost.io/api/v0` |

Midnight `src/config.ts` also contains Preview and Preprod configurations; switching needs network-specific funded wallets, fresh deployments and testing. Existing local contracts cannot be migrated by changing a URL. Never use mainnet funds.

## 7. Security and privacy

| Implemented protection | Remaining trust / limitation |
| --- | --- |
| HS256 JWT-compatible bearer tokens, PBKDF2-SHA256 salted passwords, constant-time comparisons | Custom auth implementation requires independent review; default token life is 30 days |
| Profile-bound tokens, session version checks, suspension, logout-all/password reset | No MFA or individual-session/device management guarantee |
| Role and resource checks, private drafts, assigned auditor and contract participant restrictions | Privileged backend/database operators are trusted |
| Login throttling, access logs without headers/bodies, no-store for protected responses | Not a complete public abuse-prevention strategy |
| Private receipt handling and restricted bid-account association | Receipts are sensitive; on-chain reveal data is public by design |
| File allowlists, size limits, magic/type checks, randomized storage paths, SHA-256 | Not malware scanning or proof of document truth |
| Worker locks, durable jobs, safe retry guards and escrow checks | External writes can be uncertain; manual reconciliation remains necessary |
| Public Trust Report allowlist, simulated vs recorded labels | Not independent cryptographic verification or legal certification |

Never commit or display database passwords, `ADMIN_API_KEY`, `JWT_SECRET`, Blockfrost credentials, wallet mnemonics/seeds, private receipts, `winner.json`, opening journals, state passwords or uploaded private documents. Rotate any previously shared credentials; rotate the JWT secret knowing sessions will be invalidated. Preserve existing signing keys and state passwords required to recover active escrows/private state; key replacement is a planned migration, not a troubleshooting shortcut. Limit operator access, backups and logs. Do not disable PostgreSQL profile guards or change database records to bypass chain verification.

## 8. Installation

### 8.1 Requirements

| Required | Notes |
| --- | --- |
| Windows + PowerShell and Ubuntu WSL | Reference environment; Linux cloud setup is not packaged |
| Python 3.12 or 3.13 | Installer targets these versions; pinned wheels may not support other versions |
| Node.js 22+, npm, Yarn 1.22.22 in WSL | Windows for app/Cardano scripts; WSL for Midnight |
| PostgreSQL | New database per profile |
| Docker Desktop with Ubuntu WSL integration | Local Midnight node/indexer/proof server |
| Compact compiler | Compatible with `contracts/tender.compact`; compile only for fresh runtime or intentional migration |
| Aiken v1.1.24 | Build matching V2 blueprint for fresh deployment |
| Blockfrost Preprod project and funded Preprod wallets | Only for live profiles |
| Network access | Dependency install, Cardano API and wallet queries |

### 8.2 Fresh installation

Extract the full archive into an empty project folder. Do not attach a new chain instance to an existing active procurement database. Create a fresh PostgreSQL database and independent wallet/state storage. The following examples use `D:\Workspace\CleanTender`; adapt paths to the actual checkout.

```powershell
cd D:\Workspace\CleanTender
powershell -ExecutionPolicy Bypass -File .\install-windows.ps1
```

The installer creates a venv, installs backend/Cardano/frontend packages, prepares an example `.env` with generated secrets if none exists, runs settlement tests, builds Next.js and checks/builds Aiken if available. `-SkipFrontendBuild` is for debugging only. Edit `.env` before starting. If Aiken is installed in Ubuntu rather than Windows, build a **new** V2 blueprint there:

```bash
cd /mnt/d/Workspace/CleanTender/blockchain/escrow-v2
aiken check && aiken build
```

The full archive carries legacy V1 material; do not substitute `blockchain/escrow/plutus.json` for a missing V2 blueprint. Preserve the exact blueprint used by funded escrows.

### 8.3 Fresh Midnight runtime

Start Docker Desktop. In Ubuntu, for a new empty runtime only:

```bash
cd /mnt/d/Workspace/CleanTender
bash install-ubuntu.sh "$HOME/cleantender/midnight-hello"
```

Explicit path matters: the installer defaults to `midnight-hello-v3`, whereas the current example commands use `midnight-hello`. It refuses to overwrite an existing nonempty runtime. It copies source, installs dependencies, compiles Compact, runs unit tests, starts Compose and checks DUST. Update all four command paths in `.env` if you choose a different runtime. For an existing compatible runtime, use the startup commands in section 10 instead.

### 8.4 Testnet wallet setup (fresh instance only)

```powershell
cd D:\Workspace\CleanTender\blockchain\scripts
$env:CT_PROFILE = "demo"
node create-demo-wallets.mjs
node --experimental-wasm-modules wallet-status.mjs --check
```

Generate dedicated platform/relayer and auditor wallets (`wallet.json`, `auditor.json`), preserve them privately. Configure `WALLET_DIR` if stored elsewhere. Fund the platform wallet with Preprod test ADA using a testnet faucet or another test wallet. A 10 ADA example needs the budget + reserve, fee margin and a separate pure ADA collateral UTxO (checker example: 5+ ADA). A practical initial target is 25–30 test ADA split across UTxOs; this is guidance, not a fee quote. Connecting the vendor browser wallet supplies a payout credential; it does not fund the escrow. Do not run fresh-wallet setup against existing locked funds.

## 9. Configuration and profiles

One codebase, three intentionally isolated environments. The launcher sets environment variables for its child processes and binds services to loopback.

| Profile | Settings file | Web / API | Behaviour |
| --- | --- | --- | --- |
| `demo` | `backend/.env` | 3000 / 8000 | Development + explicit shared demo accounts, real local Midnight and Cardano Preprod operations |
| `test` | `backend/.env.test` | 3001 / 8001 | New `_test` PostgreSQL, database simulation, no demo accounts or external chain commands |
| `production` | `backend/.env.production` | 3002 / 8002 | New `_production` PostgreSQL, restricted individual accounts, isolated wallets/runtime, testnet staging only |

Create separate databases ending in `_test` and `_production`, separate `storage-test` and `storage-production` folders, unique secrets and independent wallets/chain state. Profile binding rejects accidental database reuse. The test profile must use `WINNER_SOURCE=database`, `ALLOW_PLACEHOLDER_CHAIN_REFS=true`, `AUTO_SETTLE=false`, no chain credentials or commands; production requires Midnight, Preprod credentials, placeholders off and a separate absolute wallet directory. Stop the previous profile before switching. See [profile guide](ENVIRONMENT-PROFILES.md).

### 9.1 Complete demo example

Start from `backend/.env.example`, replacing placeholders **locally**. The example below preserves the reference WSL path and standard demo timings; no actual credentials are included.

```dotenv
APP_ENV=development
ENABLE_DEMO_ACCOUNTS=true
DATABASE_URL=postgresql+psycopg://cleantender:REPLACE_DB_PASSWORD@localhost:5432/CleanTender
API_URL=http://localhost:8000
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
ADMIN_API_KEY=REPLACE_WITH_UNIQUE_RANDOM_SECRET
JWT_SECRET=REPLACE_WITH_ANOTHER_UNIQUE_RANDOM_SECRET
STORAGE_DIR=./storage
MAX_UPLOAD_MB=10
AUDITOR_USER_ID=0
AUTO_SETTLE=true
ALLOW_PLACEHOLDER_CHAIN_REFS=false
WORKER_INTERVAL_SECONDS=30
REVEAL_FINALITY_GRACE_SECONDS=120
BLOCKFROST_PROJECT_ID=REPLACE_WITH_PREPROD_PROJECT_ID
BLOCKFROST_BASE_URL=https://cardano-preprod.blockfrost.io/api/v0
RELAYER_WORKDIR=D:/Workspace/CleanTender/blockchain/scripts
RELAYER_READ_WORKDIR=D:/Workspace/CleanTender/blockchain/scripts
WALLET_DIR=D:/Workspace/CleanTender/blockchain/scripts
RELAYER_READ_OUTPUT_FILE=winner.json
RELAYER_COMMAND_TIMEOUT_SECONDS=720
OPEN_TENDER_TIMEOUT_SECONDS=1800
RELAYER_MAX_ATTEMPTS=5
RELAYER_BACKOFF_SECONDS=30
OPEN_TENDER_COMMAND=node --experimental-wasm-modules open-tender.mjs {tender}
RELAYER_RELAY_COMMAND=node --experimental-wasm-modules relay.mjs {escrow_tx} {winner_file}
REFUND_COMMAND=node --experimental-wasm-modules refund.mjs {escrow_tx}
RELEASE_COMMAND=node --experimental-wasm-modules release.mjs {prev_tx}
WINNER_SOURCE=midnight
RELAYER_READ_COMMAND=wsl -d Ubuntu -- bash -ic "cd ~/cleantender/midnight-hello && yarn -s vite-node scripts/read-winner.ts {contract}"
MIDNIGHT_DEPLOY_COMMAND=wsl -d Ubuntu -- bash -ic "cd ~/cleantender/midnight-hello && yarn -s vite-node scripts/deploy-tender.ts --params {tender} {budget} {bidding_end} {reveal_end} {minimum}"
MIDNIGHT_BID_COMMAND=wsl -d Ubuntu -- bash -ic "cd ~/cleantender/midnight-hello && yarn -s vite-node scripts/submit-bid.ts {contract} {bidder} {commitment}"
MIDNIGHT_REVEAL_COMMAND=wsl -d Ubuntu -- bash -ic "cd ~/cleantender/midnight-hello && yarn -s vite-node scripts/submit-reveal.ts {contract} {secret} {amount} {payout}"
MIDNIGHT_SYNC_INTERVAL_SECONDS=120
MIDNIGHT_CUTOFF_MINUTES=10
```

Use two distinct cryptographically random secrets (at least 32 characters for explicit profiles). Generate them locally using `python -c "import secrets; print(secrets.token_hex(48))"` twice. URL-encode reserved characters in the database password. Shell variables take precedence over file values. `AUDITOR_USER_ID=0` selects automatic assignment for new tenders; do not change legacy escrow signer mappings casually. `RELAYER_READ_WORKDIR` is the Windows subprocess working directory, while `cd` inside WSL selects the actual Midnight folder. Do not add unused indexer URLs to the Python settings; network endpoints live in the Midnight runtime config.

### 9.2 Frontend settings

`frontend/.env.local` for the demo:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_ENABLE_3D=true
```

These public variables must not contain secrets. The launcher selects the API URL for each profile; rebuild after changing public build variables. Disable 3D with `NEXT_PUBLIC_ENABLE_3D=false` and restart/rebuild; dependencies are still necessary for compilation. The UI learns demo-account availability from `/config/chain` rather than a frontend demo flag.

### 9.3 Midnight runtime settings

`MIDNIGHT_NETWORK` defaults to `local`; local network ID is `undeployed`. Non-local networks require `MIDNIGHT_SEED` and compatible infrastructure; preserve the existing private-state password and wallet state. The shipped runtime supports local, Preview and Preprod configurations; a public network deployment is not part of this release's verified setup. Keep WSL environment settings private, and do not print seeds/passwords. Consult [configuration reference](reference/CONFIGURATION.md) for all backend fields and frontend/runtime variables.

## 10. Startup and health checks

### 10.1 Existing Midnight service

In Ubuntu WSL with Docker Desktop running:

```bash
cd ~/cleantender/midnight-hello
docker compose ps -a
# If the existing containers are stopped:
docker compose start
docker compose ps
yarn wait:dust
```

For a new, deliberately initialized environment use `yarn env:up`. For an existing chain, investigate missing containers/volumes before recreating anything. Expected services: `node`, `indexer`, `proof-server`. A healthy container alone does not prove that a contract read or wallet transaction succeeds.

### 10.2 Preflight and launch

```powershell
cd D:\Workspace\CleanTender\backend
.\.venv\Scripts\Activate.ps1
$env:CT_PROFILE = "demo"
python check-cardano.py
python apply_migrations.py
python doctor.py
```

The Cardano probe should report `authenticated` in the live demo; it does not spend funds or establish wallet funding. The migration is additive; back up first. Then launch from the root:

```powershell
cd D:\Workspace\CleanTender
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1 -Profile demo -Dev
```

For a built, local demo omit `-Dev` (launcher builds with the selected profile). For isolated simulation use `-Profile test -Dev`; for restricted testnet staging use `-Profile production` without `-Dev`. The launcher checks port availability and dependencies, applies migrations, runs doctor, starts API, waits for readiness, then starts the worker and frontend in separate terminals. Ctrl+C stops each process. Leave the required blockchain services running.

| Check | Demo address / expected |
| --- | --- |
| Website | <http://localhost:3000> |
| Health | <http://localhost:8000/health> — `status: ok` (liveness only) |
| Readiness | <http://localhost:8000/ready> — `status: ready` (DB/schema) |
| Chain config | <http://localhost:8000/config/chain> — correct profile and winner source |
| Swagger / OpenAPI | <http://localhost:8000/docs> / <http://localhost:8000/openapi.json> |
| Admin health | Admin Automation workspace; inspect actual recent reads |

Manual startup, if required: use separate terminals in the correct profile and directories. Do not start a second worker while the launcher is running.

```powershell
# Terminal 1: backend, venv active; after migrations
$env:CT_PROFILE = "demo"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# Terminal 2: backend, venv active
$env:CT_PROFILE = "demo"
python -m app.workers.run
# Terminal 3: frontend
npm run dev -- --hostname 127.0.0.1 --port 3000
```

## 11. User guide

### Demo accounts (local disposable demo only)

When demo is explicitly enabled, the login screen provides five profile shortcuts. Do not publish these accounts on a live internet-facing environment. Existing changed passwords are not automatically reset. Use separate browser profiles to keep role sessions, wallet connections and vendor receipts separate.

| Role | Demo email | Start here |
| --- | --- | --- |
| Buyer | `buyer@health.gov` | `/dashboard/buyer` |
| Vendor A | `vendor@apex.io` | `/dashboard/vendor` |
| Vendor B | `vendor2@example.test` | `/dashboard/vendor` |
| Auditor | `auditor@transparency.org` | `/dashboard/auditor` |
| Admin | `admin@example.test` | `/dashboard/admin` |

Use the local demo-login shortcut rather than distributing the shared password. Private accounts can be provisioned from the backend venv with the correct profile (prompts for password):

```powershell
$env:CT_PROFILE = "test"
python provision_user.py admin@example.test admin "Test Administrator"
python provision_user.py buyer@example.test buyer "Test Buyer"
python provision_user.py auditor@example.test auditor "Test Auditor"
```

Register vendor accounts separately. Apply migrations before provisioning. Never create shared demo admin accounts in test or production.

### 11.1 Buyer

1. Open My Tenders and create a draft at `/tenders/new`. Set title, scope, category, qualification requirements, budget and bidding/reveal deadlines. Add milestone values summing to the budget and attach relevant tender documents.
2. Review the immutable publication terms and request automatic opening. Wait for actual publication and recorded Midnight and Cardano references; check assigned auditor. Do not repeatedly request opening if it fails.
3. Answer supplier clarifications from the workspace. During sealed bidding, inspect counts/status, not competitors' prices. During reveal, valid revealed amounts can be public.
4. After award, use the contract handoff or Contracts workspace. Verify winning supplier association and plan. Review deliveries, return for corrections or accept eligible milestone.
5. Track auditor authorization, settlement and completion. Review payment references and public Trust Report.

### 11.2 Vendor

1. Register/login, explore marketplace, filter and bookmark opportunities; ask pre-bid clarification questions where enabled.
2. Open an eligible tender. Check budget/minimum, deadlines and payout wallet (Cardano Preprod). Where qualification is required, submit private qualification and conflict-of-interest declarations and obtain assigned-auditor approval before bidding. Submit one bid per supplier account and securely save/export the original receipt.
3. Track account-linked bids in **My Tenders** (`/dashboard/vendor#participation`); queued is not confirmed. The browser receipt can be imported on another device; account history does not recover its secret.
4. Reveal during the allowed window using original amount, secret and payout. Do not change the committed price or payout. Confirm reveal succeeded, not just that a job was queued.
5. If selected, open the contract directly from the tender or My Contracts. Submit delivery summary and supporting files; follow review feedback and resubmit as needed. Watch milestone payment status.
6. If not selected, retain participation history and public outcome. Do not access a competitor's private contract.

### 11.3 Auditor

1. Open assigned tenders and approval queue. Review required supplier declarations independently before the bidding cutoff; record the decision and reason. Use the exact milestone links from the action centre/notifications.
2. Inspect supplier evidence and buyer approval; request correction if necessary.
3. Authorize eligible V2 milestone directly in the contract workspace. Authorization is not a payment confirmation. Verify subsequent worker processing and transaction evidence.
4. Review assigned chain activity and completion. Unrelated contract evidence must remain restricted.

### 11.4 Administrator

Manage user accounts, roles, suspension and password resets; inspect audit history, transaction jobs and health. Use Cardano authentication check in Automation. When an external write is uncertain, inspect logs, journals, original escrow output and successor transaction before using reconciliation. Never force a new award or alter a vendor association without verified evidence.

### 11.5 Contract execution and payments

```mermaid
flowchart LR
    D[Delivery submitted] --> R[Buyer review]
    R -->|Return| D
    R -->|Accept| A[Assigned auditor review]
    A -->|Request changes| D
    A -->|Authorize| Q[Payment eligible]
    Q --> W[Worker / Cardano release]
    W --> S[Release recorded]
    S -->|More milestones| D
    S -->|Final settlement recorded| C[Completed]
```

The stored milestone statuses are `pending`, `approved`, `released`; review requests, buyer/auditor timestamps, delivery records and payment jobs provide additional detail. The application derives the next action from the first unreleased milestone and exposes exact `#milestone-N` links. Payment is sequential; with `AUTO_SETTLE=true`, the eligible V2 release is queued by the worker. Test simulation uses explicit simulated payment controls. Legacy V1 authorization differs; new tenders use V2. Formal disputes suspend new application-initiated payments until all holds are resolved; they cannot reverse dispatched transactions. The UI only shows final completion when the recorded tender status is completed, not merely because all visible milestones appear released.

Tender documents allow PDF/PNG/JPEG/DOCX with matching content; contract evidence also allows UTF-8 TXT. Default maximum upload is 10 MB; check applicable evidence/attachment limits in the API. Files and private messages remain restricted to permitted participants.

### 11.6 Public Trust Report

Open `/tenders/{id}/report` from a published tender or Transparency. Download JSON or use browser Print / Save PDF. The endpoint is `/tenders/{id}/trust-report`.

The report shows budget, indexed commitment/reveal counts, eligible recorded winning result, matching publication/award/milestone event references, approval indicators and cancellation refund evidence where available. It labels placeholder/simulated, recorded, unverified and pending states. It intentionally omits private supplier account mapping, secrets, contact data and delivery attachments. Indexing can lag; old records may lack provenance. A final-release transaction can contain a surplus output even when no separate cancellation refund reference is shown. Inspect the actual Cardano outputs. Do not call this a certificate or independent verification.

## 12. Data and API

### 12.1 Data model

```mermaid
erDiagram
    USERS ||--o{ TENDERS : "creates / assigned auditor / winning vendor (logical)"
    TENDERS ||--o{ MILESTONES : contains
    TENDERS ||--o{ BIDS_INDEX : indexes
    TENDERS ||--o{ DOCUMENTS : describes
    TENDERS ||--o{ CHAIN_EVENTS : records
    TENDERS ||--o{ RELAY_JOBS : award_queue
    TENDERS ||--o{ MIDNIGHT_JOBS : bid_queue
    MILESTONES ||--o{ DELIVERIES : evidence
    DELIVERIES ||--o{ DELIVERY_ATTACHMENTS : files
    USERS ||--o{ TENDER_BOOKMARKS : saves
    USERS ||--o{ TENDER_VISITS : views
    USERS ||--o{ NOTIFICATIONS : receives
    TENDERS ||--o{ TENDER_QUESTIONS : clarifications
    TENDERS ||--o{ CONTRACT_MESSAGES : collaboration
```

This is a conceptual relationship diagram, not a physical foreign-key declaration. Some account references are logical IDs. See the [complete source-derived table and field reference](reference/DATA-MODEL.md) for all ORM tables and 156 actual mapped fields.

| Data family | Tables / purpose |
| --- | --- |
| Identity | `users`, `business_profiles`, `account_audit`, `login_limits` |
| Procurement | `tenders`, `milestones`, `documents` |
| Competition and history | `bids_index`, `tender_questions`, `tender_bookmarks`, `tender_visits` |
| Contract execution | `deliveries`, `delivery_attachments`, `contract_issues`, `contract_messages`, `milestone_schedules` |
| Chain coordination | `chain_events`, `midnight_jobs`, `relay_jobs` |
| User communication | `notifications` |
| Profile guard | `ct_deployment_profile` (created by profile binding, not an ORM model) |

Tender document files are stored under `STORAGE_DIR`; delivery and attachment binaries are stored in PostgreSQL. PostgreSQL migrations are additive. Use the current `backend/apply_migrations.py`, not a historical SQL patch as a substitute. Back up file storage together with metadata and chain state. A database restore alone cannot undo a transaction on either blockchain.

### 12.2 REST API

Base URL for demo: `http://localhost:8000`. Read the [API route inventory](reference/API.md), or open Swagger `/docs` and `/openapi.json` in the running API for exact request schemas, parameters and responses. Authentication uses `Authorization: Bearer <token>`; privileged legacy integrations use `X-API-Key` only when allowed by the relevant endpoint. Never place administrator credentials in frontend code.

| Domain | Representative routes |
| --- | --- |
| Health/config | `GET /health`, `/ready`, `/config/chain` |
| Accounts | `POST /auth/register`, `/auth/login`, `GET /auth/me`, `PATCH /auth/me` |
| Tenders | `GET/POST /tenders`, `GET/PATCH /tenders/{tender_id}`, `POST .../auto-open` |
| Bidding | `GET/POST /tenders/{tender_id}/bids`, `POST .../bids/reveal`, `GET .../bid-summary` |
| Documents & clarifications | `GET/POST .../documents`, `GET/POST .../clarifications` |
| Contract | `GET /contracts`, `GET /contracts/{tid}`, `POST .../milestones/{position}/deliveries` |
| Milestones | `POST /tenders/{tender_id}/milestones/{position}/approve`, `/audit`, `/request-changes`, `/pay` |
| Personal workspace | `GET /my/participation`, `/my/clarifications`, `/my/action-centre`, `/my/analytics`, `/my/notifications` |
| Administration | `GET /admin/overview`, `/admin/account-directory`, `/admin/job-directory`, `/admin/system-health` |
| Evidence | `GET /tenders/{tender_id}/events`, `/trust-report`, `GET /public/award-summary` |

For example, a read-only request:

```powershell
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/config/chain
```

Mutation responses may represent queued work (HTTP 202), not confirmed chain transactions. Handle validation errors (400/422), unauthorized/forbidden (401/403), not found (404), conflicting state (409), file errors (413/415) and service unavailability (503). Refresh actual records before repeating timed-out mutations.

## 13. Repository and frontend design

```text
CleanTender/
├── frontend/                 Next.js App Router, components and client libraries
│   ├── app/                  Public routes, auth, role workspaces, tender/contract pages
│   ├── content/              Editable public copy, guidance and visual settings
│   ├── lib/                  API client, auth, wallet, phase logic and 3D rendering
│   ├── tests/                Node regressions
│   └── install-3d.cjs        Dependency installation / resolved lockfile helper
├── backend/
│   ├── app/core/             Settings, security, profile validation, process execution
│   ├── app/db/               SQLAlchemy sessions
│   ├── app/models/           ORM records
│   ├── app/schemas/          Pydantic input/output types
│   ├── app/routers/          REST API modules
│   ├── app/services/         Lifecycle, chain integration, storage and settlement
│   ├── app/workers/run.py     Main worker
│   ├── tests/                Backend regression suite
│   ├── apply_migrations.py   Additive schema and profile setup
│   ├── doctor.py             Local configuration diagnostics
│   ├── check-cardano.py      Read-only API authentication probe
│   └── provision_user.py     Controlled account provisioning
├── blockchain/
│   ├── escrow/               Legacy Aiken validator and blueprint
│   ├── escrow-v2/            Current milestone escrow validator
│   └── scripts/              Wallet, lock, open, relay, release, refund and settlement
├── midnight-hello/
│   ├── contracts/            Compact contract and TypeScript integration
│   ├── scripts/              Deploy, bid, reveal, read winner and wallet health
│   ├── src/                  Network configuration, providers, wallet and tests
│   └── compose.yml           Local chain services
├── tests/                    Isolated runner and browser smoke check
├── docs/                     Architecture, releases, operator and reference guides
├── .github/workflows/        CI workflow
├── install-windows.ps1       Windows dependency setup
├── install-ubuntu.sh         Fresh Midnight runtime setup
├── start-windows.ps1         Profile-aware local launcher
├── check-v1.ps1              Current release check
├── VERSION                   Project release version
└── README.md                 Start here
```

### Frontend map

| Page | Route |
| --- | --- |
| Landing / marketplace / saved | `/`, `/tenders`, `/saved` |
| Tender creation / details / report | `/tenders/new`, `/tenders/[id]`, `/tenders/[id]/report` |
| Contract workspace | `/contracts/[id]` |
| Role dashboard | `/dashboard/[role]` (buyer, vendor, auditor, admin) |
| Administration / account detail | `/admin`, `/admin/users/[id]` |
| Login / registration / settings | `/login`, `/register`, `/account` |
| Public transparency | `/transparency` |
| Learning and support | `/guide`, `/guide/[role]`, `/help`, `/about`, `/privacy`, `/accessibility` |

### Design customization

Public website content is centralized in `frontend/content/` (including `site.ts`, `help.ts`, `workspaces.ts`, `ledgerScene.ts`). Keep verified project/team/contact details there rather than hardcoding copy. Unconfirmed team/contact fields remain empty. Appearance tokens live in `frontend/app/theme-tokens.css`; editorial, workspace, trust-report and lifecycle styles are imported by the root layout. Use the shared component styles and responsive behavior rather than introducing duplicate styles. Browser session storage handles account tokens and wallet state; appearance preference is persisted separately. Receipt handling is account-scoped. Three.js is loaded on eligible devices with an SVG fallback, pause control, visibility/resize handling and reduced-motion support. Actual accessibility compliance and browser rendering require testing.

## 14. Development workflow

Use a feature branch, keep commits focused, review both frontend/backend effects and test role permissions. Run the release checks before opening a pull request. Commit dependency manifests with their resolved lockfiles. Do not stage `.env`, wallets, generated private state, databases or receipts. A source-only patch is not a database backup.

```powershell
git status
git switch -c fix/example-workflow
# Edit source and run checks
git diff
git add path/to/changed/source
# Review staged content before committing
git diff --cached
git commit -m "Fix example workflow"
```

For API development, use the **isolated test profile**. Test commands must not be pointed at the demo or production database. Local additional `conftest.py` or custom pytest modules are intentionally excluded from the shipped release runner; configure and verify these separately. Keep monetary values as integers and validate dates, roles, ownership and job transitions on the server. Avoid logging request bodies or secrets. Use server-provided phase/action eligibility rather than UI-only guards.

For new schema changes, update models, additive migration, readiness and regression tests together. For contract changes, use a separate test chain, blueprint and wallets; do not change the validator used by existing funded outputs. Major contract migration and non-custodial signing are separate future work.

## 15. Testing and release acceptance

### Automated checks

From the project root, stop app processes and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\check-v1.ps1
```

The check copies the supplied backend application and the configured release test modules into disposable storage, runs a controlled offline test environment, runs frontend Node tests, builds Next.js, checks TypeScript, and runs settlement tests. It does not run live chain operations, modify the live database or copy local `.env`. `-SkipBuild` is for diagnosis only; it is not a release acceptance pass.

The offline gate is necessary but not sufficient. Record actual results for the distributed source and target environment in the [release acceptance worksheet](reference/RELEASE-CHECKLIST.md). Run the full frontend build/typecheck, browser checks, PostgreSQL migration and live testnet workflow separately. No production security certification or live-chain acceptance is implied by packaging.

Individual checks (from their respective working folders):

```powershell
# frontend
node --test tests/*.test.cjs
npm run build
npx --no-install tsc --noEmit
# blockchain
npm test
# blockchain/scripts (live profile, read-only)
node --experimental-wasm-modules wallet-status.mjs --check
```

In a disposable Midnight test instance with compatible compiled contract:

```bash
yarn test:unit
yarn test:local
```

The integration test writes to the local chain; do not run against the only active demo instance. `aiken check` validates the contract's supplied tests; no claim of a formal audit. To run public browser smoke checks, install Playwright in the venv and Chromium, start the test profile and run from root:

```powershell
pip install playwright
python -m playwright install chromium
python tests/browser/smoke.py
```

This verifies selected public routes, theme persistence, viewport overflow and demo-option visibility. It does not cover the complete authenticated lifecycle. The CI workflow provides an additional regression gate, not deployment certification.

### Release acceptance matrix

| Scenario | Expected outcome |
| --- | --- |
| Fresh valid tender, two bids | Correct publication, commitment, reveal and lowest eligible award |
| Early read / wrong secret / wrong amount | No pre-reveal price leak; invalid reveal rejected |
| Equal bids / missing reveals | First valid reveal wins ties; unrevealed bids excluded |
| No winner | Verified final state and safe refund; no fabricated award |
| Private cancelled draft | Absent from public detail, marketplace and Trust Report |
| Old participation / new device | Account history persists; original receipt import needed |
| Other vendor or auditor access | Private contract and restricted records denied |
| Delivery returned and resubmitted | Buyer review and auditor authorization gates respected |
| Sequential milestone payment | No later release before prior release; expected value and datum |
| Duplicate request / worker restart | No blind repeat; uncertain writes require reconciliation |
| Blockfrost invalid key / WSL offline | Honest diagnostic, safe retry state, no false success |
| Completion / refund | Actual final transaction outputs verified; report provenance matches |
| All roles, mobile, themes | Navigation, keyboard access, loading/error states and account isolation |

- [ ] Production build and complete typecheck passed on target machine.
- [ ] Isolated regressions and configured custom tests passed.
- [ ] PostgreSQL migrations and `/ready` passed.
- [ ] Midnight services, wallet and actual contract reads verified.
- [ ] Blockfrost authentication, wallet funding and V2 blueprint verified.
- [ ] Fresh complete live procurement with two vendors, all milestones and final outputs verified.
- [ ] Critical exception cases and recovery verified safely.
- [ ] UI, browser, permissions and report reviewed.
- [ ] Evidence saved with commit, test date, profile, transaction references and operator sign-off.

After acceptance, tag the reviewed commit using the version selected for public distribution and push the tag to the configured remote. Do not tag an unverified build merely because source is packaged. See [acceptance evidence template](reference/RELEASE-CHECKLIST.md).

## 16. Hackathon demonstration

### Preparation

Use actual tenders at different stages. The default cutoff and proof times make a complete lifecycle too long for a five-minute presentation. Create sample tenders with non-sensitive documents and generous bidding/reveal windows (30 minutes each or longer). Keep five account sessions in separate browser profiles, use testnet wallets, and prepare genuine transaction references and the completed report. Prepare a recorded rehearsal plus the separate test simulator as fallback. Clearly label simulated results and recordings.

| Demo record | What to show |
| --- | --- |
| Open tender | Requirements, milestone plan, escrow and commitment submission |
| Reveal-stage tender | Receipt opening and valid reveal |
| Awarded tender | Winning result, identified supplier and direct contract handoff |
| Approved milestone | Auditor evidence review, authorization and pending/confirmed settlement |
| Completed tender | Verified outputs, final surplus and Trust Report |

### Suggested five-minute pitch

| Time | Focus |
| --- | --- |
| 0:00–0:40 | Problem, institutional relevance and motivation |
| 0:40–1:10 | Product and why two networks are used |
| 1:10–2:10 | Sealed competition and reveal rules |
| 2:10–3:10 | Awarded contract and evidence workflow |
| 3:10–4:15 | Independent review and actual testnet transaction evidence |
| 4:15–5:00 | Trust Report, limitations and future pilot plan |

Show one bounded live action if connectivity permits; use previously recorded genuine transactions for longer stages. A queued operation must be presented as pending. Be clear that Midnight is local and Cardano is public Preprod. The trusted relay and managed keys are deliberate MVP boundaries. Do not claim a trustless cross-chain bridge, production security or verified impact.

**Fallbacks:** A — local live demonstration with internet for Cardano; B — isolated test simulator, labeled simulation; C — genuine rehearsal recording and saved report/transaction evidence. Never manufacture hashes or substitute fake records to demonstrate a failed live operation.

Research, architecture and demo runbook are linked in section 21. Record only verified evidence.

## 17. Deployment

### Current supported setup: local Windows demonstration

The launcher binds the API and web application to loopback, and the Windows worker invokes Midnight through WSL. Cardano calls require internet. This is the lowest-change way to present the working prototype. Use the built frontend (omit `-Dev`) after successful build verification. Keep Docker Desktop running, prevent sleep during rehearsal and prepare a backup network. No domain or public cloud is required for a genuine local-chain plus public-testnet demonstration.

### Proposed restricted remote access (not implemented here)

```mermaid
flowchart TD
    J[Invited judges] --> HTTPS[HTTPS access gate / tunnel]
    HTTPS --> RP[Reverse proxy]
    RP --> WEB[Next.js frontend]
    RP --> API[FastAPI API]
    API --> PRIVATE[Private database / worker / wallets / chain services]
```

A temporary secure tunnel or reverse proxy can make the application reachable remotely, but the current loopback launcher is not a public deployment tool. The browser must use a reachable HTTPS API URL (or a correctly configured same-origin API route); `localhost:8000` on a judge's device refers to that device, not your laptop. Configure explicit CORS origins and rebuild Next.js with the correct public URL. Test login, protected endpoints, uploads, wallet integrations and request timeouts from an external device.

Do **not** expose the shared demo profile publicly. Use an access-controlled separate environment with individual accounts, isolated testnet funds, quotas/rate limits, TLS, secure secret storage, no debug-only routes exposed beyond intended operators, and explicit teardown after the demo. Never expose PostgreSQL, Docker daemon, wallet/state folders, internal node/indexer/proof ports or administrator keys. A simple tunnel alone does not solve these security requirements.

### Future persistent cloud deployment (proposed)

A Linux VM or container platform can run the web/API/worker, native Node and Midnight commands, private persistent PostgreSQL and file storage behind a reverse proxy. This requires Linux-specific paths/commands instead of WSL, stable runtime and compiled artifacts, service supervision, migrations, backups, health checks, secrets, observability, least privilege and security verification. There is no fully packaged cloud Compose deployment for the complete application in this release; the included Compose file runs Midnight services. A public Midnight testnet migration is separate work involving fresh network-specific contracts and wallets. Do not move existing active local contracts by editing a network variable.

## 18. Troubleshooting

Start with the earliest meaningful error, not the final stack frame. Preserve transaction state and redact credentials before sharing diagnostics.

| Symptom | Likely meaning | Safe response |
| --- | --- | --- |
| `Can't resolve 'three'` | Frontend dependency missing | Run `node frontend/install-3d.cjs` at root; verify `npm list three @types/three` in frontend |
| `Can't resolve './trust-report.css'` | Missing application stylesheet | Restore the matching complete application source; don't remove required imports |
| Webpack cache unexpected EOF | Generated cache corrupted | Stop frontend; remove its generated `.next` cache (or profile-specific cache) and rebuild |
| `GET /sw.js 404` | Possible old service worker registration | Inspect browser Application tab; unregister stale worker if appropriate |
| PostgreSQL password authentication failed | Database reachable; supplied credentials rejected | Correct selected profile's URL; check shell override and actual user password |
| Explicit profile guard error | Named test/production database used without matching profile or wrong settings | Set correct `CT_PROFILE`; do not disable validation; use current isolated check runner |
| `conftest.py` import error during release check | Local extra tests or incompatible check script | Restore the supplied `check-v1.ps1` and `tests/run-offline.py`; run custom tests separately |
| Blockfrost 403 | Credential rejected or unauthorized | Verify actual Preprod project, clear stale shell overrides, run `python check-cardano.py` |
| Blockfrost 402/429 | Quota/rate restriction | Review provider limits; avoid repeated requests; wait/reconcile safely |
| `UTxO Balance Insufficient` | Funding, input selection, fee or collateral issue | Inspect wallet status and distinct collateral; do not assume total balance is all spendable |
| WSL `0x80072746`, `ECONNREFUSED` | WSL or service/network interruption | Check Docker context/services/logs, preserve local chain; see WSL recovery guide |
| PostgreSQL NUL error saving WSL diagnostic | Subprocess diagnostic encoding issue | Check the current decoder and sanitized writes; preserve diagnostics privately |
| Worker `job ... interrupted ... marked failed` | Recovery safeguard | Verify original transaction and escrow state before administrator reconciliation |
| Opening failed / operator reconciliation | One or more opening stages failed; outcome may be uncertain | Read full diagnostic, existing journal and chain state before resubmitting |
| Bid/reveal pending for minutes | Wallet/proof/indexing latency or unavailable service | Check job status, deadlines, runtime and worker; queued is not confirmed |
| Awarded but contract missing | Winning vendor association unresolved or wrong account | Verify `winnerKey` and indexed account link; never assign identity by guess |
| Approval without payment | Waiting for auditor, prior release, worker, or chain confirmation | Inspect first unpaid milestone and action centre; verify actual transaction state |
| Wrong account data / missing receipt | Different browser profile or older anonymous record | Sign into intended account; import original receipt; do not disclose secret |

### Read-only diagnostics

PowerShell, in backend venv, selected demo profile:

```powershell
$env:CT_PROFILE = "demo"
python doctor.py
python check-cardano.py
```

Inspect environment variable *presence* without printing values: `Test-Path Env:DATABASE_URL`, `Test-Path Env:BLOCKFROST_PROJECT_ID`. In a fresh terminal, remove unwanted temporary overrides (e.g. `Remove-Item Env:BLOCKFROST_PROJECT_ID -ErrorAction SilentlyContinue`) then restart all affected processes. The Cardano script loader also recognizes `BLOCKFROST_KEY`. Do not run live test commands while `CT_PROFILE=test`.

In WSL:

```bash
cd ~/cleantender/midnight-hello
docker compose ps -a
docker compose logs --tail=60 node indexer proof-server
grep -n winnerKey scripts/read-winner.ts
```

Do not run `docker compose down -v`, delete journals, reset the database or regenerate keys as an automatic recovery step.

In pgAdmin, select the correct database and use read-only queries. Replace the example tender ID with the affected tender:

```sql
SELECT id, title, status, winning_vendor_id, assigned_auditor_id,
       midnight_contract, escrow_tx, winning_bid, awarded_tx
FROM tenders WHERE id = 33;

SELECT id, tender_id, status, attempts, last_error, tx_hash, next_attempt_at
FROM relay_jobs WHERE tender_id = 33 ORDER BY id DESC;

SELECT tender_id, event_type, payload->>'error' AS error, observed_at
FROM chain_events WHERE tender_id = 33 AND event_type = 'open_failed'
ORDER BY observed_at DESC;
```

These are operator diagnostics; do not share raw private errors or database dumps publicly. Inspect the opening journal under `blockchain/scripts/.cleantender-open/` as applicable. The WSL recovery guide explains why a connection loss can occur and why interrupted relay jobs are marked failed. Reconcile actual chain outcomes, not just database status. A failed or unavailable Blockfrost preflight does not guarantee all earlier writes were absent.

## 19. Backups and operations

Before upgrading or rehearsing, create a protected backup of the repository revision, PostgreSQL database, document/evidence storage, chain journals, private bid receipts, platform/auditor wallet files and Midnight state/volumes (using a consistent stopped or otherwise supported backup procedure). Protect secret material separately and test recovery in an isolated environment. A restore must reconcile external ledger state; it cannot undo a confirmed transaction. Do not run a restored worker against the same funded wallet or active chain with overlapping tender IDs.

Monitor `/ready`, recent Midnight read evidence, Blockfrost auth, pending/failed jobs, disk/storage, worker timing and actual escrow outputs. The 30-second interval is not a deadline guarantee. For uncertain writes, pause further operations on affected records, inspect the original escrow/transaction and journals, use the supported admin sync/reconciliation controls only after verifying outcome, and record decisions. Never blindly retry an award, refund or release. Operator recovery is not a substitute for formal incident management.

Before sharing source, run `git status`, review ignored and tracked sensitive paths (ignore rules do not remove already tracked files), rotate exposed credentials, remove any secrets from distribution artifacts, and review the Git history. Secure backups and wallet state are not part of a public GitHub release.

## 20. Limitations and roadmap

### Current boundaries

- Local Midnight chain plus Cardano Preprod; simulated test profile has no actual chain execution.
- Managed signing wallets and trusted relay; no trustless cross-chain winner proof or independent wallet-controlled buyer/auditor signing.
- Sealed confidentiality only before reveal. Operator sees private associations; public reveal data is deliberate. Anonymous legacy bids may lack account association.
- Document and human review do not prove physical delivery, legal compliance or supplier identity. No formal security audit or production-grade malware scanning.
- Uncertain external writes require manual reconciliation; no automatic restoration of WSL or Docker state.
- A deployment called `production` is still testnet staging. Hosting, real-money, regulatory and operational readiness are separate.
- Full production build, browser and live acceptance must be recorded locally; offline regression results are not sufficient.
- Public evidence may lag or be incomplete; no invented historical references. Current version has basic login throttling, not a comprehensive internet abuse mitigation system.

### Proposed post-hackathon work (not implemented)

| Priority area | Candidate work |
| --- | --- |
| Security | Independent review, MFA, email verification/recovery, individual session controls, identity verification, secure upload scanning, threat modeling |
| Procurement governance | Amendments, on-chain dispute enforcement and arbitration, richer organizational qualification verification, privacy-preserving reveal protocol |
| Blockchain | Non-custodial signatures, independent auditor wallet, stronger cross-chain verification, network migration and formal validator testing |
| Platform operations | Containerized full deployment, backup/restore rehearsals, CI/CD gates, observability, structured transaction reconciliation and resource isolation |
| Product | User research, accessible design validation, notification preferences, procurement integrations and measurable pilot outcomes |

Feature freeze before public distribution is recommended; prioritize actual defects, safe live demonstration and validation. A future business model of organizational subscriptions and integration/support is a hypothesis, not established revenue or adoption.

## 21. Documentation, credits and references

### Documentation map

| Document | Purpose |
| --- | --- |
| [API reference](reference/API.md) | Source-derived route inventory and live schema guidance |
| [Data model](reference/DATA-MODEL.md) | ORM inventory |
| [Configuration reference](reference/CONFIGURATION.md) | Environment settings |
| [Release acceptance worksheet](reference/RELEASE-CHECKLIST.md) | Record actual acceptance evidence |
| [Environment profiles](ENVIRONMENT-PROFILES.md) | Isolated demo, test and staging setup |
| [Architecture](hackathon/ARCHITECTURE.md) | Trust boundaries |
| [Demo runbook](hackathon/DEMO-RUNBOOK.md) | Rehearsal and evidence plan |
| [Integrity and outcomes](INTEGRITY-AND-OUTCOMES.md) | Qualification, disputes and cancellation safeguards |
| [Opening recovery](hackathon/OPENING-RECOVERY.md) | Safe reconciliation of failed openings |
| [WSL recovery](hackathon/WSL-RECOVERY.md) | Service diagnostics and uncertain relay jobs |
| [Research](hackathon/RESEARCH.md) | Background and pilot plan |
| [Future non-custodial settlement](NON_CUSTODIAL_MIGRATION.md) | Proposed architecture, not current behavior |

### Technology and research references

- [Midnight](https://midnight.network/) · [Midnight documentation](https://docs.midnight.network/)
- [Cardano developer portal](https://developers.cardano.org/) · [Blockfrost](https://blockfrost.io/) · [Aiken](https://aiken-lang.org/) · [MeshJS](https://meshjs.dev/)
- [Next.js](https://nextjs.org/docs) · [React](https://react.dev/) · [Three.js](https://threejs.org/docs/)
- [FastAPI](https://fastapi.tiangolo.com/) · [SQLAlchemy](https://docs.sqlalchemy.org/) · [PostgreSQL](https://www.postgresql.org/docs/) · [Docker Compose](https://docs.docker.com/compose/)
- [OECD integrity in public procurement](https://www.oecd.org/en/topics/integrity-in-public-procurement.html) and the additional sources in the research notes.

These links are technical/background references, not partnerships or endorsements.

### Credits and license

**CleanTender by Horosyx — developed by Team Horous.** Project credit: Achintha Sewmina Gamage, as identified in `frontend/content/site.ts`. GitHub: [Sewmina-as](https://github.com/Sewmina-as). The supplied project root contains no project-wide LICENSE file; the owner should select and add one before public redistribution if appropriate. Individual dependencies and contract subprojects have their own license metadata, which is not a project-wide license grant.

---

<div align="center">

**CleanTender · Horosyx**

Built to make procurement decisions easier to follow, from sealed competition to accountable execution.

**Hackathon prototype — testnet only.**

</div>
