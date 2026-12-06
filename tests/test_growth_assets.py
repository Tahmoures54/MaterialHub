from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_production_env_template_exists():
    assert (ROOT / ".env.example").exists()
    assert not (ROOT / ".env").exists()


def test_public_landing_and_marketing_assets_exist():
    templates = ROOT / "templates"
    assert (templates / "index.html").exists()
    assert (templates / "_materialhub_story.html").exists()
    assert (templates / "marketing" / "contact.html").exists()

    # The public landing page lives at templates/index.html; pricing is a
    # separate company-admin destination rather than a homepage section.
    assert not (templates / "marketing" / "landing.html").exists()
    assert not (templates / "marketing" / "demo.html").exists()
    assert (templates / "marketing" / "pricing.html").exists()


def test_health_and_wsgi_exist():
    assert (ROOT / "wsgi.py").exists()
    assert (ROOT / "blueprints" / "health.py").exists()
    health = (ROOT / "blueprints" / "health.py").read_text(encoding="utf-8")
    assert "/health/live" in health
    assert "/health/ready" in health


def test_production_docker_assets_exist():
    assert (ROOT / "Dockerfile.production").exists()
    assert (ROOT / "docker-compose.production.yml").exists()


def test_role_workspace_service_exists():
    assert (ROOT / "role_workspace.py").exists()
