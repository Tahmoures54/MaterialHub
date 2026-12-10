# MaterialHub — Audit and Remediation Report

**Date:** 2026-12-10  
**Branch:** `audit/remediation-20261210`  
**Latest verified code commit:** `073aa73e988a13ea6f5a60143b995fa8b2ff5337`  
**Scope:** source inspection and branch-specific GitHub Actions. This is not a production database inspection or penetration test.

## Executive decision

The direct PO authorization/QC bypass and broken PO workspace have been remediated. A tenant-scoped append-only audit event system, supplier-score query fixes and bounded-memory warehouse reads/exports have been added. The inbound E2E now exercises the primary material-to-warehouse path through public routes for most handoffs.

**The branch is CI-green, but the broader audit is not closed and PR #47 remains draft. This is not production approval.**

## Closed findings

### Direct PO creation bypassed MR/QC

- Direct PO creation requires a tenant-scoped approved Material Requisition.
- MR quality status must be `passed` or `not_required`.
- Submitted project must be the MR's tenant-owned project.
- Supplier ID must resolve to a supplier account.
- PO and linked `PurchaseOrderItem` are committed together.
- Tender award repeats tenant, approval, QC and project checks immediately before issuance.
- Project and eligible MR form choices are tenant-scoped.
- Regression tests reject pending-QC and foreign-tenant MRs and verify valid MR/material/quantity linkage.

### Broken legacy PO workspace

- Removed calls to nonexistent `/purchase_orders/api/*` endpoints.
- Replaced the client-side placeholder list with a bounded server-rendered tenant-scoped PO register.
- Procurement users are directed to the existing tender workflow for QC-cleared approved MR sourcing.

### Domain audit events and Company Admin visibility

- Added `domain_audit_event` with tenant, actor, entity, action, timestamp and before/after payload.
- Transactional events cover material creation/specification updates, MR creation/approval, pre-purchase QC, PO creation/tender award and receiving QC.
- ORM listeners reject event updates/deletes; PostgreSQL trigger rejects UPDATE/DELETE at the database boundary.
- Company Admin has a read-only tenant-scoped Audit Trail page.
- Tests verify event history, actor attribution, tenant isolation and ORM immutability.

### Supplier performance and warehouse query efficiency

- Supplier delivery dates and delayed statuses are loaded in a batch rather than queried per PO.
- QC scoring now follows the supplier's linked PO IDs; QC inspector IDs are not mistaken for supplier IDs.
- Warehouse inventory JSON and CSV are streamed in batches.
- OPI inventory indicators use SQL aggregates rather than loading every inventory row into Python.

### Expanded material lifecycle E2E

The main E2E now uses public APIs for Material Master creation, Engineering MR submission, pre-purchase QC review, Project Manager approval and direct PO creation, then continues through delivery fixture setup, packing list, goods receipt, receiving QC, inventory release and warehouse issue. It asserts actor-attributed audit events and tenant isolation. Delivery creation/PO release remain partly fixture-driven and are not claimed as fully end-to-end.

## Open high-priority findings

### Role-scoped operational queues and onboarding

The workspace hub exists, but bounded role-specific next tasks, pending approvals, delayed materials and blockers are not yet complete acceptance-tested queues. Company Admin onboarding through team setup, role assignment, invitations and first material action also needs end-to-end acceptance.

### Configurable in-process QC

Pre-purchase and receiving QC are enforced. Configurable in-process inspection stages and policy-driven mandatory/optional rules remain undefined. Confirm the operational policy before introducing a migration; do not weaken existing QC gates.

### Complete audit coverage

The new audit system covers the named material, MR, PO and receiving-QC actions, but not every import, delivery, warehouse issue or disposition path. Expand event coverage transactionally as those paths are reviewed.

## Open medium-priority findings

- Strict Alembic `flask db check` exposed legacy schema/model mismatches across multiple existing tables. The check is intentionally not a blocking gate until canonical nullability, enum, index, uniqueness and FK behavior is reconciled. See `MIGRATION_DRIFT_REPORT.md`.
- Live Production database revision, current deployment and production configuration were not queried.
- Full tenant isolation review across every route/import/export/admin action remains broader than the PO and audit-event paths tested here.

## Verification evidence

GitHub Actions [run 48528047042](https://github.com/Tahmoures54/MaterialHub/actions/runs/48528047042), commit `073aa73e988a13ea6f5a60143b995fa8b2ff5337`:

- Quality: Ruff, Mypy, shell validation, **150 pytest passed / 1 skipped**, 91.87% coverage, Bandit and pip-audit — all passed.
- PostgreSQL: fresh migrations, schema revision `20261210_0025`, concurrent TOTP replay, forward upgrade, backup/restore and readiness/public-funnel smoke — all passed.
- Docker: Nginx validation, production image build and Trivy scan — all passed.

## Limitations

The local clone failed due DNS resolution for github.com. No local test execution is claimed. Branch CI ran the exact commit successfully. No claim is made that Production database state, live secrets, customer data or a live production deployment were inspected.
