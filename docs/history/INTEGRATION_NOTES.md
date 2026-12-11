# Integrated Phase 1 repair — 27 November 2026

This is a development/testnet update, not a production or end-to-end verified release. It combines the earlier repaired archive with the newly supplied Windows dependency manifests, migrations, and the original Cardano Aiken validator/compiled blueprint. The existing Midnight source is reused. No active wallet files, live .env files, installed packages, or fake-relay scripts are included.

## Changes in this update
- Backend requirements, Alembic history and a new revision 0009 for the Midnight queue/payout key are included. `alembic heads` returns 0009. The existing idempotent SQL update path remains available for already manually migrated databases.
- Plain hosted Postgres URLs (`postgres://` and `postgresql://`) now select the psycopg 3 driver explicitly. Use a fresh test DB and the external URL when connecting from Windows; never send credentials in chat.
- Next.js package.json, matching package-lock.json and tsconfig.json included; MeshJS package.json and lockfile included.
- The supplied Aiken source and original compiled Plutus blueprint are bundled unchanged. The script resolves the blueprint relative to its own file. The installer preserves any existing escrow directory rather than silently changing the script address.
- The backend relayer and the normal Cardano relay CLI now refuse a lower-than-budget winning bid with the legacy validator, before submitting SetWinner. Previous release checks remain in place. This is a safety stop, not support for discounted bids. It can leave a tender waiting for administrative reconciliation. Do not open competitive funded tenders with this release. Same-budget single-vendor tests only. Existing already-awarded lower-bid escrows cannot be repaired automatically; do not run the release CLI on them.

## Validation
- 12 Python regression tests passed (offline; installed environment, not a fresh installation from requirements).
- Python compilation, JavaScript syntax checks for all seven active Cardano scripts, shell syntax check, and Alembic revision graph passed.
- npm ci --offline was attempted for both frontend and blockchain but dependencies are not cached. No successful Next.js build or MeshJS runtime transaction test.
- No Aiken/Compact compiler, PostgreSQL server, WSL/Docker local network or funded test wallet in this environment. No on-chain transactions were submitted. The supplied blueprint was not rebuilt or independently audited.

## Database migration
Use `python apply_migrations.py` from backend for a fresh test database or a database already running the phase-1 schema. Back up any existing database first. If the database is managed by Alembic and has an authentic recorded revision, use `alembic current` then `alembic upgrade head` instead. Do not mix these workflows on a fresh DB: create_all does not stamp Alembic, and old non-idempotent revisions would attempt to create existing tables. If the DB has existing tables but no revision, inspect its schema before deciding how to baseline it; do not blindly stamp. The 0009 revision is additive and cannot be automatically downgraded (to avoid dropping bid/reveal jobs).

## Next required work: escrow v2
The existing validator's SetWinner transition only changes the vendor and preserves the original milestone plan. Its Release transition pays that original plan. A lower winning bid therefore cannot safely settle. Proposed design (not implemented): add the winning amount to the award redeemer, verify a deterministic integer proportional payout plan derived from the original plan, enforce a suitable minimum output policy, preserve surplus in escrow until an explicit buyer refund, and ensure the backend and chain report exactly the same payout amounts. Add tests for rounding, small outputs, fee handling, authorizations, cancellation rules, multiple script inputs and final payout. Compile the new validator and update the datum/redeemer encoding and script address together. Existing UTxOs remain under the old validator and need a separate recovery/migration policy. Never simply replace plutus.json on an active funded escrow.

## Missing Midnight runtime files
The existing `midnight-hello/contracts/tender.compact`, `contracts/tender.ts`, and six scripts are already present. The runtime imports `src/config.ts`, `src/wallet.ts`, `src/providers.ts` and generated contract bindings. Please provide `src/` (including tests), package.json, yarn.lock, tsconfig.json, and actual Docker compose config(s), plus any build/compiler scripts used by that project. No seeds, mnemonic files, .env or node_modules. These are needed to test the actual runtime API and wallet synchronization.

## Local setup
Stop the API, worker and website. Back up your repository and DB. Use `install-windows.ps1` only in a separate test working copy (pass -Root), then install dependencies in backend/frontend/blockchain as needed. For the backend the provided dependency pins are unverified on Python 3.14; Python 3.12 is a conservative test option. For npm use the supplied lockfiles (`npm ci` in each directory). Use the existing WSL project for Midnight; the included `install-ubuntu.sh` copies and recompiles the source but cannot supply missing runtime files. Start the API, worker and website per README. Check `/ready` in addition to `/health`.

The uploaded scripts.zip contained wallet.json and vendor.json. They are excluded here. Treat their recovery material as exposed and create replacement wallets. Do not share any mnemonic or private key, or delete an old wallet until its funds and escrow obligations have been reconciled safely. The legacy platform wallet remains the buyer/funding wallet, not a browser wallet, and the auditor may be the same key. Independent authorization and buyer wallet funding are not implemented by this update.
