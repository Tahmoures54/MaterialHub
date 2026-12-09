"""Fast unit tests for MaterialHub's role-aware workspace contract."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]

def test_python_sources_parse():
    for path in ROOT.rglob("*.py"):
        if ".venv" in path.parts or "__pycache__" in path.parts:
            continue
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_legacy_role_dashboard_templates_are_retired():
    base = ROOT / "templates" / "workspaces"
    assert not list(base.glob("*.html"))



def test_role_workspace_blueprint_contains_expected_routes():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    for route in ["/", "/<role>", "/team"]:
        assert route in source
    for role in ["admin", "company_admin", "engineering", "procurement", "warehouse", "delivery", "quality", "supplier", "supply_manager"]:
        assert role in source


def test_role_aliases_cover_operational_roles():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    for alias in ["purchase", "buyer", "qc", "qa", "storekeeper", "delivery", "vendor"]:
        assert f'"{alias}"' in source


def test_login_uses_role_aware_workspace():
    source = (ROOT / "blueprints" / "auth.py").read_text(encoding="utf-8")
    assert "role_workspace.my_workspace" in source


def test_legacy_role_routes_redirect_to_the_seven_stage_hub():
    source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    assert 'return redirect(url_for("role_workspace.my_workspace"))' in source
    assert 'def team_management()' in source
    assert 'abort(403)' in source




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



def test_company_admin_team_management_is_tenant_scoped_and_available_from_hub():
    role_source = (ROOT / "role_workspace.py").read_text(encoding="utf-8")
    team_source = (ROOT / "blueprints" / "project_dashboard.py").read_text(encoding="utf-8")
    hub = (ROOT / "templates" / "dashboard" / "workspace_hub.html").read_text(encoding="utf-8")
    assert 'can_manage_company_team=bool(getattr(current_user, "is_company_admin", False))' in role_source
    assert 'if not getattr(current_user, "is_company_admin", False):' in role_source
    assert 'tenant_query(User).order_by(User.id.asc()).all()' in team_source
    assert 'company_id=current_user.company_id' in team_source
    assert 'url_for(\'role_workspace.team_management\')' in hub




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


