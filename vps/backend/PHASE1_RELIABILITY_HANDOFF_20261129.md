# MYR Invoice — Phase 1 GitHub reliability handoff (2026-11-29)

## Scope and release boundary
Code-only review. No live VPS command, schema migration, provider login, real invoice, email, charge, or production activation was performed. The legacy frontend changes are source changes, not approval of a native live HTML manifest. The reviewed deployment is pinned; the frontend timer does not update backend services. Do not bypass the existing pinned-release/rollback controls.

## Ten workstreams
| Area | Code evidence / remaining gate |
|---|---|
| Direct Connect | Owner-only candidate, encrypted vault, optional expiry; actual vault loader regression test. Draft PRs 14/15 remain staged: PR 14 needs conflict resolution against current main; PR 15 blocks invoice operations pending issuer binding. Real authorization and safe scoped runtime acceptance remain necessary. |
| Easy Connect | Fixed bridge, duplicate JSON keys/oversize responses and invalid throttle state rejected. Existing approved-pilot identity remains enforced; official intermediary eligibility, customer authorization and actual login unverified. |
| Submission | Durable reservation, isolated worker and receipt tests exist. Previous PR 18/19 adds read-only retries and trusted endpoint guard. No live submission enabled. Actual native routing, isolated DB installation, issuer binding, mutation fences and signing review remain. |
| UUID / QR | Matching invoice/issuer/receipt required; cancellation clears legacy validation link; isolated polling tests exist. No real receipt verified. |
| Cancellation / rejection | 72-hour conservative workflow, strict official cancellation UUID/status parsing and legacy frontend regression. Buyer rejection stays Valid until issuer cancellation. No live cancellation/rejection worker or incoming buyer route. |
| Billing | Persisted intent and provider currency must match MYR; no payment activation changes. Merchant approval, paid Sandbox transaction and recurring charging/expiry enforcement remain. |
| Email | Fixed HTTPS gateway, explicit no-proxy/no-redirect and bounded response guards; offline sender tests. Actual inbox delivery and transactional scheduler consent still pending. |
| Database | Existing owner/member, session and payment guards tested; add read-only catalog counts of PUBLIC grants and callable SECURITY DEFINER functions. No live DB audit performed in this review; inspect results on VPS and separately review legacy Supabase RPC grants. |
| Backups | Validate private paths and files, restrict PostgreSQL environment, exact archive pruning pattern, offline permission tests. Verify existing directory modes, real local backup and independent restore/offsite before replacing installed script. |
| Deployment | Run secret-free offline CI and isolated PostgreSQL rehearsal. Compare current native live frontend to exact candidate anchors before approving an immutable manifest. Prepare separately reviewed backend release; do not deploy a moving branch or change live markers blindly. |

## Operator acceptance order
1. Review successful CI for the exact PR commit and check main/draft branch divergence. Resolve conflicts by reusing current self-service code and tests, not reverting later security fixes.
2. On the VPS, fetch reviewed source and run `python3 -B vps/backend/check_pilot_preflight.py` and `python3 -B vps/backend/check_launch_preflight.py` using the installed dependency environment. Both are read-only, but the bridge probes require working network/configuration. Inspect anonymous auth guards, local backup, database role and PUBLIC ACL counts. Do not infer provider authorization from readiness alone.
3. Compare served HTML, current manifest state and pinned runtime. Only publish exact reviewed releases that match live anchors; preserve rollback. Rehearse real independent restore before enabling new credential storage.
4. Verify separately authorized Direct/Easy Sandbox issuer and environment; then stage isolated durable intent storage and test one expressly approved ordinary invoice, reconcile official result and QR. Cancel/reject only separately approved test documents.
5. Complete payment and email acceptance, provider-specific document versions/signatures, production release and commercial launch review. No production secrets belong in Git or chat.

SDK: https://sdk.myinvois.hasil.gov.my/einvoicingapi/03-cancel-document/ and https://sdk.myinvois.hasil.gov.my/einvoicingapi/04-reject-document/.

This handoff is an inventory of completed code checks and unresolved dependencies, not a production certificate.
