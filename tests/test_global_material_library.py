"""Regression tests for the shared global material reference library."""
import pytest

from extensions import db
from models import AccessLevel, GlobalMaterial, MaterialMaster
from tests.test_app_integration import _authenticate_session, _persist_user


def _global_material(app, creator_id):
    with app.app_context():
        row = GlobalMaterial(
            global_code="MH-000001",
            family_code="PIP",
            material_name="Carbon steel pipe",
            description="PIPE, CS, ASTM A106 Gr.B, DN100, SCH 40",
            unit="m",
            discipline="Piping",
            standard="ASTM A106",
            grade="Gr.B",
            size="DN100",
            schedule="SCH 40",
            fingerprint="a" * 64,
            status="published",
            created_by=creator_id,
        )
        db.session.add(row)
        db.session.commit()
        return row.id


def test_engineer_can_import_global_material_into_company_library(app, client, monkeypatch):
    from blueprints import material_master as material_master_module

    monkeypatch.setattr(material_master_module, "validate_csrf", lambda token: None)
    platform_admin = _persist_user(
        app, "global-owner@example.com", AccessLevel.project_manager, "Platform", admin=True
    )
    engineer = _persist_user(
        app, "global-engineer@example.com", AccessLevel.engineering, "EPC Alpha"
    )
    global_id = _global_material(app, platform_admin.id)

    _authenticate_session(client, engineer)
    response = client.post(
        f"/api/material-library/global/{global_id}/import",
        json={"csrf_token": "test-token"},
    )
    assert response.status_code == 201, response.get_json()
    imported = response.get_json()["material"]
    assert imported["source_global_id"] == global_id
    assert imported["company_name"] == "EPC Alpha"
    assert imported["material_code"].startswith("MAT-")

    with app.app_context():
        row = MaterialMaster.query.filter_by(id=imported["id"]).one()
        assert row.company_id == engineer.company_id
        assert row.standard == "ASTM A106"
        assert row.grade == "Gr.B"


def test_global_library_is_shared_but_company_materials_remain_tenant_scoped(app, client, monkeypatch):
    from blueprints import material_master as material_master_module

    monkeypatch.setattr(material_master_module, "validate_csrf", lambda token: None)
    admin = _persist_user(
        app, "global-admin-2@example.com", AccessLevel.project_manager, "Platform 2", admin=True
    )
    alpha = _persist_user(app, "alpha-engineer@example.com", AccessLevel.engineering, "Alpha EPC")
    beta = _persist_user(app, "beta-engineer@example.com", AccessLevel.engineering, "Beta EPC")
    global_id = _global_material(app, admin.id)

    _authenticate_session(client, alpha)
    global_response = client.get("/api/material-library/global")
    assert global_response.status_code == 200
    assert [item["id"] for item in global_response.get_json()] == [global_id]
    imported_alpha = client.post(
        f"/api/material-library/global/{global_id}/import",
        json={"csrf_token": "test-token"},
    )
    assert imported_alpha.status_code == 201

    _authenticate_session(client, beta)
    assert client.get("/api/material-master").get_json() == []
    imported_beta = client.post(
        f"/api/material-library/global/{global_id}/import",
        json={"csrf_token": "test-token"},
    )
    assert imported_beta.status_code == 201
    assert imported_beta.get_json()["material"]["material_code"] == imported_alpha.get_json()["material"]["material_code"]


def test_only_platform_admin_can_publish_global_material(app, client, monkeypatch):
    from blueprints import material_master as material_master_module

    monkeypatch.setattr(material_master_module, "validate_csrf", lambda token: None)
    engineer = _persist_user(
        app, "no-global-publish@example.com", AccessLevel.engineering, "Tenant EPC"
    )
    _authenticate_session(client, engineer)
    response = client.post(
        "/api/material-library/global",
        json={
            "csrf_token": "test-token",
            "family": "Pipe",
            "material_name": "Test pipe",
            "description": "Test pipe reference",
            "unit": "m",
        },
    )
    assert response.status_code == 403
