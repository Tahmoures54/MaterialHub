# MaterialHub Production Readiness Report

Repository: Tahmoures54/MaterialHub  
Target branch: main  
Review/update date: 2026-12-05  
Current release baseline: `97fae4018e591011acc01359639a8d6f941cedeb` (PRs #5, #6, #7, #8 and #10 merged)  
Production deployment: `dpl_BFuR5mJVi2gxmyS8VF4HnZBrWjmm`  
Status: **Production deployment READY; commercial go-live is not yet approved.**

## Executive summary

The Flask/PostgreSQL application is deployed on Vercel and the latest `main` commit has passed all three GitHub Actions jobs. PR #5 delivered dependency security updates, PR #6 hardened production telemetry and crawler/landing-page behavior, and PR #7 added a platform-administrator-only inquiry inbox.

A successful build is not proof of full live operational acceptance. Resend sender configuration and live delivery, real-operator acceptance, tenant isolation, a complete business workflow, production backup restoration and pilot onboarding remain open.

## Verified repository and deployment state

- PR #5: merged — Pillow/OpenTelemetry dependency security updates.
- PR #6: merged — OpenTelemetry initialization timing, robots.txt, missing logo request, regression tests and launch documentation.
- PR #7: merged — administrator-only sales inquiry inbox at `/admin/inquiries`.
- PR #8: merged — production go-live audit and launch documentation.
- PR #10: merged — optional SMTP alert baseline; superseded by the Resend API change currently under review.
- Current main commit: `97fae4018e591011acc01359639a8d6f941cedeb`.
- Main CI run #487 (run ID `47527775547`): Quality, PostgreSQL Integration and Docker/Trivy all completed successfully.
- Production deployment: READY — `dpl_BFuR5mJVi2gxmyS8VF4HnZBrWjmm`, built from commit `97fae401`.
- Live `/health/live`, `/health/ready` and `/` smoke checks returned HTTP 200.
- Verified Vercel production domain: `material-hub-pied.vercel.app`.
- The latest checked 30-minute Vercel runtime-log window returned no entries. This is not evidence of a successful live HTTP transaction or observed trace.
- Release target: PostgreSQL Alembic head `20261206_0020`, including stable company IDs across tenant-owned tables. Production rollout remains pending until collision preflight, backup review, and a controlled maintenance window are complete.
- No production database reset was performed.

## Implemented controls

### Application security
- Production requires PostgreSQL; SQLite is limited to development/test configurations.
- Production SECRET_KEY is environment-only and validated to contain at least 32 bytes.
- Secure session and remember cookies, CSRF protection, request-size limits and security headers are configured.
- TOTP secrets are encrypted at rest; QR provisioning payloads are not persisted.
- Password hashing uses Argon2id, with migration of legacy Werkzeug hashes after successful authentication.
- Dependency auditing, Bandit and Trivy are included in CI.

### Business workflow integrity
- Material Master identity is required for controlled warehouse receiving.
- Packing Lists and Goods Receipts are explicit inbound documents.
- Receipt lines retain expected vs received quantity and inspection status.
- OS&D records discrepancies generated from inbound receiving.
- QC can release passed receipt-line stock from quarantine.
- Warehouse transactions retain inbound document references.
- Warehouse issue preserves cumulative inbound quantity and reduces only available balance.
- Reconciliation reports expose quantity differences through the procurement-to-warehouse chain.

### Production runtime and observability
- Multi-stage Python 3.12-slim production image, Gunicorn and a dedicated non-root user.
- Nginx TLS termination and private Docker networking are defined in the production Docker configuration.
- PostgreSQL and Redis health checks, persistence and resource limits are defined in the Docker production configuration.
- JSON application logs include request ID, user ID when available, duration, status, method and route template.
- Liveness, readiness and Prometheus metrics endpoints are implemented.
- OpenTelemetry Flask and SQLAlchemy instrumentation is initialized in the application factory before request handling.

## Database and backup status

The previous production deployment verified Alembic head `20261017_0018` with 36 tables. The company registry was added in `20261206_0019`; this branch adds stable company IDs and targets `20261206_0020`. CI verifies the migration on an empty PostgreSQL database, forward upgrade from the prior schema revision, and backup/restore into an isolated test database. The production database has not been migrated to `20261206_0020`; run the collision preflight against a reviewed backup before any production rollout.

**Not yet verified:** an encrypted off-host backup schedule and a restore rehearsal using an actual production backup. Do not run destructive reset scripts or modify an already-applied migration in Production.

## Customer acquisition status

Implemented:
- Public landing page, demo, pricing and contact routes.
- ContactInquiry persistence in PostgreSQL.
- Sitemap, Open Graph metadata and robots.txt.
- Platform-administrator-only inbox at `/admin/inquiries` for the latest 100 inquiries.

Still required:
- Configure Resend API credentials and a verified sender domain, then test low-volume new-inquiry alerts. The code is prepared, but delivery remains disabled until owner-provided credentials and a sender domain are configured.
- Assign a sales owner and response-time target.
- Prepare a short product walkthrough and a clean synthetic demo tenant.
- Verify canonical URL and social preview behavior.
- Complete onboarding and first-project setup instructions.
- Recruit 3–5 pilot EPC/engineering companies and collect structured feedback.

## Go-live gates

- [ ] Verify a real production HTTP request, readiness response and observed request log/trace after deployment.
- [ ] Verify Redis connectivity and shared rate-limit behavior in the deployed runtime. Production configuration rejects `memory://`; runtime behavior still needs an acceptance test.
- [ ] Confirm TLS/HSTS and canonical-domain behavior. The currently verified production hostname is a Vercel subdomain; a separate custom domain is not recorded as configured.
- [ ] Test login, 2FA, password/TOTP recovery and RBAC with real operator accounts.
- [ ] Perform a two-company tenant-isolation acceptance test.
- [ ] Complete a real workflow: MR → Tender/RFQ → PO → Delivery → QC → Warehouse → Reconciliation.
- [ ] Configure Resend API credentials and verified sender domain; test the three-per-day capped inquiry alert; assign an owner and response target.
- [ ] Schedule encrypted off-host backups and rehearse restore of a production backup into an isolated database.
- [ ] Publish onboarding material and conduct pilot-customer acceptance.
- [ ] Enable suitable GitHub branch protection/rules for `main`.
- [ ] Create a release tag only after all go-live gates are signed off.

## Vercel environment-variable review

The environment audit confirmed that primary database, Redis and `RATELIMIT_STORAGE_URI` entries include Sensitive visibility. Several legacy/duplicate PostgreSQL aliases and `SECRET_KEY` remain marked Encrypted rather than Sensitive. Review and reclassify these entries in Vercel without changing their values. Do not print secrets in logs, tickets or source control.

Do not rotate `SECRET_KEY` casually: TOTP ciphertext may depend on it. Any rotation needs a planned re-encryption or MFA recovery procedure. Coordinate database credential rotation between Neon and Vercel.

## Repository hygiene

The merged release work is on `main`. The following merged topic branches were still present at the time of review and can be deleted after confirming no active work depends on them:
- `recovery/materialhub-pillow-security-ci`
- `release/materialhub-production-hardening`
- `release/materialhub-sales-inbox`

## Conclusion

MaterialHub is technically deployed and its current main CI and migration checks are green. It is **not yet approved for a full commercial launch**. The next work should close the operational and customer-acceptance gates above rather than add unrelated features.
