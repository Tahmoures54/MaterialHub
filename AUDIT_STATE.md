# MaterialHub Audit State

- Date: 2026-12-10
- Target: `main`
- Working branch: `audit/remediation-20261210`
- Baseline: `48d0aa42b1e4bece668a5ea26b81be092119b5b9`
- Latest verified code commit before workspace queue work: `073aa73e988a13ea6f5a60143b995fa8b2ff5337`
- Latest workspace queue commit: `127e21dea98b0fa9fb4c9bdd2b9fc18e4ebd4e0a` (Vercel Preview check passed; Actions verification not yet reported)
- Migration head: `20261210_0025`
- PR: [#47 — draft audit remediation](https://github.com/Tahmoures54/MaterialHub/pull/47)
- Status: **Critical procurement controls remediated; CI green; broader production-readiness audit remains open.**

## Latest branch verification

The previous fully green CI evidence remains run #847 on commit `4b027bd7937367ead37498b5598098733e000e27`. Subsequent workspace-queue iterations exposed and corrected an import issue and duplicate queue markup; an intermediate test run failed on the duplicate markup. The latest branch commit is `127e21dea98b0fa9fb4c9bdd2b9fc18e4ebd4e0a`; do not treat it as CI-green until a new Actions run completes.

GitHub Actions [run #845](https://github.com/Tahmoures54/MaterialHub/actions/runs/48528047042), exact code commit `073aa73e988a13ea6f5a60143b995fa8b2ff5337`: all three jobs succeeded.

- Quality: Ruff, Mypy, shell validation, pytest (**150 passed, 1 skipped; 91.87% coverage**), Bandit and pip-audit.
- PostgreSQL: fresh production migrations, schema revision check, concurrent TOTP replay, forward upgrade from `20260922_0015`, backup/isolated restore and production readiness/public-funnel smoke tests.
- Docker: Nginx validation, production image build and Trivy scan.
- Local clone/test execution was unavailable because the environment could not resolve github.com; GitHub Actions checked out and tested the exact branch commit.

## Completed remediation

1. Direct PO creation requires a tenant-owned approved MR and pre-purchase QC status `passed` or `not_required`.
2. Submitted project must be the MR's tenant-owned project; supplier ID must resolve to a supplier account.
3. PO and linked PO item are persisted transactionally with MR/material/quantity traceability.
4. Tender award revalidates MR tenant, approval, QC and project consistency before issuing a PO.
5. PO form project and eligible MR choices are tenant-scoped.
6. Purchase-order workspace no longer calls unregistered legacy `/purchase_orders/api/*` endpoints; it renders a bounded tenant-scoped list and directs procurement users to the tender workflow.
7. Added tenant-scoped append-only `DomainAuditEvent` records for material creation/specification updates, MR creation/approval, pre-purchase QC, PO creation/tender award and receiving QC. Events share the business transaction; ORM listeners and PostgreSQL trigger reject update/delete.
8. Added read-only Company Admin Audit Trail page with tenant filtering and actor display.
9. Expanded inbound E2E to use public APIs for material creation, MR submission, pre-purchase QC, PM approval and PO creation, then exercise receipt QC and warehouse issue.
10. Fixed supplier performance N+1 delivery lookups and corrected QC attribution through supplier-linked PO IDs rather than inspector user IDs.
11. Streamed warehouse inventory JSON/CSV responses and replaced full inventory materialization in OPI metrics with database aggregates.
12. Advanced migration runner and repository head to `20261210_0025`; PostgreSQL fresh/upgrade/restore checks pass.

## Remaining audit work

- Complete audit-event coverage for additional paths such as MR CSV imports, delivery lifecycle and warehouse issue/disposition; current event coverage is intentionally explicit, not universal.
- Complete the E2E with delivery creation and PO release driven entirely through public business routes, and run the full lifecycle test against PostgreSQL.
- Role-scoped operational queue cards now cover pending MRs, pre-purchase QC and delayed deliveries, with tenant-scoped counts; the quality role also retains its pending inspection queue. New role-visibility tests were added. Final CI verification of the latest branch head is still pending.
- Confirm the product policy for configurable in-process QC before adding a schema/workflow migration. Pre-purchase and receiving QC gates remain enforced.
- Reconcile legacy model/schema drift described in `MIGRATION_DRIFT_REPORT.md`. Strict `flask db check` is not a blocking gate until the baseline mismatches are resolved.
- Verify the live Production database revision, current deployment and production configuration with an authorized operator. These were not inspected in this audit.
- Continue systematic tenant-isolation review across all routes, imports, exports and admin actions.

## Release decision

Keep PR #47 in draft. Do not merge or claim production readiness until remaining release-critical gates are implemented or explicitly accepted, and the final branch head remains CI-green.
