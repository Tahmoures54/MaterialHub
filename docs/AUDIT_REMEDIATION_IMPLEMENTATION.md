# Audit Remediation Integration — Implementation and Acceptance Report

**Status: IN PROGRESS — selective integration committed; final CI and PostgreSQL acceptance pending.**  
**Review date:** 2026-12-11  
**Initial main SHA:** `ad69e965da3579eaee0acf60949af5c2c7446de2`  
**Source branch:** `audit/remediation-20261210`  
**Source SHA reviewed:** `636cbc7572024bb58a36be4ffaa913a9d8c107d5`  
**Integration branch:** `feature/audit-remediation-integration`  
**Integration PR:** [#59](https://github.com/Tahmoures54/MaterialHub/pull/59)

## Git strategy and current state

- Current `main` remains the integration base; no source-branch history was merged wholesale.
- Source branch diverged by 65 commits ahead and 10 behind main. Direct PR #60 was opened for GitHub conflict calculation, confirmed unmergeable, then closed as superseded by this selective port.
- Original PR #47 remains closed and unmerged. Its final comments were used to identify already-completed source-branch fixes.
- PR #55 is an unrelated merged documentation/pilot change and is not the audit remediation.
- PR #59 is the active main-based integration PR. It is currently open and out of Draft; do not merge until required checks are green.
- The integration branch is based directly on initial main SHA `ad69e965da3579eaee0acf60949af5c2c7446de2` and has no behind commits at the last comparison.
- No force-push, main reset, production data reset or Production migration was performed.

## Source-branch corrections preserved

The following fixes had already been made on the source branch and were carried forward:
1. Audit migration revision `20261210_0026` follows main's `20261210_0025`.
2. CI and `scripts/vercel_migrate.py` assert the new Alembic head.
3. `company_id` is stamped on PO/Tender headers and PO item creation.
4. PostgreSQL audit trigger permits FK-driven actor/company nulling while protecting audit payloads.

## Implemented on the integration branch

- Added `DomainAuditEvent` model and Alembic revision `20261210_0026`.
- Added transactional `services/audit.py` with recursive redaction of password, secret, token, API key, authorization, cookie and credential-like keys.
- Added a read-only Company Admin Audit Trail page with actor/action/entity/date filters, pagination, tenant/role tests and sensitive-field redaction.
- Added audit event calls for Material creation/specification updates, MR creation/approval/CSV import, pre-purchase QC, receiving QC, PO creation/release, Tender award, Delivery creation, Warehouse Issue and OS&D Disposition.
- Ported the server-side PO gate: MR ownership, approval, QC state, project match, supplier account role, atomic PO + item creation and audit in the same transaction.
- Added an API release endpoint for pending POs that rechecks tenant, MR approval/QC, project and supplier account before issuing.
- Added `/delivery/api/deliveries` to create deliveries against issued, tenant-owned POs; the existing UI create route now performs the same server-side checks and records an audit event. API clients may supply a unique `DLV-####` ID for idempotent retries; repeated identical requests return the existing Delivery and conflicting reuse returns 409.
- Updated Delivery form choices to tenant-owned issued POs.
- Ported Supplier Performance delivery batching and QC attribution through linked POs; retained main's `include_identity` compatibility option.
- Ported streaming warehouse exports and SQL OPI aggregation while restoring current-main `company_id` stamping on PackingListLine, GoodsReceiptLine and OSDReportLine.
- Ported tenant-scoped workspace queue cards and the Company Admin audit route.
- Updated CI and the production migration runner to revision `20261210_0026`.
- Added explicit `TEST_DATABASE_URL` support to TestingConfig. It does not inherit `DATABASE_URL`, avoiding accidental connection to a production database.
- Added CI PostgreSQL raw-SQL checks for the append-only trigger and configured a PostgreSQL lifecycle/audit/supplier/warehouse test suite after migration and production smoke checks.
- Added PO tests that deliberately bypass WTForms choice validation to exercise server-side authorization, plus a rollback test simulating audit persistence failure. Tender tests reject cross-tenant tender IDs and bidders without a Supplier role.
- Added a public-route lifecycle E2E covering Material, MR, pre-purchase QC, approval, PO creation, API PO release, API Delivery creation, Packing List, Goods Receipt, receiving QC, disposition and Warehouse Issue.
- Replaced the broken PO template's unregistered AJAX endpoints with a server-rendered tenant-scoped PO register, a validated direct-PO form and a Tender workspace link; preserved mobile responsive styling and server-side business rules.
- Added procurement queues for open tenders and pending PO release, plus warehouse queues for pending receiving QC and available stock; all counts use tenant-scoped queries. Added their responsive operational-queue card renderer to the Workspace Hub template.
- Added CSV formula neutralization and project/warehouse filters to streaming inventory exports, with tests for tenant isolation and CSV/JSON output.

## Important current-main safeguards retained

- Kept the stronger tenant-scoped join in `quality_control.update_receipt_inspection`; did not copy the source branch's weaker two-step fetch.
- Preserved `compute_supplier_performance(..., include_identity=...)`.
- Restored required `company_id` values on warehouse child-line constructors that were missing from the source branch.
- Kept the main branch as the merge base; no main-only functionality was intentionally removed.

## Audit immutability by database dialect

- **PostgreSQL:** revision `20261210_0026` installs a database trigger rejecting direct UPDATE/DELETE. The trigger permits only FK-driven `ON DELETE SET NULL` updates when PostgreSQL reports nested trigger depth; direct SQL nulling at ordinary trigger depth is rejected. CI exercises raw SQL payload mutation and deletion after applying the migration.
- **SQLite and other non-PostgreSQL development/test dialects:** ORM `before_update` and `before_delete` listeners reject normal SQLAlchemy mutation. There is no equivalent database-level trigger guarantee in this migration for these dialects; privileged raw SQL can bypass ORM hooks. Production configuration requires PostgreSQL, so SQLite is not an approved Production audit store.

## Acceptance matrix

| Capability | Implementation status | Acceptance evidence still required | Current result |
|---|---|---|---|
| A. PO security | Gate, release API, atomic transaction and forged-choice tests added | Latest full tests; supplier scope and Tender cross-tenant tests | PARTIAL |
| B. Tender award | MR/QC/project recheck, supplier role check and audit event added | Forged bid/tender cross-tenant tests on final SHA | PARTIAL |
| C. Audit Trail | Model, service, redaction, PostgreSQL trigger and event call sites added | PostgreSQL trigger step and full event coverage verification | PARTIAL |
| D. Audit dashboard | Company Admin page, filters, pagination, tenant and non-admin tests added | Latest test run and large-history pagination behavior | PARTIAL |
| E. Seven-stage lifecycle | Public-route E2E extended through PO release and Delivery API | Latest SQLite + PostgreSQL E2E run must pass; Tender award path separate | PARTIAL |
| F. Supplier performance | Batched Delivery query and PO-linked QC attribution; test added | Latest test pass and bounded query-count assertion | PARTIAL |
| G. Warehouse/OPI | Streaming exports, SQL aggregation, filters and CSV formula neutralization ported | Large-data memory and mid-stream failure behavior tests | PARTIAL |
| H. Role dashboards | Engineering, QC, Logistics, Procurement and Warehouse queues ported; role visibility tests added | Full six-role data-count matrix and Company Admin combined view | PARTIAL |
| I. Purchase Order UI | Server-rendered PO register and direct-PO form ported; broken unregistered AJAX calls removed | Route/UI regression and mobile verification; no supported edit/delete/export API currently exists | PARTIAL |
| J. Migrations | 0026 follows 0025; runner/CI updated | Current run's fresh install, upgrade and PostgreSQL test results | PENDING |
| K. CI/Production runner | CI revision assertions and isolated PostgreSQL test URL added | Latest Actions run green, including security/dependency and Docker jobs | PENDING |

## CI execution record

- **Run #897:** Ruff, Mypy and shell syntax checks passed. Pytest reported 160 passed and one failure: a source-contract test expected the established QC rejection wording. The wording was corrected.
- **Run #903:** Ruff, Mypy and shell syntax checks passed. Pytest reported 161 passed and one failure: the new Delivery API test used `/api/deliveries` without the registered `/delivery` blueprint prefix. The test now uses `/delivery/api/deliveries`.
- **Run #906:** started on an intermediate SHA before the Delivery URL correction; not final acceptance evidence.
- **Run #907:** failed before the route-prefix correction was included; this failure was fixed.
- **Run #921:** Ruff, Mypy and shell checks passed. Pytest reported 162 passed and 6 failures, all caused by comparing a string-backed receiving-inspection column to an Enum object in the newly added Warehouse queue. The filter now compares against `InspectionStatus.pending.value`; cross-tenant Tender and invalid supplier-role tests, Audit filters/pagination tests, and Warehouse export tests have since been added. A fresh run on the updated head is required.
- **Run #931:** Ruff, Mypy and shell checks passed. Pytest reported 169 passed and 2 failures: the Workspace Hub queue data was not rendered, and a supplier test fixture used an invalid Delivery ID. Both were corrected.
- **Run #943:** quality passed, including Ruff, Mypy, shell validation, full SQLite pytest, Bandit and pip-audit. PostgreSQL migration to `20261210_0026`, raw SQL append-only trigger checks, TOTP concurrency, forward upgrade, backup/restore and production readiness smoke checks all passed. The PostgreSQL acceptance suite then exposed an existing FK-cycle issue in the shared test fixture: `db.drop_all()` cannot sort the `company_registry` / `project` / `user` cycle. The test fixture now resets only the isolated PostgreSQL test database using `TRUNCATE ... RESTART IDENTITY CASCADE`, preserving the migrated schema and audit trigger; SQLite behavior is unchanged.
- **Run #944:** was started before the PostgreSQL fixture correction and is not final acceptance evidence.
- **Run #949:** SQLite quality suite and security checks passed. PostgreSQL migration, revision, raw SQL audit trigger, TOTP concurrency, forward upgrade, backup/restore and readiness smoke checks passed. The PostgreSQL application suite then reported 4 fixture-only failures: direct test inserts omitted the now-required `Delivery.material_id`, `WarehouseInventory.material_id`, and `PurchaseOrderItem.company_id`. The fixtures now seed real MaterialMaster references and the required tenant ID; application constraints were not weakened.
- **Run #954:** quality and security checks passed. PostgreSQL migration to `20261210_0026`, raw SQL trigger immutability, TOTP concurrency, forward upgrade, backup/restore, readiness smoke, the full public lifecycle E2E, and warehouse streaming export tests passed. Two Supplier Performance fixtures still omitted required `QualityControl.material_id` (and explicit tenant ID); both fixtures now reference the seeded MaterialMaster and buyer tenant.
- **Run #957:** full quality suite, Ruff, Mypy, shell checks, Bandit and pip-audit passed. PostgreSQL migration, raw SQL append-only enforcement, TOTP concurrency, forward upgrade, backup/restore, readiness smoke, lifecycle E2E and warehouse exports passed. One Supplier Performance fixture still omitted `QualityControl.material_id`; that final fixture now references the seeded MaterialMaster and buyer tenant.
- **Next run:** must verify the final Supplier Performance PostgreSQL fixtures and complete Docker/Trivy on the current head.

## Files changed on the integration branch

1. `.github/workflows/ci.yml`
2. `blueprints/delivery.py`
3. `blueprints/material_master.py`
4. `blueprints/material_requisition.py`
5. `blueprints/purchase_order.py`
6. `blueprints/quality_control.py`
7. `blueprints/warehouse.py`
8. `config/config.py`
9. `docs/AUDIT_REMEDIATION_IMPLEMENTATION.md`
10. `forms/material_forms.py`
11. `migrations/versions/20261210_0026_domain_audit_events.py`
12. `models.py`
13. `role_workspace.py`
14. `scripts/vercel_migrate.py`
15. `services/audit.py`
16. `templates/dashboard/audit_log.html`
17. `templates/procurement/purchase_order.html`
18. `tests/test_audit_log.py`
19. `tests/test_inbound_e2e.py`
20. `tests/test_supplier_performance.py`
21. `tests/test_warehouse_exports.py`
22. `tests/test_workspace_hub.py`
23. `templates/dashboard/workspace_hub.html`
24. `tests/conftest.py`
25. `utils.py`
26. `MIGRATION_DRIFT_REPORT.md`

## Legacy schema drift review

The source branch's `MIGRATION_DRIFT_REPORT.md` was located and preserved at the repository root. It records a PostgreSQL 16 CI schema observation at Alembic revision `20261210_0025`. The report explicitly says the new audit-event table was not itself drifted, but lists legacy mismatches in:

- `account_recovery_token`, `delivery`, `goods_receipt`, `material_master`, `material_receipt`, `material_requisition`, `material_trace`, `osd_report`, `packing_list`, `project`, `purchase_order`, `quality_control`, `rfq`, `supplier_invoice`, `tender`, `warehouse_inventory`, and `warehouse_transaction`.
- Difference types include nullable mismatches, VARCHAR-vs-Enum storage, unique constraint/index representation, missing/extra indexes, FK definition/name differences, and FK dependency cycles among `company_registry`, `project`, and `user`.

**Decision:** no blanket autogenerate migration was created. The report is a CI schema snapshot, not proof of the live Production schema. Each difference must be classified against intended behavior and a sanitized Production schema snapshot before explicit forward-only migrations are authored. Strict drift checking should be re-enabled only after the baseline is reconciled.

## Product decisions and technical consequences

### In-process QC policy — not changed

- **Option A: mandatory for every material.** Strongest uniform control and simplest policy to explain; increases cycle time and inspection workload for low-risk consumables and bulk materials.
- **Option B: configurable by material or material family.** Supports risk-based inspection plans and is the most flexible; requires a governed configuration model, defaults, auditability and a test matrix for each policy combination.
- **Option C: optional, default off.** Lowest operational friction and smallest implementation; creates inconsistent controls and makes downstream PO eligibility harder to reason about.
- **Recommendation for product review:** Option B with a conservative default based on material family. No default or schema was silently changed.

### Company Admin onboarding — not changed

- **Option A: mandatory guided wizard** (company profile → team setup → invitations → role assignment → first Engineering MR). Strong activation guidance; adds onboarding gates and more UI/state handling.
- **Option B: progressive Workspace checklist.** Lets administrators enter the product immediately and complete setup in context; smaller release risk and easier recovery for partially configured teams.
- **Option C: unrestricted workspace entry.** Simplest implementation but leaves teams unsure how to invite users or start the first workflow.
- **Recommendation for product review:** Option B, with an explicit first-MR call to action and visible setup completion. No onboarding gate was introduced.

### Legacy schema drift — blocked on canonical schema evidence

- **Option A: compare against sanitized Production schema and create explicit forward-only migrations.** Safest because it reconciles actual deployed state with intended behavior; requires authorized schema access and careful per-table review.
- **Option B: treat the CI database as canonical and normalize all listed differences.** Easier to automate but risks breaking existing Production data or compatibility with deployed constraints.
- **Recommendation:** Option A. The source report is a CI snapshot at revision 0025 and cannot establish Production truth.

## Product decisions intentionally not made

1. **In-process QC:** decide whether QC policy is configurable per material/material family or mandatory by default.
2. **Company Admin onboarding:** define the registration, team setup, invitations, role assignment and first engineering action sequence.
3. **Legacy schema drift:** reconcile `MIGRATION_DRIFT_REPORT.md` against intended model semantics and an authorized sanitized Production schema snapshot. Do not generate a blanket migration.
4. **Production revision:** not queried; operator approval and a verified live revision are required before any Production migration.

## Remaining risks and release gate

- Supplier eligibility scope and Tender cross-tenant/bid tampering need dedicated negative tests.
- Audit UI still needs the requested filters and pagination.
- The role workspace still does not prove all six requested role queues.
- Warehouse CSV formula injection and mid-stream error behavior need tests/hardening.
- PO template replacement was intentionally not transplanted due the 594-line deletion/regression risk; existing main UI remains until parity is proven.
- Production database revision and migration status are unknown; no Production mutation has been performed.

**Release decision: NOT DONE / BLOCKED pending final CI.** Merge only after latest PR SHA has green quality, PostgreSQL migration/lifecycle, security/dependency and Docker scans; verify mergeable; then verify post-merge main CI. No force-push or Production migration is authorized by this work.
