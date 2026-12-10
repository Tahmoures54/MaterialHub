# MaterialHub Audit State

- Date: 2026-12-10
- Target: `main`
- Working branch: `audit/remediation-20261210`
- Baseline: `48d0aa42b1e4bece668a5ea26b81be092119b5b9`
- Verified remediation commit: `1e6a8cfbcc98c9098881a9af5fca58ff9324b751`
- Status: **Procurement PO/QC gate remediation complete and CI green; broader audit remains open. Not production approval.**

## Verified branch CI

GitHub Actions run [#826](https://github.com/Tahmoures54/MaterialHub/actions/runs/48520024546), commit `1e6a8cfbcc98c9098881a9af5fca58ff9324b751`: all 3 jobs succeeded.

- Quality: Ruff, Mypy, shell validation, pytest (**147 passed, 1 skipped; 91.87% coverage**), Bandit and pip-audit passed.
- PostgreSQL integration: clean production migrations, previous-revision upgrade, concurrent TOTP replay test, backup/restore and production smoke tests passed.
- Docker: Nginx validation, production image build and Trivy scan passed.
- Main CI is no longer being used as a substitute for branch evidence.

## Remediation completed

8. Added immutable tenant-scoped `DomainAuditEvent` records for material creation/specification changes, MR approval, pre-purchase QC, PO creation/tender award and receiving QC. PostgreSQL trigger prevents UPDATE/DELETE; ORM listeners provide the same guard in application sessions.
9. Advanced production migration head and migration runner to `20261210_0025`.
10. Removed supplier-performance per-PO delivery/QC query pattern; delivery records are batch-loaded and QC is attributed through linked supplier POs, not inspector user IDs.
11. Expanded inbound E2E to create material, demand/MR, pre-purchase QC, MR approval and PO through public routes before receipt/QC/warehouse issue.

1. Direct PO creation now requires a tenant-owned approved MR and pre-purchase QC status `passed` or `not_required`.
2. The selected project must be the MR's tenant-owned project; the supplier must be a supplier account.
3. A PO item is created transactionally and linked to the MR/material with quantity and derived unit price.
4. Tender award rechecks MR tenant, approval, QC and project consistency immediately before committing the PO.
5. PO form project and eligible MR choices are tenant-scoped.
6. Purchase-order workspace no longer calls nonexistent legacy `/purchase_orders/api/*` endpoints. It renders a bounded tenant-scoped list and directs procurement users to the tender workflow.
7. Regression tests cover QC-pending and cross-tenant MR rejection plus valid PO/MR item linkage.

## Remaining audit work

- Append-only actor-attributed audit events for PO approval/issuance, material-spec changes and QC decisions.
- Full seven-stage E2E continuity from Material Coding through Engineering Demand, MR, Technical Review/PO, Delivery, Receiving/QC, Warehouse/Issue.
- Decide and verify configurable in-process inspection requirements.
- Role-scoped queues for next actions, pending approvals, delayed materials and blockers; complete onboarding acceptance.
- Review supplier-performance N+1 and bound/paginate warehouse queries.
- Add an explicit migration-drift CI check and verify the actual Production DB revision against migration head.
- Verify deployment/preview behavior and complete a controlled production acceptance review.

## Release decision

Keep PR #47 in draft. Do not merge or claim production readiness until remaining release-critical controls are implemented or explicitly accepted, and final CI is green on the final branch head.
