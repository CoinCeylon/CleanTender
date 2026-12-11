# WSL reliability and recovery

[← Project README](../../README.md)

A lost WSL/indexer connection or an interrupted subprocess can leave an operation uncertain. Check actual ledger evidence before retrying.

## Diagnostic safeguards

- Capture subprocess streams as bytes, independently decode UTF-8/UTF-16 (BOM and ASCII-heavy BOM-less WSL errors), and sanitize diagnostics before writing PostgreSQL TEXT/JSONB. Do not strip arbitrary NUL characters from machine-readable JSON or transaction output.
- Use the same decoder for the redirected opening, bidding/reveal, refund and payment logs. On reader failure, preserve the beginning and end of the diagnostic, not just the final Node stack trace.
- Roll back the previous DB transaction before recording a safe failure/retry. Compute retry backoff from the actual time after the failed command, not from the original claim time. Limit the relay batch to one job per pass. Ambiguous sends and interrupted running jobs still require reconciliation; never automatically resend an uncertain Cardano write.
- Require explicit administrator confirmation on a failed relay requeue; check Blockfrost's original escrow output consumption state and refuse if unknown or spent. This is not a mempool/finality proof: the operator must also rule out pending/unindexed submissions. The check uses `GET /txs/{hash}/utxos` (https://docs.blockfrost.io/) and fails closed if `consumed_by_tx` is absent. A spent escrow is a reconciliation task, not a reason to create a new award.
- The bundled WSL stdout-only reader now performs optional bid polling off the main worker thread, with one read in flight, a backoff on connection failures and a check that the tender/contract is still current before applying a snapshot. The final award reader remains authoritative. Legacy shared-output readers are still serialized. Transaction-producing operations remain serialized and final award/refund reads and Cardano milestone sync can still block their own worker step. Do not run multiple workers to bypass this.
- The admin system-health panel reports the most recent worker contract read and whether it failed, succeeded or is stale. This is not a guarantee of network, proof-server or transaction health. Worker logs show command durations and slow steps.

## Restore the actual services (read-only checks first)

In PowerShell, run `wsl --list --verbose`, then `wsl -d Ubuntu`. Ensure Docker Desktop is running and Ubuntu integration is enabled if Docker is not reachable. Inside Ubuntu:

```bash
cd ~/cleantender/midnight-hello
docker compose ps -a
docker compose logs --tail=60 node indexer proof-server
```

If the original containers exist but are stopped, run `docker compose start`, then verify service health and the configured ports. Do not remove or recreate containers or volumes, reset wallet state, or create a replacement Midnight contract for the affected tender. If the original network cannot be recovered, preserve logs and state for reconciliation; the application cannot reconstruct a lost chain.

## Reconcile an uncertain relay (example tender ID 33)

Run these read-only SQL queries in pgAdmin:

```sql
SELECT id, status, midnight_contract, escrow_tx, winning_bid, awarded_tx
FROM tenders WHERE id = 33;
SELECT id, tender_id, status, attempts, last_error, tx_hash, next_attempt_at, updated_at
FROM relay_jobs WHERE tender_id = 33 ORDER BY id DESC;
```

Use the actual Midnight contract address returned in the first query. In the existing WSL runtime, read it without sending a transaction:

```bash
cd ~/cleantender/midnight-hello
yarn -s vite-node scripts/read-winner.ts <actual-contract-address>
```

Replace the placeholder before running. For a closed reveal with a winner the reader should return exit 0, matching contract/tender terms, `revealClosed: true`, `hasWinner: true`, and the actual `winnerKey`, `winnerPayout` and `lowestBid`. Exit 2 means reveal open; exit 3 means no winner. A connectivity failure or empty reader output proves neither outcome. Do not use a database-mode winner or refund to bypass this check.

With the original network healthy, start demo mode from the Windows root:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1 -Profile demo -Dev
```

A persisted `pending` relay can retry according to its recorded schedule. A previously interrupted `running` relay is marked `failed` on worker startup and is not blindly retried. For a failed job, inspect original escrow on Cardano Preprod, local transaction/worker logs, and pending/unindexed transactions. If no award has already been submitted and the original escrow is confirmed unspent, use the administrator Automation section (`/dashboard/admin#automation`) → **Reconcile & queue relay**, explicitly confirm the inspection. Backend checks the original output again. If the output is spent, unknown, or the reader reports unexpected terms, stop and reconcile instead; do not modify job statuses or delete database rows. The Cardano sync feature only syncs recorded awards, not recovery of an unknown award transaction. If evidence of a previous award exists, obtain and reconcile its transaction before any further writes.

## Validation boundaries

Regression tests cover actual binary child output, UTF-8 and UTF-16 variants, injected NUL rejection on SQLite, retry timestamp, uncertain restart, guarded requeue, poll isolation/stale result, and recorded health evidence. These fixtures are not live Windows, PostgreSQL, WSL, Blockfrost, or chain tests. The complete Next.js build and full browser/live settlement rehearsal remain required locally. No automatic WSL restarts or container recreation are introduced.
