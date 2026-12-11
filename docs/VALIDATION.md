# Validation record — Hackathon MVP candidate

## Executed in the preparation environment

| Check | Result |
|---|---|
| Python pytest, isolated SQLite / mocked chain operations | 52 passed |
| Node settlement tests (including 100 generated valid plans) | 4 passed |
| TypeScript/TSX syntax transpilation across frontend and Midnight | 47 source files, zero syntax diagnostics |
| Cardano JavaScript syntax (`node --check`) | Passed |
| `bash -n install-ubuntu.sh` | Passed |
| Alembic revision discovery | 0011 (head) |
| Frontend/Cardano manifest and lockfile root agreement | Passed |

The Python tests cover role authorization, private draft access, account provisioning, auditor assignment and workload balancing, demo account opt-in and session disabling, schema detection, heartbeat, transaction guards and settlement calculations. They are not a PostgreSQL integration or a cryptographic test. The JS tests exercise pure arithmetic, not MeshJS network calls. Transpilation is not type checking or browser rendering.

## Not verified here

- Installation of all locked npm/Yarn packages and the Next.js production build/type check.
- PowerShell launchers on Windows; the Ubuntu script syntax was checked, but not its execution in WSL.
- Aiken validator compilation (V2 blueprint must be built locally) and Compact contract compilation.
- Actual PostgreSQL migrations on the user's existing database or a fresh PostgreSQL instance.
- Docker services, Midnight wallet synchronization, local contract tests, Blockfrost access and wallet funding.
- Actual Cardano/Midnight deployment, signing, confirmation, winner relay, payments, refunds and full end-to-end workflow.
- Wallet generator runtime with installed BIP39 dependencies, browser interaction and layout, production security audit.

Aiken, Compact, Docker and PowerShell were not available in the preparation environment. Use the included check script and complete ACCEPTANCE.md on the target machine. No live service was contacted and no real blockchain funds were spent. Do not claim a production-ready or fully tested live release until the appropriate checks pass.
