"""`POST /api/auth/demo-login/` signs in without a credential, so each condition
that keeps it on a developer's own machine is proven to refuse on its own.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.test import override_settings
from django.urls import Resolver404, resolve
from rest_framework.test import APIRequestFactory

from common.models import SecurityAuditLog
from common.views.demo_login_views import DemoLoginView

BACKEND_DIR = Path(__file__).resolve().parents[2]
URL = "/api/auth/demo-login/"


def _post(data=None, **extra):
    request = APIRequestFactory().post(URL, data or {}, format="json", **extra)
    return DemoLoginView.as_view()(request)


@pytest.fixture
def demo_on(admin_user, admin_profile):
    with override_settings(
        DEBUG=True, IS_DEV_ENV=True, DEMO_LOGIN_EMAIL=admin_user.email
    ):
        yield admin_user


@pytest.mark.django_db
class TestDemoLogin:
    def test_signs_in_the_configured_account(self, demo_on, org_a):
        response = _post()

        assert response.status_code == 200
        assert response.data["access_token"]
        assert response.data["refresh_token"]
        assert response.data["user"]["email"] == demo_on.email
        assert response.data["current_org"]["id"] == str(org_a.id)

    def test_records_the_sign_in(self, demo_on):
        before = SecurityAuditLog.objects.count()
        _post()
        assert SecurityAuditLog.objects.count() == before + 1

    def test_ignores_an_account_named_in_the_request(self, demo_on, regular_user):
        response = _post({"email": regular_user.email})
        assert response.data["user"]["email"] == demo_on.email

    @pytest.mark.parametrize(
        "off", [{"DEBUG": False}, {"IS_DEV_ENV": False}, {"DEMO_LOGIN_EMAIL": ""}]
    )
    def test_refuses_when_any_one_setting_is_off(self, demo_on, off):
        with override_settings(**off):
            assert _post().status_code == 404

    @pytest.mark.parametrize("address", ["192.168.1.20", "203.0.113.9", ""])
    def test_refuses_another_machine(self, demo_on, address):
        assert _post(REMOTE_ADDR=address).status_code == 404

    def test_a_forwarded_loopback_address_is_not_believed(self, demo_on):
        response = _post(REMOTE_ADDR="203.0.113.9", HTTP_X_FORWARDED_FOR="127.0.0.1")
        assert response.status_code == 404

    def test_accepts_ipv6_loopback(self, demo_on):
        assert _post(REMOTE_ADDR="::1").status_code == 200

    @pytest.mark.parametrize("change", [{"is_active": False}, {"is_superuser": True}])
    def test_refuses_an_inactive_or_superuser_account(self, demo_on, change):
        type(demo_on).objects.filter(pk=demo_on.pk).update(**change)
        assert _post().status_code == 404

    def test_refuses_an_unknown_account(self, demo_on):
        with override_settings(DEMO_LOGIN_EMAIL="nobody@example.com"):
            assert _post().status_code == 404


def test_the_route_does_not_exist_by_default():
    with pytest.raises(Resolver404):
        resolve(URL)


@pytest.mark.parametrize(
    ("env_type", "debug", "kept"),
    [
        ("dev", "True", "demo@example.com"),
        ("dev", "False", ""),
        ("production", "True", ""),
    ],
)
def test_the_setting_is_emptied_outside_local_dev(env_type, debug, kept):
    """In a subprocess, because the check runs when the settings module loads."""
    env = {
        **os.environ,
        "SECRET_KEY": "k" * 48,
        "ENV_TYPE": env_type,
        "DEBUG": debug,
        "FRONTEND_URL": "https://app.example.com",
        "DOMAIN_NAME": "https://api.example.com",
        "DEMO_LOGIN_EMAIL": "demo@example.com",
    }
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import crm.settings as s; print('value=' + s.DEMO_LOGIN_EMAIL)",
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == f"value={kept}"
