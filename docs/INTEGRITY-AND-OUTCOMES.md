# Procurement integrity and outcome handling

[← Project README](../README.md)

These controls are application safeguards; they do not establish a trustless cross-chain bridge or production security certification.

| Control | Implementation and boundary |
| --- | --- |
| One supplier account, one bid | The bid API locks the tender row before checking another account-linked bidder key; it rejects a new key for the same account. Identical existing commitment retries remain permitted. Multiple accounts and direct ledger access are not prevented cryptographically. |
| Supplier eligibility | Tenders created through the application enable `integrity_policy`. If their published qualification requirements are non-empty, vendors must submit a declaration and a conflict-of-interest declaration and receive a decision from the assigned independent auditor before creating a new bid. The recorded decision is final. The vendor and assigned auditor can view relevant records; administrators can inspect them; the buyer, unrelated suppliers, auditors and public cannot read the declarations. Review is self-reported eligibility, not government registry verification. |
| Audit record | Qualification submission/review timestamps, reviewer ID, reason and independence confirmation requirement; private dispute reporter/resolver/timestamps and reasons. No declarations, secrets or reporter details in public bid or trust-report responses. |
| Formal disputes | The private contract Issues view now distinguishes ordinary concerns and formal disputes. The latter hold new application-initiated payments while any remain open, including already queued but not dispatched releases, manual release recording, and simulated payments. The assigned participants can raise a formal dispute on an active awarded contract; an administrator records a reasoned resolution. Existing buyer/auditor approvals are retained; queued valid payments can resume after all holds clear. |
| Payment dispatch synchronization | The final worker check locks the same tender row used by the dispute API before spawning the release command. Holds cannot reverse or cancel a dispatched transaction. Chain synchronization must still record actual transactions, even if a hold is open. Directly running wallet scripts can bypass application holds; this is not an on-chain freeze or a formal legal arbitration system. |
| Relay preflight | For new integrity-policy tenders in Midnight mode, require the reported winner to match the final ledger bid row and lowest revealed price, match the local account-linked verified reveal and payout binding, verify eligibility if required, and observe that the original Cardano escrow output is unspent. Unknown escrow evidence defers via existing pre-submit retry policy; mismatch/spent escrow requires operator reconciliation. Never substitute a different winner.  |
| Relay evidence | An application preflight record with a SHA-256 digest of the reader snapshot is persisted before relay. The public trust report shows a preflight only when associated with the recorded award's job. This is a trusted application observation, not a signed oracle attestation, independent proof, or live indexer audit. |
| Upload safeguards | Both tender uploads and contract evidence inspect DOCX ZIP member names, required Word parts, member counts, expanded-size/ratio bounds, encryption, symlinks, macro and embedded-object locations. Downloads use attachment disposition and no-sniff/no-store protection. These checks do not fully validate XML or scan malware; PDF/image checks are still signature-based. |

## Outcome semantics

- Distinguish no submissions, no reveals and no eligible winner only when decision evidence supports the reason. Unknown causes remain unknown.
- Refund requested, queued, running, failed and recorded are different states. Do not infer a payment or amount from a budget or job status.
- A cancelled milestone plan is not an active obligation. The public Trust Report distinguishes recorded, pending, simulated and unverified evidence; it excludes private declarations and receipts.
- After reveal, wait for finality and verified award processing. A failed status lookup is not evidence that a write failed. Preserve receipts and journals; reconcile uncertain writes before retrying.
- Use [opening recovery](hackathon/OPENING-RECOVERY.md) and [WSL recovery](hackathon/WSL-RECOVERY.md) for operator diagnostics.

## Local acceptance matrix

Use the isolated test profile for low-risk scenario rehearsals; use demo for genuine local Midnight and Cardano Preprod tests. Never create fictitious transaction references in the live profile.

- [ ] A tender with no submissions expires, shows no-bid/no-winner explanation and separates refund status.
- [ ] At least one submitted commitment is not revealed; after final verification the tender closes with no-reveal/no-winner explanation.
- [ ] A valid winner is selected; no cancellation or refund banner appears erroneously.
- [ ] Cancel a published open tender via existing authorized workflow; inspect recorded reason and refund reference.
- [ ] Verify cancelled tenders with incomplete records display uncertainty rather than invented reasons.
- [ ] Verify queued, running, and failed refund states and failed award verification; no success shown before evidence exists.
- [ ] Verify formal dispute hold and resolution; no new payment before eligible release.
- [ ] Verify buyer, vendor, auditor and admin workspace summaries; unrelated account receives no private cancellation notice.
- [ ] Verify Trust Report print and JSON, transaction links, and simulated labels.
- [ ] Temporarily disconnect the frontend from the API during read-only status monitoring; restore connectivity and verify polling recovers. Do not interrupt or repeat a live financial write for this test.
- [ ] Check responsive layout and dark/light themes, desktop/mobile, and production build.

