# MaterialHub — Static Audit Report

**Date:** 2026-12-10  
**Branch:** `audit/remediation-20261210`  
**Baseline:** `48d0aa42b1e4bece668a5ea26b81be092119b5b9`  
**Scope:** static source inspection; not a runtime/security penetration test.

## Executive decision
**Not ready to merge or declare production-ready.** The current codebase has meaningful foundations (tenant query helpers, role workspaces, pre-purchase QC fields, receiving QC, CI coverage), but critical workflow bypass and auditability gaps remain. CI evidence from main cannot substitute for branch-specific verification.

## Findings

### CRITICAL — Direct purchase-order creation bypasses MR/QC gate
- **Location:** `blueprints/purchase_order.py`, `create_purchase_order()`, route `/create_purchase_order` (approximately lines 49–76).
- **Evidence:** after form validation, route constructs and commits a `PurchaseOrder` using project/supplier/price fields; it does not require a tenant-scoped Material Requisition, approved status, or `quality_status in ('not_required', 'passed')`.
- **Risk:** a procurement user may create a PO outside the intended approved requisition and pre-purchase quality gate.
- **Required fix:** require a tenant-scoped eligible MR; validate project, supplier and quantity/price consistency; enforce QC gate server-side in the service layer shared by all PO issuance paths; add negative and positive regression tests.
- **Owner:** Security Specialist + Industrial Procurement & Supply Chain Specialist.
- **Effort:** M.
- **Decision:** high business value; moderate implementation cost; high technical/security risk if left open; high operational impact. Fix before merge.

### HIGH — Incomplete business audit trail not demonstrated
- **Evidence:** current admin audit-event infrastructure is not sufficient evidence of a complete actor-attributed history for PO approval, material specification changes and QC acceptance.
- **Risk:** weak accountability, dispute handling and forensic traceability.
- **Required fix:** define append-only domain audit events with tenant, actor, entity, action, timestamp, before/after or immutable event payload, and correlation/document references. Ensure writes occur transactionally with the business action.
- **Owner:** Senior Software Architect + Security Specialist.
- **Effort:** L.
- **Decision:** high value and high risk reduction; design before broad implementation.

### HIGH — Seven-stage end-to-end traceability not fully proven
- **Evidence:** `role_workspace.py` defines seven stages; inbound E2E test covers downstream MR → PO → delivery/receiving/QC/warehouse flow. The inspected evidence does not prove continuity from Material Coding → Engineering Demand → MR, nor actor/document history at every handoff.
- **Required fix:** establish one canonical material identity and linked transaction references across all seven stages; add full lifecycle E2E test asserting tenant scope, IDs, actors, approvals and attached records.
- **Owner:** Industrial Procurement & Supply Chain Specialist + QA & Release Manager.
- **Effort:** L.

### HIGH — In-process QC configurability not established
- **Evidence:** pre-purchase MR quality fields and receiving QC are present; inspected model evidence does not establish configurable inspection-stage definitions for in-process checks.
- **Required fix:** confirm business requirement and existing schema; if absent, add configurable inspection stage/type and policy-driven mandatory/optional rules, with migration and tests. Do not treat this as a substitute for the two mandatory QC gates.
- **Owner:** Industrial Procurement & Supply Chain Specialist.
- **Effort:** M/L.

### HIGH — Operational dashboard does not explicitly answer all four questions
- **Location:** `templates/dashboard/workspace_hub.html`.
- **Evidence:** role-based workspace actions and onboarding/team content exist, but explicit role-scoped views for (1) next tasks, (2) approvals waiting, (3) delayed materials and (4) blockers are not established in the inspected template.
- **Required fix:** provide bounded, tenant-scoped operational queues with counts, ownership and actionable links; hide irrelevant queues by role.
- **Owner:** Product Strategy Manager + UX Manager.
- **Effort:** M.

### MEDIUM — Onboarding flow is only partially evidenced
- **Location:** `templates/dashboard/workspace_hub.html`.
- **Evidence:** company team setup and social sharing are present. Full sequence from welcome/company context through team creation, role assignment, colleague invitation, first workspace/material action and next-step completion is not proven.
- **Required fix:** test and complete progressive onboarding with explicit completion state and role-aware next action.
- **Owner:** UX Manager.
- **Effort:** M.

### MEDIUM — Potential N+1 and unbounded collection queries
- **Locations:** `utils.py` supplier performance computation; `blueprints/warehouse.py` unbounded `.all()` calls (previously observed near lines 66, 584, 654).
- **Risk:** response time and memory use degrade as tenants grow.
- **Required fix:** inspect query plans and relationships; batch/aggregate supplier delivery data; paginate or bound user-facing collections; add relevant indexes only after query review.
- **Owner:** Senior Software Architect.
- **Effort:** M.

### MEDIUM — Production launch documentation is stale
- **Location:** `docs/PRODUCTION_LAUNCH.md`.
- **Evidence:** reviewed guide states migration head `20261206_0023`, while repository includes `20261209_0024`.
- **Required fix:** reconcile commit/deployment/revision claims against actual current production and CI evidence. Do not simply replace revision strings without checking deployment state.
- **Owner:** QA & Release Manager.
- **Effort:** S.

### MEDIUM — Migration drift gate not found
- **Location:** `.github/workflows/ci.yml`.
- **Evidence:** workflow upgrades schemas and tests PostgreSQL backup/restore at revision `20261209_0024`; no explicit autogenerate drift check was found in the inspected workflow.
- **Required fix:** add a deterministic migration drift check using the project's Flask-Migrate/Alembic configuration and fail CI when model metadata differs from migration head.
- **Owner:** QA & Release Manager.
- **Effort:** S/M.

## Existing strengths observed
- Tenant-aware query helper usage in PO/tender paths.
- Pre-purchase QC status/requirements migration and tender gate.
- Receiving and warehouse workflow scaffolding plus inbound E2E and tenant-isolation tests.
- Role workspace hub and team administration onboarding elements.
- CI has static analysis, tests, PostgreSQL migration/upgrade and backup/restore coverage.
- Sales inquiry alerts have a Redis-backed daily limiter and idempotency behavior.

## Verification limitations
- Source review is static; no local runtime test, lint, migration check or route-level exploit reproduction was possible in this environment.
- Main CI results are baseline evidence only; no audit-branch CI run has been verified.
- Findings marked “not established” require code-wide confirmation before implementation decisions; absence in the inspected excerpt is not proof of total absence.
