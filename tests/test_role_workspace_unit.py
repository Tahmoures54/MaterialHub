"""Fast unit tests for MaterialHub's role-aware workspace contract."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]

EXPECTED = {
    "admin": "admin.html",
    "project_manager": "project_manager.html",
    "engineering": "engineering.html",
    "procurement": "procurement.html",
    "warehouse": "warehouse.html",
    "delivery": "delivery.html",
    "quality": "quality.html",
    "supplier": "supplier.html",
    "supply_manager": "supplier.html",
}


def test_python_sources_parse():
    for path in ROOT.rglob("*.py"):
        if ".venv" in path.parts or "__pycache__" in path.parts:
            continue
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_all_role_workspace_templates_exist():
    base = ROOT / "templates" / "workspaces"
    for filename in EXPECTED.values():
        assert (base / filename).is_file(), filename


def test_role_workspace_blueprint_contains_expected_routes():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    for route in ["/", "/<role>", "/api/kpis"]:
        assert route in source
    for role in EXPECTED:
        assert role in source


def test_role_aliases_cover_operational_roles():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    for alias in ["purchase", "buyer", "qc", "qa", "storekeeper", "delivery", "vendor"]:
        assert f'"{alias}"' in source


def test_login_uses_role_aware_workspace():
    source = (ROOT / "blueprints" / "auth.py").read_text(encoding="utf-8")
    assert "role_workspace.my_workspace" in source


def test_live_kpi_api_is_used_by_workspaces():
    for path in (ROOT / "templates" / "workspaces").glob("*.html"):
        source = path.read_text(encoding="utf-8")
        assert "role_workspace.api_kpis" in source
        assert "MaterialHubKPIs" in source


def test_company_manager_workspace_guides_first_run():
    source = (ROOT / "templates" / "workspaces" / "project_manager.html").read_text(encoding="utf-8")
    assert "Get your company ready" in source
    assert "Team and responsibilities" in source
    assert "Engineering request (MR)" in source
    assert "Receipt and warehouse" in source


def test_setup_snapshot_is_tenant_scoped():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    assert "def company_setup_snapshot()" in source
    assert "query.filter(model.company_id == company_id)" in source
    assert "query.filter_by(company_name=company)" in source  # legacy fixture fallback
    assert "scoped_count(User)" in source
    assert "scoped_count(Project)" in source
    assert "scoped_count(MaterialRequisition)" in source


def test_design_system_is_loaded():
    css = ROOT / "static" / "css" / "design-system.css"
    assert css.is_file()
    base = (ROOT / "templates" / "base.html").read_text(encoding="utf-8")
    assert "design-system.css" in base



def test_new_company_owner_lands_on_seven_stage_hub_with_team_setup_available():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    auth = (ROOT / "blueprints" / "auth.py").read_text(encoding="utf-8")
    team = (ROOT / "blueprints" / "project_dashboard.py").read_text(encoding="utf-8")
    hub = (ROOT / "templates" / "dashboard" / "workspace_hub.html").read_text(encoding="utf-8")
    assert 'return render_template(' in source
    assert '"dashboard/workspace_hub.html"' in source
    assert "project_dashboard.dashboard" in source
    assert "login_user(user)" in auth
    assert "role_workspace.my_workspace" in auth
    assert "User.encrypt_totp_secret(totp_secret)" in team
    assert "Seven material workflow stages" in hub
    assert "Engineering Demand" in source


def test_purchase_and_delivery_roles_have_dedicated_workspaces():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    assert '"purchase": "procurement"' in source
    assert '"delivery": "delivery"' in source
    assert '"delivery": "workspaces/delivery.html"' in source
    assert (ROOT / "templates" / "workspaces" / "delivery.html").is_file()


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


def test_supply_manager_uses_supplier_workspace_template():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    assert '"supply_manager": "workspaces/supplier.html"' in source
    assert 'registry.company_type == "supplier"' in source
