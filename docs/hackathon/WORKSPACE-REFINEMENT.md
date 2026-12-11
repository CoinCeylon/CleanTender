# v1.0.1 — Workspace refinement

## Scope and installation

Cumulative v1.0.0 source plus workspace and confidentiality fixes. Install the incremental patch over v1.0.0. Stop all services, back up PostgreSQL and source, preserve .env, npm lockfiles, wallets, private receipts, chain runtime and journals. Run `node frontend/install-3d.cjs` if dependencies need preparation; run `powershell -ExecutionPolicy Bypass -File .\check-v1.ps1` at the project root, then `powershell -ExecutionPolicy Bypass -File .\start-windows.ps1 -Profile demo -Dev`. The launcher runs apply_migrations.py. Its metadata create_all creates the new tender_visits table, without dropping existing records. Apply separately to each configured profile. No smart-contract or WSL source changes.

## Source audit and changes

- Account-scoped, paginated participation query consolidates bids, questions, bookmarks, wins and recent visits; does not derive ownership from public keys. Viewing history starts with this release and can be cleared without deleting bids. Older anonymous bids remain discoverable through the private receipts section where receipts exist; no fabricated retroactive ownership.
- Action centre pulls from the permitted account portfolio rather than the latest 200 public tenders. Includes draft management, open clarification tasks, eligible reveals, delivery tasks, independent review, payment actions and failed job investigation. Some actions derive from existing alert logic. The task collection is server-generated but currently paginated on the client, not optimized for enterprise scale.
- Buyer/vendor clarification queues use focused links to the exact public question; the author ID is not exposed. Direct URL fragments and previous outcome links are supported.
- Dashboard active panels mount explicitly. Nested panels no longer inherit a global hidden rule. Analytics links navigate to matching sections. Receipt status and contract portfolios refresh; account changes remount private components. Bid forms check account-linked bid state before enabling a new receipt submission, but do not change the existing multi-bid backend policy. Concurrent submission races still require backend policy decisions.
- Auditor queue paginated; chain activity restricted to assigned tenders, including configured legacy V2 audit assignments, without event payloads. Legacy assigned auditors use the tender milestone screen instead of an inaccessible private contract workspace. Admin overview is now admin-only; admin has a combined paginated job directory with tender-ID/status filters. Existing relay tools remain available in Automation, but no new automatic retry logic is added.
- Cancelled unpublished drafts remain private in listing, category counts, details, bids, documents, clarifications, bookmarks, visits and reports. Historical cancelled records without either publication reference are conservatively treated as private. Public auto-opening failures no longer return raw diagnostics.
- Total indexed bid counts are independent of the displayed page. Pending/failed bid and reveal states are distinct; receipt import remains local. Failed uncertain payment/refund actions no longer encourage blind retries; payments for later milestones are disabled until the prior one is released. The backend remains the authority for eligibility and finality.

## Verification performed

103 backend regression tests passed using isolated SQLite fixtures (six new HTTP regression tests). 25 frontend tests passed (three new source-level navigation/retry tests, not browser tests). Four settlement unit tests passed. 98 TypeScript/TSX files transpiled for syntax, ten CSS files parsed. These checks do not establish complete TypeScript type correctness. npm offline install failed because undici-types-6.21.0.tgz was not cached. The full Next.js build, actual browser rendering, live PostgreSQL migration, Windows launcher and live Midnight/Cardano acceptance are still unverified. No real funds were spent.

## Local acceptance (complete before tagging)

1. Build and run check-v1.ps1; ensure all checks pass. Start demo, verify new schema and all accounts.
2. Vendor A submits a new sealed bid and sees it under My tenders > My bids without revisiting the marketplace. Vendor B sees only their own activity. Sign in on a different browser/device: same account-linked record appears, but original private receipt must be imported to reveal.
3. Ask a clarification, save and view an opportunity. Check all filters and search, buyer Supplier questions and vendor My clarifications, exact question navigation. Answer as the owner and check notification. Clear recent visits only; bids/bookmarks remain.
4. Verify sealed/queued/revealed/failed/won/lost statuses, phase boundaries, pending action removal, and old anonymous receipt access. Open contract from the winning supplier record and test delivery, review, payment, completion and trust report.
5. Buyer: own drafts, published and cancelled history, clarification tasks, evidence review. Cancel an unpublished draft; unrelated accounts and public category/marketplace cannot see it.
6. Auditor: assigned list, approvals, direct legacy/new review links, activity isolation. Admin: accounts, combined job directory, filters and safe investigation. Do not retry an uncertain chain transaction before reconciling.
7. Test direct links, back/forward, refresh, theme, mobile layout, sign-out/account switching, empty and failed API states. Run both simulated and live testnet end-to-end workflows. Use the existing demo runbook for detailed acceptance.

## Remaining boundaries

Not a production readiness certification. Real chain idempotency and recovery, stronger independent anonymity, identity verification, malware scanning, reliable event-driven external notifications and comprehensive enterprise-scale pagination remain larger tasks. The original pitch materials are retained as v1.0.0 baseline materials; update the validation slide with actual local results before presenting.

The final v1.0.1 archive also includes the Windows subprocess and relay reliability update. See [WSL-RECOVERY.md](WSL-RECOVERY.md) for the additional fixes, limitations and test/recovery instructions.
