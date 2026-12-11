# CleanTender Nexus — update over Lumen

## Installation

Stop the frontend, API and worker. Back up the entire checkout and PostgreSQL database. Extract the archive over the Lumen checkout, preserving `.env`, wallet files, compiled contracts, private bid receipts and existing data. It is a source overlay, not a standalone distribution. No Midnight files are changed. The prior Cardano private-draft API authentication fix is incorporated in the updated helper.

From the project root on Windows, with existing Python and npm dependencies installed:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-windows.ps1 -Profile demo -Dev
```

The launcher migrates the selected database, checks readiness and starts three terminals. Stop all three before switching. See ENVIRONMENT-PROFILES.md for new test/production databases and account provisioning. If needed install existing frontend dependencies with `npm ci` from frontend. Do not reset your existing database or Docker volumes. Existing sessions may require signing in again.

## Changes

- Scoped full-portfolio analytics with date-bucketed tender creation and recorded payments; exact data table alongside charts. Summary counts and contract values are all-time within the authorized portfolio; chart period changes only the series. A vendor's portfolio includes linked bids and awarded contracts; legacy anonymous receipts cannot be associated retroactively.
- Server-filtered paginated workspace tender directory; public award totals computed across all recorded awards with winning bid; public award list search and pagination.
- Persistent per-recipient notifications and read/unread controls; generated from current task and award records on polling and worker cycles, not guaranteed event capture between scans. No email or push notifications.
- Self-reported private business profile fields, participant-only contract conversation and multi-file evidence (up to five files, 5 MiB each, 15 MiB combined). Signature/type/size checks and authenticated downloads, not malware scanning.
- Operational milestone planning date recorded once before submission, not a change to escrow terms; timeline derived from records, not a comprehensive immutable event stream. Recorded payment transaction references and existing correction workflow retained. Concerns do not freeze or reverse payment.
- Admin-only operational health and audit views, including local worker heartbeat and on-demand Blockfrost health. Configured is not equivalent to live chain health; use the operator preflight for wallet and Midnight checks.
- Demo sign-in shortcuts restored for all roles including admin; backend-only demo gate, no shared credentials in frontend bundle. Production/test disable these shortcuts. Login throttling for explicitly selected profiles. Account recovery currently administrator-assisted; no SMTP recovery or MFA.
- Theme-aware charts, gradient metric cards, notification UI, revised authentication surfaces and editable team content. Existing Lumen content and motion retained. No fabricated analytics or unimplemented social login. Unknown team portraits/links remain blank until supplied.

## Validation and limitations

Backend: 87 pytest tests passed (SQLite fixtures, no live blockchain calls); frontend: 17 existing Node regression tests passed; 72 TS/TSX files passed syntax transpilation; six CSS stylesheets parsed; modified JS scripts passed node syntax checks. These are not full type checking, browser, PostgreSQL migration, Windows launcher or blockchain acceptance tests. Offline npm install failed because a dependency (undici-types) was unavailable in cache. Run the production build on your machine before acceptance. The update has not been verified against your actual local edits or database.

Suggested acceptance checks: (1) demo admin shortcut visible only in demo; (2) profiles reject cross-profile databases and old tokens; (3) all roles see only their authorized analytics, notifications, messages and documents; (4) test mode cannot execute external chain commands; (5) new tender with two vendor accounts, reveal, award, winner identity, deliverables, review, payment; (6) notification read states survive refresh; (7) responsive keyboard navigation and themes; (8) admin health distinguishes unavailable services; (9) no unrevealed prices exposed; (10) verify the original demo environment still works after switching back.

Remaining: full Playwright/E2E suite, full Next.js type/build checks, live migration/launcher/chain checks, email password recovery, MFA, legal supplier verification, malware scanning, richer full historical audit exports, guaranteed event-driven notification delivery, advanced dispute arbitration, comprehensive service probes, non-custodial signing and actual mainnet release. Older dashboard task lists may still reflect a capped loaded subset; the new analytics and directory do not. Team interaction, contact form, marketplace layout variants and full component-library restructuring remain future work.
