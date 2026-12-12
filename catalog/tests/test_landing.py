import pytest
from django.urls import reverse

from catalog.models import Task, Worker

pytestmark = pytest.mark.django_db


def test_anonymous_sees_the_landing_page(client):
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert "landing.html" in [t.name for t in response.templates]
    assert "Wypróbuj demo" in response.content.decode()


def test_signed_in_user_sees_the_dashboard(client_logged):
    response = client_logged.get(reverse("home"))
    assert "dashboard.html" in [t.name for t in response.templates]


def test_demo_login_seeds_on_first_visit_and_signs_in_as_lead(client, settings):
    settings.DEMO_ENABLED = True

    response = client.post(reverse("demo_login"))

    assert response.url == reverse("home")
    user = Worker.objects.get(username=settings.DEMO_USERNAME)
    assert user.role == Worker.Role.LEAD
    assert int(client.session["_auth_user_id"]) == user.pk
    assert Task.objects.exists()
    assert "dashboard.html" in [t.name for t in client.get(reverse("home")).templates]


def test_demo_login_reuses_existing_data(client):
    client.post(reverse("demo_login"))
    tasks = Task.objects.count()
    client.logout()
    client.post(reverse("demo_login"))
    assert Task.objects.count() == tasks


def test_demo_login_is_post_only_and_can_be_disabled(client, settings):
    assert client.get(reverse("demo_login")).status_code == 405
    settings.DEMO_ENABLED = False
    assert client.post(reverse("demo_login")).status_code == 404
    assert "Wypróbuj demo" not in client.get(reverse("home")).content.decode()


def test_demo_account_has_no_usable_password(client):
    client.post(reverse("demo_login"))
    assert not Worker.objects.get(username="demo").has_usable_password()


def test_login_page_offers_demo_and_skips_when_signed_in(client, worker):
    assert "Wypróbuj demo" in client.get(reverse("login")).content.decode()
    client.force_login(worker)
    assert client.get(reverse("login")).status_code == 302


def test_page_title_joins_the_page_name_and_the_app_name(client_logged):
    dashboard = client_logged.get(reverse("home")).content.decode()
    assert "<title>Dashboard · Task Manager</title>" in dashboard
    client_logged.logout()
    login = client_logged.get(reverse("login")).content.decode()
    assert "<title>Log in · Task Manager</title>" in login
