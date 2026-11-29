# Direct Connect — consolidated Sandbox release handoff

## Verified evidence
- GitHub Actions at d579596e79669deef9a7d527e726e8a0caa41ac9: offline release gate, static site validation, isolated Sandbox rehearsal and Direct ERP reminder/selection tests all succeeded.
- Operator VPS output confirmed the guard-only sidecar and reviewed updater timer, empty encrypted vault provisioning, local recovery rehearsal, SHA256 match of the laptop recovery copy, and local daily encrypted snapshot timer.
- These checks do not establish real LHDN issuer identity, independent host recovery, real email delivery or production submission.

## Consolidated source release
The reconciliation commit includes both original draft histories while retaining current main's vault, pilot, transport, frontend security and billing fixes. The sidecar can handle only owner-scoped status, save, verify and disconnect. All document actions are blocked; neither a direct document transport nor a vault document session is included. There is no per-company manual onboarding grant. Single-process owner/global throttles supplement the existing per-company durable vault protection; multi-instance limits still require review.
The source merge does not install any service or authorize a provider call.

## Operator sequence
1. Review the exact consolidated commit's CI and verify independent encrypted key recovery, offsite retention and local vault permissions. Existing guard-only deployment and pinned core are unchanged.
2. Fetch the exact reviewed commit. Run the existing VPS read-only launch and pilot preflights first, then use `direct_pilot_reviewed_release.py --stage <exact-reviewed-commit-sha>` in the installed Python environment. The stage checks current guard/service health and assembles a temporary candidate with offline tests. Do not substitute a moving branch or blindly overwrite an installed service.
3. Only after recovery, proxy timeout and pinned-runtime review, explicitly approve the separate connection-only installation. It uses the existing service switch and rollback. Verify real native owner login, save/verify/disconnect and actual Sandbox credentials with the authorized company. OAuth/TIN lookup is not independent issuer binding.
4. Keep expiry mail scheduling disabled until opted-in recipient, reviewed mail gateway and actual delivery are verified. Expiry is optional, so unknown dates never trigger reminders.
5. Enable no invoice operations until an issuer-bound, isolated durable submission release is separately reviewed. Real acceptance, polling, cancellation, document version/signing and production authorization remain external release gates.

No live actions or provider requests were performed by this GitHub-only reconciliation.
