# MaterialHub — Production Launch Guide

**Target:** current `main` release candidate  
**Last reviewed:** 2026-12-10 (repository migration metadata reconciled; production deployment state still requires verification)  
**Reviewed main commit:** `9763300b3db1e288aee9c0a71f9694e5f7348e03`  
**Latest verified Production deployment:** `dpl_44AFigwXv93v5nKbgymLguJFnAqq`  
**Production origin:** https://material-hub-pied.vercel.app  
**Decision:** deployed, migration-verified and smoke-tested; commercial go-live remains gated.

This guide separates deployment and schema evidence from acceptance work that requires operator accounts, a real backup or pilot customers.

---

## 1. Production architecture

The repository includes a Docker production topology using Nginx for TLS termination, Gunicorn/Flask application workers, PostgreSQL and Redis. Vercel is a separate serverless hosting target and should not be assumed to run that Docker topology.

Production configuration requires PostgreSQL and shared rate-limit storage. The application rejects `memory://` rate-limit storage when production mode is selected.

## 2. Verified release facts

- Main CI run #718 (run ID `47849739725`) passed Quality, PostgreSQL Integration and Docker/Trivy for commit `9763300`. PR #22 CI run #717 also passed before merge.
- Vercel deployment `dpl_J1nEYbAuhC2iLGsMqFQPZvS4tit7` is READY and built from the same main commit.
- The Vercel build command runs `scripts/vercel_migrate.py`; the current script expects Alembic revision `20261210_0025`. The repository and CI backup/restore check also identify `20261210_0025` as the current head. The actual Production database revision and the latest successful deployment must still be verified independently before commercial sign-off. A strict Alembic model-drift check was evaluated in CI but exposed pre-existing schema/model mismatches across legacy tables; it is not enabled as a release gate until those baseline differences are reconciled.
- Production smoke checks returned HTTP 200 for `/`, `/auth/login`, `/material_marketplace`, `/health/live` and `/health/ready`.
- The readiness endpoint reported PostgreSQL and Redis as healthy.
- Recent request logs showed successful live requests; recent runtime-error aggregation found no error clusters.
- Production hostname: `https://material-hub-pied.vercel.app`.
- No Production database reset was performed.
- PR #22 merged the story modal compatibility fix, its regression test and updated production documentation. A READY deployment and green CI do not replace the operator, tenant-isolation and off-host backup acceptance checks below.

## 3. Environment and secret handling

- Keep database, Redis, Resend and other credentials in Vercel's secret store; never commit them or paste them into issues/logs.
- Prefer Sensitive visibility for secret environment variables.
- Review duplicate/legacy PostgreSQL aliases without changing values until the runtime and migration script consumers are confirmed.
- Do not rotate `SECRET_KEY` without a plan for existing encrypted TOTP data and account recovery.
- Coordinate database credential rotation between the database provider and Vercel.
- Confirm `RATELIMIT_STORAGE_URI` points to shared Redis-compatible storage in Production and test behavior across independent serverless instances.

## 4. Database and migrations

Current migration chain:
- `20261206_0019`: company registry.
- `20261206_0020`: stable company IDs on tenant-owned tables; fails closed on normalized company-name collisions.
- `20261206_0021`: company administrator, audit events and deletion requests.
- `20261206_0022`: persisted organization type.
- `20261206_0023`: global material reference library and tenant import provenance.
- `20261210_0025`: pre-purchase quality review controls on material requisitions (repository migration head observed 2026-12-10).

The Vercel build migration runner is the controlled production migration point. The repository now contains migration `20261210_0025` after `20261206_0023`. The production runner currently expects `20261210_0025`; verify the live database reports that revision before sign-off. A repository migration head does not prove Production has migrated.

- Never edit an already-applied migration.
- Do not run database reset or demo-seed commands against Production.
- CI validates migrations and backup/restore against isolated PostgreSQL test databases.
- Still required: schedule encrypted off-host Production backups, document retention, and restore a real Production backup into a separate isolated database. Verify row counts and application-level integrity.

## 5. Global material library

- Authenticated company users can search published global reference materials.
- Authorized company roles can import a published material directly into their own company library; this does not require manual approval from the MaterialHub platform administrator.
- Imported company records retain the source global material ID.
- Duplicate imports are checked within the tenant.
- Only the platform administrator can publish, update or archive global reference records.

Before commercial launch, perform a two-company test proving that each import belongs only to the importing company and cannot be read or changed by another tenant. Verify duplicate behavior and moderation of platform-published entries.

## 6. Post-deployment smoke and acceptance

The latest live smoke check passed for the public home page, login, marketplace, liveness and readiness. Continue to monitor these routes after every production deployment.

Then:
1. Test login, 2FA enrollment, recovery codes, password recovery and role-based permissions with dedicated operator accounts.
2. Use two separate companies and confirm neither can read or mutate the other's records.
3. Verify global-library import provenance and cross-tenant isolation.
4. Complete one end-to-end material workflow: MR → Tender/RFQ → PO → Delivery → QC → Warehouse → Reconciliation.
5. Verify shared Redis-backed rate limits across independent serverless instances.
6. Confirm the public homepage, contact form, inquiry inbox and canonical URL.
7. Record tester, date, deployment ID, evidence and pass/fail result for each acceptance gate. Use synthetic data for test submissions.

## 7. Sales inquiry handling

The application stores contact inquiries in PostgreSQL and provides a platform-administrator-only inbox at `/admin/inquiries`.

Low-volume Resend API alerts are implemented for new demo/contact inquiries. Alerts remain disabled until owner-provided credentials and a verified sender are configured.

| Variable | Purpose |
|---|---|
| `RESEND_API_KEY` | Resend API key (Sensitive) |
| `RESEND_FROM_EMAIL` | Verified sender address |
| `SALES_NOTIFICATION_TO` | Sales/admin alert recipient |
| `EMAIL_ALERT_DAILY_LIMIT` | Maximum alerts per UTC day; defaults to 3 |
| `RATELIMIT_STORAGE_URI` | Shared Redis URL used for the daily cap |

The inquiry inbox remains the source of truth. Configure the variables as Sensitive/appropriate Vercel project variables, submit one synthetic inquiry, verify delivery and assign a sales owner plus response-time target. Do not purchase a domain or paid email plan without owner approval.

## 8. Demo and customer onboarding

- Create a dedicated demo tenant containing synthetic data only.
- Never publish shared demo credentials in repository documentation.
- Issue individual, time-limited accounts to pilot users; require password change and 2FA where available.
- Prepare a short walkthrough and first-project onboarding guide.
- Recruit 3–5 pilot EPC/engineering companies; capture structured feedback before paid campaigns.
- Verify canonical URL, TLS/HSTS, sitemap and Open Graph previews for the public hostname.

## 9. Hosting access and repository controls

- The verified hostname is the Vercel subdomain `material-hub-pied.vercel.app`; no separate custom domain was recorded as attached.
- Vercel SSO protection is now configured for Preview deployments only. Production is configured for public access, consistent with the public acquisition funnel; Preview deployments remain protected.
- GitHub reports `main` as unprotected (`protected=false`, `protection.enabled=false`). The connected integration has no branch-protection write action; enable required CI checks and restrict direct pushes in GitHub repository settings.
- Protect `main` with required CI checks and restrict direct pushes where repository policy permits.
- Create release tags only after every go-live gate has evidence and an owner sign-off.

## 10. Go-live sign-off checklist

- [x] Main CI Quality, PostgreSQL Integration and Docker/Trivy passed.
- [x] Latest reviewed main commit deployed to Vercel Production with READY state.
- [ ] Production migration guard updated and verified against repository head `20261210_0025` and actual Production database revision.
- [ ] Reconcile legacy model/schema drift before enabling `flask db check` as a blocking CI gate.
- [x] Live liveness/readiness, PostgreSQL and Redis smoke checks passed.
- [x] Public homepage, login and marketplace returned successful responses.
- [x] Story modal compatibility correction merged and re-deployed.
- [x] Vercel SSO configured for Preview deployments only; Production domain remains attached and configured for public access.
- [ ] Shared Redis rate-limit behavior verified across serverless instances.
- [ ] Real-operator login, 2FA, recovery and RBAC accepted.
- [ ] Two-company tenant isolation and global-library import accepted.
- [ ] Full material workflow accepted.
- [ ] Resend sender configured and synthetic alert delivered; sales owner assigned.
- [ ] Encrypted off-host backup schedule active and Production restore rehearsal passed.
- [ ] Synthetic demo tenant, onboarding guide and walkthrough ready.
- [ ] Pilot customer acceptance completed.
- [ ] Main branch protection and release approval verified.

**Do not declare commercial go-live or create a release tag while any required gate remains unchecked.**
