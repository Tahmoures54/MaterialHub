# Deferred Work — MaterialHub Audit

This list separates completed procurement hardening, release gates that remain mandatory, and features intentionally deferred beyond the first reliable release.

## Completed in this remediation branch
- Append-only, tenant-scoped domain audit events for material creation/specification changes, MR approval, pre-purchase QC, PO creation/tender award and receiving QC.
- Expanded E2E coverage across the material coding-to-warehouse lifecycle.
- Supplier performance query batching and correction of QC attribution through supplier-linked POs.
- Direct PO creation requires a tenant-owned approved MR and passed/not-required pre-purchase QC.
- Tender award revalidates tenant, MR approval, QC and project consistency.
- PO creation persists a linked PO item for MR/material/quantity traceability.
- Tenant-scoped project/MR choices and tenant-scoped server-rendered PO list.
- Regression coverage and branch CI verification.

## Must be closed before production release
- Append-only actor-attributed audit history for PO approval/issuance, material-spec changes and QC acceptance.
- Full seven-stage lifecycle traceability from Material Coding through Warehouse/Issue.
- Explicit tenant-isolation coverage for all relevant read/write/import/export paths.
- Role-scoped queues for next tasks, pending approvals, delayed materials and blockers.
- Review and bound supplier-performance N+1 and warehouse list queries.
- Reconcile existing legacy model/schema drift; live Production DB revision verification remains operator-only.

## Controlled follow-up (not a blocker to core workflow integrity)
- Configurable in-process QC beyond mandatory pre-purchase and receiving gates, pending confirmation of exact inspection policy.
- Advanced supplier analytics beyond correctness and query-efficiency fixes.
- Marketplace expansion, automated bidding intelligence and Future Intelligence/AI capabilities.
- Advanced notification channels; retain low-noise, idempotent, event-driven notifications.
- Nonessential visual redesign and new feature requests.

## Deferral rule
Do not defer tenant isolation, procurement authorization, mandatory QC gates or domain accountability for a production launch. Every controlled follow-up must have an owner role, acceptance criteria and target milestone in ROADMAP.md.
