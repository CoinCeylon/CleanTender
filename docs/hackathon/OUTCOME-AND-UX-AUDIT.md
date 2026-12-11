# v1.0.3 — Outcome and reliability polish

**Scope:** the supplied v1.0.3 full source plus the opening-recovery patch. This is a cumulative reliability patch, not a new product release. No schema migration, new package dependency, Compact contract or Aiken validator change is required beyond the existing v1.0.3 requirements.

## Installation

1. Stop frontend, backend, worker and manual chain-writing commands. Back up the repository, database, wallets, receipts, storage and transaction journals.
2. Extract the cumulative patch into the CleanTender repository root. Review the Git diff, especially if locally modified. The archive preserves `.env`, `.env.local`, manifests, wallets, journals and data. It overwrites matching application source files.
3. If the earlier opening-recovery patch's two Midnight scripts have not already been installed, copy the bundled scripts from the Windows repository into the existing Linux runtime. Do not reset Docker volumes or wallets.

   ```bash
   cp -v /mnt/d/Workspace/CleanTender/midnight-hello/scripts/{deploy-tender,session}.ts ~/cleantender/midnight-hello/scripts/
   cd ~/cleantender/midnight-hello
   docker compose ps
   MIDNIGHT_NETWORK=local yarn wait:dust
   ```

4. Run the existing local gate from PowerShell at the repository root:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\check-v1.ps1
   ```

5. Start the application using the usual profile. The underlying v1.0.3 schema is still required. Revisit a historically cancelled tender, then exercise the acceptance matrix below. Do not reset or edit a failed opening's parameters without the reconciliation procedure in [OPENING-RECOVERY.md](OPENING-RECOVERY.md).

## Audit findings and implemented changes

| Situation | Problem in previous presentation | Improvement |
| --- | --- | --- |
| No bids submitted | Cancelled without an explanation | Record no-winner observation and distinguish no submissions when the decision evidence includes the bid list |
| Commitments but no reveals | Generic cancellation | Record no-reveal reason from final reader evidence or simulated decision |
| No eligible winner | Generic cancellation | Distinguish no-winner decision from a relay failure; do not claim specific invalidity without evidence |
| Buyer/admin cancellation | Status alone | Record direct cancellation or refund dispatch reason; distinguish draft withdrawal |
| Historical cancellation | No recorded reason | Use matching recorded no-winner evidence where available; otherwise explicitly show reason not recorded |
| Refund queued/running | Could be mistaken for returned funds | Separate status, explain checks and pending confirmation |
| Refund failure | Failed transaction may be uncertain | Operator reconciliation required; no blind manual retry instructions |
| Successful recorded refund | No explanation in outcome | Link matching recorded Cardano refund reference only with real publication provenance; no invented amount or transaction |
| Simulated cancellation | Potential confusion with real blockchain | Explicit simulated outcome; no real transaction link |
| Reveal elapsed, no award yet | Indefinite generic waiting | Distinguish finality, queued/processing, no winner, failed relay/operator review and pending recording |
| Cancellation controls unavailable | Disappearing actions | Explain active reveal, pending finality or winner processing; show status-read errors |
| Cancelled milestone plan | Looks like unpaid work | Display original planned milestones, not active obligations; report marks award not_awarded and milestone payments not_applicable |
| Formal dispute | Some payment screens lacked a clear hold explanation | Explain formal hold and disable affected controls; server-side safeguards remain authoritative |
| Opening status lookup fails | Initial idle or stale progress may be misleading | Poll even after a failed lookup, require known status before opening, explain unknown outcome |
| Bid/reveal status lookup fails | Initial failed read could stop polling | Continue status checks, show unknown/stale status and keep the original receipt; no promised proof latency |
| Vendor participation | Generic cancelled state | Show recorded reason and refund state, link to outcome |
| Buyer/auditor/admin directory | Generic cancelled status | Paginated opt-in outcome summary and direct link |
| Notifications | Cancellation/refund missing | Role-scoped notifications collected on existing notification polling, deduplicated by existing event-key scheme; up to 100 latest cancelled records in scope per collection |
| Trust Report | Cancelled award labelled pending, planned payments unclear | Report version 3 includes outcome projection, not_awarded/not_applicable, and matching refund transaction where supported |
| Timeline and public data | New reason text could expose internal information | Public reason and source codes strictly allowlisted; raw diagnostics, journal contents, bidder keys, amounts and identities not added to outcome projection |

## API and evidence design

- `GET /tenders/{id}/outcome`: authorized with the same visibility policy as tender details. Returns `reason`, `reason_evidence`, `source`, `refund_state`, `refund_transaction`, `waiting_state`, `indexed_commitments`, `indexed_reveals` (null before bidding closes), `cancelled_at`.
- `GET /tenders?include_outcomes=true`: enriches cancelled tenders in the permitted paginated result; default marketplace query does not request these additional snapshots.
- `GET /my/participation` and `/my/participation/{id}`: cancelled entries include the outcome projection.
- `GET /tenders/{id}/actions`: adds finality, relay-block and payment-hold indicators; does not change transaction eligibility.
- `GET /tenders/{id}/trust-report`: version 3 includes `outcome`; cancelled award/payment states use `not_awarded` / `not_applicable`.
- Existing `chain_events` records carry new `no_winner_verified` and `tender_cancelled` observations, and bounded reason codes on refund events. These are application observations, not independent chain attestations.

Cancellation is separate from settlement. `recorded` means the application has a refund event and matching real publication provenance, not a fresh independent chain audit. Indexed counts can lag the ledger; they are not used to invent a legacy cancellation cause. An old cancellation with only an exact no-winner relay result plus a subsequent refund request and event is labelled historical no-winner evidence, not a verified count of unrevealed bids. No transaction amount is inferred from the original budget. Uncertain outcomes remain operator tasks.

## Local acceptance matrix

Use the isolated test profile for low-risk scenario rehearsals; use demo for genuine local Midnight and Cardano Preprod tests. Never create fictitious transaction references in the live profile.

- [ ] A tender with no submissions expires, shows no-bid/no-winner explanation and separates refund status.
- [ ] At least one submitted commitment is not revealed; after final verification the tender closes with no-reveal/no-winner explanation.
- [ ] A valid winner is selected; no cancellation or refund banner appears erroneously.
- [ ] Cancel a published open tender via existing authorized workflow; inspect recorded reason and refund reference.
- [ ] Verify older cancelled tenders with incomplete records display uncertainty rather than invented reasons.
- [ ] Verify queued, running, and failed refund states and failed award verification; no success shown before evidence exists.
- [ ] Verify formal dispute hold and resolution; no new payment before eligible release.
- [ ] Verify buyer, vendor, auditor and admin workspace summaries; unrelated account receives no private cancellation notice.
- [ ] Verify Trust Report print and JSON, transaction links, and simulated labels.
- [ ] Temporarily disconnect the frontend from the API during read-only status monitoring; restore connectivity and verify polling recovers. Do not interrupt or repeat a live financial write for this test.
- [ ] Check responsive layout and dark/light themes, desktop/mobile, and production build.

## Verification in preparation environment

- 165 backend tests passed in isolated SQLite fixtures, including 17 new outcome tests and the inherited opening recovery suite.
- 40 frontend Node tests passed (logic and source-level regressions).
- Four settlement and five opening journal guard tests passed.
- 91 frontend TypeScript/TSX files syntax-transpiled with zero error diagnostics (not full semantic type checking).
- Total: 214 passing automated tests. No chain writes were performed by this test run.
- Full npm dependency install could not complete offline: `undici-types@6.21.0` was not cached (`ENOTCACHED`). The production Next.js build, semantic type checking, browser rendering, actual PostgreSQL migrations and live blockchain acceptance remain required on the operator's machine.

## Boundaries / remaining work

This is a source-level audit of procurement and transaction lifecycle presentation, not an exhaustive full-product security or accessibility audit. Existing qualification, delivery return, authorization and completion workflows were reviewed for integration and retained. The patch does not implement a new live deployment progress protocol, independent wallet custody, on-chain dispute holds, a trustless relay, comprehensive malware scanning, or an automatic safe reconciliation mechanism. It does not change escrow contract rules, reset pending transactions, or promise instant blockchain confirmation. No actual local machine files or database state were inspected. Preserve v1.0.3 and the operator's prior changes; test before recording the submission video.
