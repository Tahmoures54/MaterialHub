# MaterialHub — Audit and Remediation Report

**Date:** 2026-12-10  
**Branch:** `audit/remediation-20261210`  
**Baseline:** `48d0aa42b1e4bece668a5ea26b81be092119b5b9`  
**Scope:** source inspection and GitHub Actions verification. This is not a production database inspection or penetration test.

## Executive decision

**The direct purchase-order authorization/QC bypass is fixed and verified. The broader audit is not closed and this PR remains draft.** The final verified code commit passed all three CI jobs, including 147 pytest passes, PostgreSQL migration/upgrade/backup checks and Docker/Trivy.

## Closed finding — Direct PO creation bypassed MR/QC

**Files:** `blueprints/purchase_order.py`, `forms/material_forms.py`, `tests/test_inbound_e2e.py`.

- Direct PO creation now requires a tenant-scoped approved Material Requisition.
- Only MR quality states `passed` and `not_required` are eligible.
- The project must be tenant-owned and match the MR's project; the supplier ID must resolve to a supplier account.
- The PO and its linked `PurchaseOrderItem` are committed together, preserving MR/material/quantity traceability.
- Tender award independently revalidates tenant, approval, QC and project consistency before changing bid/tender state or issuing the PO.
- Form choices for projects and eligible MRs are tenant-scoped.
- Regression tests prove QC-pending and foreign-tenant MRs cannot create POs, while an eligible MR creates a linked PO item.

**Decision:** closed for the inspected direct-create and tender-award paths; no claim is made that every possible data-import or administrative path has been exhaustively security-tested.

## Closed finding — Broken legacy PO workspace API references

**Files:** `blueprints/purchase_order.py`, `templates/procurement/purchase_order.html`.

- The template previously called `/purchase_orders/api/*` endpoints that are not registered by the application.
- The page now renders a bounded (100-row) server-side list from the tenant-scoped PO query.
- Procurement users are directed to the existing tender workflow to create POs from approved, QC-cleared requisitions.
- Search filters the rendered list locally; unsupported edit/delete/export API calls were removed from this page.

## Open high-priority findings

### HIGH — Complete domain audit trail not established

Existing admin audit infrastructure is not sufficient evidence of a complete append-only, actor-attributed history for PO approval/issuance, material specification changes and QC decisions.

**Next action:** define tenant-scoped immutable domain events with actor, timestamp, entity, action, before/after or immutable payload and document/correlation references. Write events transactionally with the business action; test exactly-once creation and tenant isolation.

### HIGH — Seven-stage traceability not fully proven

Existing role-workspace stages and downstream inbound E2E are useful foundations, but the complete chain from Material Coding and Engineering Demand through Warehouse/Issue has not been demonstrated with stable identity, actors and linked documents at every handoff.

**Next action:** add a PostgreSQL E2E test for the full canonical seven-stage journey and assert each handoff, actor, approval, document link and tenant boundary.

### HIGH — Configurable in-process QC not established

Pre-purchase MR QC and receiving QC are present. Configurable in-process inspection stages and policy-driven mandatory/optional rules remain unverified.

**Next action:** confirm requirements and current schema before adding a migration; do not weaken the two mandatory QC gates.

### HIGH — Role-scoped operational queues and onboarding acceptance

The workspace hub and company team setup exist, but role-specific next tasks, approvals waiting, delayed materials and blockers are not fully proven as bounded actionable queues.

**Next action:** validate these four queues for each role and complete the Company Admin onboarding path through team setup, role assignment, colleague invitation and first material action.

## Closed in this continuation

### Domain audit events
Added append-only tenant-scoped events for material create/specification updates, MR approval, pre-purchase QC, PO creation/tender award and receiving QC. Each event is written in the same transaction as its business action. ORM mutation listeners and a PostgreSQL trigger reject update/delete. The full inbound E2E now asserts actor-attributed event coverage.

### Supplier performance query correctness
Removed per-PO delivery lookups and batch-loaded delivery rows. QC scoring now follows the supplier's PO IDs; QC inspector IDs are no longer mistaken for supplier IDs. Added regression coverage.

### Expanded lifecycle E2E
The main inbound E2E now exercises material creation, engineering MR submission, QC pre-purchase review, PM approval and PO creation through public routes before continuing through delivery, receipt, receiving QC and warehouse issue.

## Open medium-priority findings

- Potential N+1 behavior in supplier performance computation and unbounded warehouse collections require query review and bounded pagination/aggregation.
- A strict `flask db check` was evaluated and found pre-existing model/schema drift across legacy tables (enum-vs-string columns, nullable mismatches, index/unique differences and missing legacy FKs). It is intentionally not a blocking gate until these baseline differences are reconciled; CI verifies the actual migrated schema revision and forward upgrade instead.
- The actual Production database revision was not queried; the launch guide reflects repository migration head `20261210_0025`, not proof of the live database state.

## Verification evidence

GitHub Actions [run #826](https://github.com/Tahmoures54/MaterialHub/actions/runs/48520024546), commit `1e6a8cfbcc98c9098881a9af5fca58ff9324b751`:

- Quality job: Ruff, Mypy, shell validation, **147 passed / 1 skipped**, 91.87% coverage, Bandit and pip-audit — all passed.
- PostgreSQL integration: clean migrations, forward upgrade, concurrent TOTP replay, backup/restore and smoke checks — all passed.
- Docker job: Nginx config, production image and Trivy — all passed.

## Limitations

The local clone still failed because this execution environment could not resolve github.com. The branch-specific GitHub Actions run executed the required CI checks successfully. No claim is made that the live Production database, production secrets, or customer data were inspected.
