# Cardano milestone escrow — V2

Active validator for new CleanTender tenders. From this directory, with Aiken v1.1.24 installed:

```bash
aiken check && aiken build
```

Confirm `plutus.json` was generated in this directory. The validator is intended to enforce proportional milestone schedules, distinct buyer/auditor signatures, preservation of value and final surplus return. Never replace it with the V1 artifact. Do not fund a tender until compilation and dedicated Preprod acceptance succeed. Preserve the exact blueprint used for funded outputs. See the [operator guide](../../docs/OPERATOR-GUIDE.md#6-blockchain-design) for managed signer and trusted relay boundaries.
