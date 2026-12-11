# Hackathon submission verification, 11 December 2026

173 backend tests passed, including the simulated tender lifecycle and heartbeat file-lock regressions. All 44 frontend tests, 9 settlement and opening-journal tests, and 2 Aiken checks passed. A fresh checkout installed the locked frontend dependencies, built all 22 static pages and passed TypeScript checking. Live Midnight deployment, Cardano Preprod settlement and signed-out playback of the demo video remain unverified in this run.

# Historical release validation — v1.0.3 outcome polish

165 backend + 40 frontend + 4 settlement + 5 opening-journal tests = **214 passing offline tests**. See [Outcome and UX audit](OUTCOME-AND-UX-AUDIT.md) for scope, limitations and live acceptance. Full production build and live Windows/WSL, browser and blockchain acceptance remain pending.

---

# Historical release validation — v1.0.2

126 backend tests, 31 frontend regression tests, 4 settlement tests passed (161 total). Full production build, TypeScript type checking, authenticated browser testing and live integration remain pending. See [v1.0.2 release notes](V1.0.2-RELEASE.md).

---

Historical v1.0.0 validation:

# Validation record — 2026-11-28

Preparation environment: isolated source, no local deployment credentials, no actual funds or network writes.

| Check | Result |
|---|---|
| Backend regression tests (SQLite fixtures) | 97 passed |
| Frontend Node regression tests (global TypeScript for source tests) | 22 passed |
| Cardano settlement algorithm Node tests | 4 passed |
| Simulated full procurement workflow | Passed in backend acceptance test |
| No bids, no reveal, equal-price tie | Passed in isolated simulation |
| Public report privacy, evidence provenance, error redaction | Passed in HTTP fixtures |
| Refund finality guard | Passed in HTTP/DB fixture |
| TypeScript/TSX syntax transpilation (93 files, including Midnight scripts) | Passed; not full type checking |
| Pitch deck | 8 slides rendered and visually inspected |
| Full Next.js build / full TypeScript typecheck | Not verified; npm registry DNS unavailable; Three.js dependencies not installed here |
| Actual WebGL / responsive / Playwright execution | Not verified |
| Windows PowerShell scripts execution | Not verified here; Linux preparation environment |
| PostgreSQL migration and local profile startup | Not verified live |
| Midnight compile and live Cardano payments/refunds | Not verified live |

The supplied full source includes the base npm lock from Apex. `node frontend/install-3d.cjs` installs exact Three.js and types and updates the lock on your machine; no new lock is fabricated. The incremental patch preserves existing local npm manifests. `check-v1.ps1` is provided for local verification but has not been executed in Windows. Do not publish the v1.0.0 tag until critical live checks in DEMO-RUNBOOK pass.
