# Security Findings Addendum — 2026-12-10

## CRITICAL — Cross-tenant project and supplier choices in PurchaseOrderForm

- **Location:** `forms/material_forms.py`, `PurchaseOrderForm.__init__()`.
- **Evidence:** project choices are built from `Project.query.all()`; supplier choices are built from `User.query.filter_by(access_level=AccessLevel.supplier).all()`. Neither query is scoped to the current user's company.
- **Related route:** `blueprints/purchase_order.py`, `create_purchase_order()` persists submitted `project_id` and `supplier_id` into a PO whose `company_name` is set to the current user's company.
- **Risk:** cross-company project/supplier identifiers may be exposed in the form and may be submitted directly. The route must not trust WTForms choices as authorization. This can create inconsistent or cross-tenant references even if later tenant-scoped listing hides the PO.
- **Required remediation:** scope form choices to the authenticated tenant where appropriate; independently reload and authorize submitted project and supplier IDs in the route/service; enforce supplier eligibility and company relationship policy; validate that the MR, project, supplier and PO all belong to the intended tenant/business relationship; reject invalid IDs before any write.
- **Regression tests:** tenant A must not see tenant B's project/supplier choices; crafted POSTs with tenant B IDs must fail with no PO row created; valid same-tenant procurement flow must pass.
- **Owners:** Security Specialist + Senior Software Architect + Industrial Procurement & Supply Chain Specialist.
- **Effort:** M.
- **Decision:** very high security/business value; moderate cost; high risk if left unfixed. Block merge.

## CRITICAL — Direct PO route has no MR/QC linkage
See AUDIT_REPORT.md. The direct create route accepts project/supplier/price without a linked eligible MR and without pre-purchase QC. Both findings should be fixed in a shared issuance service, not as UI-only validation.

## Test fixture caveat
`tests/test_inbound_e2e.py` seeds `PurchaseOrder` and `PurchaseOrderItem` directly through the ORM after constructing an approved MR. This verifies downstream receiving behavior, but it does not exercise the HTTP PO-creation authorization/QC gate. Add dedicated route-level tests rather than treating the inbound E2E as proof that PO issuance is protected.
