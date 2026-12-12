"""Unit tests for the single seven-stage workspace architecture."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]


def test_python_sources_parse():
    for path in ROOT.rglob("*.py"):
        if ".venv" in path.parts or "__pycache__" in path.parts:
            continue
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_workspace_has_one_role_independent_entry_point():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    assert '@role_workspace_bp.get("/")' in source
    assert '"dashboard/workspace_hub.html"' in source
    assert 'return redirect(url_for("role_workspace.my_workspace"))' in source
    assert "WORKSPACE_TEMPLATES" not in source


def test_role_aliases_cover_operational_roles():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    for alias in ["purchase", "buyer", "qc", "qa", "storekeeper", "delivery", "vendor"]:
        assert f'"{alias}"' in source


def test_login_uses_the_seven_stage_workspace():
    source = (ROOT / "blueprints" / "auth.py").read_text(encoding="utf-8")
    assert "role_workspace.my_workspace" in source


def test_company_admin_team_management_is_tenant_scoped():
    source = (ROOT / "blueprints" / "project_dashboard.py").read_text(encoding="utf-8")
    assert "company.admin_user_id == current_user.id" in source
    assert "company_id=current_user.company_id" in source
    assert "tenant_query(User)" in source
    assert "AccessLevel[add_user_form.new_access_level.data]" in source
    assert "abort(403)" in source


def test_company_admin_entry_is_not_shown_to_other_roles():
    hub = (ROOT / "templates" / "dashboard" / "workspace_hub.html").read_text(encoding="utf-8")
    assert "current_user.is_company_admin" in hub
    assert "Manage company team" in hub


def test_team_member_form_limits_roles_to_operational_departments():
    source = (ROOT / "forms" / "user_forms.py").read_text(encoding="utf-8")
    for role in ["engineering", "purchase", "delivery", "quality", "warehouse"]:
        assert f'("{role}",' in source
    assert '("project_manager",' not in source
    assert '("supplier",' not in source


def test_public_signup_exposes_only_the_two_administrator_account_types():
    source = (ROOT / "forms" / "auth_forms.py").read_text(encoding="utf-8")
    assert "company_type = SelectField('Account type'" in source
    assert "('company_admin', 'Company Admin — Execution Company')" in source
    assert "('supply_manager', 'Supplier — Supplier Company')" in source
    register_form = source.split("class RegisterForm(FlaskForm):", 1)[1].split("\nclass LoginForm", 1)[0]
    assert "access_level" not in register_form


def test_supplier_company_admin_remains_a_distinct_role():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    assert 'registry.company_type == "supplier"' in source
    assert 'return "supply_manager"' in source

def test_material_code_lookup_and_quick_add_live_inside_mr_wizard():
    requisition = (ROOT / "templates" / "procurement" / "material_requisition.html").read_text(encoding="utf-8")
    workspace = (ROOT / "templates" / "dashboard" / "workspace_hub.html").read_text(encoding="utf-8")
    assert 'id="mrItemCode"' in requisition
    assert 'id="toggleNewMrMaterial"' in requisition
    assert "Add a material to your company library" in requisition
    assert "url:'/api/material-master'" in requisition
    assert "Material Coding System" not in workspace
    assert "STAGE 01" not in workspace


def test_quality_assurance_is_a_control_thread_across_all_seven_stages():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    stage_base = (ROOT / "templates" / "dashboard" / "stage_base.html").read_text(encoding="utf-8")
    lifecycle = (ROOT / "templates" / "_material_lifecycle.html").read_text(encoding="utf-8")
    for checkpoint in [
        "Set material criticality", "acceptance criteria", "pre-purchase QC",
        "source surveillance", "receiving inspection", "quarantined",
    ]:
        assert checkpoint.lower() in source.lower()
    assert "stage.quality_checkpoint" in stage_base
    # Public lifecycle motion must show QC as embedded checkpoints, not a second flow.
    for checkpoint in ["SPEC", "MR REVIEW", "ITP REVIEW", "FAT / SOURCE", "RECEIVING", "RELEASE"]:
        assert checkpoint in lifecycle
    assert "mh-quality-thread" not in lifecycle
    assert "CONTINUOUS QUALITY ASSURANCE" not in lifecycle
    assert "Pre-purchase QC Reviews" in source


def test_pre_purchase_qc_gate_is_enforced_before_tender_and_po():
    source = (ROOT / "blueprints" / "purchase_order.py").read_text(encoding="utf-8")
    qc = (ROOT / "blueprints" / "quality_control.py").read_text(encoding="utf-8")
    model = (ROOT / "models.py").read_text(encoding="utf-8")
    migration = (ROOT / "migrations" / "versions" / "20261209_0024_pre_purchase_quality_review.py").read_text(encoding="utf-8")
    assert "quality_status in ('not_required', 'passed')" in source
    assert "QC review must pass before a purchase order can be issued." in source
    assert "/api/material-requisitions/<int:mr_id>/review" in qc
    assert "tenant_query(MaterialRequisition)" in qc
    assert "quality_reviewed_at" in model
    assert "quality_status" in migration
