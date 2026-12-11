# Contributing to CleanTender

Use a feature branch and keep changes focused. Read the [README](README.md) and [operator guide](docs/OPERATOR-GUIDE.md) before setting up a disposable local environment.

- Discuss major protocol, authorization or custody changes before implementing them.
- Include reproduction steps, rationale, affected roles and test evidence in a pull request. Update relevant documentation when behavior changes.
- Run `powershell -ExecutionPolicy Bypass -File .\check-v1.ps1` on the supported environment. Record actual results and distinguish offline checks from live testnet acceptance.
- Use isolated test databases, wallets and runtime state. Never commit credentials, private keys, tender documents or private receipts. Do not use real funds.
- Submit only material you have the right to contribute; project contributions are under [Apache-2.0](LICENSE), with third-party notices preserved.

For vulnerabilities, follow [SECURITY.md](SECURITY.md) instead of publishing exploit details in an issue.
