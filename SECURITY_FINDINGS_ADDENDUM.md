# Security Findings Addendum — 2026-12-10

## CLOSED — Direct PO authorization and pre-purchase QC

- **Locations:** `forms/material_forms.py`, `blueprints/purchase_order.py`.
- Project and eligible MR choices are tenant-scoped.
- Direct PO creation reloads the MR using `tenant_query`, requires approved status and QC `passed` or `not_required`, and verifies the submitted project matches the MR's tenant-owned project.
- Supplier ID is reloaded server-side and must identify a supplier account.
- PO and linked `PurchaseOrderItem` are committed in one transaction.
- Tender award repeats tenant, approval, QC and project checks immediately before issuing the PO.
- Regression tests reject pending-QC and foreign-tenant MRs, then verify successful PO item linkage.
- Supplier accounts remain global marketplace identities by design; supplier records are not constrained to the buyer's tenant registry.

## CLOSED — Transactional domain audit history

- Added `domain_audit_event` with tenant, actor, entity, action, timestamp and before/after payload.
- Events are written in the same transaction as material creation/specification updates, MR creation/approval, pre-purchase QC, PO creation/tender award and receiving QC.
- ORM listeners reject event UPDATE/DELETE; PostgreSQL trigger enforces append-only behavior at the database boundary.
- Company Admin has a read-only tenant-scoped Audit Trail page.
- Tests cover actor attribution, tenant isolation and ORM immutability.

## CLOSED — PO workspace API mismatch

- **Location:** `templates/procurement/purchase_order.html`.
- Removed references to unregistered `/purchase_orders/api/*` endpoints.
- The page renders a bounded list from the tenant-scoped PO query and links procurement users to the tender workflow.

## Remaining security and assurance work

1. Extend audit coverage to MR imports, delivery lifecycle, warehouse issue and disposition events.
2. Complete public-route E2E for delivery creation and PO release, then run the lifecycle against PostgreSQL.
3. Verify every read/write API, CSV/import/export path and admin action for tenant scoping, not only the inspected PO and audit paths.
4. Reconcile legacy model/schema drift documented in `MIGRATION_DRIFT_REPORT.md` before enabling strict Alembic drift detection.
5. Verify live Production DB revision and deployment state before release.

## Verification

GitHub Actions [run 48528047042](https://github.com/Tahmoures54/MaterialHub/actions/runs/48528047042), commit `073aa73e988a13ea6f5a60143b995fa8b2ff5337`: 150 passed, 1 skipped, 91.87% coverage; Ruff, Mypy, Bandit, pip-audit, PostgreSQL migration/upgrade/backup/restore, smoke tests, Docker build and Trivy passed.
