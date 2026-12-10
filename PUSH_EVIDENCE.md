# Push and Verification Evidence

**Verified code commit:** `1e6a8cfbcc98c9098881a9af5fca58ff9324b751`  
**Branch:** `audit/remediation-20261210`  
**GitHub Actions:** [Run #826](https://github.com/Tahmoures54/MaterialHub/actions/runs/48520024546)  
**Overall conclusion:** SUCCESS — all 3 jobs completed successfully.

| Gate | Exact branch evidence | Status |
|---|---|---|
| Ruff | Quality job, run #826 | PASS |
| Mypy | Quality job, run #826 | PASS |
| Operational shell scripts | Quality job, run #826 | PASS |
| Pytest | 147 passed, 1 skipped; 91.87% coverage | PASS |
| Bandit | Quality job, run #826 | PASS |
| pip-audit | No known vulnerabilities found | PASS |
| PostgreSQL fresh migration | Integration job, run #826 | PASS |
| PostgreSQL forward upgrade | Previous revision to current migration head | PASS |
| Concurrent TOTP recovery replay | PostgreSQL integration | PASS |
| PostgreSQL backup/isolated restore | Integration job | PASS |
| Production app/readiness/public funnel smoke | Integration job | PASS |
| Nginx configuration | Docker job | PASS |
| Production Docker image build | Docker job | PASS |
| Trivy vulnerability scan | Docker job | PASS |
| Direct PO MR/QC gate | Regression tests: pending-QC and foreign-tenant rejected; valid MR linked to PO item | PASS |
| Tenant PO list | Existing tenant-isolation test plus server-side tenant query | PASS |
| Lifecycle E2E | Public routes cover material creation, MR, pre-purchase QC, approval, PO, delivery, receipt QC and warehouse issue; delivery creation/PO release still partially fixture-driven | PARTIAL |
| Domain audit trail | Transactional append-only events for material, MR, PO and QC actions; ORM guard and PostgreSQL trigger | PASS for covered actions |
| In-process configurable QC | Not yet established | OPEN |
| Migration drift | Strict Alembic check exposed pre-existing legacy schema drift; blocking gate intentionally disabled pending reconciliation | OPEN |
| Production DB revision | Live database not queried | OPERATOR CHECK |

## Local environment note

A local clone attempt failed with DNS resolution error (exit 128). This did not prevent branch CI: run #826 checked out the branch and executed the full quality, PostgreSQL integration and Docker jobs successfully.

## Release decision

The code commit is CI-green. Keep PR #47 in draft while the remaining audit items are completed or explicitly accepted. CI success alone is not proof of live Production database state or production acceptance.
