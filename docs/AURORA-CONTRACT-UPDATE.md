# CleanTender / Horosyx — Aurora and contract workspaces

This cumulative application update was assembled from the Hackathon MVP, Bid Privacy Fix and Role Management Update. It replaces the frontend and backend source (not environment files or signing wallets) and changes one Midnight reader script. It supersedes earlier application update notes where they conflict.

## Install (existing Windows + WSL project)

1. Stop Next.js, FastAPI and the Python worker. Back up your PostgreSQL database and project. Keep the WSL runtime, testnet wallets and bid receipts. Do not truncate the database.
2. Extract the archive into `D:\Workspace\CleanTender`, replacing matching files. Do not replace `.env` or wallet secrets (none are included).
3. In PowerShell, `cd D:\Workspace\CleanTender\backend`, activate `.\.venv\Scripts\Activate.ps1`, then run `python apply_migrations.py` and `python doctor.py`. New nullable bid identity and winner fields, delivery records, contract concerns and indexes are additive. Earlier role-management migrations are included. Actual PostgreSQL migration must be tested on a backup first.
4. In Ubuntu WSL, copy only the reader into the existing runtime:
   `cp /mnt/d/Workspace/CleanTender/midnight-hello/scripts/read-winner.ts ~/cleantender/midnight-hello/scripts/read-winner.ts`
   This assumes the active runtime is `~/cleantender/midnight-hello`. If the `.env` reader command points elsewhere, use that directory instead. No new smart contract, compilation or Docker reset is needed if the existing V2 contract already exposes `winnerKey`.
5. Restart the backend (`python -m uvicorn app.main:app --reload --port 8000`) and worker (`python -m app.workers.run`) in separate activated backend terminals. Keep the existing Midnight Docker services running.
6. In PowerShell `cd D:\Workspace\CleanTender\frontend`; use `npm ci` only if dependencies are absent, then `npm run build`; `node --test tests/*.test.cjs`; `npm run dev`. Hard refresh and sign in again. If build fails, stop and inspect the error before testing a payment.

## New workflow

- Buyer: Active contracts, winning supplier identity (if verified), contact, delivery review, return reasons, financial summary, CSV and alerts.
- Vendor: My bid outcomes, My contracts, delivery submissions (summary plus optional file up to 5 MiB), revision history, contact, payment summary and alerts. Keep private receipts.
- Auditor: Assigned contracts, private evidence and review queue; existing independent authorization remains separate. Corrections send the latest evidence back to the supplier.
- Administrator: Existing role/account management, contract monitoring, concerns and resolution records, internal guide protected by API role checks, alerts. The public homepage, help and learning centre do not contain internal operational manuals. Admin demo quick-login is removed; local operators can use their existing account manually.
- Contract issues are a recorded concern/resolution workflow, not automatic escrow freezing, arbitration, refund or reversal. Contact is through listed business email, not in-app messaging.
- Notification view derives current tasks and outcomes from records. No email, push, read/unread or persisted delivery service. Reports are CSV financial summaries, not comprehensive regulatory/audit reports.

## Privacy and identity design

Website submissions store `vendor_id` on a restricted bid index row and mark the authenticated submitter's commitment proof at reveal. The final relay reads the exact Midnight `winnerKey` and requires a matching final ledger bid and amount before linking the supplier. The database operator is trusted and can access this association; this is not operator-independent anonymity. Public tender and bid responses omit the association, private contacts and evidence. Only the buyer, verified winner, assigned auditor and authenticated administrator can access the contract. Losing bidders see their own outcome. No losing-bid identity is disclosed in contract workspaces. A copied public key without the matching reveal secret cannot establish a verified award association.

Old bids with no mapping, old awards and externally submitted bids remain unidentified. They are not inferred from payout keys, emails or bid amounts. Existing legacy milestone approval remains available for these awards to avoid stranding old escrow; it is not the new evidence-gated workflow. New linked awards require supplier submission before buyer approval. Test with a fresh tender and newly submitted version-3 receipts. Do not delete receipts or old transactions.

## Design choices and research

Aurora uses saturated indigo/violet, mint and cyan accents, layered radial backgrounds, translucent navigation/hero surfaces, opaque tables and forms, dedicated phase colors, responsive grids, visible focus, reduced-motion and reduced-transparency fallbacks. It uses the existing Framer Motion dependency. Phase banner and stepper now share `phaseOf(tender, now)`, including the verification phase; confirmed award and completion still depend on recorded state.

References consulted: GOV.UK Sourcing Playbook (https://www.gov.uk/government/publications/the-sourcing-and-consultancy-playbooks/the-sourcing-playbook-html); MDN backdrop-filter (https://developer.mozilla.org/en-US/docs/Web/CSS/backdrop-filter); W3C contrast guidance (https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html). No claim of formal accessibility conformance or completed visual audit.

## Verification and remaining gaps

79 backend tests passed in isolated offline SQLite fixtures (11 new tests), 14 frontend regression tests passed, 61 TypeScript/TSX source files syntax-transpiled, and 3 stylesheets parsed. A full Next.js production build/type check was blocked by the offline npm cache (undici-types). Browser/device rendering, accessibility checks, real PostgreSQL migration, Midnight reader execution and real testnet transactions were not executed here. No smart contracts or wallet signing protocol changed.

Acceptance checklist: migrate a database copy; build frontend; sign in with separate browser profiles; confirm public and unrelated users cannot access private contract/guide endpoints; run a new two-vendor sealed bidding/reveal/award; verify buyer sees winning supplier, winner sees contract, loser sees outcome only; check phase stepper and banner change together; submit evidence, return/resubmit, approve, independently authorize and pay on Cardano; verify transaction and payment totals; log out and use browser Back; test narrow/mobile layouts and reduced motion. Inspect failed transactions before retrying.

Remaining production gaps include actual supplier/legal identity verification, non-custodial signing, independent cross-chain proofs, MFA, email recovery, persistent notification delivery/read history, formal arbitration and escrow dispute rules, extensive audit exports and file malware scanning/retention policy. Evidence files are stored privately in PostgreSQL and downloaded as attachments; use only disposable demo files. No full account-wide activity or external communications integration is claimed.
