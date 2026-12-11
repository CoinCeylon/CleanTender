# Release handoff

- Source version: 1.0.0 release candidate, cumulative from Apex 3D.
- Existing Apex 3D installation: apply the incremental update to preserve your resolved dependency manifests, existing contracts and local customizations as far as possible. Back up any changed files first.
- Full source: use for fresh checkout or recovery; the base frontend lock must be prepared using the included install helper. Do not overwrite an existing resolved dependency lock unnecessarily.
- No new SQL schema changes, on-chain contract changes or new WSL copies required for Apex 3D users. Existing migrations remain included for fresh installations.
- The report does not perform a fresh remote chain read or prove delivery quality; it identifies matching indexed records and gives independently inspectable references only where the publication provenance supports them.
- Existing older records may have unknown award provenance. Keep them unknown rather than backfilling assumed evidence.
- Equal-price simulation now retains first valid reveal, matching Compact's strict-less-than update. The legacy database relayer mode was not redesigned; live demo uses Midnight, isolated test uses simulation.
- Cardano refund adds finality/queued job gating and V2 ledger term checks. Interrupted/uncertain external transactions remain operator-reconciled; do not auto-retry.
- Public action errors are sanitized. Operators use admin views and private logs to investigate.
- User must provide actual hackathon rules, team names/contact details, live evidence, and recording. A pitch deck, script, research notes, rehearsal and test templates are provided; no fake video or results.
