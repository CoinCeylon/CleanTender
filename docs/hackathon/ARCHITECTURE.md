# Architecture and trust boundaries

```mermaid
flowchart TD
    U[Buyer / Vendor / Auditor / Admin] --> W[Next.js UI - role workspaces]
    V[Public visitor] --> W
    W --> A[FastAPI - authentication and authorization]
    A --> D[(PostgreSQL - accounts, bids index, jobs, evidence metadata)]
    A --> F[Restricted evidence file storage]
    D --> B[Single background worker / trusted relay]
    B --> M[Local Midnight - Compact sealed bid contract]
    B --> C[Cardano Preprod - Aiken V2 escrow]
    M --> B
    C --> B
    D --> R[Public evidence snapshot / trust report]
```

## State and data flows

- Publication: validate tender and plan, assign auditor, deploy compatible Midnight contract, lock budget plus V2 reserve, persist references.
- Bid: vendor browser generates receipt and commitment. Backend stores restricted account association and queues commitment on Midnight. Secret is needed at reveal; never disclose it to competing users or through public report. Operator trust remains required.
- Reveal: deadline, ownership and cryptographic commitment match; actual ledger is the winner source in demo. Contract keeps first valid reveal on ties. Worker observes the final result and relays payout key and winning value to Cardano. The trusted relay is not a cryptographic cross-chain bridge.
- Contract: winning bidder key resolves to registered account only where association is verified; legacy anonymous awards may remain unidentified. Supplier uploads private evidence. Buyer and assigned auditor approvals are checked by API; Cardano signing uses platform-held testnet keys.
- Settlement: effective milestone plan in integer lovelace is proportional to winning bid. Final V2 transaction returns surplus/reserve; actual output verification is required. The public trust report summarizes matching recorded evidence, not an independent chain audit or proof that work was delivered.

## Security and limitations

JWT session versioning, server-side role and resource checks, suspension, account audit history, rate limiting, scoped private receipts, restricted evidence and public report allowlist. A single worker lock limits duplicate jobs; uncertain external writes still require reconciliation. Test profile uses a separate database and simulator, not blockchain execution. Production profile is isolated testnet staging. Mainnet, non-custodial signing, stronger identity privacy, legal supplier verification, MFA, secure recovery, malware scanning and formal audit remain outside v1.

## Source landmarks

- `midnight-hello/contracts/tender.compact`: commitment/reveal/minimum/lowest bid; no business identity.
- `blockchain/escrow-v2/validators/`: escrow validator; scripts in `blockchain/scripts/`.
- `backend/app/services/`: lifecycle, relayer, chain actions, simulation, settlement.
- `backend/app/routers/trust_report.py`: explicit public evidence fields.
- `frontend/content/`: editable public content; `frontend/app/theme-tokens.css`: visual tokens; `frontend/lib/visuals/`: 3D render.
