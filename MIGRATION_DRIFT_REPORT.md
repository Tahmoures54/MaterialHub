# Legacy Model / Database Drift Report

**Observed:** 2026-12-10  
**Environment:** PostgreSQL 16 CI database created by the repository's production migration runner  
**Alembic revision:** `20261210_0025`  
**Result:** Strict `flask db check` is not currently safe as a blocking gate.

## Summary

After applying every migration through `20261210_0025`, Alembic autogenerate detected model/database differences in legacy tables. The newly introduced `domain_audit_event` table itself was not reported as drifted. The findings are not limited to one new migration and should not be auto-corrected without deciding which representation is canonical.

## Detected differences

- `account_recovery_token`: unique constraint vs unique index representation for `token_hash`.
- `delivery`: nullable mismatch on `material_id`; unique-index mismatch on `delivery_id`.
- `goods_receipt`: database VARCHAR vs model Enum for `status`; model indexes missing for `received_by` and `status`.
- `material_master`: model indexes missing for `created_by`, `lifecycle_status`, and `supplier_material_no`.
- `material_receipt`: unique-index mismatch for `receipt_no`.
- `material_requisition`: unique-index mismatch for `mr_no`; FK name/definition mismatch for `quality_reviewed_by`.
- `material_trace`: unique-index mismatch for `trace_code`.
- `osd_report`: database VARCHAR vs model Enum for `status`; model indexes missing for `created_by`, `status`, and `supplier_id`.
- `packing_list`: model indexes missing for `created_by` and `status`.
- `project`: unique-index mismatch for `project_no`.
- `purchase_order`: unique-index mismatch for `order_no`.
- `quality_control`: nullable mismatch for `material_id`; model expects foreign keys for `goods_receipt_id` and `receipt_line_id` that the database does not report.
- `rfq`: unique-index mismatch for `rfq_no`.
- `supplier_invoice`: unique-index mismatch for `invoice_no`.
- `tender`: unique-index mismatch for `tender_no`.
- `warehouse_inventory`: nullable mismatch for `material_id`; unique-index mismatch for `warehouse_id`.
- `warehouse_transaction`: nullable mismatch for `material_id`; model expects indexes for `delivery_id`, `project_no`, `reference_no`, `transaction_type`, and `user_id`; database indexes `created_at` and legacy `type` are not represented in the model; model expects foreign keys for `receipt_line_id`, `packing_list_id`, and `goods_receipt_id`.

Alembic also warned that foreign-key dependency ordering has cycles among `company_registry`, `project`, and `user`; those constraints are not considered by its table-sort pass.

## CI policy

- CI continues to run the production migration runner and verify the exact database revision `20261210_0025`.
- CI tests forward upgrade from `20260922_0015`, PostgreSQL backup/restore, TOTP concurrency, and production readiness smoke checks.
- Strict `flask db check` was removed from the blocking path because it fails on the baseline differences listed above, not on the new audit-event table.
- Do not create a blanket autogenerate migration from this report. Review each legacy table's intended nullability, uniqueness, enum storage, index and FK policy, then create explicit forward-only migrations with data-safety checks.

## Required closure

1. Establish canonical schema behavior for each listed field and constraint.
2. Compare against a sanitized snapshot of the deployed Production schema, not only an empty CI database.
3. Create explicit migrations only for confirmed defects or performance gaps.
4. Re-enable strict drift detection after the baseline is reconciled and a clean PostgreSQL migration run produces no unexpected operations.
