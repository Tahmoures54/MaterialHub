# MaterialHub Remediation Roadmap

## Gate 0 — Restore reproducible engineering environment
- **Owner:** QA & Release Manager
- **Acceptance:** source archive or working checkout available; Python 3.12 dependencies install; exact baseline commit recorded; tests can run locally.
- **Dependency:** repository access/DNS blocker.

## Gate 1 — Close procurement safety bypasses
- **Owners:** Security Specialist; Industrial Procurement & Supply Chain Specialist
- **Work:** centralize PO issuance eligibility; require tenant-scoped approved MR and passed/not-required pre-purchase QC; validate project/supplier/material/quantity; add direct-route and tender-path regression tests.
- **Acceptance:** unauthorized, cross-tenant, unapproved and QC-pending/failed requests are rejected; valid approved flow succeeds; no PO is committed on failure.

## Gate 2 — Establish auditable transaction history
- **Owners:** Senior Software Architect; Security Specialist
- **Work:** append-only tenant-scoped events for PO approval/issuance, material-spec revisions and QC decisions; persist actor, timestamp, action, entity and correlation/document links transactionally.
- **Acceptance:** each critical action produces exactly one attributable event; failed transactions do not leave orphan events; cross-tenant reads are denied.

## Gate 3 — Prove lifecycle and quality controls
- **Owners:** Industrial Procurement & Supply Chain Specialist; QA & Release Manager
- **Work:** full seven-stage test from material coding through warehouse issue; verify stable material identity and linked documents/actors; validate pre-purchase and receiving QC; decide and implement configurable in-process inspections.
- **Acceptance:** full E2E test passes on PostgreSQL; QC failures block downstream transition; accepted records remain tenant-isolated.

## Gate 4 — Role operations and onboarding
- **Owners:** Product Strategy Manager; UX Manager
- **Work:** role-scoped tasks, pending approvals, delayed materials and blockers; progressive Company Admin onboarding; team/role/invitation/first-action completion.
- **Acceptance:** each operational role sees only relevant queues and can reach the next permitted action; Company Admin sees team setup and invitation progress.

## Gate 5 — Performance, integrity and release hygiene
- **Owners:** Senior Software Architect; QA & Release Manager
- **Work:** batch supplier performance queries; paginate/bound warehouse collections; validate indexes/constraints; add migration drift check; update launch docs against actual production revision.
- **Acceptance:** no identified N+1 in reviewed paths; bounded list endpoints; migrations are current and drift check passes.

## Gate 6 — Release verification and PR
- **Owner:** QA & Release Manager
- **Acceptance:** Ruff, Mypy, full pytest, Bandit, pip-audit, PostgreSQL migration/upgrade, backup/restore, tenant-isolation, full lifecycle, both QC gates and migration drift all pass on this branch. Record exact commands and exit codes in PUSH_EVIDENCE.md. Then open PR; do not merge until required checks are green and review is complete.

## Commercial validation (after technical gates)
- Recruit one pilot EPC/engineering company.
- Guide Company Admin through team setup and one material cycle.
- Capture time-to-first-MR, PO lead time, delivery/QC exceptions and user feedback.
- Keep Marketplace expansion and AI/Future Intelligence on roadmap until core workflow is reliable.
