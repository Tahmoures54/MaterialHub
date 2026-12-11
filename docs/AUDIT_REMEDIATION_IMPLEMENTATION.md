# Audit Remediation Integration — Implementation and Acceptance Report

**Status: BLOCKED — review and integration branch prepared; feature code is not yet accepted or merged.**  
**Review date:** 2026-12-11  
**Target:** `main`  
**Source candidate:** `audit/remediation-20261210`  
**Integration branch:** `feature/audit-remediation-integration`

## Baseline and Git state

- Initial `main` SHA: `ad69e965da3579eaee0acf60949af5c2c7446de2`.
- Source branch SHA reviewed: `636cbc7572024bb58a36be4ffaa913a9d8c107d5`.
- Source branch divergence at review: 65 commits ahead, 10 behind; merge base `48d0aa42b1e4bece668a5ea26b81be092119b5b9`.
- Existing PR #47 is closed, unmerged, and reports `mergeable=false`; it is not a safe integration mechanism.
- Only `main` and `audit/remediation-20261210` existed before this task. The integration branch was created from `main`.
- The last green CI run visible on the reviewed main SHA is run #893: https://github.com/Tahmoures54/MaterialHub/actions/runs/48752453288.
- No GitHub Actions run exists for source SHA `636cbc7572024bb58a36be4ffaa913a9d8c107d5`. Its only reported status is a successful Vercel check, which is not a substitute for CI.

## Review findings

The source branch contains useful implementation work, but it is not safe to transplant wholesale.

### A. Purchase Order security

**Partial; not accepted.** The source validates that the MR is tenant-scoped, approved, QC-cleared, and associated with the selected project, and flushes the PO before adding its item in the same SQLAlchemy transaction. However, supplier validation is a global `User.query` lookup by ID and supplier role. It does not establish that the supplier is an eligible/authorized supplier for the buyer's company or the relevant tender/sourcing scope. This must be resolved before accepting the PO path. Tests must cover cross-tenant supplier identifiers and rollback of the header/item pair.

### B. Tender award

**Partial; not accepted.** The source rechecks MR tenant, approval, QC and project at award time. The reviewed award path does not independently prove that the winning bid's supplier is valid and eligible for the tender/company, and the bid lookup is not visibly tenant-scoped. Add authorization at award time and tests for forged bid/supplier IDs and cross-company tender references.

### C. Audit Trail

**Schema/service/UI present in source; coverage and portability incomplete.**

- Source adds `DomainAuditEvent`, `services/audit.py`, a PostgreSQL append-only trigger and an Audit Trail page.
- Source service records only explicitly supplied snapshots; no central recursive redaction/scrubbing policy was found in the reviewed service. Callers must not be trusted to remember every secret-bearing field. Add allowlisted snapshots or centralized redaction and tests for passwords, tokens, API keys and secrets.
- Source PR description itself lists missing event coverage for MR import, delivery, warehouse issue and disposition. Receiving QC and all delivery/warehouse mutation paths also need a call-site inventory.
- PostgreSQL has a database trigger; equivalent database-level immutability is not established for other supported dialects. Document the exact guarantee per dialect and test ORM bypass/raw SQL behavior where supported.
- Review whether FK-driven `SET NULL` updates are acceptable for immutable event metadata, and ensure the tenant identity remains durable if a CompanyRegistry row is deleted.
- Audit filters, pagination, role permissions and tenant isolation require dedicated tests, including a user who is not a Company Admin and a company administrator from another tenant.

### D. Audit dashboard

**Partial; not accepted.** A template and route exist in the source. Acceptance still requires tests for every filter (actor, action, date range, entity type), pagination boundaries, role/permission checks and tenant isolation. Ensure the UI does not expose email addresses or sensitive before/after payload fields to unauthorized viewers.

### E. Seven-stage lifecycle

**Partial; not accepted.** The source expands inbound tests, but the existing test structure still creates key records directly through ORM fixtures/setup and does not yet prove every stage through the intended public API/UI. The required PostgreSQL E2E must cover material creation, MR creation/approval, technical review/pre-purchase QC, tender/PO creation and release, delivery creation, packing list, goods receipt, receiving QC, inventory posting and warehouse issue. Verify idempotency, cross-tenant foreign keys, quantities, and stock availability.

### F. Supplier performance

**Candidate improvement present.** Source adds supplier-performance tests and changes query/attribution logic. Run the tests on the integration branch and verify query count/statement count plus correct QC attribution for multiple supplier POs and tenants before acceptance.

### G. Warehouse exports and OPI

**Candidate improvement present.** Source changes JSON/CSV inventory output and OPI aggregation. Validate bounded memory/streaming behavior, CSV formula injection, tenant/project/warehouse filters, content types, and output correctness on large fixtures.

### H. Role dashboards

**Partial; not accepted.** Source adds role queue cards and tests, but the required role matrix includes Engineering, Purchasing/Procurement, QC, Warehouse, Logistics and Company Admin. Verify every queue is permission-driven, tenant-scoped, and backed by the correct operational status/count. Do not infer access from a display role label alone.

### I. Purchase Order UI

**Regression risk.** The source replaces a large legacy template and removes substantial code. The PR description says broken unregistered endpoints were removed, but the replacement must be compared against the current `main` user-visible workflows. Do not accept the large deletion until every existing PO, tender, bid, export, search, modal, and mobile workflow has an explicit replacement test.

### J. Migrations and database integrity

**Not accepted pending PostgreSQL verification.**

- Source adds revision `20261210_0026` after `20261210_0025`.
- The source drift report lists legacy schema mismatches across many existing tables. Do not generate a blanket autogenerate migration from that report.
- Validate fresh install, upgrade from the actual prior supported revision, rerun/failure recovery, backfill row counts, foreign keys, indexes, and final Alembic head on PostgreSQL.
- No live Production database revision was queried. Production migration must remain an operator-approved action; no production migration was run as part of this review.

### K. CI and production migration runner

**Not accepted.** The last successful run is on an earlier main SHA, not the source branch head. The source SHA has no GitHub Actions run. Validate that CI runs all new tests against PostgreSQL, that the migration runner expects the exact Alembic head, and that logs do not reveal connection strings or secrets.

## Acceptance matrix

| Capability | Source branch evidence | Acceptance required | Current result |
|---|---|---|---|
| A. PO security | PO route validation and transaction | Authorized supplier scope, tenant attacks, atomic rollback tests | BLOCKED |
| B. Tender award | MR/QC/project recheck | Tenant-scoped bid and supplier eligibility at award | BLOCKED |
| C. Audit event store | Model, service, migration, PostgreSQL trigger | Full coverage, redaction, immutability tests on supported DBs | PARTIAL |
| D. Audit UI | Route and template | Filters, pagination, permission and tenant tests | PARTIAL |
| E. Seven-stage lifecycle | Expanded inbound E2E | Full public-route E2E on PostgreSQL | BLOCKED |
| F. Supplier performance | Query changes and tests | Correctness and query-count evidence | NOT RUN |
| G. Warehouse/OPI | Streaming and SQL aggregation changes | Large-data, security and filter tests | NOT RUN |
| H. Role dashboards | Workspace changes and tests | Full six-role permission/tenant matrix | PARTIAL |
| I. PO UI | Replacement template | Regression parity and responsive UI tests | BLOCKED |
| J. Migrations | Revisions 0025/0026 and drift report | PostgreSQL fresh/upgrade/rerun tests and operator review | BLOCKED |
| K. CI/runner | Workflow and runner changes | Green CI on final integration SHA | BLOCKED |

## Product decisions intentionally not made

1. **In-process QC:** no schema or workflow policy change should be made until the product owner decides whether this is configurable per material/material family or mandatory by default.
2. **Company Admin onboarding:** define the required sequence for company registration, team setup, invitations, role assignment and first engineering action before declaring onboarding complete.
3. **Legacy schema drift:** reconcile each reported mismatch against the intended model and a sanitized Production schema snapshot; no blanket migration.
4. **Production revision:** requires an authorized operator to verify the live revision and deployment configuration. Do not guess or mutate Production.

## Test and build execution record

No dependency installation, lint, type check, unit test, integration test, PostgreSQL migration test, lifecycle E2E, production build or security scan was executed by this review session. GitHub connector inspection can read repository state and workflow metadata but does not provide a local application runtime or PostgreSQL service. The previous CI run #893 is evidence for its own SHA only; it does not validate this candidate.

## Changed files in this integration branch

At the time this report was prepared, no application source files have been transplanted or changed. This report is the integration assessment. Feature implementation must be performed in small, reviewable changes from this main-based branch, with test evidence attached to the exact resulting SHA.

## Release decision

**DO NOT MERGE. DO NOT RUN PRODUCTION MIGRATIONS.**

The integration is complete only when each blocked/partial matrix row has implementation and passing acceptance tests on the same final branch SHA, the PR is mergeable, required CI checks are green, and the post-merge main CI is green. No force-push or production data reset is permitted.
