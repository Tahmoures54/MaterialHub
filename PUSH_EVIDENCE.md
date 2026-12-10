# Push and Verification Evidence

**Verified code commit:** `073aa73e988a13ea6f5a60143b995fa8b2ff5337`  
**Branch:** `audit/remediation-20261210`  
**GitHub Actions:** [Run 48528047042](https://github.com/Tahmoures54/MaterialHub/actions/runs/48528047042)  
**Overall conclusion:** SUCCESS — all 3 jobs completed successfully.

| Gate | Exact branch evidence | Status |
|---|---|---|
| Ruff | Quality job, run 48528047042 | PASS |
| Mypy | Quality job, run 48528047042 | PASS |
| Operational shell scripts | Quality job, run 48528047042 | PASS |
| Pytest | 150 passed, 1 skipped; 91.87% coverage | PASS |
| Bandit | Quality job, run 48528047042 | PASS |
| pip-audit | Quality job, run 48528047042 | PASS |
| PostgreSQL fresh migration | Integration job, run 48528047042 | PASS |
| PostgreSQL schema revision | Verified `20261210_0025` | PASS |
| PostgreSQL forward upgrade | Previous revision `20260922_0015` to current head | PASS |
| Concurrent TOTP recovery replay | PostgreSQL integration | PASS |
| PostgreSQL backup/isolated restore | Integration job | PASS |
| Production app/readiness/public funnel smoke | Integration job | PASS |
| Nginx configuration | Docker job | PASS |
| Production Docker image build | Docker job | PASS |
| Trivy vulnerability scan | Docker job | PASS |
| Direct PO MR/QC gate | Pending-QC and foreign-tenant MRs rejected; valid MR linked to PO item | PASS |
| Tenant PO list | Server-side tenant query, bounded to 100 rows | PASS |
| Domain audit trail | Transactional events for material, MR, PO and receiving QC; ORM guard and PostgreSQL trigger; Company Admin read-only page | PASS for covered actions |
| Supplier performance | Batched delivery query and QC attribution through supplier POs | PASS |
| Warehouse performance | Inventory JSON/CSV streaming and aggregate OPI queries | PASS |
| Lifecycle E2E | Public routes cover material, MR, pre-purchase QC, approval, PO, receipt QC and warehouse issue; delivery/PO release partly fixture-driven | PARTIAL |
| In-process configurable QC | Policy not yet defined/implemented | OPEN |
| Legacy model/schema drift | Strict Alembic check exposed pre-existing differences; report recorded, blocking gate deferred pending reconciliation | OPEN |
| Production DB revision | Live database not queried | OPERATOR CHECK |
| Role queues/onboarding acceptance | Not complete | OPEN |

## Local environment note

A local clone attempt failed with DNS resolution error (exit 128). This did not prevent branch CI: run 48528047042 checked out the exact branch commit and executed the quality, PostgreSQL integration and Docker jobs successfully.

## Release decision

The branch code commit is CI-green. Keep PR #47 in draft while the remaining audit gates are completed or explicitly accepted. CI success is not proof of live Production database state or production acceptance.
