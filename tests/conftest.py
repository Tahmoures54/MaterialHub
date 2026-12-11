"""Shared pytest fixtures for Flask integration tests."""
import os

os.environ.setdefault("SECRET_KEY", "test-secret-key-materialhub-0123456789abcdef")

import pytest

from app import create_app
from extensions import db


def _reset_test_database():
    """Reset an isolated test DB without DROP ordering failures on PostgreSQL FK cycles."""
    db.session.remove()
    if db.engine.dialect.name == "postgresql":
        # Keep the migrated schema and DB triggers intact. TRUNCATE ... CASCADE
        # safely clears the cyclic company_registry/project/user relationship.
        db.create_all()
        preparer = db.engine.dialect.identifier_preparer
        table_names = []
        for table in db.metadata.tables.values():
            schema = table.schema or "public"
            table_names.append(
                f"{preparer.quote_schema(schema)}.{preparer.quote(table.name)}"
            )
        if table_names:
            with db.engine.begin() as connection:
                connection.exec_driver_sql(
                    "TRUNCATE TABLE " + ", ".join(table_names) + " RESTART IDENTITY CASCADE"
                )
    else:
        db.drop_all()
        db.create_all()


@pytest.fixture
def app():
    application = create_app("testing")
    application.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    # Do NOT keep an app context pushed across the test: client requests must
    # push their own context so that per-request state (flask.g, including
    # flask-login's cached user) cannot leak between requests.
    with application.app_context():
        _reset_test_database()
    yield application
    with application.app_context():
        db.session.remove()
        if db.engine.dialect.name != "postgresql":
            db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
