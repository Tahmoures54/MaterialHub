# MaterialHub Production Readiness Report

Repository: Tahmoures54/MaterialHub  
Target branch: main  
Review/update date: 2026-12-08  
Reviewed main commit: `8ecfd8e05560196402e9cb2e7f2f4842c79b2146`  
Latest verified production deployment: `dpl_AKEZUcmirbXHQqAvoUA9qPJVU1f9`  
Production alias: https://material-hub-pied.vercel.app  
Status: **Technical release checks and Production deployment are verified; commercial go-live remains gated by operational acceptance, backup rehearsal, notification setup and pilot-customer acceptance.**

## Executive summary

MaterialHub is a Flask/PostgreSQL application for engineering and EPC material operations. The reviewed `main` commit `8ecfd8e` passed all three GitHub Actions jobs in run #761 (Quality, PostgreSQL Integration, Docker/Trivy). The same tree passed all three jobs in PR #35 before merge. Vercel deployed the merged `main` commit as a READY Production deployment.

The Production build runs `scripts/vercel_migrate.py`, which applies Alembic migrations and verifies the expected schema revision `20261206_0023`, required company-administration tables and `company_id` columns across the tenant and child tables. The successful deployment is evidence that the guarded migration and schema checks completed; it is not proof of two-company business acceptance or of a rehearsed restore from a real Production backup.

The current CI run verifies the public homepage, liveness/readiness endpoints, contact route, robots.txt and sitemap, and checks the expected demo/pricing redirects. The Production deployment is READY and recent Vercel runtime-error aggregation found no runtime error clusters. Recent Production request logs recorded successful static-asset responses (HTTP 200). These checks do not replace authenticated operator testing or end-to-end business acceptance.

## Verified repository, CI and deployment state

- Repository: `Tahmoures54/MaterialHub`; default branch: `main`.
- Reviewed main commit: `8ecfd8e05560196402e9cb2e7f2f4842c79b2146` — production hardening, tenant-scoped reconciliation query, safer demo seeding, development secret fallback and regression tests; merged via PR #35.
- Main CI run #761, ID `48149924426`: Quality, PostgreSQL Integration and Docker/Trivy all completed successfully.
- PR #35 CI run #760, ID `48149138007`: all three jobs completed successfully before merge.
- Vercel Production deployment: READY — `dpl_AKEZUcmirbXHQqAvoUA9qPJVU1f9`, built from main commit `8ecfd8e`.
- Production alias: `https://material-hub-pied.vercel.app`.
- Project framework: Flask; Python runtime: 3.12; deployment region: `iad1`.
- CI smoke checks cover `/`, `/health/live`, `/health/ready`, `/contact`, `/robots.txt` and `/sitemap.xml`, and verify demo/pricing redirects.
- PostgreSQL migration, previous-revision upgrade, concurrent TOTP recovery replay, and isolated PostgreSQL backup/restore all passed in CI. The CI restore test is not a restore rehearsal from a real Production backup.
- Recent Vercel runtime-error aggregation returned no runtime error clusters. Recent Production logs recorded successful static-asset responses (HTTP 200).
- PR #35 is merged; PRs #33 and #34 are also merged. Their topic branches remain in GitHub and should be deleted after confirming they are no longer needed. The connected GitHub integration does not expose a branch-delete action.
- GitHub branch metadata explicitly reports `main` as unprotected (`protected=false`, `protection.enabled=false`). The connected integration does not expose a branch-protection write action; enable branch protection and required checks in GitHub repository settings.
- No Production database reset or destructive migration was performed.

## Database and migration status

The current linear migration chain is:

| Revision | Purpose |
|---|---|
| `20261206_0019` | Company registry |
| `20261206_0020` | Stable company IDs on tenant-owned tables |
| `20261206_0021` | Company administrator ownership, audit events and deletion requests |
| `20261206_0022` | Persist organization type |
| `20261206_0023` | Platform global material reference library and tenant import provenance |

The production migration runner:
- runs only when `VERCEL_ENV=production`;
- resolves a configured PostgreSQL URL without printing its value;
- only stamps the pre-Alembic baseline when all baseline tables exist and no revision is recorded;
- otherwise runs Alembic upgrade;
- verifies required registry and administrator tables;
- verifies `company_id` on all 33 listed tenant and child tables;
- verifies the exact Alembic revision `20261206_0023`.

The latest READY Production build completed with this migration guard enabled. This is evidence that the guarded migration reached and verified `20261206_0023`; it does not expose customer data or prove business-level tenant isolation.

Revision `20261206_0020` deliberately detects normalized company-name collisions and fails instead of silently merging tenants. Existing `company_name` values are retained for compatibility while stable IDs are populated. Do not edit applied migrations or run destructive reset scripts.

## Global material library

Implemented in the current code:
- `global_material_library` stores platform-level reference materials separately from tenant-owned material master records.
- Published global records can be searched by authenticated company users.
- Authorized company roles can import a published global material directly into their own company library without waiting for manual platform approval.
- Import creates a tenant-owned `MaterialMaster` record and retains `source_global_id` provenance.
- Duplicate imports are checked within the tenant by technical fingerprint.
- Only the platform administrator can publish, edit or archive global reference records.
- Import and write operations validate CSRF tokens and require the appropriate role.

Still required: execute a real two-company acceptance test proving that imported records are tenant-owned, visible only to the importing company, and cannot be modified or retrieved by another tenant. Also verify global catalog quality, duplicate handling for sparse specifications, and the moderation process for platform-published records.

## Implemented controls

### Application security
- Production requires PostgreSQL; SQLite is limited to development/test configurations.
- Production `SECRET_KEY` is environment-only and validated.
- Secure session and remember cookies, CSRF protection, request-size limits and security headers are configured.
- TOTP secrets are encrypted at rest; QR provisioning payloads are not persisted.
- Password hashing uses Argon2id, with migration of legacy Werkzeug hashes after successful authentication.
- Dependency auditing, Bandit, pip-audit and Trivy are included in CI.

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
- Production Docker image uses Python 3.12 slim, Gunicorn and a non-root user.
- Nginx TLS termination and private Docker networking are defined for the Docker production topology. Vercel is a separate serverless hosting target.
- PostgreSQL and Redis health checks, persistence and resource limits are defined for Docker production.
- JSON application logs include request ID, user ID when available, duration, status, method and route template.
- Liveness, readiness and Prometheus metrics endpoints are implemented.
- OpenTelemetry Flask and SQLAlchemy instrumentation is initialized in the application factory before request handling.

## Public landing page and story modal

The public homepage, material marketplace and login page returned successful live responses. The story-modal refactor regression was corrected by restoring the markup to the existing `landing.css` and inline homepage JavaScript contract, without adding nonexistent assets. The regression test is now in `tests/test_story_modal_assets.py` and passed in PR #22 and main CI #718. The merged correction is deployed in Production.

## Database backup and restore

Verified:
- CI runs PostgreSQL migrations on an empty database.
- CI upgrades from the previous schema revision.
- CI performs a PostgreSQL dump and restores it into an isolated test database.
- CI verifies restored Alembic revision `20261206_0023` and checks that one-time account-recovery tokens are not restored as active tokens.

Not yet verified:
- encrypted off-host Production backup schedule and retention;
- restore rehearsal from an actual Production backup into a separate isolated database;
- post-restore row-count and application-level integrity review.

Do not claim backup readiness solely from the CI round trip.

## Customer acquisition and notifications

Implemented:
- Public landing page, demo, contact and pricing routes.
- ContactInquiry persistence in PostgreSQL.
- Sitemap, Open Graph metadata and robots.txt.
- Platform-administrator-only inquiry inbox at `/admin/inquiries`.
- Low-volume Resend API alert integration with a daily cap and shared Redis enforcement.

Still required:
- Configure a verified sender domain and owner-provided Resend API credentials.
- Submit a synthetic inquiry and verify real delivery.
- Assign a sales owner and response-time target.
- Prepare a synthetic demo tenant, walkthrough and first-project onboarding guide.
- Recruit 3–5 pilot EPC/engineering companies and record structured acceptance feedback.

Do not publish API keys, database URLs, customer records or recovery secrets in the repository.

## Environment and domain review

- The verified production hostname is `material-hub-pied.vercel.app`; no separate custom domain was recorded as attached.
- Vercel SSO protection was changed during this review from `all_except_custom_domains` to `preview`: Production deployments are now configured for public access, while Preview deployments remain SSO-protected. The production hostname remains `material-hub-pied.vercel.app`.
- Review duplicate/legacy PostgreSQL environment aliases and their visibility without changing values.
- Prefer Sensitive visibility for secret environment variables.
- Do not rotate `SECRET_KEY` casually: TOTP ciphertext may depend on it. Any rotation requires a re-encryption or MFA recovery plan.
- Coordinate database credential rotation between the database provider and Vercel.
- Production readiness currently confirms Redis connectivity, but shared rate-limit behavior across independent serverless instances still needs an acceptance test.

## Go-live gates

- [x] Main CI Quality, PostgreSQL Integration and Docker/Trivy passed for reviewed commit.
- [x] Latest reviewed main commit deployed to Vercel Production with READY state.
- [x] Production migration runner verified Alembic revision `20261206_0023` and required tenant columns.
- [x] Live liveness and readiness checks returned HTTP 200; database and Redis checks were healthy.
- [x] Live homepage, login and marketplace routes returned successful responses.
- [x] Story modal compatibility correction merged and re-deployed.
- [x] Configure Vercel SSO for Preview deployments only; Production remains attached to `material-hub-pied.vercel.app` and is configured for public access.
- [ ] Verify shared Redis rate-limit behavior across separate serverless instances.
- [ ] Test login, 2FA enrollment, recovery and RBAC with dedicated real operator accounts.
- [ ] Complete two-company tenant-isolation acceptance, including global-library import provenance.
- [ ] Complete a full operator workflow: MR → Tender/RFQ → PO → Delivery → QC → Warehouse → Reconciliation.
- [ ] Configure Resend credentials and verified sender; verify a synthetic inquiry alert and assign a sales owner.
- [ ] Schedule encrypted off-host backups and rehearse restore from a real Production backup.
- [ ] Prepare synthetic demo tenant, onboarding material and walkthrough.
- [ ] Complete pilot-customer acceptance.
- [ ] Verify/enable suitable branch protection and required checks for `main`.
- [ ] Create a release tag only after all go-live gates have evidence and owner sign-off.

## Conclusion

MaterialHub is beyond the stage where a rewrite or unrelated feature expansion is justified. The current technical baseline, migration checks and Vercel deployment are healthy. The remaining work is concentrated on one UI regression correction, tenant/operator acceptance, off-host backup and restore evidence, notification configuration, access-policy confirmation and pilot onboarding.

**Do not declare full commercial go-live while any required gate above remains unchecked.**
