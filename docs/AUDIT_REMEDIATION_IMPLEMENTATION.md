# MaterialHub Audit Remediation — Implementation & Acceptance Report

**Release status: BLOCKED — implementation and CI acceptance are green; Production migration approval is outstanding.**

- Initial `main` SHA: `ad69e965da3579eaee0acf60949af5c2c7446de2`
- Source branch: `audit/remediation-20261210`
- Source SHA reviewed: `636cbc7572024bb58a36be4ffaa913a9d8c107d5`
- Integration branch: `feature/audit-remediation-integration`
- Pull request: [#59](https://github.com/Tahmoures54/MaterialHub/pull/59)
- Final PR head SHA: `936861195e9cfc0b0439888ba018b533f887f4f2`
- Final fully green CI: [Run #963](https://github.com/Tahmoures54/MaterialHub/actions/runs/48836581124) — all three jobs passed
- No force-push, Production data reset, or Production migration was performed.

## Integration approach

The source branch diverged from current main, so the useful capabilities were selectively ported onto a fresh branch from main. The source branch's complete history was not merged. Current-main safeguards were retained, including the tenant-scoped Receiving QC join, supplier-performance identity compatibility, and mandatory company_id values on warehouse child rows.

## Implemented capabilities

1. **PO security:** server-side MR tenant ownership, approval, QC state, project match and Supplier-account validation; PO and item creation plus audit event are transactional. A release API rechecks the linked MR, project and supplier before issuing.
2. **Tender award:** tenant/MR/QC/project and supplier-role checks are repeated at award time; Tender and PO audit events are recorded with the award transaction.
3. **Audit Trail:** tenant-scoped DomainAuditEvent model, centralized recursive redaction, append-only PostgreSQL trigger, read-only Company Admin page, actor/action/entity/date filters and pagination.
4. **Audit coverage:** Material create/update, MR create/approval/import, pre-purchase QC, receiving QC, PO create/release, Tender award, Delivery create, Warehouse Issue and OS&D Disposition.
5. **Delivery:** tenant-owned issued-PO choices in the UI; UI/API server-side checks; audit event and idempotent delivery-ID handling.
6. **Supplier Performance:** batched Delivery retrieval and QC attribution through supplier-linked POs; backward-compatible `include_identity` option.
7. **Warehouse and OPI:** streaming JSON/CSV exports, tenant/project/warehouse filters, SQL-side aggregation and CSV formula neutralization; main's required child-row tenant stamps retained.
8. **Role dashboards:** tenant-scoped operational queues and role-aware Workspace cards for Engineering, Procurement, QC, Warehouse, Logistics and Company Admin.
9. **Purchase Order UI:** server-rendered tenant-scoped PO register, validated direct-PO form and Tender navigation; broken unregistered AJAX calls removed.
10. **CI and migration runner:** revision assertion at `20261210_0026`, isolated `TEST_DATABASE_URL`, PostgreSQL migration/trigger/lifecycle suites, dependency/security checks and Docker/Trivy checks.
11. **Migration drift:** source `MIGRATION_DRIFT_REPORT.md` retained and reviewed; no blanket drift migration was generated because the report is not evidence of the live Production schema.

## Files changed

- `.github/workflows/ci.yml`
- `MIGRATION_DRIFT_REPORT.md`
- `blueprints/delivery.py`
- `blueprints/material_master.py`
- `blueprints/material_requisition.py`
- `blueprints/purchase_order.py`
- `blueprints/quality_control.py`
- `blueprints/warehouse.py`
- `config/config.py`
- `docs/AUDIT_REMEDIATION_IMPLEMENTATION.md`
- `forms/material_forms.py`
- `migrations/versions/20261210_0026_domain_audit_events.py`
- `models.py`
- `role_workspace.py`
- `scripts/vercel_migrate.py`
- `services/audit.py`
- `templates/dashboard/audit_log.html`
- `templates/dashboard/workspace_hub.html`
- `templates/procurement/purchase_order.html`
- `tests/conftest.py`
- `tests/test_audit_log.py`
- `tests/test_inbound_e2e.py`
- `tests/test_supplier_performance.py`
- `tests/test_warehouse_exports.py`
- `tests/test_workspace_hub.py`
- `utils.py`

## Acceptance matrix

| Requirement | Implementation / acceptance evidence | Latest result |
|---|---|---|
| A. PO authorization and atomicity | Server-side gates, forged-choice/tenant tests and rollback test | PASS — quality + PostgreSQL suite |
| B. Tender Award security | Revalidation at award, cross-tenant and invalid supplier-role tests | PASS — quality + PostgreSQL suite |
| C. Audit Trail and immutability | Redaction tests, event coverage, PostgreSQL raw-SQL UPDATE/DELETE trigger test | PASS |
| D. Audit dashboard | Company Admin page, filters, pagination, tenant and non-admin permission tests | PASS |
| E. Seven-stage lifecycle | Public-route E2E: Material → MR → QC/approval → PO → release → Delivery → Packing List → Goods Receipt/Receiving QC → Disposition → Warehouse Issue | PASS — PostgreSQL |
| F. Supplier Performance | Delivery batching, PO-linked QC attribution and bounded query test | PASS — quality + PostgreSQL suite |
| G. Warehouse/OPI | Streaming export, SQL aggregation, tenant/project/warehouse filters and CSV safety tests | PASS |
| H. Role dashboards | Role visibility and tenant-scoped queue tests | PASS |
| I. PO UI | Route/template regression and server-side form validation tests | PASS in CI; manual device/browser review remains advisable |
| J. Migrations | Fresh PostgreSQL migration, previous-revision forward upgrade, revision assertion and isolated restore | PASS in CI |
| K. CI/security/build | Ruff, Mypy, pytest, Bandit, pip-audit, Docker build and Trivy | PASS — Run #961 |

## CI verification

Latest final-head run: [GitHub Actions #963](https://github.com/Tahmoures54/MaterialHub/actions/runs/48836581124), on SHA `936861195e9cfc0b0439888ba018b533f887f4f2`. The first Docker attempt timed out downloading a dependency from files.pythonhosted.org; the failed Docker job was rerun and all three final-head jobs passed.

All three jobs completed successfully:

- **quality:** dependency installation, Ruff, Mypy, shell validation, pytest/core coverage, Bandit and pip-audit.
- **integration:** fresh PostgreSQL migration, schema revision check, raw-SQL append-only trigger enforcement, TOTP concurrency, forward upgrade, backup/restore, production-readiness smoke test and audit/supplier/full lifecycle/warehouse tests.
- **docker:** Nginx validation, production image build and Trivy scan.

Earlier CI failures were corrected on the branch; Run #961 is the current full green evidence. Any subsequent source change must receive its own green run before merge.

## Database and Production safety

- Migration `20261210_0026_domain_audit_events.py` follows `20261210_0025`; previous migrations were not rewritten.
- PostgreSQL CI confirms fresh install and forward upgrade. PostgreSQL append-only trigger rejects direct UPDATE/DELETE. SQLite/non-PostgreSQL dialects rely on ORM mutation guards; privileged raw SQL is not equivalently protected there. Production configuration requires PostgreSQL.
- **Production Alembic revision verified from the latest Production Vercel build log:** `20261210_0025`, 40 tables, on deployment `dpl_8hChqWyiPMrVt4rrPHYfC5NGDM8b` (main SHA `ad69e965da3579eaee0acf60949af5c2c7446de2`). This is direct deployment-runner evidence, not a new live SQL query. No Production DB migration was performed.
- Important: repository `vercel.json` sets `buildCommand` to `python scripts/vercel_migrate.py`. The runner applies Alembic migrations on a Production Vercel build. Therefore merging/deploying can cause a Production schema migration. Do not deploy until an authorized operator verifies the live revision, confirms a backup/restore plan and explicitly approves the migration window.
- An earlier Vercel check reported a build-rate-limit failure; the Vercel check on the current closeout SHA is now successful. This is a Preview check, not proof that the Production deployment or Production migration has run. Production deployment remains unverified.

## Decisions intentionally left open

### In-process QC policy
- Mandatory for all materials: consistent control, but adds inspection time for low-risk materials.
- Configurable by material/family: risk-based and flexible, but needs governed defaults and a policy test matrix.
- Optional/default-off: simplest, but creates inconsistent downstream PO controls.
- No product default was silently changed. Product decision required; configurable by material/family is the flexible option.

### Company Admin onboarding
- Guided mandatory wizard: stronger activation guidance but more onboarding gates.
- Progressive Workspace checklist: lower release risk and lets admins start immediately.
- Unrestricted entry: simplest but weak guidance.
- No onboarding flow was silently changed. Product decision required.

### Legacy schema drift
The report describes CI schema differences across legacy tables, including nullable/enum/index/FK variations and dependency cycles. It is not a sanitized Production schema snapshot. No blanket migration was generated. Reconcile each difference against an authorized sanitized Production schema before writing forward-only migrations.

## Remaining release gates

1. Create/verify a recoverable Production backup (Neon snapshot/branch or encrypted off-host `pg_dump`) and prove restore/readability before migration. The existing env inventory does not prove the documented backup pipeline is configured.
2. Vercel deployment must be retried after its build-rate-limit failure and verified independently; no successful Production deployment is claimed.
3. Product decisions for in-process QC and Company Admin onboarding remain open.
4. Legacy schema drift needs a sanitized Production schema snapshot and explicit forward-only migration review.
5. Manual browser/device UX review is not represented by automated CI.

## Final disposition

**Implementation and CI acceptance: PASS. Pull request merge: BLOCKED pending explicit Production migration approval and a verified Production revision.**

GitHub currently reports the PR as mergeable at the Git level, but its merge state is not clean because the Vercel status is failing. No merge or Production migration has been performed. Do not enable auto-merge: a later Production deployment would invoke the migration runner automatically.
