# MaterialHub Remediation Roadmap

## Gate 0 — Reproducible verification
- **Status:** CLOSED for branch CI.
- **Evidence:** [GitHub Actions run 48528047042](https://github.com/Tahmoures54/MaterialHub/actions/runs/48528047042), all 3 jobs green on `073aa73e988a13ea6f5a60143b995fa8b2ff5337`.
- 150 passed, 1 skipped; 91.87% coverage; PostgreSQL migration/upgrade/backup/restore and Docker/Trivy passed.

## Gate 1 — Procurement safety and PO workspace
- **Status:** CLOSED for direct PO creation and tender-award paths.
- **Implemented:** tenant-owned approved MR; passed/not-required pre-purchase QC; project/MR consistency; supplier validation; transactional PO item linkage; tenant-scoped form choices; tender-award revalidation; regression tests.
- **UX:** replaced nonexistent legacy PO API calls with a server-rendered tenant-scoped PO register and tender workflow entry point.

## Gate 2 — Auditable transaction history
- **Status:** PARTIALLY CLOSED.
- **Implemented:** append-only events for material creation/specification changes, MR creation/approval, pre-purchase QC, PO creation/tender award and receiving QC; ORM immutability listeners; PostgreSQL append-only trigger; read-only tenant-scoped Company Admin audit page.
- **Remaining:** cover additional import, delivery, warehouse issue and disposition actions; continue testing transaction rollback and tenant isolation.

## Gate 3 — Seven-stage traceability and QC
- **Status:** PARTIALLY CLOSED.
- **Implemented:** public-route E2E for Material Coding, Engineering Demand/MR, pre-purchase QC, PM approval, PO creation, Receiving/QC and Warehouse issue; delivery/PO release setup remains partly fixture-driven.
- **Remaining:** drive delivery creation and PO release through business routes and run the full seven-stage journey against PostgreSQL. Confirm configurable in-process QC policy before schema changes.

## Gate 4 — Role operations and onboarding
- **Status:** OPEN.
- Provide bounded, role-scoped next tasks, approvals waiting, delayed materials and blockers.
- Complete Company Admin onboarding acceptance: team setup, role assignment, colleague invitation and first material action.

## Gate 5 — Performance and release integrity
- **Status:** PARTIALLY CLOSED.
- Supplier performance N+1 removed; QC linked to supplier PO; warehouse JSON/CSV streaming and OPI aggregation implemented.
- Strict Alembic model drift check found legacy schema differences; reconcile the baseline before enabling it as a blocking gate. Details in `MIGRATION_DRIFT_REPORT.md`.
- Verify live Production DB revision against migration head `20261210_0025`; current live DB was not queried.

## Gate 6 — Final release decision
- **Status:** NOT APPROVED.
- Keep PR #47 draft until Gates 2–5 are completed or the remaining risk is explicitly accepted by the product owner, then rerun all checks on the final branch head.
- CI success is necessary, not sufficient, for production release.

## Commercial validation after technical acceptance
- Recruit one pilot EPC/engineering company.
- Guide Company Admin through team setup and one material cycle.
- Measure time-to-first-MR, PO lead time, delivery/QC exceptions and user feedback.
