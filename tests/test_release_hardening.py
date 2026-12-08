"""Regression guards for the production-readiness fixes.

These are source-level checks so they run without a database or network.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(*parts):
    return (ROOT.joinpath(*parts)).read_text(encoding="utf-8")


def test_no_fixed_demo_password_is_committed():
    for relative in ("scripts/seed_demo.py", "CHANGELOG.md", "README.md"):
        assert "Demo@MaterialHub2026" not in _read(*relative.split("/")), relative


def test_demo_seed_refuses_production_even_with_force():
    seed = _read("scripts", "seed_demo.py")
    assert "_is_production" in seed
    assert "Refusing to seed: production environment detected" in seed
    # The production guard must run before any database work happens.
    assert seed.index("_is_production") < seed.index("create_app(config_name)")
    assert "secrets.token_urlsafe" in seed


def test_reconciliation_filters_purchase_order_items_in_sql():
    reconciliation = _read("blueprints", "material_reconciliation.py")
    # Loading the whole table and filtering in Python is the pattern that was removed.
    assert "PurchaseOrderItem.query.all()" not in reconciliation
    assert "def _tenant_po_items(" in reconciliation
    assert "PurchaseOrder.company_id ==" in reconciliation
    assert "PurchaseOrderItem.material_requisition_id.in_(" in reconciliation


def test_development_secret_key_has_safe_fallback():
    config = _read("config", "config.py")
    assert "secrets.token_hex(32)" in config
    assert "Production must set SECRET_KEY" in config
    assert "Production database must be PostgreSQL." in config


def test_docs_do_not_reference_missing_files():
    readme = _read("README.md")
    assert "docs_USER_GUIDE.md" not in readme
    assert "PRODUCT_OVERVIEW.md" not in readme
