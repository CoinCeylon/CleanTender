# Hackathon release gate

Do not mark a test complete merely because a screen exists or a command is configured. Save transaction IDs and screenshots from your own test run. Use a fresh test database, fresh wallets and isolated Midnight development chain; no real funds.

## Preflight

- [ ] Python 3.12/3.13 dependencies installed; offline regression tests pass.
- [ ] Frontend `npm ci` and `npm run build` pass; browser works on desktop and mobile.
- [ ] V2 `aiken check` and `aiken build` succeed; V2 address differs from V1; retain both blueprints.
- [ ] Midnight `yarn compile`, `yarn test:unit`, Docker health, `yarn wait:dust` and `yarn test:local` succeed.
- [ ] PostgreSQL migration helper succeeds; `/ready` reports ready; worker heartbeat observed.
- [ ] Fresh platform and separate auditor wallets exist; sufficient preprod balance and collateral; Blockfrost query succeeds.
- [ ] All five demo profiles work; admin cannot authorize V2 milestones; draft privacy and role redirects work.

## Genuine happy-path rehearsal

- [ ] Create sample 10 ADA tender with 2/3/5 milestones, sufficient deadlines; automatic independent auditor assignment, Midnight deployment and indexed Cardano lock of 12 ADA.
- [ ] Submit 8 and 7 ADA commitments from two vendor accounts; before reveal no bid amount or secret exposed by API/ledger. Download both receipts; test importing backup.
- [ ] Reveal both after bidding closes and before online cutoff. Verify commitment checks reject invalid receipt.
- [ ] After reveal deadline/grace, automatic award records 7 ADA and scales to 1.4/2.1/3.5; inspect Cardano award transaction.
- [ ] Buyer approves each milestone in sequence; wrong auditor denied; assigned auditor authorizes; payment automatically submitted and confirmed exactly once.
- [ ] Final transaction pays vendor and refunds 5 ADA (3 surplus + 2 reserve) to funder, excluding fees. Verify actual outputs, not only database status.
- [ ] Public transparency page displays real tender and links; all milestones released and tender completed.

## Negative paths

- [ ] Separate tender with no valid revealed bids automatically refunds after final verification; no award fabricated.
- [ ] Insufficient balance/invalid deadlines are handled without locking funds.
- [ ] Simulate API unavailable, wallet/indexer unavailable and worker restart on disposable test; preserve journals, verify no duplicate escrow/payment. Never blindly retry uncertain submission.
- [ ] Check login, sign-out, session restoration, expired token, role mismatch, private drafts, account provisioning, empty/loading/error states.
- [ ] Confirm non-demo launch does not permit predictable demo credentials or existing demo tokens.

## Rehearsal for judges

Use several **real, previously executed** demo tenders (one open, one in reveal, one awarded, one completed). Label local Midnight and preprod Cardano clearly. Keep the live UI and genuine explorer evidence ready; show one new action and its asynchronous progress rather than promise a whole tender within a short pitch. Keep a recorded successful run as a fallback, clearly label it as recording. Use the product identity Horosyx / Team Horous. Explain the trusted relayer and platform-managed testnet signing trade-off; non-custodial wallets are future scope.

## Preparation environment results

The archive is a candidate, not a certified release. The final offline test results and unverified items are recorded in `VALIDATION.md`. All live boxes above remain for the operator to complete.
