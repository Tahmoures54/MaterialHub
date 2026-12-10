# Security Findings Addendum — 2026-12-10

## CLOSED — PurchaseOrderForm tenant choices and direct PO authorization

- **Locations:** `forms/material_forms.py`, `blueprints/purchase_order.py`.
- Project and eligible MR choices are now built from tenant-scoped queries.
- Direct PO creation reloads the MR using `tenant_query`, requires approved status and pre-purchase QC `passed` or `not_required`, and checks that the submitted project is the same tenant-owned project linked to the MR.
- Supplier ID is reloaded server-side and must identify a supplier account.
- The PO and linked `PurchaseOrderItem` are committed in one transaction, preserving MR/material/quantity linkage.
- Tender award repeats the tenant, approval, QC and project checks immediately before issuing a PO.
- Regression tests reject a QC-pending MR and a foreign-tenant MR, then verify successful PO item linkage for an eligible MR.
- Supplier choices remain global marketplace supplier accounts by design; supplier is not constrained to the buyer's company registry. This is an explicit business relationship, not tenant ownership of the supplier account.

## CLOSED — Legacy PO workspace API mismatch

- **Location:** `templates/procurement/purchase_order.html`.
- Removed references to unregistered `/purchase_orders/api/*` endpoints from this workspace.
- The page now renders a bounded list from the tenant-scoped PO query and links procurement users to the tender workflow.
- Existing PO data is not deleted or migrated by this UI correction.

## Closed — Transactional domain audit history

- Added `domain_audit_event` with tenant, actor, entity, action, timestamp and before/after payload.
- Material create/specification update, MR approval, pre-purchase QC, PO creation/tender award and receiving QC write events in the same transaction as the business action.
- ORM listeners reject update/delete; PostgreSQL trigger enforces append-only behavior at the database boundary.
- E2E asserts actor-attributed QC history and lifecycle actions.

## Remaining security and assurance work

1. Complete append-only actor-attributed domain audit events for PO approval/issuance, material-spec revisions and QC decisions.
2. Add full seven-stage PostgreSQL E2E coverage and assert tenant boundaries and actor/document continuity.
3. Verify every read/write API and CSV/import path for tenant scoping, not only the inspected PO and tender paths.
4. Add explicit model-to-migration drift validation and verify the deployed Production database revision before release.

## Verification

Code commit `1e6a8cfbcc98c9098881a9af5fca58ff9324b751` passed [GitHub Actions run #826](https://github.com/Tahmoures54/MaterialHub/actions/runs/48520024546): 147 passed, 1 skipped, 91.87% coverage; Ruff, Mypy, Bandit, pip-audit, PostgreSQL migration/upgrade/backup checks, smoke tests, Docker build and Trivy passed.
