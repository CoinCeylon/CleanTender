# Demo runbook

## Release gate (operator signs off)

Record actual results, not assumed passes. After installing dependencies, run `powershell -ExecutionPolicy Bypass -File .\check-v1.ps1` at the project root. Verify migrations on a backup/isolated database first; launch demo profile. The live checks below are not performed in the packaged environment.

- [ ] Full production build / TypeScript / all offline tests pass locally.
- [ ] `/health`, `/ready`, `/config/chain` report expected demo settings; worker heartbeat and WSL container health checked.
- [ ] In Ubuntu, `cd ~/cleantender/midnight-hello`, `yarn test:unit`, `yarn wait:dust`, `grep -n winnerKey scripts/read-winner.ts`. Run `yarn test:local` only against a disposable integration chain and dedicated test state. No resetting live demo volumes.
- [ ] In Windows `blockchain/escrow-v2`, `aiken check` and compatible compiled V2 blueprint. Do not overwrite a blueprint used by existing escrow with a different contract. In `blockchain/scripts`, `node --experimental-wasm-modules wallet-status.mjs --check`. Confirm adequate spendable Preprod funds plus separate collateral.
- [ ] All five demo login shortcuts; no admin manual visible publicly; sign out clears session; buyer/vendor sessions separate. Use separate browser profiles for vendor A/B or separate tab sessions; never overwrite private receipts.
- [ ] Desktop/mobile (320, 390, 768, 1440px), light/dark/system, keyboard navigation, pause 3D/reduced motion, console/network errors, error states. `NEXT_PUBLIC_ENABLE_3D=false` is a visual fallback after restart/rebuild; dependency installation remains necessary.

## Scenario (example inputs, not measured results)

Computer equipment procurement; 10 ADA budget; milestones 2, 3, 5 ADA; vendor A 8 ADA, vendor B 7 ADA. Minimum feasible bid 5 ADA. Allow at least 30 minutes each for bidding and reveal in rehearsal, or longer depending on proof latency, configured cutoff (default 10 minutes) and finality grace. Don't adjust actual on-chain deadlines in SQL. Expected V2 lock 12 ADA; winning bid 7 ADA; effective milestones 1.4, 2.1, 3.5 ADA; final 5 ADA refund to funding wallet (3 surplus + 2 reserve, excluding network fees). Confirm actual outputs. Set AUTO_SETTLE=false only if you want to demonstrate manual payment/refund initiation; otherwise authorized payments can be automatically queued by the worker. Restart services after configuration changes.

1. Admin: verify readiness, buyer/vendor/auditor accounts, no production credentials on screen.
2. Buyer: create draft, add requirements and milestones, upload a test document, publish. Confirm escrow and Midnight reference, assigned auditor.
3. Vendors: submit qualification and conflict declarations where required; the assigned auditor records eligibility before bidding. Connect separate Preprod payout wallets, submit bids, download receipts. Verify buyer API, public list and trust report do not disclose prices or private identities before reveal. Verify unrelated users cannot manage drafts.
4. After the bidding deadline, reveal each receipt before cutoff. Test incorrect secret/amount in a separate safe test; no private secret shown in recording. Confirm both prices and synchronized phase UI. After reveal/finality, expected winner B; inspect award, verify supplier identity and access; losing vendor denied contract.
5. Vendor B: submit evidence. Buyer reviews; auditor requests correction before authorization; vendor resubmits; buyer accepts; independent auditor authorizes. Check other accounts cannot pay. Repeat all milestones in order; inspect each Cardano transaction and final refund. Buyer sees contract completion.
6. Public: open Transparency > Trust report. Show actual recorded references, approvals, and budget difference; print/save PDF or download JSON. Compare transactions in Preprod explorer and Midnight reader independently.

## Exceptional scenarios

Use the isolated test profile first. Create new tenders, not existing live escrow; preserve state.

| Scenario | Expected result | Local result |
|---|---|---|
| No bids | Test cancels; demo real refund only after verified no-winner + finality | TBD |
| All bids unrevealed | No award; refund after final verification in real mode | TBD |
| Equal valid prices | First valid reveal wins on Midnight; simulator aligns | TBD |
| Wrong secret/amount or wrong vendor | Rejected; no price disclosed prematurely | TBD |
| Wrong auditor / unrelated vendor | Denied | TBD |
| Cancel draft or open tender | Draft cancels; real locked escrow requires confirmed refund | TBD |
| Duplicate payment click | One requested payment; no duplicate transfer | TBD |
| Worker interruption / uncertain tx | Stops or reconciles, no blind retry | TBD |
| Wallet/provider unavailable | Honest pending/error state; no false award | TBD |
| Receipt recovery | Import saved JSON, keep account scope | TBD |

For real no-winner, the worker must confirm the actual closed Midnight state, wait finality and pending reveal jobs, and verify tender terms before refunding. If a transaction fails or times out, save the relevant logs and recorded hashes privately. Do not delete journals, recreate wallets, reset chain state or retry an uncertain payment. Independently inspect the spent escrow UTxO, successor output, expected datum and transaction outputs; use existing administrator sync where appropriate. An unresolved mismatch is a demo blocker, not something to hide.

## Evidence sheet

| Evidence | Actual value / link |
|---|---|
| Commit SHA / release version | |
| Date / tester / profile | |
| Full build result | |
| Tender ID | |
| Midnight contract / verified reader output | |
| Cardano escrow lock tx | |
| Award tx | |
| Milestone 1 tx | |
| Milestone 2 tx | |
| Final milestone / refund output | |
| Trust report JSON / PDF | |
| Simulated backup tested | |
| Exceptions checked | |

## Judge-day plan

Prepare actual tenders in open, reveal, awarded and completed stages. Avoid waiting on proof generation during a 5-minute presentation. Execute one small safe live action and use real previously recorded outcomes for other steps. Record a genuine successful rehearsal for fallback; label any recording and simulated test profile clearly. Use the test profile if external services fail; it never transfers funds. No fabricated records or claims. Sign off on all critical live gates before release tagging.
