import pytest
from django.core.management import call_command
from django.db import DatabaseError


def test_health_answers_without_allowed_host(client):
    # Probes come with the pod IP as Host, which is not in ALLOWED_HOSTS.
    response = client.get("/health/", HTTP_HOST="10.42.0.7:8000")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_ready_when_database_is_migrated(client):
    response = client.get("/ready/", HTTP_HOST="10.42.0.7")

    assert response.status_code == 200


@pytest.mark.django_db
def test_ready_reports_pending_migrations(client, monkeypatch):
    monkeypatch.setattr(
        "django.db.migrations.executor.MigrationExecutor.migration_plan",
        lambda self, targets: ["0099_new"],
    )

    response = client.get("/ready/")

    assert response.status_code == 503
    assert response.json()["pending_migrations"] == 1


def test_ready_reports_database_down(client, monkeypatch):
    def broken(*args, **kwargs):
        raise DatabaseError("connection refused")

    monkeypatch.setattr("core.health.MigrationExecutor", broken)

    response = client.get("/ready/")

    assert response.status_code == 503
    assert response.json()["database"] == "down"


def test_other_paths_still_validate_the_host(client):
    response = client.get("/login/", HTTP_HOST="evil.example.com")

    assert response.status_code == 400


@pytest.mark.django_db
def test_wait_for_db_succeeds_when_migrated(capsys):
    call_command("wait_for_db", "--migrated", "--timeout", "1")

    assert "database ready" in capsys.readouterr().out


@pytest.mark.django_db
def test_wait_for_db_gives_up(monkeypatch):
    from django.core.management.base import CommandError
    from django.db.utils import OperationalError

    def down():
        raise OperationalError("could not connect\nmore details")

    monkeypatch.setattr("django.db.connection.ensure_connection", down)

    with pytest.raises(CommandError, match="could not connect"):
        call_command("wait_for_db", "--timeout", "0", "--interval", "0")


def test_security_headers(client):
    response = client.get("/login/")
    assert "script-src 'self';" in response["Content-Security-Policy"]
    assert "camera=()" in response["Permissions-Policy"]


def test_swagger_is_exempt_from_csp(client):
    response = client.get("/api/docs/")
    assert "Content-Security-Policy" not in response
