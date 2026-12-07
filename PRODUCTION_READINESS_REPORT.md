# MaterialHub Production Readiness Report

Repository: Tahmoures54/MaterialHub  
Target branch: main  
Review/update date: 2026-12-07  
Reviewed main commit: `9763300b3db1e288aee9c0a71f9694e5f7348e03`  
Latest verified production deployment: `dpl_44AFigwXv93v5nKbgymLguJFnAqq`  
Production alias: https://material-hub-pied.vercel.app  
Status: **Production deployment and database migration are verified; commercial go-live remains gated by customer and operational acceptance.**

## Executive summary

MaterialHub is a Flask/PostgreSQL application for engineering and EPC material operations. The current `main` commit passed all three GitHub Actions jobs (Quality, PostgreSQL Integration, Docker/Trivy). Vercel built the same commit as a READY Production deployment.

The Vercel production build runs `scripts/vercel_migrate.py`. That script runs Alembic in production and then verifies revision `20261206_0023`, required company-administration tables, and `company_id` columns across the 33 tenant and child tables. The latest READY deployment therefore provides evidence that the guarded migration and post-migration schema checks completed successfully. This is not a substitute for a separately reviewed production backup restore or two-company business acceptance.

A real production smoke check returned HTTP 200 for the public home page, login, marketplace, liveness and readiness routes. The readiness response reported PostgreSQL and Redis as `ok`. Recent runtime-error aggregation found no runtime error clusters. Request logs captured successful live requests. The previous runtime-log query issue was caused by requesting beyond Hobby retention; a 30-minute query succeeded.

## Verified repository, CI and deployment state

- Repository: `Tahmoures54/MaterialHub`; default branch: `main`.
- Reviewed main commit: `9763300b3db1e288aee9c0a71f9694e5f7348e03` — story modal compatibility fix, regression coverage and refreshed production documentation; merged via PR #22.
- Main CI run #718, ID `47849739725`: Quality, PostgreSQL Integration and Docker/Trivy all completed successfully. PR #22 CI run #717 also passed all three jobs before merge.
- Vercel Production deployment: READY — `dpl_J1nEYbAuhC2iLGsMqFQPZvS4tit7`, built from the same `14d963e` commit.
- Production alias: `https://material-hub-pied.vercel.app`.
- Project framework: Flask; runtime region observed: `iad1`.
- Live smoke checks: `/`, `/auth/login`, `/material_marketplace`, `/health/live`, and `/health/ready` returned HTTP 200.
- Readiness payload reported `database=ok` and `redis=ok`.
- Recent runtime-error aggregation returned no error clusters. Recent request logs included successful homepage, liveness, readiness and login requests.
- PR #22 is merged; no open pull requests were present at review time. The merged topic branch remains in GitHub because the connected integration has no branch-delete action.
- GitHub branch metadata explicitly reports `main` as unprotected (`protected=false`, `protection.enabled=false`). The connected integration does not expose a branch-protection write action, so enabling protection must be completed in GitHub repository settings.
- No Production database reset was performed.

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
