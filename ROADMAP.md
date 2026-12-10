# MaterialHub Remediation Roadmap

## Gate 0 — Reproducible verification
- **Status:** CI verification complete; local clone unavailable.
- **Evidence:** GitHub Actions run #826, all 3 jobs green.

## Gate 1 — Procurement safety and PO workspace
- **Status:** CLOSED for direct PO form and tender-award paths.
- **Implemented:** tenant-owned approved MR requirement; pre-purchase QC pass/not-required gate; project/MR consistency; supplier validation; transactional PO item linkage; tenant-scoped form choices; tender-award revalidation; regression tests.
- **Additional UX fix:** replaced nonexistent legacy PO API calls with server-rendered tenant-scoped list and tender workflow entry point.
- **Acceptance:** CI green, including 147 passed, 1 skipped and PostgreSQL integration.

## Gate 2 — Auditable transaction history
- **Status:** CLOSED for the implemented lifecycle actions; extend coverage as new business actions are added.
- Append-only domain events now capture material creation/specification changes, MR approval, pre-purchase QC, PO creation/tender award and receiving QC. Actor, tenant, entity, action, timestamp and before/after payload are persisted transactionally.
- Acceptance: exactly one event per successful action; no orphan event after rollback; cross-tenant reads denied.

## Gate 3 — Seven-stage traceability and QC
- **Status:** PARTIALLY CLOSED.
- The E2E now exercises Material Coding, Engineering Demand/MR, pre-purchase QC, PM approval/PO, Delivery, Receiving/QC and Warehouse issue through public routes and asserts audit events. Remaining gap: make delivery creation/PO release a fully API-driven transaction and assert every document/actor handoff in PostgreSQL integration.
- Verify stable material identity, linked documents, actors, approvals and tenant boundaries.
- Confirm configurable in-process inspection requirements and implement only after schema/requirements review.

## Gate 4 — Role operations and onboarding
- **Status:** OPEN.
- Provide bounded, role-scoped next tasks, approvals waiting, delayed materials and blockers.
- Validate Company Admin onboarding through team setup, role assignment, colleague invitation and first material action.

## Gate 5 — Performance and release integrity
- **Status:** OPEN.
- Review supplier-performance N+1 behavior and paginate/bound warehouse queries.
- Add explicit migration drift check.
- Verify live Production DB revision against migration head `20261210_0025`.

## Gate 6 — Final release decision
- **Status:** NOT APPROVED.
- Keep PR #47 draft until Gates 2–5 are completed or the remaining risk is explicitly accepted by the product owner, then rerun all checks on the final branch head.
- CI success is necessary, not sufficient, for production release.

## Commercial validation after technical acceptance
- Recruit one pilot EPC/engineering company.
- Guide Company Admin through team setup and one material cycle.
- Measure time-to-first-MR, PO lead time, delivery/QC exceptions and user feedback.
