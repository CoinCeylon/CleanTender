# CleanTender phase 1 — repair notes

## Scope
This is a replacement/overlay package for the November 23 source upload, not a self-contained application. It preserves FastAPI, Next.js, Midnight and Cardano. No credentials, compiled validator, package lockfiles, generated Midnight contract or live data were provided. No real transactions were sent.

## Changed behavior
- Opening: check wallet funding before deployment; show clearer UTxO failure; journal deployed contract and submitted lock hash in `blockchain/scripts/.cleantender-open/`; stop on ambiguous lock submission instead of automatically locking again. Preserve that directory. Existing transactions made before this patch are not in the journal. Check them manually before any retry. Do not run manual wallet scripts alongside the worker.
- Cardano: reserve distinct collateral for script spending; wait for Blockfrost indexing before reporting successful opening/relay/payment/refund; confirmation timeout is ambiguous and must be reconciled. This is not a guarantee of finality. Minimum UTxO and fee calculation still depend on Mesh and the real validator. Platform wallet supplies funds, not the browser wallet. Use only preprod.
- Lifecycle: require future deadlines; protect queued/running openings from edits and cancellation; require adequate bidding/reveal windows for online cutoffs; use one worker process to avoid overlapping shared-wallet transactions. A failed opening may need administrative recovery. Refund after the reveal now requires a fresh Midnight result in the worker, and pending/running relay jobs block refund requests.
- Bid security: new receipts bind tender ID, amount and payout key in database and Midnight modes; save the receipt before transmission; retry same commitment; older unbound receipts are blocked for real escrow. Public receipt status is checked before success is shown. Ledger observations can reconcile failed jobs. Reveal job terminal paths clear their payload; external reveal errors are sanitized. This is not full private storage or proof of vendor identity.
- Real escrow manual release hashes are no longer accepted from buyers; real manual publication is administrator-only recovery. Missing historic escrow event is treated conservatively as potentially real. Administrator recovery must verify references manually; full on-chain provenance verification still needs validator/blueprint.
- Winner validation checks configured deadline, amount and real escrow; ambiguous external relay failures require manual inspection. Placeholder escrow is not sent to Cardano. Database-mode placeholder demo still does not provide a full completed demo lifecycle.
- Database initializer creates missing tables before applying the provided phase 1 migration. Back up your existing database; this does not substitute for missing historical migrations. The install script backs up replaced source and copies offline regression tests.

## Critical payment blocker
The uploaded Compact contract selects a lowest bid; the Cardano scripts lock and release the original full budget. The datum and SetWinner code preserve the original milestone amounts. Example: 3 ADA locked, winning bid 2 ADA, original plan 1+1+1 ADA => 3 ADA would be paid instead of 2. The patch refuses website payment if winning price and original budget differ. This deliberately prevents overpayment but does not implement repricing or return the surplus. Do not fund new lower-bid tenders until the actual Aiken validator and desired policy are reviewed. The existing CLI release script can bypass website policy, so do not manually use it on mismatched tenders. Existing escrow must be handled on its actual deployed contract; changing source does not change a deployed contract.

## Verification performed here
- API imports (37 routes) and worker imports (8 steps).
- `/health` and `/config/chain` return HTTP 200 in isolated smoke tests.
- 10 offline pytest tests pass; SQLite URL is used only to import application, no database operations or chain calls in these tests.
- Python compileall, Node `--check` for 7 `.mjs` scripts, TypeScript syntax/transpile for 36 `.ts`/`.tsx` files, Bash installer syntax.
- Not run: actual Postgres migrations, Next.js typecheck/build, MeshJS transaction construction, Compact compilation, wallet synchronization, proof generation, Cardano/Midnight live transactions, Windows installer. No integration or security audit guarantee.

## Install and test
Use a separate Git branch and disposable database, keep existing `.env` and wallet files local. Stop API, worker, frontend. Follow README.md for Windows and WSL overlay. Never copy mnemonic files or secrets to the assistant. Merge `.gitignore` patterns with your root file, preserve `.cleantender-open`. Before restarting existing funded tenders, reconcile previous submitted transactions. To run offline tests in the backend directory in a clean shell (no real DB):

```powershell
$env:DATABASE_URL = 'sqlite://'
$env:JWT_SECRET = 'offline-test-only'
python -m pip install pytest httpx
python -m pytest -q tests/test_repair.py
Remove-Item Env:DATABASE_URL, Env:JWT_SECRET
```

Do not use the test environment for the actual API/worker. Start those in fresh shells with the real development `.env`.

## Files required for the next integration pass
- `blockchain/escrow/validators/escrow.ak`, `blockchain/escrow/plutus.json`, `blockchain/escrow/aiken.toml` and supporting Aiken source/tests.
- `blockchain/package.json` and lockfile, frontend `package.json`, lockfile, `tsconfig.json`, `next.config.*`, plus remaining frontend assets/config.
- Backend `requirements.txt` or `pyproject.toml`, original migrations/Alembic and any schema setup files.
- WSL `midnight-hello/package.json`, `yarn.lock`, `tsconfig.json`, `src/`, Docker Compose files, tests and generated contract files if practical.
- Sanitized `.env` example showing actual command templates and paths (replace database passwords, API keys, tokens and JWT secrets), current error logs without secrets, and intended winner-payment policy.

Exclude `node_modules`, `.venv`, `.git`, caches, `.next`, private wallet JSON, all real `.env` files, bid receipts, DB exports, logs containing secrets, and `.cleantender-open` journals. Do not delete these from your local environment; just omit them from uploads.
