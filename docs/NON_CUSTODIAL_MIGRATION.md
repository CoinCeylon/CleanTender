# Non-custodial settlement: next contract version

Status: design specification only. Do not lock buyer-owned funds using the existing managed-wallet scripts. This update implements per-tender **account** assignment, not independent wallet custody.

## Current trust boundary

- V2 uses the same platform-controlled funding key in `wallet.json` and auditor signer in `auditor.json` for every tender. The assigned auditor's account authorizes the worker at the application layer; it does not prove possession of that signer.
- Browser CIP-30 connectivity provides an address and balance, not authentication or a transaction witness. Testnet network ID alone does not distinguish Preview and Preprod.
- The existing validator requires buyer signatures for `SetWinner` and `Cancel`, and buyer plus auditor signatures for `Release`. It does not verify the Midnight result itself. Switching to user keys without redesigning the automated award/refund path could strand funds.

## Proposed V3 flow

1. Each privileged account links a Cardano payment key by signing a server-issued, short-lived, single-use challenge with CIP-30 `signData`. Verify CIP-8 COSE structure, Ed25519 signature, address/key hash, exact user/session/domain/network/challenge binding and expiration on the server. Do not accept an unverified wallet address as identity. Ensure independent buyer/auditor keys, and provision verified auditor accounts before opening.
2. The allocator chooses a verified auditor and snapshots buyer key, auditor key, relayer authorization and refund destination in immutable tender/contract terms. Existing V2 locks stay with V2; wallet rotation cannot silently change existing contract authority.
3. Build unsigned funding transaction using buyer-provided public UTxOs, change address, protocol parameters and exact escrow datum/value. Show the outputs and fee in the wallet; buyer signs locally and submits or returns witnesses. Verify the actual confirmed transaction and datum before publication. Never trust a client-reported hash alone. Handle rejection, expired plans, stale UTxOs and ambiguous submissions idempotently.
4. Separate the narrowly scoped relayer authority from buyer and auditor keys. For automated award/refund, redesign the validator to enforce the deadline, correct escrow/tender identity, allowed state transitions and a verifiable attestation of the final Midnight result. An authorized relayer signature alone is a trust assumption, not a proof. Consider threshold attestations; document the trust model and fail-closed recovery policy. Relayer cannot redirect refunds or release vendor funds independently.
5. For milestone release, prepare an unsigned transaction that spends the exact current escrow UTxO. Buyer and auditor inspect the same immutable transaction body and sign through their own wallets; combine witnesses only for that body hash. Require both independent signatures, check inputs, outputs, collateral, change, fees, expiry and milestone sequence. Rebuild and request fresh signatures if the transaction body changes. A relayer can sponsor operational fees and submit the completed transaction, but cannot sign on users' behalf.
6. Verify confirmed on-chain transactions against the expected action and datum before updating PostgreSQL. Keep durable idempotent signing jobs and never auto-resubmit uncertain spends. Midnight currently uses a platform relayer; vendor-owned Midnight signing is a separate integration and cannot be achieved merely by connecting a Cardano wallet.

## Acceptance gate

No V3 feature should be enabled for funds until validator compilation and adversarial tests, CIP-30 signing/witness interoperability, testnet fund/release/refund paths, concurrent UTxO handling, session isolation, and recovery from stale/expired transactions are tested. Include wrong-signer, wrong-payout, double-spend, premature-award, false-result, missing-signature, relayer compromise and refund scenarios. Keep V2 operational with its original key configuration until all old escrows are settled.
