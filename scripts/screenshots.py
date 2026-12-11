"""Screenshots of the app for the README (desktop and phone, light and dark).

Usage (dev server with demo data running at BASE_URL, same database settings):
    python scripts/screenshots.py --base-url http://127.0.0.1:8765 --out docs/screenshots

Logs in as the demo user by creating a session directly in the database,
so it works with the unusable demo password.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "it_company_task_manager.settings")
os.environ.setdefault("DEBUG", "1")

import django

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY  # noqa: E402
from django.contrib.sessions.backends.db import SessionStore  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from catalog.models import Project, Task, Worker  # noqa: E402

DESKTOP = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}


def session_for(username):
    user = Worker.objects.get(username=username)
    session = SessionStore()
    session[SESSION_KEY] = str(user.pk)
    session[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
    session[HASH_SESSION_KEY] = user.get_session_auth_hash()
    session.create()
    return session.session_key


def pages():
    task = Task.objects.filter(comments__isnull=False).order_by("pk").first()
    project = Project.objects.order_by("pk").first()
    return {
        "dashboard": "/",
        "board": "/board/",
        "tasks": "/tasks/",
        "task": f"/tasks/{task.pk}/" if task else "/tasks/",
        "projects": "/projects/",
        "project": f"/projects/{project.pk}/" if project else "/projects/",
        "teams": "/teams/",
        "people": "/people/",
        "notifications": "/notifications/",
        "api": "/api/docs/",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8765")
    parser.add_argument("--out", default="docs/screenshots")
    parser.add_argument("--only", nargs="*", help="page names to capture")
    parser.add_argument("--landing", action="store_true", help="also the public landing page")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    key = session_for(settings.DEMO_USERNAME)
    targets = {k: v for k, v in pages().items() if not args.only or k in args.only}

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for device, viewport in (("desktop", DESKTOP), ("phone", PHONE)):
            for theme in ("light", "dark"):
                context = browser.new_context(
                    viewport=viewport,
                    device_scale_factor=2 if device == "phone" else 1,
                    color_scheme=theme,
                    is_mobile=device == "phone",
                    has_touch=device == "phone",
                )
                if args.landing:
                    page = context.new_page()
                    page.goto(args.base_url + "/", wait_until="networkidle")
                    page.screenshot(path=out / f"landing-{device}-{theme}.png")
                    page.close()
                context.add_cookies([{"name": "sessionid", "value": key, "url": args.base_url}])
                for name, path in targets.items():
                    page = context.new_page()
                    page.goto(args.base_url + path, wait_until="networkidle")
                    page.wait_for_timeout(700)  # entry animations, charts
                    page.screenshot(path=out / f"{name}-{device}-{theme}.png")
                    print(out / f"{name}-{device}-{theme}.png")
                    page.close()
                context.close()
        browser.close()


if __name__ == "__main__":
    main()
