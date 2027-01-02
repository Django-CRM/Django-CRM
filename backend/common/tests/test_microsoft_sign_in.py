"""Microsoft sign-in on the web (`MicrosoftOAuthCallbackView`, #905 slice 1).

The ID tokens here are real RS256 JWTs signed with a throwaway key; only the
JWKS lookup and the token-endpoint call are stubbed, so audience, issuer,
expiry and nonce are checked by the same code path production uses.
"""

import time
from unittest.mock import MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from rest_framework import status

from common.models import User

CLIENT_ID = "microsoft-client-id"
TID = "9188040d-6c67-4c5b-b112-36a304b66dad"
OID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
NONCE = "session-nonce"

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _id_token(key=_KEY, **overrides):
    now = int(time.time())
    claims = {
        "iss": f"https://login.microsoftonline.com/{TID}/v2.0",
        "aud": CLIENT_ID,
        "exp": now + 3600,
        "iat": now,
        "nbf": now,
        "tid": TID,
        "oid": OID,
        "nonce": NONCE,
        "email": "person@example.com",
        "name": "Person Example",
        "xms_edov": True,
    }
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="RS256")


def _post(client, id_token, nonce=NONCE):
    token_response = MagicMock()
    token_response.status_code = 200
    token_response.json.return_value = {"id_token": id_token}
    with (
        patch(
            "common.views.auth_views.requests.post", return_value=token_response
        ) as mock_post,
        patch(
            "common.views.auth_views._microsoft_signing_key",
            return_value=_KEY.public_key(),
        ),
        patch("common.tasks.send_welcome_email.delay"),
    ):
        response = client.post(
            "/api/auth/microsoft/callback/",
            {
                "code": "authcode",
                "code_verifier": "verifier",
                "redirect_uri": "http://localhost:5181/login",
                "nonce": nonce,
            },
            format="json",
        )
    return response, mock_post


@pytest.fixture(autouse=True)
def _microsoft_configured():
    with override_settings(
        MICROSOFT_CLIENT_ID=CLIENT_ID, MICROSOFT_CLIENT_SECRET="secret"
    ):
        yield


@pytest.mark.django_db
class TestMicrosoftOAuthCallbackView:
    def test_first_sign_in_creates_user_and_stores_identity(
        self, unauthenticated_client
    ):
        response, mock_post = _post(unauthenticated_client, _id_token())

        assert response.status_code == status.HTTP_200_OK
        assert response.data["user"]["email"] == "person@example.com"
        assert response.data["access_token"]
        assert response.data["refresh_token"]
        user = User.objects.get(email="person@example.com")
        assert (user.microsoft_tid, user.microsoft_oid) == (TID, OID)
        assert user.name == "Person Example"
        sent = mock_post.call_args.kwargs["data"]
        assert sent["grant_type"] == "authorization_code"
        assert sent["code_verifier"] == "verifier"

    def test_returning_user_recognised_by_identity_not_email(
        self, unauthenticated_client
    ):
        user = User.objects.create(
            email="old@example.com",
            password="unusable",
            microsoft_tid=TID,
            microsoft_oid=OID,
        )

        # The address moved and is no longer verified: the stored tid+oid
        # still names the same person.
        response, _ = _post(
            unauthenticated_client,
            _id_token(email="new@example.com", xms_edov=False),
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["user"]["id"] == str(user.id)
        assert response.data["user"]["email"] == "old@example.com"
        assert User.objects.count() == 1

    def test_verified_email_links_existing_account(self, unauthenticated_client):
        user = User.objects.create(email="Person@Example.com", password="unusable")

        response, _ = _post(unauthenticated_client, _id_token())

        assert response.status_code == status.HTTP_200_OK
        assert response.data["user"]["id"] == str(user.id)
        user.refresh_from_db()
        assert (user.microsoft_tid, user.microsoft_oid) == (TID, OID)

    def test_unverified_email_matching_existing_account_is_refused(
        self, unauthenticated_client
    ):
        user = User.objects.create(email="person@example.com", password="unusable")

        response, _ = _post(unauthenticated_client, _id_token(xms_edov=False))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        user.refresh_from_db()
        assert user.microsoft_oid is None
        assert user.last_login is None

    def test_unverified_email_without_account_is_refused(self, unauthenticated_client):
        claims = _id_token()
        token = _id_token(xms_edov=None)
        assert claims != token

        response, _ = _post(unauthenticated_client, token)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.exists()

    def test_wrong_nonce_is_refused(self, unauthenticated_client):
        response, _ = _post(
            unauthenticated_client, _id_token(), nonce="another-session"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.exists()

    def test_token_for_another_app_is_refused(self, unauthenticated_client):
        response, _ = _post(
            unauthenticated_client, _id_token(aud="some-other-client-id")
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.exists()

    def test_token_signed_by_another_key_is_refused(self, unauthenticated_client):
        response, _ = _post(unauthenticated_client, _id_token(key=_OTHER_KEY))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.exists()

    def test_expired_token_is_refused(self, unauthenticated_client):
        now = int(time.time())
        response, _ = _post(
            unauthenticated_client, _id_token(exp=now - 60, iat=now - 7200)
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.exists()

    def test_disabled_account_is_refused(self, unauthenticated_client):
        User.objects.create(
            email="person@example.com",
            password="unusable",
            is_active=False,
            microsoft_tid=TID,
            microsoft_oid=OID,
        )

        response, _ = _post(unauthenticated_client, _id_token())

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.data["error"] == "User account is disabled"

    def test_disabled_unlinked_account_is_not_linked(self, unauthenticated_client):
        user = User.objects.create(
            email="person@example.com", password="unusable", is_active=False
        )

        response, _ = _post(unauthenticated_client, _id_token())

        assert response.status_code == status.HTTP_403_FORBIDDEN
        user.refresh_from_db()
        assert user.microsoft_oid is None

    def test_different_microsoft_account_cannot_relink(self, unauthenticated_client):
        user = User.objects.create(
            email="person@example.com",
            password="unusable",
            microsoft_tid=TID,
            microsoft_oid="11111111-2222-3333-4444-555555555555",
        )

        response, _ = _post(unauthenticated_client, _id_token())

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        user.refresh_from_db()
        assert user.microsoft_oid == "11111111-2222-3333-4444-555555555555"

    def test_missing_parameters(self, unauthenticated_client):
        response = unauthenticated_client.post(
            "/api/auth/microsoft/callback/", {"code": "authcode"}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @override_settings(MICROSOFT_CLIENT_SECRET="")
    def test_not_configured_is_refused_before_exchange(self, unauthenticated_client):
        with patch("common.views.auth_views.requests.post") as mock_post:
            response = unauthenticated_client.post(
                "/api/auth/microsoft/callback/",
                {
                    "code": "authcode",
                    "code_verifier": "verifier",
                    "redirect_uri": "http://localhost:5181/login",
                    "nonce": NONCE,
                },
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        mock_post.assert_not_called()

    def test_microsoft_unreachable(self, unauthenticated_client):
        import requests as requests_lib

        with patch(
            "common.views.auth_views.requests.post",
            side_effect=requests_lib.RequestException("down"),
        ):
            response = unauthenticated_client.post(
                "/api/auth/microsoft/callback/",
                {
                    "code": "authcode",
                    "code_verifier": "verifier",
                    "redirect_uri": "http://localhost:5181/login",
                    "nonce": NONCE,
                },
                format="json",
            )

        assert response.status_code == status.HTTP_502_BAD_GATEWAY


@pytest.mark.django_db
class TestAuthProvidersView:
    url = "/api/auth/providers/"

    def test_microsoft_on_only_with_id_and_secret(self, unauthenticated_client):
        response = unauthenticated_client.get(self.url)
        assert response.status_code == status.HTTP_200_OK
        assert response.data["microsoft"] is True

        with override_settings(MICROSOFT_CLIENT_SECRET=""):
            response = unauthenticated_client.get(self.url)
        assert response.data["microsoft"] is False

        with override_settings(MICROSOFT_CLIENT_ID=""):
            response = unauthenticated_client.get(self.url)
        assert response.data["microsoft"] is False

    def test_google_needs_both_too(self, unauthenticated_client):
        with override_settings(GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET=""):
            response = unauthenticated_client.get(self.url)
        assert response.data["google"] is False

        with override_settings(GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="s"):
            response = unauthenticated_client.get(self.url)
        assert response.data["google"] is True


def _post_mobile(client, id_token):
    with (
        patch(
            "common.views.auth_views._microsoft_signing_key",
            return_value=_KEY.public_key(),
        ),
        patch("common.tasks.send_welcome_email.delay"),
    ):
        return client.post("/api/auth/microsoft/", {"idToken": id_token}, format="json")


@pytest.mark.django_db
class TestMicrosoftIdTokenView:
    """Mobile sign-in (#905 slice 2): MSAL hands the phone an ID token and
    the backend decides exactly as the web callback does, minus the
    session nonce MSAL does not expose."""

    def test_first_sign_in_creates_user_and_stores_identity(
        self, unauthenticated_client
    ):
        response = _post_mobile(unauthenticated_client, _id_token())

        assert response.status_code == status.HTTP_200_OK
        assert response.data["user"]["email"] == "person@example.com"
        assert response.data["JWTtoken"]
        assert response.data["refresh_token"]
        assert response.data["organizations"] == []
        user = User.objects.get(email="person@example.com")
        assert (user.microsoft_tid, user.microsoft_oid) == (TID, OID)

    def test_token_without_nonce_is_accepted(self, unauthenticated_client):
        claims = _id_token()
        import jwt as pyjwt

        payload = pyjwt.decode(claims, options={"verify_signature": False})
        del payload["nonce"]
        token = pyjwt.encode(payload, _KEY, algorithm="RS256")

        response = _post_mobile(unauthenticated_client, token)

        assert response.status_code == status.HTTP_200_OK

    def test_returning_user_recognised_by_identity_not_email(
        self, unauthenticated_client
    ):
        user = User.objects.create(
            email="old@example.com",
            password="x",
            microsoft_tid=TID,
            microsoft_oid=OID,
        )

        response = _post_mobile(
            unauthenticated_client,
            _id_token(email="new@example.com", xms_edov=False),
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["user"]["id"] == str(user.id)
        assert User.objects.count() == 1

    def test_unverified_email_matching_existing_account_is_refused(
        self, unauthenticated_client
    ):
        user = User.objects.create(email="person@example.com", password="x")

        response = _post_mobile(unauthenticated_client, _id_token(xms_edov=False))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        user.refresh_from_db()
        assert user.microsoft_oid is None
        assert user.last_login is None

    def test_token_for_another_app_is_refused(self, unauthenticated_client):
        response = _post_mobile(
            unauthenticated_client, _id_token(aud="some-other-client-id")
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.exists()

    def test_token_signed_by_another_key_is_refused(self, unauthenticated_client):
        response = _post_mobile(unauthenticated_client, _id_token(key=_OTHER_KEY))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.exists()

    def test_expired_token_is_refused(self, unauthenticated_client):
        now = int(time.time())
        response = _post_mobile(
            unauthenticated_client, _id_token(exp=now - 60, iat=now - 7200)
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.exists()

    def test_disabled_account_is_refused(self, unauthenticated_client):
        User.objects.create(
            email="person@example.com",
            password="x",
            is_active=False,
            microsoft_tid=TID,
            microsoft_oid=OID,
        )

        response = _post_mobile(unauthenticated_client, _id_token())

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_missing_id_token(self, unauthenticated_client):
        response = unauthenticated_client.post(
            "/api/auth/microsoft/", {}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @override_settings(MICROSOFT_CLIENT_SECRET="")
    def test_not_configured_is_refused(self, unauthenticated_client):
        response = _post_mobile(unauthenticated_client, _id_token())

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.exists()
