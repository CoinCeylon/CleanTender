# CleanTender Apex — incremental update over Nexus

## Installation
Back up source, PostgreSQL and vendor receipt files. Stop all services. Extract Apex into the project root and overwrite matching files. Keep your .env files, wallets, local Midnight runtime and data. The archive is a cumulative patch **requiring Nexus**, not a replacement for the entire repository. No blockchain script changes.

Run `powershell -ExecutionPolicy Bypass -File .\start-windows.ps1 -Profile demo -Dev` from the root. The existing launcher applies migrations. If launching manually, activate the backend virtual environment and run `python apply_migrations.py` and `python doctor.py` first. New tables: tender_questions, tender_bookmarks. New column: tenders.qualification_requirements (empty default). No data deletion. Stop services before switching profiles.

## Test simulation
Use the existing separate test profile and database. Keep ALLOW_PLACEHOLDER_CHAIN_REFS=true, WINNER_SOURCE=database and AUTO_SETTLE=false; no external credentials or chain commands. Provision a buyer, two vendors and an auditor (see ENVIRONMENT-PROFILES.md). Start with `start-windows.ps1 -Profile test -Dev` (web 3001, API 8001). Create a **new** tender. Test-mode publication automatically assigns an eligible auditor, requires a feasible V2 milestone plan and generates placeholder references. Vendor may generate a test payout key on BidForm; retain the receipt. Bids use the same v3 commitment scheme. After the bidding deadline, reveal; after the reveal deadline, the worker selects the lowest valid verified reveal and apportions milestone amounts. No valid reveals cancels the simulated tender. The buyer approves submitted evidence; the assigned auditor authorizes; the buyer uses Simulate payment. A simulated payment records no transaction hash and moves no ADA. Existing pre-Apex test tenders may not be compatible with this V2 simulation. This is **not** an emulation of the Midnight VM, Cardano consensus, chain failure or reorganization.

## Features
- Public tender clarification board: vendors ask, only the owner buyer answers; deadline enforced, answers immutable, no author account IDs exposed. Public text must not contain secrets or personal information. No moderation or qualification scoring yet.
- Private bookmarks, public categories and grid/list marketplace. Bookmarks do not currently schedule notifications.
- Qualification requirements are editable only before publication; informational only, not identity or qualification verification.
- Collapsible searchable dashboard navigation, refreshed authentication styling, responsive light/dark surfaces.
- Registration rate-limit reuse and duplicate registration race handling.
- Test-only award and payment simulation with explicit records and no generated payment transaction hashes.

## Verification
Backend: from backend `python -m pytest -q`; frontend: `npm ci`, `node --test tests/*.test.cjs`, `npm run build`, `npx tsc --noEmit`. CI workflow adds separate backend, frontend and disposable PostgreSQL migration jobs. CI is provided but not run here. For browser smoke, install `pip install playwright`, `python -m playwright install chromium`, start test profile, then `python tests/browser/smoke.py` from project root. Browser smoke does not replace full authenticated workflow E2E.

## Remaining production work
Email verification/recovery with actual mail infrastructure; MFA and individual device sessions; verified suppliers; malware scanning; formal disputes and amendments (do not alter escrow terms without an on-chain design); complete event-driven notifications; audit exports; CI/CD deployment and production infrastructure; separate development/staging launch profiles; actual blockchain integration testing; non-custodial signing and mainnet. Three.js, Recharts, TanStack Query, Storybook, Redis, S3 and other optional dependencies are not introduced here. Existing dashboards and public site retained. Production profile remains testnet staging, not real-money ready.

References: https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers ; https://playwright.dev/python/docs/intro ; https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html .
