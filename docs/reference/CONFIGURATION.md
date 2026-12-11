# Configuration reference — CleanTender

[← Main README](../../README.md)

## Backend Settings

Defaults below come from the actual Python `Settings` class, not the demo .env example. Explicit profiles impose additional validation; blank defaults do not make secrets optional in those profiles. Never publish actual values.

| Variable | Type | Code default | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | `str` | `Required` | Required PostgreSQL connection URL (SQLite is used only in isolated fixtures). |
| `APP_ENV` | `str` | `'production'` | Development enables local demo opt-in; production does not. |
| `ENABLE_DEMO_ACCOUNTS` | `bool` | `False` | Shared accounts only in demo; never enable on public service. |
| `CORS_ORIGINS` | `str` | `'http://localhost:3000'` | Comma-separated explicit browser origins. |
| `ADMIN_API_KEY` | `str` | `''` | Privileged integration secret; generate independently. |
| `RELAYER_READ_COMMAND` | `str` | `''` | Read final/public Midnight state; {contract}. |
| `RELAYER_RELAY_COMMAND` | `str` | `''` | Cardano award; {escrow_tx}, {winner_file}. |
| `RELAYER_WORKDIR` | `str` | `''` | Absolute Cardano scripts directory. |
| `RELAYER_READ_OUTPUT_FILE` | `str` | `'winner.json'` | Temporary winner output filename. |
| `RELAYER_COMMAND_TIMEOUT_SECONDS` | `int` | `240` | General command timeout in seconds; shipped demo example sets 720. |
| `RELAYER_MAX_ATTEMPTS` | `int` | `5` | Maximum relay attempts. |
| `RELAYER_BACKOFF_SECONDS` | `int` | `30` | Initial retry backoff seconds. |
| `WALLET_DIR` | `str` | `''` | Wallet directory override; distinct absolute path required in production. |
| `STORAGE_DIR` | `str` | `'./storage'` | Tender document file storage; isolate per profile. |
| `MAX_UPLOAD_MB` | `int` | `10` | Default upload size setting in MB. |
| `BLOCKFROST_PROJECT_ID` | `str` | `''` | Preprod API credential; secret. |
| `BLOCKFROST_BASE_URL` | `str` | `'https://cardano-preprod.blockfrost.io/api/v0'` | Cardano API endpoint. |
| `WORKER_INTERVAL_SECONDS` | `int` | `30` | Worker cycle interval; execution can take longer. |
| `AUDITOR_USER_ID` | `int` | `0` | 0 auto assignment for new tenders; legacy recovery only otherwise. |
| `AUTO_SETTLE` | `bool` | `True` | Automatically queue eligible settlement work. |
| `REVEAL_FINALITY_GRACE_SECONDS` | `int` | `120` | Finality grace before award/no-winner processing. |
| `WINNER_SOURCE` | `str` | `'database'` | midnight for real local chain; database for simulator. |
| `RELAYER_READ_WORKDIR` | `str` | `''` | Optional subprocess working directory; falls back to relayer_workdir. |
| `MIDNIGHT_SYNC_INTERVAL_SECONDS` | `int` | `120` | Routine public ledger polling interval. |
| `ALLOW_PLACEHOLDER_CHAIN_REFS` | `bool` | `False` | Database-mode simulation only; forbidden in production. |
| `OPEN_TENDER_COMMAND` | `str` | `''` | Automatic opening; {tender}. |
| `OPEN_TENDER_TIMEOUT_SECONDS` | `int` | `1800` | Opening command timeout. |
| `REFUND_COMMAND` | `str` | `''` | Pre-award refund; {escrow_tx}. |
| `MIDNIGHT_DEPLOY_COMMAND` | `str` | `''` | Deploy contract; {tender}, {budget}, {bidding_end}, {reveal_end}, {minimum}. |
| `MIDNIGHT_BID_COMMAND` | `str` | `''` | Place commitment; {contract}, {bidder}, {commitment}. |
| `MIDNIGHT_REVEAL_COMMAND` | `str` | `''` | Reveal; {contract}, {secret}, {amount}, {payout}. |
| `MIDNIGHT_CUTOFF_MINUTES` | `int` | `10` | Online submissions stop this many minutes before each chain deadline. |
| `RELEASE_COMMAND` | `str` | `''` | Release next milestone; {prev_tx}. |
| `JWT_SECRET` | `str` | `''` | Signing secret; generate independently; rotation ends existing sessions. |

## External process and profile settings

| Variable | Consumer | Purpose |
| --- | --- | --- |
| `CT_PROFILE` | Python / Node / launcher | Select demo, test, production; no profile uses legacy mode with restrictions |
| `API_URL` | Cardano scripts / launcher | API publication endpoint; not a Python Settings field |
| `BLOCKFROST_KEY` | Cardano scripts | Legacy alias; explicit profile maps project ID to key; shell overrides must be checked |
| `NEXT_PUBLIC_API_URL` | Next.js | Browser-reachable API base; build-time public variable |
| `NEXT_PUBLIC_ENABLE_3D` | Next.js | Set false to disable WebGL visual, not package resolution |
| `NEXT_PUBLIC_ENABLE_DEMO_LOGINS` | Legacy wallet context | Guards legacy demo wallet shortcut; not needed for backend-discovered demo login accounts; leave off |
| `MIDNIGHT_NETWORK` | Midnight runtime | local (default), preview, preprod |
| `MIDNIGHT_SEED` | Midnight wallet | Required on non-local network; local can use test seed; secret |
| `MIDNIGHT_STATE_PASSWORD` | Midnight private-state provider | Required non-local; preserve existing configured password; local has test-only fallback |
| `MIDNIGHT_PROOF_SERVER` | Midnight runtime | Proof-server override for public networks |
| `MIDNIGHT_FULL_DUST_HISTORY` | Midnight wallet | Set 1 to disable wallet history optimization |
| `LOG_LEVEL` | Midnight session | Default warn |
| `CT_BROWSER_URL`, `CT_BROWSER_API` | Browser smoke test | Override test web/API URLs; must still be test profile |
| `CT_V1_TEST_DIR`, `CT_V1_PYTHON` | Release check | Internal disposable runner paths; launcher sets these |

The Python configuration ignores unknown fields. `MIDNIGHT_INDEXER_URL` and `MIDNIGHT_INDEXER_WS_URL` are not backend Settings fields; actual runtime endpoints live in `midnight-hello/src/config.ts`. The `API_URL` example is used by the Node integration, not Python settings. The legacy demo wallet flag is distinct from the demo account feature.

## Profile isolation

Use the matching example in `backend/.env.example`, `.env.test.example` or `.env.production.example`; the selected live file must exist. Test/production databases require matching suffixes and separate storage, and are bound to one profile. Test mode disables external chain execution. Production mode is Cardano Preprod only, with separate absolute wallet directory and no shared demo credentials. See [environment profile guide](../ENVIRONMENT-PROFILES.md).

Secrets should be supplied privately. Environment variables in a process can override file values; stop services and start a fresh shell after credential updates. Use `python check-cardano.py` for the read-only live authentication test and `python doctor.py` for local configuration checks.
