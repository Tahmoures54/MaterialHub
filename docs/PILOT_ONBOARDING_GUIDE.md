# Pilot Customer Onboarding Guide

This guide covers the end-to-end process for onboarding a pilot EPC/engineering
company onto MaterialHub. It addresses the "Sales and onboarding" checklist
items from issue #9.

## Pre-onboarding checklist

Before inviting a pilot customer:

- [ ] **Sales owner assigned** — one team member is the single point of contact
- [ ] **Response-time target set** — e.g., "inquiries answered within 4 business hours"
- [ ] **SMTP/Resend configured** — inquiry notifications are tested and delivering
- [ ] **Demo tenant seeded** — `SEED_DEMO=1 python scripts/seed_demo.py` has been
      run on the staging environment and verified
- [ ] **Smoke test passed** — `python scripts/smoke_test_production.py <staging-url>`
      returns all green
- [ ] **Backup rehearsal completed** — at least one encrypted backup + restore cycle
      has been verified on staging

## Onboarding steps

### 1. Company registration (15 minutes)

The pilot company's designated admin registers at `/register`:

1. Select **Company** account type (not Supplier)
2. Enter company name, email, phone, address, country
3. Complete TOTP 2FA enrollment (scan QR with Microsoft Authenticator or Google Authenticator)
4. The first company registrant automatically becomes the **Company Admin**

The Company Admin can then:
- Invite team members via the Company Admin team management page
- Assign roles: Project Manager, Engineering, Purchase, Quality, Delivery, Warehouse

### 2. Role assignment (10 minutes)

Recommended role distribution for a pilot team:

| Role | Access Level | Typical User |
|---|---|---|
| Company Admin | Project Manager + admin | Project director / ops manager |
| Engineering | Engineering | Discipline engineers (piping, structural, electrical) |
| Purchase | Purchase | Procurement officers |
| Quality | Quality | QC inspectors |
| Delivery | Delivery | Logistics coordinators |
| Warehouse | Warehouse | Warehouse managers / storekeepers |

### 3. Project setup (10 minutes)

1. Company Admin or Project Manager creates the first project:
   - Project number (e.g., `PRJ-2026-001`)
   - Project name
2. Engineers create Material Master items for the project's BOM
3. Engineers create Material Requisitions (MRs) against the BOM

### 4. Walkthrough: the seven-stage material lifecycle (30 minutes)

Walk the pilot team through one complete cycle:

```
Need → MR → Approval → Tender/RFQ → PO → Delivery → QC → Warehouse
```

1. **Engineer** creates a Material Requisition (`/material_requisitions/`)
2. **Project Manager** approves the MR (pre-purchase QC gate if applicable)
3. **Purchase** creates a Tender from the approved MR (`/purchase_order/tenders`)
4. **Supplier** submits a Bid (or Purchase creates a direct PO)
5. **Purchase** accepts the winning Bid → PO is issued
6. **Delivery** logs the delivery and creates a Packing List
7. **Warehouse** receives the goods (Goods Receipt) — OS&D auto-generated on variance
8. **Quality** inspects receipt lines and releases/retains quarantined stock
9. **Warehouse** issues material to the site (Warehouse Transaction)

### 5. Key features to demonstrate (20 minutes)

| Feature | Where | What to show |
|---|---|---|
| Executive dashboard | `/control-center` | Live KPI cards (open MRs, pending POs, delayed deliveries, low stock) |
| Material reconciliation | `/material-reconciliation` | MR→PO→Delivery→Warehouse chain with variance detection |
| Operations Copilot | `/operations-copilot` | Risk alerts, readiness scores, supplier performance ranking |
| Material traceability | `/material-intelligence` | Heat/lot/serial tracking, QR code generation |
| Report sharing | Any report → "Share" | Generate a secure share link (token-based, no login required) |
| CSV import/export | MR, inventory, materials | Bulk import via CSV/Excel |
| Encrypted backup | `scripts/backup_encrypted.sh` | Show the backup strategy doc |

### 6. Acceptance criteria

The pilot is considered "onboarded" when the team has independently (without
trainer assistance):

- [ ] Created at least 5 Material Requisitions across 2 disciplines
- [ ] Approved at least 3 MRs
- [ ] Created at least 1 Tender and received at least 1 Bid
- [ ] Issued at least 2 Purchase Orders
- [ ] Logged at least 2 Deliveries with Packing Lists
- [ ] Posted at least 1 Goods Receipt with QC inspection
- [ ] Issued material from the warehouse at least once
- [ ] Viewed the control center dashboard and understood the KPIs
- [ ] Generated and shared at least 1 report link

### 7. Feedback collection

After the pilot team completes the acceptance criteria, collect structured
feedback:

1. **Usability** (1-5 scale): How easy was it to navigate the workspace?
2. **Completeness** (1-5): Did the seven-stage lifecycle cover your real workflow?
3. **Missing features** (free text): What functionality would you need that's not present?
4. **Performance** (1-5): Was the application responsive enough for daily use?
5. **Tenant isolation confidence** (1-5): Did you feel your company data was private?
6. **Likelihood to recommend** (0-10): NPS score

Record feedback in a structured document and link it to issue #9.

## Demo tenant

A synthetic demo tenant is available for walkthroughs:

```bash
# On staging only (never on production)
SEED_DEMO=1 python scripts/seed_demo.py
```

The demo tenant includes:
- 2 companies (EPC Co + Supplier Co)
- 5 users across all roles
- 3 projects with MRs, POs, deliveries, QC records, warehouse inventory
- 1 open tender with 2 bids
- 1 contact inquiry

**Demo password** is set via `DEMO_PASSWORD` env var (or a random one printed once).
Demo seeding refuses to run when `FLASK_ENV=production` or `VERCEL_ENV=production`.

## Sales notification setup

To receive email/webhook notifications when a new inquiry is submitted via
`/contact`:

1. **Configure SMTP or Resend API key** in production environment variables:
   ```
   SMTP_HOST=smtp.your-provider.com
   SMTP_PORT=587
   SMTP_USERNAME=your-username
   SMTP_PASSWORD=your-password
   MAIL_FROM=noreply@your-domain.com
   ```

2. **Or configure Resend** (for serverless):
   ```
   RESEND_API_KEY=re_xxxxx
   MAIL_FROM=noreply@your-domain.com
   ```

3. **Verify the sender domain** with your email provider (SPF, DKIM, DMARC).

4. **Test**: Submit a synthetic inquiry at `/contact` and verify the notification
   arrives in the admin inbox at `/admin/inquiries`.

5. **Assign a sales owner** who monitors the inbox and responds within the
   agreed response-time target.

## Issue #9 checklist mapping

| Issue #9 item | Addressed by |
|---|---|
| "Implement or configure SMTP/approved webhook notifications for new inquiries" | Sales notification setup above |
| "Verify notification success, failure handling and that secrets never enter logs" | Test step in notification setup |
| "Assign sales owner and response-time target" | Pre-onboarding checklist |
| "Prepare synthetic demo tenant, walkthrough and first-project onboarding guide" | Demo tenant + this document |
| "Recruit 3-5 pilot EPC/engineering companies and capture feedback" | Acceptance criteria + feedback collection |
