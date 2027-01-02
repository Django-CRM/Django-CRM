"""No API answer names a stored secret.

Read from the published schema, so a model column added tomorrow is covered
too: a serializer that lists "every field except" publishes new ones unasked.
"""

import re

import pytest
from drf_spectacular.generators import SchemaGenerator

from invoices.models import Estimate

SECRET = re.compile(r"secret|password|hash|token|api_?key|signing", re.IGNORECASE)
# Answers that carry one on purpose: a sign-in, a credential shown once to the
# admin who just made it, a count, or whether one is set.
EXPECTED = {
    "APISettingsList.apikey",  # blanked for everyone but an admin
    "AccessTokenListResponse.tokens",
    "DeletionPending.restore_token",
    "EmailTemplateField.token",  # a placeholder's name
    "GoogleIdTokenResponse.JWTtoken",
    "GoogleIdTokenResponse.refresh_token",
    "GoogleOAuthResponse.access_token",
    "GoogleOAuthResponse.refresh_token",
    "InboundMailbox.has_webhook_secret",
    "InboundMailboxListRow.has_webhook_secret",
    "Invoice.public_token",  # the page it opens only shows the invoice
    "MacroPlaceholder.token",
    "MagicLinkVerifyCodeResponse.access_token",
    "MagicLinkVerifyCodeResponse.refresh_token",
    "MagicLinkVerifyResponse.access_token",
    "MagicLinkVerifyResponse.refresh_token",
    "MicrosoftIdTokenResponse.JWTtoken",
    "MicrosoftIdTokenResponse.refresh_token",
    "MicrosoftOAuthResponse.access_token",
    "MicrosoftOAuthResponse.refresh_token",
    "OrgAccessToken.token_prefix",
    "OrgAccessTokenListResponse.tokens",
    "OrgApiKeyResponse.api_key",
    "OrgApiKeyRotateResponse.api_key",
    "OrgSwitchResponse.access_token",
    "OrgSwitchResponse.refresh_token",
    "PersonalAccessTokenCreated.token",
    "PersonalAccessTokenCreated.token_prefix",
    "PersonalAccessTokenList.token_prefix",
    "PortalLoginVerifyResponse.access_token",
    "UserListRow.active_token_count",
    "WebFormDetail.has_captcha_secret",
    "WebhookEndpoint.secret_hint",
    "WebhookEndpointCreated.secret",
    "WebhookEndpointCreated.secret_hint",
    "WebhookRotateSecretResponse.secret",
    "WebhookRotateSecretResponse.secret_hint",
}


def _readable(schema):
    """Every `Component.property` an answer may carry."""
    return {
        f"{name}.{key}"
        for name, component in schema["components"]["schemas"].items()
        if not name.endswith("Request")
        for key, field in component.get("properties", {}).items()
        if not field.get("writeOnly")
    }


def test_no_answer_names_a_secret():
    schema = SchemaGenerator().get_schema(request=None, public=True)
    named = {
        name for name in _readable(schema) if SECRET.search(name.partition(".")[2])
    }
    assert sorted(named - EXPECTED) == []


@pytest.mark.django_db
def test_an_estimate_keeps_its_signing_code_to_itself(
    admin_client, org_a, admin_user, client
):
    estimate = Estimate.objects.create(
        org=org_a,
        title="x",
        status="Sent",
        client_email="dana@buyer.example",
        created_by=admin_user,
    )
    assert client.post(f"/api/public/estimate/{estimate.public_token}/code/").json()
    estimate.refresh_from_db()
    stored = estimate.signing_secret["code"]
    for path in (
        f"/api/invoices/estimates/{estimate.pk}/",
        "/api/invoices/estimates/",
        f"/api/public/estimate/{estimate.public_token}/",
    ):
        answer = admin_client.get(path)
        assert answer.status_code == 200
        text = answer.content.decode()
        assert "signing_secret" not in text and stored not in text
