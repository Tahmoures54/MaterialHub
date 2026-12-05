# MaterialHub — Production Launch Guide

**Target:** current `main` release candidate  
**Last reviewed:** 2026-12-05  
**Current main baseline:** `8dce6523ae3a3a7dd87653c15b5dff81a610b8a8`  
**Production deployment:** `dpl_9nZsdjq388aVBLc2vccN2EDLtuzq`  
**Decision:** deployed and CI-verified; commercial go-live remains gated.

This guide distinguishes deployment checks from acceptance checks that require real production traffic, operator accounts or customer participation.

---

## 1. Production architecture

The repository includes a Docker production topology using Nginx for TLS termination, Gunicorn/Flask application workers, PostgreSQL and Redis. The Vercel production deployment is a separate serverless hosting target and should not be assumed to run that Docker topology.

Production configuration requires PostgreSQL and shared rate-limit storage. The application rejects `memory://` rate-limit storage when production mode is selected.

## 2. Verified release facts

- PR #5, #6, #7 and #8 are merged.
- Main CI run #483 passed Quality, PostgreSQL Integration and Docker/Trivy for the pre-audit baseline.
- The documentation audit in PR #8 passed Quality, PostgreSQL Integration and Docker/Trivy before merge.
- Vercel reported the prior production deployment READY; the latest main commit must be redeployed and verified independently.
- PostgreSQL migration head `20261017_0018` and 36 tables were verified during the prior deployment.
- The verified production hostname is `https://material-hub-pied.vercel.app`.
- No destructive database reset was performed.
- A READY deployment and green CI do not replace the live acceptance tests below.

## 3. Environment and secret handling

- Set `SECRET_KEY` to a randomly generated value of at least 32 bytes.
- Keep database, Redis, SMTP and webhook credentials in the hosting provider's secret store; never commit them or paste them into issues/logs.
- Review duplicate/legacy PostgreSQL aliases in Vercel and remove unused aliases only after confirming which variables the runtime and migration commands consume.
- Prefer Sensitive visibility for secret environment variables. Reclassify visibility without changing values where possible.
- Do not rotate `SECRET_KEY` without a plan for existing encrypted TOTP data and account recovery.
- Coordinate database password rotation between Neon and Vercel.
- Verify `RATELIMIT_STORAGE_URI` points to shared Redis-compatible storage in the production environment; test actual behavior from deployed requests.

## 4. Database and backups

- Confirm the single Alembic head is `20261017_0018`.
- Apply migrations through the controlled deployment process; never edit an already-applied migration.
- Do not run database reset or demo-seed commands against Production.
- CI validates migrations and backup/restore against isolated PostgreSQL test databases.
- Still required: schedule encrypted off-host production backups, document retention, and restore a real production backup into a separate isolated database. Verify row counts and application-level integrity before declaring the rehearsal successful.

## 5. Post-deployment smoke and acceptance

Run from an authorized operator workstation against the production origin:

```bash
curl -fsS https://material-hub-pied.vercel.app/health/live
curl -fsS https://material-hub-pied.vercel.app/health/ready
```

Confirm the expected HTTP 200 responses. If a route is not exposed by the current deployment target, record that explicitly rather than treating a failed probe as a pass.

Then:
1. Open the public landing page, pricing and contact pages.
2. Submit a clearly synthetic contact inquiry and confirm it appears in `/admin/inquiries` for a platform administrator only.
3. Verify a non-admin cannot view the inquiry inbox or other tenants' inquiries.
4. Verify one real production request appears in request logs/telemetry; no entries in a quiet log window are not a successful test.
5. Verify Redis-backed rate limits across separate serverless instances/requests.
6. Test login, 2FA enrollment, recovery codes, password reset and role-based permissions with dedicated operator accounts.
7. Use two separate companies and confirm neither can read or mutate the other's records.
8. Complete one end-to-end material workflow: MR → Tender/RFQ → PO → Delivery → QC → Warehouse → Reconciliation.

Record tester, date, deployment ID, evidence and pass/fail result for each acceptance gate. Do not use real customer data for synthetic tests.

## 6. Sales inquiry handling

The application stores contact inquiries in PostgreSQL and provides a platform-administrator-only inbox at `/admin/inquiries` for the latest 100 entries.

Optional best-effort SMTP alerts are implemented for new inquiries. They are disabled until the following Vercel environment variables are configured:

| Variable | Purpose |
|---|---|
| `SMTP_HOST` | SMTP server hostname |
| `SMTP_PORT` | SMTP port (default 587) |
| `SMTP_USERNAME` | SMTP login username (optional if relay allows unauthenticated sending) |
| `SMTP_PASSWORD` | SMTP login password |
| `SMTP_USE_TLS` | Enable STARTTLS; defaults to true |
| `SMTP_TIMEOUT` | Connection timeout in seconds (default 10) |
| `MAIL_FROM` | Verified sender address |
| `SALES_NOTIFICATION_TO` | Sales inbox recipient |

Set credentials as Sensitive environment variables in Vercel, for Production and Preview as appropriate. Do not send credentials in chat or commit them. After configuration, submit a synthetic inquiry and verify delivery. A mail failure is logged only by exception type and does not discard the inquiry or fail the form submission. Email delivery is best-effort, not a durable queue; continue reviewing the admin inbox.

Also:
- Assign a named sales owner and a response-time target.
- Document the daily inbox review process.

## 7. Demo and customer onboarding

- Create a dedicated demo tenant containing synthetic data only.
- Never publish shared demo credentials in repository documentation.
- Issue individual, time-limited accounts to pilot users; require password change and 2FA where available.
- Prepare a short walkthrough and first-project onboarding guide.
- Recruit 3–5 pilot EPC/engineering companies; capture feedback and support issues before paid campaigns.
- Verify canonical URL, TLS/HSTS, sitemap and Open Graph previews for the public hostname.

## 8. Repository and release controls

- Protect `main` with required CI checks and restrict direct pushes where repository policy permits.
- Delete merged topic branches only after confirming no active work depends on them.
- Keep release tags off until every go-live gate has evidence and an owner sign-off.
- Maintain rollback instructions and avoid automatic destructive migration downgrades.

## 9. Go-live sign-off checklist

- [ ] Live HTTP smoke and telemetry evidence captured.
- [ ] Redis connectivity and shared rate-limit behavior verified.
- [ ] TLS/HSTS and canonical-domain behavior verified.
- [ ] Real-operator login, 2FA, recovery and RBAC accepted.
- [ ] Two-company tenant isolation accepted.
- [ ] Full material workflow accepted.
- [ ] SMTP inquiry notification configured and tested; sales owner assigned.
- [ ] Encrypted off-host backup schedule active and production restore rehearsal passed.
- [ ] Synthetic demo tenant, onboarding guide and walkthrough ready.
- [ ] Pilot customer acceptance completed.
- [ ] Main branch protection and release approval completed.

**Do not declare commercial go-live or create a release tag while any required gate remains unchecked.**

For the full risk register and current evidence, see `PRODUCTION_READINESS_REPORT.md` and `SECURITY.md`.
