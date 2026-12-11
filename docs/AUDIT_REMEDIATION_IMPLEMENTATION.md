# Audit Remediation Integration — Implementation and Acceptance Report

**Status: BLOCKED — source branch contains substantial remediation, but cannot yet be safely integrated or merged.**  
**Review date:** 2026-12-11  
**Target:** `main`  
**Source candidate:** `audit/remediation-20261210`  
**Assessment branch:** `feature/audit-remediation-integration`  
**Integration PR:** [#60](https://github.com/Tahmoures54/MaterialHub/pull/60) (Draft; GitHub reports mergeable=false)

## Baseline and Git state

- Initial `main` SHA: `ad69e965da3579eaee0acf60949af5c2c7446de2`.
- Source branch SHA reviewed: `636cbc7572024bb58a36be4ffaa913a9d8c107d5`.
- Source branch divergence: 65 commits ahead, 10 behind; merge base `48d0aa42b1e4bece668a5ea26b81be092119b5b9`.
- Original PR #47 is closed and unmerged. Its final comments document several reconciliations already made on the source branch.
- PR #55 is already merged but covers architecture docs, delivery prediction, and pilot onboarding; it is not the audit-remediation integration.
- PR #60 was opened from the source branch to current `main` as a Draft to use GitHub's suggested PR workflow. GitHub currently reports `mergeable=false`.
- The separate assessment branch `feature/audit-remediation-integration` is one documentation-only commit ahead of `main`; it is not the feature integration branch.
- Last green CI evidence visible for the earlier main SHA is run #893: https://github.com/Tahmoures54/MaterialHub/actions/runs/48752453288. This does not validate the source branch.
- No GitHub Actions workflow run is present for source SHA `636cbc7572024bb58a36be4ffaa913a9d8c107d5`. The Vercel status is not CI evidence.

## What the source branch already implements

The source branch contains meaningful work and should remain the implementation candidate rather than be discarded:

- PO creation checks tenant-scoped MR ownership, approval, pre-purchase QC state and project consistency; PO and PO item are committed together.
- Tender award rechecks the MR approval/QC/project gate.
- Source PR review confirms supplier-account validation is present; the final acceptance suite must still exercise invalid, unauthorized and cross-tenant supplier/bid identifiers at both PO creation and Tender award.
- Audit model/service, PostgreSQL append-only trigger, read-only Company Admin page, and audit tests exist.
- Material/MR/QC/PO/receiving/warehouse changes and an expanded public-route lifecycle test exist.
- Supplier performance batches Delivery queries and attributes QC through supplier-linked POs.
- Warehouse JSON/CSV exports use streaming and OPI calculations use SQL aggregation.
- Workspace queue cards and role-visibility tests exist.
- Legacy PO page API calls were replaced with a server-rendered register/tender workflow.

## Confirmed reconciliation already completed on source branch

PR #47 comments explicitly record these fixes at source head `636cbc7572024bb58a36be4ffaa913a9d8c107d5`:

1. Audit migration was renumbered to `20261210_0026`, chained after main's `20261210_0025`.
2. `scripts/vercel_migrate.py` and CI migration assertions were updated to expect `20261210_0026`.
3. `company_id=current_user.company_id` was added to direct and tender-award PO headers, Tender creation, and both PurchaseOrderItem creation paths.
4. The PostgreSQL audit trigger was adjusted for referential `ON DELETE SET NULL` updates while retaining append-only payload protection.

These are not outstanding implementation tasks and must not be reverted or duplicated.

## Remaining blockers and acceptance work

### A. PO and Tender authorization

The primary server-side gate exists. The earlier PR review identified a quality gap: existing negative tests can be rejected by WTForms choice filtering without proving the server-side re-authorization. Add tests that bypass/forge form choice values and assert that unapproved MRs, failed-QC MRs, cross-company MR/project/supplier identifiers, and invalid tender bids are rejected server-side. Verify transaction rollback leaves neither PO header nor item after any failure.

### B. Audit Trail coverage and hardening

The source includes the model, service, PostgreSQL trigger, UI and baseline tests. Remaining work:
- add events for MR CSV import, Delivery creation, Warehouse Issue and Disposition changes;
- inventory all receiving-QC and delivery/warehouse mutation paths for missing audit calls;
- centrally redact/allowlist snapshot fields so callers cannot accidentally persist passwords, tokens, API keys or secrets;
- test ORM and raw SQL UPDATE/DELETE rejection on PostgreSQL;
- document the exact immutability guarantee on each supported non-PostgreSQL dialect;
- test Company Admin permission, unauthorized user denial, tenant isolation, filters and pagination.

### C. Seven-stage lifecycle

The source E2E exercises public routes for Material, MR, pre-purchase QC, approval, PO, receipt QC and warehouse issue. The PR's remaining-gates section explicitly calls for making Delivery creation and PO release API-driven in the full seven-stage E2E and running it against PostgreSQL. Add those steps and assert tenant/project/MR/PO linkage, quantities, idempotency, stock and audit records.

### D. Supplier performance

The N+1 batching and supplier QC attribution improvements are present. Still run correctness tests with multiple POs, suppliers and tenants, and add a query-count assertion demonstrating bounded query growth.

### E. Warehouse exports and OPI

Streaming and SQL aggregation improvements are present. Verify large-result memory behavior, mid-stream serialization failure handling (the original review noted the generator can fail after the response starts), CSV formula injection, tenant/project/warehouse filters, and exact JSON/CSV content.

### F. Role dashboards

Source adds role-scoped pending MR, pre-purchase QC and delayed-delivery cards, while quality users retain their inspection queue. Acceptance must verify the full requested matrix: Engineering, Purchasing/Procurement, QC, Warehouse, Logistics and Company Admin. Any missing queue must be implemented; each count and card must be permission-based and tenant-scoped.

### G. Purchase Order UI

The source replaces broken legacy API calls with a bounded server-rendered register/tender workflow, but the template diff removes 594 lines. Compare against current main's workflows and add route/template tests for existing PO listing, create, tender, bid decisions, exports, search, and mobile behavior before accepting the replacement.

### H. Migration, CI and current-main conflicts

The migration revision collision and PO/Tender child-company stamping were fixed on the source branch. The remaining issue is integration with the newer current main: PR #47's final comment names overlapping changes in `quality_control.py`, `warehouse.py`, `utils.py`, `workspace_hub.html` and CI that still require three-way reconciliation. GitHub confirms the source PR is currently not mergeable. Resolve those conflicts against the actual current-main versions without overwriting main-only fixes, then run PostgreSQL fresh-install and upgrade tests, verify Alembic head, and test the production migration runner with a non-production database.

### I. Legacy schema drift and Production

Do not create a blanket migration from `MIGRATION_DRIFT_REPORT.md`. Reconcile each drift item against intended model semantics and an authorized, sanitized schema snapshot. No live Production revision was queried and no Production migration was run. Production migration remains an operator-approved step.

## Acceptance matrix

| Capability | Source status | Required acceptance evidence | Result |
|---|---|---|---|
| PO security | Gate implemented | Server-side bypass/forged-ID negative tests; atomic rollback | PARTIAL |
| Tender award | Rechecks MR gate | Cross-tenant tender/bid/supplier negative tests | PARTIAL |
| Audit event store | Model/service/trigger present | Missing event coverage, redaction, raw SQL immutability tests | PARTIAL |
| Audit UI | Read-only page present | Filter, pagination, permission and tenant tests | PARTIAL |
| Seven-stage lifecycle | Public-route E2E partial | API-driven PO release + Delivery + PostgreSQL E2E | BLOCKED |
| Supplier performance | N+1 and QC attribution fix present | Correctness + query-count test run | NOT VERIFIED |
| Warehouse/OPI | Streaming and SQL aggregation present | Large-data, mid-stream, injection and tenant-filter tests | NOT VERIFIED |
| Role dashboards | Several role queues present | Complete six-role matrix + tenant/permission tests | PARTIAL |
| PO UI | Legacy endpoint calls replaced | Regression parity and responsive UI acceptance | PARTIAL |
| Migrations | 0025/0026 chain reconciled on source | Three-way integration + PostgreSQL fresh/upgrade/rerun tests | BLOCKED |
| CI/runner | Revision assertions updated on source | Green Actions on final integration SHA | BLOCKED |

## Product decisions intentionally not made

1. **In-process QC:** decide whether the policy is configurable per material/material family or mandatory by default before changing schema/workflow behavior.
2. **Company Admin onboarding:** define company registration, team setup, invitations, role assignment and first engineering action.
3. **Legacy schema drift:** reconcile against intended schema and authorized sanitized Production evidence.
4. **Production revision:** must be checked by an authorized operator; do not infer or mutate it.

## Test and build execution record

- No local dependency installation, lint, type-check, unit test, integration test, PostgreSQL migration test, lifecycle E2E, production build or security scan was executed in this session.
- No GitHub Actions run exists for source SHA `636cbc7572024bb58a36be4ffaa913a9d8c107d5`.
- The Vercel Preview status on that source SHA was successful, but it is not a substitute for CI or PostgreSQL acceptance.
- PR #60 is Draft and GitHub currently reports `mergeable=false`.

## Assessment branch contents

Only this report has been committed to `feature/audit-remediation-integration`; no application source has been transplanted there. The actual feature candidate is PR #60 from `audit/remediation-20261210`.

## Release decision

**BLOCKED — DO NOT MERGE PR #60 AND DO NOT RUN PRODUCTION MIGRATIONS YET.**

Next work is to reconcile the named overlapping files with current main, close the acceptance gaps above, run full PostgreSQL-backed CI on the final PR head, and verify the post-merge main SHA. No force-push, reset or production data mutation is permitted.
