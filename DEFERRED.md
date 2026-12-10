# Deferred Work — MaterialHub Audit

This list intentionally separates release-critical remediation from features that should not expand the current release scope.

## Must not be deferred past merge
- Direct PO issuance must enforce an approved, tenant-owned MR and passed/not-required pre-purchase QC.
- Domain audit trail for PO approval, material-spec changes and QC acceptance.
- Tenant-isolation regression tests for all affected operations.
- Seven-stage lifecycle identity/traceability verification.
- Migration head documentation reconciliation and branch CI verification.

## Deferred to controlled follow-up
- Configurable in-process QC beyond mandatory pre-purchase and receiving gates, pending confirmation of exact inspection policy.
- Broader dashboard enhancements beyond the four operational queues required for the initial release.
- Advanced supplier analytics beyond correctness and query-efficiency fixes.
- Marketplace expansion, automated bidding intelligence and Future Intelligence/AI capabilities.
- Advanced notification channels; retain low-noise, idempotent, event-driven notifications.
- Nonessential visual redesign and new feature requests.

## Deferral rule
Every deferred item must have an owner role, acceptance criteria, risk statement and target milestone in ROADMAP.md. Do not defer tenant isolation, procurement authorization or mandatory QC controls.
