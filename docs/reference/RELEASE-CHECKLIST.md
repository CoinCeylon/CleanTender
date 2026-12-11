# Release acceptance worksheet — CleanTender

[← Main README](../../README.md)

Record actual results. Leave unknowns blank; do not mark a check passed solely because an offline suite passes. Use a disposable test profile for negative tests and a dedicated testnet setup for live writes. Do not record private keys, secrets or unredacted error payloads.

| Release evidence | Actual result |
| --- | --- |
| Commit SHA / VERSION | |
| Date / operator / profile | |
| OS / installed runtime versions | |
| Database readiness and migration | |
| Backend tests / custom suite | |
| Frontend tests / build / typecheck | |
| Settlement tests / Aiken / Compact tests | |
| Browser smoke test | |
| Cardano authentication / wallet funding / collateral | |
| Midnight node/indexer/proof health / wallet / reader | |

## Workflow gates

- [ ] Buyer creates and publishes valid tender with real local Midnight contract and Cardano Preprod escrow.
- [ ] Vendor A and B submit distinct commitments; private receipts saved securely.
- [ ] Before reveal, API, UI, public report and unrelated accounts do not expose sealed amounts.
- [ ] Bid/reveal deadlines and cutoff work; original receipt opens; invalid opening rejected.
- [ ] Final eligible result equals lowest valid reveal; tied prices retain first valid reveal.
- [ ] Award linked to correct registered vendor; contract accessible only to permitted participants.
- [ ] Vendor history, clarification, bookmark, visits, notification and action links work across sessions.
- [ ] Supplier submits evidence; buyer returns/resubmits/accepts; assigned auditor reviews and authorizes.
- [ ] Sequential settlement, exact amounts and final refund outputs verified; no unauthorized or duplicate payments.
- [ ] Completion and Trust Report distinguish actual recorded transactions, pending and simulated records.

- [ ] Required qualification and conflict declarations remain private; assigned auditor approves/rejects before cutoff; unapproved vendor cannot bid.
- [ ] One supplier account cannot submit a second bidder key; correct identical retries remain safe.
- [ ] Formal disputes prevent new payment dispatch; authorized resolution clears holds only when all are resolved.
- [ ] Cancellation reason, no-winner decision, refund progress and unknown status remain distinct.
- [ ] Royal crest, light/dark appearance, scroll progress, responsive layout, avatar fallback and reduced motion verified in browser.

## Exceptional scenarios

| Check | Environment | Result / evidence / issue |
| --- | --- | --- |
| No bids / all unrevealed | Test then safe live scenario | |
| Equal bids | Test / dedicated integration | |
| Wrong reveal / wrong user | Test | |
| Cancel unpublished draft remains private | Test | |
| Older account-linked bid beyond first page | Test | |
| Receipt import on second browser | Test / demo | |
| Unrelated auditor / losing vendor denied | Test | |
| Duplicate action and worker interruption | Isolated / mock before live | |
| Invalid Blockfrost credential / quota | Mock or isolated | |
| Unavailable WSL/indexer | Isolated | |
| Uncertain write recovery and escrow check | Dedicated test instance | |

## User experience

- [ ] Four workspaces, direct award-to-contract and exact milestone links.
- [ ] Desktop and mobile widths 320, 390, 768, 1440 px; keyboard navigation.
- [ ] Light, dark, system, reduced motion and WebGL fallback.
- [ ] Login, logout, password/session revocation and account isolation.
- [ ] Loading/empty/error states and accurate pending versus confirmed status.

## Live procurement evidence

| Evidence | Actual reference / observation |
| --- | --- |
| Tender ID / initial budget / minimum | |
| Midnight contract / network / reader state | |
| Cardano escrow transaction | |
| Vendor A / B revealed amount (public only) | |
| Winning bid / verified source | |
| Cardano award transaction | |
| Milestone 1 release / actual payout | |
| Milestone 2 release / actual payout | |
| Remaining releases / final refund output | |
| Total paid / budget difference | |
| Trust Report export | |

## Presentation and release

- [ ] Real records prepared at different stages; test profile and recording ready as labeled backups.
- [ ] No credentials, private receipts or documents on projected screen or in repository.
- [ ] Demo accounts remain loopback-only; remote access (if used) separately restricted and verified.
- [ ] Backup state, database and storage; review Git staged files and secrets.
- [ ] Rehearsed pitch, network distinction and trust limitations stated.
- [ ] Critical defects resolved or explicitly documented; no uncertain active escrow writes.

**Decision:** [ ] Accept for hackathon  [ ] Hold for fixes

Operator / date: ____________________

Notes: ____________________
