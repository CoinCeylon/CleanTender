# CleanTender — 5-minute pitch

Replace placeholders with actual team members, event name, demo URLs and verified transaction evidence. Slide deck is editable. Never claim the live workflow was tested unless you have completed the runbook.

**0:00–0:45 — Problem.** Public procurement is consequential: in 2023, procurement expenditure was 12.7% of GDP across OECD countries (OECD, Government at a Glance 2025). Procurement must balance confidentiality during competition with accountability afterwards. Price exposure can undermine fair competition, and payment accountability is a different challenge. We focus on a specific mechanism, not eliminating corruption in general.

**0:45–1:15 — Product.** CleanTender by Horosyx connects buyer, supplier, independent auditor and administrator in one workflow. A buyer publishes requirements, suppliers submit sealed commitments, then reveal, the winner is recorded, delivery is reviewed and payment is authorized. Show the marketplace and role-specific workspaces.

**1:15–2:15 — Why Midnight.** The Compact contract binds each sealed bid to its tender, secret, amount and payout key. During bidding, other participants see commitments, not prices. After the reveal window opens, valid reveals become public; the contract retains the lowest valid price. Ties retain the first valid reveal. Show two genuine bid receipts without exposing secrets; show sealed buyer view and reveal result from a prepared tender.

**2:15–3:15 — Why Cardano.** Cardano Preprod escrow holds funds against milestones. Our trusted relay carries the verified result to the escrow. The application verifies delivery and requires separate buyer and assigned auditor approval before the payment workflow. Show supplier evidence, independent review and a confirmed transaction from the rehearsal. Note platform-managed testnet signers, not decentralized independent wallet authorization.

**3:15–4:15 — Trust report.** Show actual tender budget, winning price, recorded approvals and payment references. Follow an actual Preprod explorer link. A trust report summarizes records, not an independent audit; the audience can inspect the underlying evidence. Explicitly distinguish the test simulator and live testnet.

**4:15–5:00 — Impact / ask.** We propose measuring first-time task completion, valid bid/reveal rate, time to award, approval turnaround and payment reconciliation. We have not validated impact with real buyers yet. Invite a pilot with a university procurement team and supplier volunteers. Next: stronger identity verification, non-custodial signing, independent relay verification, formal security audit and production safeguards.

## Judge Q&A

- Why not a database? Database handles management and private files; contracts enforce commitment consistency and constrain escrow spending. The trusted relay is a limitation.
- Is it zero knowledge end-to-end? No. Midnight supports programmable privacy; this prototype's concrete confidentiality mechanism is sealed commitments and reveal. The platform operator can link accounts to bids, and valid prices become public. Do not claim operator-independent anonymity.
- Is lowest price always best? No. MVP supports feasible price-only selection after required application-level qualification review; richer independent identity verification and multi-criteria evaluation are future work.
- What if no one reveals? No winner is fabricated. Real refund waits for verified closed state, finality and pending job checks; simulation cancels without funds.
- What if a payment fails? The system blocks blind re-submission of uncertain writes; operator reconciliation with actual escrow output is required.
- Are these real funds? No, Cardano Preprod test ADA; local Midnight chain. The production profile is restricted testnet staging, not mainnet.
- What distinguishes the project? End-to-end procurement plus separate competition and settlement contracts and a public evidence report. No claim of being the first or only such platform.
- Revenue model? Hypothesis: software subscriptions for procurement organizations and optional integration/support. No claimed customers, revenue, market share or partnerships.
