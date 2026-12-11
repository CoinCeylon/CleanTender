# Opening recovery

[← Project README](../../README.md)

For a failed draft in the local demo profile. Do not reset chain state, wallets or volumes.

## Inspect and recover a failed draft (example tender ID 39)

The utility is intentionally operator-only and offline. Keep API, worker and manual blockchain operations stopped throughout. Do not assume stopping a parent process stopped its WSL children. Check previous complete logs, Midnight ledger/deployment history and Cardano wallet/escrow history for **all** attempts for this tender. Missing addresses, a failed exit, and a sync error do not by themselves prove no transaction was submitted. If you cannot establish no deployment or funding, do NOT reset. Recover the existing chain state through an administrator; if necessary prepare a separate demo tender only after resolving any uncertain funding. Never alter a deployed contract's deadlines.

From PowerShell in `backend` with the existing virtual environment activated:

```powershell
$env:CT_PROFILE = 'demo'
python recover_opening.py 39
```

Read-only inspection validates the failed draft state, database chain references, published history, indexed bids and the expected journal format. It rejects known contract/escrow, uncertain Cardano lock, published or incomplete journal. Legacy or uncertain Midnight deployment needs positive operator reconciliation even if no address is recorded. It cannot query or prove chain non-submission on your behalf.

Only **after** verifying no deployment/funding occurred, supply your actual reconciliation note (no secrets):

```powershell
$evidence = Read-Host 'Record the checks you actually performed and their results'
python recover_opening.py 39 --apply --evidence "$evidence"
```

At the prompt type `RESET 39 NO CHAIN WRITES` only if true. This archives the original active journal under `.cleantender-open/recovery-archive/`, records `open_reset` in the existing `chain_events` table, and changes the derived opening state to idle. No tender history is removed. If the database commit fails or the command is interrupted, keep services stopped and inspect the archive and event; filesystem and database updates are not one atomic transaction. Do not repeat blindly. The utility is restricted to explicit demo profile, the standard opening command and an absolute scripts workdir.

Start the normal demo launcher, refresh the tender page, open **Edit draft / attach documents**, set bidding end at least 60 minutes from now and reveal end another 30 minutes later, save, and click **Open bidding automatically**. Confirm the updated deadlines in the page. The actual minimum is ten minutes plus your online cutoff; the worker rechecks it before launching. A deployment that consumes the available lead time can still require reconciliation.

## Safeguards and limits

- Failed drafts stay frozen until operator reset. Queued/running and published tenders remain protected. Same-terms retry of known contract/escrow still follows the original journal; legacy journals with unrecorded deployment and newly uncertain Midnight submissions cannot automatically redeploy. Operator-supplied known addresses must be independently verified.
- New `deploySubmitting` journal flag is saved before invoking the Midnight deployment subprocess and cleared on success. A subprocess failure or timeout leaves it uncertain; no automatic inference from stderr is used to reset it.
- Failed opening logs are retained in the OS temporary folder. The worker reports the path. Logs may contain sensitive diagnostics: keep private, review and redact before sharing. Successful logs are still removed. Logs do not survive arbitrary OS temp cleanup.
- Local port preflight and selected SDK error fields improve diagnostics but cannot establish finality or wallet health. No persistent wallet session, automatic container restart, detailed real-time phase telemetry, or trustless reconciliation is introduced.
- Before sending new escrow after deployment, recheck that at least 10 minutes remain. Existing deployment can still require manual recovery if its deadline has expired. Never modify an on-chain deadline via SQL.

## Verification

Run `powershell -ExecutionPolicy Bypass -File .\check-v1.ps1` from project root. The offline tests are not live-chain acceptance. On Windows, verify PostgreSQL, full Next build, WSL copy, service connectivity, and a fresh real tender. Exercise recovery in a disposable demo database with an actually unfunded failure, and check that funded/uncertain cases remain blocked. Never intentionally interrupt a live wallet submission for a demo.
