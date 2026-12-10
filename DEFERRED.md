# Deferred Work — MaterialHub Audit

This list separates completed remediation, release gates still required, and features intentionally deferred beyond the first reliable release.

## Completed in this remediation branch
- Tenant-scoped PO creation from approved, QC-cleared MR; tender-award revalidation.
- Transactional PO item linkage to MR/material/quantity.
- Tenant-scoped project/MR choices and server-rendered PO register.
- Append-only audit events for material, MR, PO and receiving-QC actions; PostgreSQL trigger and ORM immutability guard.
- Read-only tenant-scoped Company Admin Audit Trail.
- Expanded lifecycle E2E and supplier-performance query correction.
- Warehouse inventory JSON/CSV streaming and OPI SQL aggregation.
- Branch CI: 150 passed, 1 skipped; PostgreSQL integration and Docker/Trivy green.

## Must be closed before production release
- Extend audit events to remaining import, delivery, warehouse issue and disposition paths.
- Complete public-route delivery creation and PO release in the full lifecycle E2E; execute against PostgreSQL.
- Complete role-scoped queues for next tasks, approvals, delays and blockers.
- Complete Company Admin onboarding acceptance.
- Confirm policy and implement configurable in-process QC if required for pilot materials.
- Reconcile legacy model/schema drift before enabling strict `flask db check`; see `MIGRATION_DRIFT_REPORT.md`.
- Verify the live Production DB revision and current deployment with an authorized operator.
- Finish tenant-isolation review across all read/write/import/export/admin paths.

## Controlled follow-up
- Advanced supplier analytics beyond correctness and query-efficiency fixes.
- Marketplace expansion and automated bidding intelligence.
- Advanced notification channels; retain low-noise, idempotent, event-driven notifications.
- Nonessential visual redesign and new feature requests.

## Deferral rule
Do not defer tenant isolation, procurement authorization, mandatory QC gates or domain accountability for a production launch. Any controlled follow-up must have an owner, acceptance criteria and target milestone in `ROADMAP.md`.
