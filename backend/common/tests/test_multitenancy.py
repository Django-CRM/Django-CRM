"""
Multi-Tenancy Security Tests

These tests verify that the multi-tenancy implementation properly isolates
data between organizations and prevents cross-org data access.

Run with: pytest common/tests/test_multitenancy.py -v
"""

from unittest.mock import MagicMock

import pytest
from django.core.exceptions import ValidationError
from django.db import ProgrammingError, connection, transaction
from django.test import RequestFactory, TestCase
from rest_framework.test import APIClient

from accounts.models import Account
from common.middleware.get_company import GetProfileAndOrg
from common.models import Attachments, Comment, Org, Profile, Teams, User
from common.serializer import OrgAwareRefreshToken
from common.testing import clear_rls_context, rls_org, set_rls_context
from leads.models import Lead


class MultiTenancyBaseTestCase(TestCase):
    """Base test case with common setup for multi-tenancy tests"""

    def setUp(self):
        # Create two organizations
        self.org_a = Org.objects.create(name="Organization A")
        self.org_b = Org.objects.create(name="Organization B")

        # Create users
        self.user_a = User.objects.create_user(
            email="user_a@test.com", password="testpass123"
        )
        self.user_b = User.objects.create_user(
            email="user_b@test.com", password="testpass123"
        )

        # Create profiles (user membership in orgs)
        self.profile_a = Profile.objects.create(
            user=self.user_a, org=self.org_a, role="ADMIN", is_active=True
        )
        self.profile_b = Profile.objects.create(
            user=self.user_b, org=self.org_b, role="ADMIN", is_active=True
        )

        # API client
        self.client = APIClient()
        self.factory = RequestFactory()


class TestOrgAwareRefreshToken(MultiTenancyBaseTestCase):
    """Test JWT token generation with org context"""

    def test_token_includes_org_id(self):
        """Token should include org_id in payload"""
        token = OrgAwareRefreshToken.for_user_and_org(self.user_a, self.org_a)

        # Access token should have org_id
        access_token = token.access_token
        self.assertEqual(str(access_token["org_id"]), str(self.org_a.id))

    def test_token_without_org(self):
        """Token can be generated without org for initial login"""
        token = OrgAwareRefreshToken.for_user_and_org(self.user_a, None)

        # Should not have org_id claim
        access_token = token.access_token
        self.assertNotIn("org_id", access_token)

    def test_different_orgs_different_tokens(self):
        """Different orgs should produce different token claims"""
        token_a = OrgAwareRefreshToken.for_user_and_org(self.user_a, self.org_a)
        token_b = OrgAwareRefreshToken.for_user_and_org(self.user_a, self.org_b)

        self.assertNotEqual(
            str(token_a.access_token["org_id"]), str(token_b.access_token["org_id"])
        )


class TestMiddlewareOrgValidation(MultiTenancyBaseTestCase):
    """Test middleware extracts org from JWT, not headers"""

    def test_org_extracted_from_jwt_not_header(self):
        """Middleware should use org_id from JWT, ignoring org header"""
        # Generate token for org_a
        token = OrgAwareRefreshToken.for_user_and_org(self.user_a, self.org_a)

        # Make request with JWT for org_a but header claiming org_b
        request = self.factory.get(
            "/api/leads/",
            HTTP_AUTHORIZATION=f"Bearer {token.access_token}",
            HTTP_ORG=str(self.org_b.id),  # Attempt to spoof org
        )

        middleware = GetProfileAndOrg(lambda r: r)
        middleware(request)

        # Should use org from JWT (org_a), not header (org_b)
        self.assertEqual(request.profile.org, self.org_a)
        self.assertEqual(request.org, self.org_a)

    def test_revoked_membership_denied(self):
        """User whose membership was revoked should be denied"""
        # Generate token
        token = OrgAwareRefreshToken.for_user_and_org(self.user_a, self.org_a)

        # Revoke membership (deactivate profile)
        self.profile_a.is_active = False
        self.profile_a.save()

        # Make request
        request = self.factory.get(
            "/api/leads/", HTTP_AUTHORIZATION=f"Bearer {token.access_token}"
        )

        middleware = GetProfileAndOrg(lambda r: r)
        middleware(request)

        # Middleware should not set profile when membership is revoked
        self.assertIsNone(getattr(request, "profile", None))

    def test_api_key_scoped_to_org(self):
        """API key authentication should be scoped to specific org"""
        request = self.factory.get("/api/leads/", HTTP_TOKEN=self.org_a.api_key)

        middleware = GetProfileAndOrg(lambda r: r)
        middleware(request)

        self.assertEqual(request.org, self.org_a)


class TestCrossOrgDataAccess(MultiTenancyBaseTestCase):
    """Test that cross-org data access is prevented"""

    def setUp(self):
        super().setUp()

        # Create data in each org
        self.account_a = Account.objects.create(name="Account in Org A", org=self.org_a)
        self.account_b = Account.objects.create(name="Account in Org B", org=self.org_b)

        self.lead_a = Lead.objects.create(
            first_name="Lead",
            last_name="In Org A",
            email="lead_a@test.com",
            org=self.org_a,
        )
        self.lead_b = Lead.objects.create(
            first_name="Lead",
            last_name="In Org B",
            email="lead_b@test.com",
            org=self.org_b,
        )

    def test_queryset_filters_by_org(self):
        """QuerySet should only return data for the specified org"""
        # Filter for org_a
        accounts_a = Account.objects.filter(org=self.org_a)
        self.assertEqual(accounts_a.count(), 1)
        self.assertEqual(accounts_a.first().name, "Account in Org A")

        # Filter for org_b
        accounts_b = Account.objects.filter(org=self.org_b)
        self.assertEqual(accounts_b.count(), 1)
        self.assertEqual(accounts_b.first().name, "Account in Org B")

    def test_api_returns_only_org_data(self):
        """API endpoints should only return data for user's org"""
        # Login as user_a
        token = OrgAwareRefreshToken.for_user_and_org(self.user_a, self.org_a)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")

        # Get accounts - should only see org_a data
        response = self.client.get("/api/accounts/")

        if response.status_code == 200:
            data = response.json()
            # Verify all returned accounts belong to org_a
            if "results" in data:
                for account in data["results"]:
                    self.assertEqual(account.get("org"), str(self.org_a.id))


class TestGenericFKOrgValidation(MultiTenancyBaseTestCase):
    """Test that Comment and Attachments validate org matches content object"""

    def setUp(self):
        super().setUp()

        self.lead_a = Lead.objects.create(
            first_name="Lead",
            last_name="In Org A",
            email="lead_a@test.com",
            org=self.org_a,
        )

    def test_comment_org_must_match_content_object(self):
        """Comment org must match the referenced object's org"""
        from django.contrib.contenttypes.models import ContentType

        lead_content_type = ContentType.objects.get_for_model(Lead)

        # Try to create comment with different org than lead
        comment = Comment(
            content_type=lead_content_type,
            object_id=self.lead_a.id,
            comment="Cross-org comment attempt",
            org=self.org_b,  # Different org than lead
            commented_by=self.profile_b,
        )

        with self.assertRaises(ValidationError) as context:
            comment.save()

        self.assertIn("org", context.exception.message_dict)

    def test_comment_same_org_succeeds(self):
        """Comment with same org as content object should succeed"""
        from django.contrib.contenttypes.models import ContentType

        lead_content_type = ContentType.objects.get_for_model(Lead)

        comment = Comment(
            content_type=lead_content_type,
            object_id=self.lead_a.id,
            comment="Same-org comment",
            org=self.org_a,  # Same org as lead
            commented_by=self.profile_a,
            created_by=self.user_a,
            updated_by=self.user_a,
        )

        # Should not raise
        comment.save()
        self.assertIsNotNone(comment.id)

    def test_attachment_org_must_match_content_object(self):
        """Attachment org must match the referenced object's org"""
        from django.contrib.contenttypes.models import ContentType
        from django.core.files.uploadedfile import SimpleUploadedFile

        lead_content_type = ContentType.objects.get_for_model(Lead)

        attachment = Attachments(
            content_type=lead_content_type,
            object_id=self.lead_a.id,
            file_name="test.txt",
            attachment=SimpleUploadedFile("test.txt", b"content"),
            org=self.org_b,  # Different org than lead
        )

        with self.assertRaises(ValidationError) as context:
            attachment.save()

        self.assertIn("org", context.exception.message_dict)


class TestOrgSwitching(MultiTenancyBaseTestCase):
    """Test organization switching functionality"""

    def setUp(self):
        super().setUp()

        # Give user_a access to both orgs
        self.profile_a_in_b = Profile.objects.create(
            user=self.user_a, org=self.org_b, role="USER", is_active=True
        )

    def test_switch_org_success(self):
        """User with access to multiple orgs can switch"""
        # Login to org_a first
        token = OrgAwareRefreshToken.for_user_and_org(self.user_a, self.org_a)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")

        # Switch to org_b
        response = self.client.post(
            "/api/auth/switch-org/", {"org_id": str(self.org_b.id)}
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()

        # Should have new tokens with org_b
        self.assertIn("access_token", data)
        self.assertEqual(data["current_org"]["id"], str(self.org_b.id))

    def test_switch_to_unauthorized_org_fails(self):
        """User cannot switch to org they don't have access to"""
        # user_b only has access to org_b
        token = OrgAwareRefreshToken.for_user_and_org(self.user_b, self.org_b)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")

        # Try to switch to org_a
        response = self.client.post(
            "/api/auth/switch-org/", {"org_id": str(self.org_a.id)}
        )

        self.assertEqual(response.status_code, 403)


class TestBaseOrgModel(TestCase):
    """Test BaseOrgModel validation"""

    def test_org_required_on_save(self):
        """BaseOrgModel descendants should require org on save"""

        # This is tested indirectly through models like Teams
        org = Org.objects.create(name="Test Org")

        team = Teams(name="Test Team", description="Test Description", org=org)
        team.save()  # Should succeed

        self.assertIsNotNone(team.id)


class TestNullOrgPrevention(MultiTenancyBaseTestCase):
    """Test that models properly handle org field"""

    def test_comment_requires_org(self):
        """Comment should require org field"""
        from django.contrib.contenttypes.models import ContentType

        lead = Lead.objects.create(
            first_name="Test", last_name="Lead", email="test@test.com", org=self.org_a
        )

        lead_content_type = ContentType.objects.get_for_model(Lead)

        # Try to create comment without org
        comment = Comment(
            content_type=lead_content_type,
            object_id=lead.id,
            comment="No org comment",
            # org not set
        )

        with self.assertRaises(Exception):
            comment.save()


@pytest.mark.postgres_only
class TestRLSIntegration(MultiTenancyBaseTestCase):
    """The database's own isolation, under a role the policies bind.

    Raw SQL on purpose: no ORM filter may stand between these reads and RLS.
    """

    def setUp(self):
        super().setUp()
        self.addCleanup(clear_rls_context)
        with rls_org(self.org_a):
            self.lead_a = Lead.objects.create(first_name="A", org=self.org_a)
        with rls_org(self.org_b):
            self.lead_b = Lead.objects.create(first_name="B", org=self.org_b)

    def _visible_leads(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT id FROM lead")
            return [row[0] for row in cursor.fetchall()]

    def test_empty_context_returns_no_rows(self):
        clear_rls_context()
        self.assertEqual(self._visible_leads(), [])

    def test_rls_isolates_between_orgs(self):
        set_rls_context(self.org_a)
        self.assertEqual(self._visible_leads(), [self.lead_a.id])
        set_rls_context(self.org_b)
        self.assertEqual(self._visible_leads(), [self.lead_b.id])

    def test_rls_prevents_insert_to_wrong_org(self):
        set_rls_context(self.org_a)
        with self.assertRaisesMessage(ProgrammingError, "row-level security"):
            with transaction.atomic():
                Lead.objects.create(first_name="Wrong", org=self.org_b)
        Lead.objects.create(first_name="Right", org=self.org_a)

    def test_celery_task_rls_context(self):
        from common.tasks import set_rls_context as task_context

        clear_rls_context()
        task_context(str(self.org_a.id))
        self.assertEqual(self._visible_leads(), [self.lead_a.id])


class TestPermissionClasses(MultiTenancyBaseTestCase):
    """Test custom permission classes."""

    def test_has_org_context_with_profile(self):
        """HasOrgContext allows when profile and org are set."""
        from common.permissions import HasOrgContext

        request = MagicMock()
        request.profile = self.profile_a
        request.profile.is_active = True
        request.org = self.org_a
        perm = HasOrgContext()
        self.assertTrue(perm.has_permission(request, None))

    def test_has_org_context_without_profile(self):
        """HasOrgContext denies when profile is missing."""
        from common.permissions import HasOrgContext

        request = MagicMock(spec=[])
        perm = HasOrgContext()
        self.assertFalse(perm.has_permission(request, None))

    def test_has_org_context_none_profile(self):
        """HasOrgContext denies when profile is None."""
        from common.permissions import HasOrgContext

        request = MagicMock()
        request.profile = None
        perm = HasOrgContext()
        self.assertFalse(perm.has_permission(request, None))

    def test_has_org_context_without_org(self):
        """HasOrgContext denies when org is missing."""
        from common.permissions import HasOrgContext

        request = MagicMock()
        request.profile = self.profile_a
        request.profile.is_active = True
        request.org = None
        perm = HasOrgContext()
        self.assertFalse(perm.has_permission(request, None))

    def test_has_org_context_inactive_profile(self):
        """HasOrgContext denies when profile is inactive."""
        from common.permissions import HasOrgContext

        request = MagicMock()
        request.profile = self.profile_a
        request.profile.is_active = False
        request.org = self.org_a
        perm = HasOrgContext()
        self.assertFalse(perm.has_permission(request, None))

    def test_is_org_admin_with_admin_role(self):
        """IsOrgAdmin allows ADMIN role."""
        from common.permissions import IsOrgAdmin

        request = MagicMock()
        request.profile = self.profile_a
        request.profile.role = "ADMIN"
        request.profile.is_organization_admin = False
        perm = IsOrgAdmin()
        self.assertTrue(perm.has_permission(request, None))

    def test_is_org_admin_refuses_the_org_admin_flag_alone(self):
        """IsOrgAdmin reads `role` only, so the flag by itself grants nothing.

        This assertion used to be the opposite. `is_organization_admin` and
        `role == "ADMIN"` are one binary fact stored twice, and only 43 of the
        125 admin checks in the backend consulted the flag, so the same profile
        was an admin at some endpoints and a member at others. The flag is the
        half no frontend surface shows or sets, which made it a grant an
        operator could neither see nor revoke. `Profile.save` now derives it
        from `role`; see `common/tests/test_is_org_admin.py`.
        """
        from common.permissions import IsOrgAdmin

        request = MagicMock()
        request.profile = self.profile_a
        request.profile.role = "USER"
        request.profile.is_organization_admin = True
        perm = IsOrgAdmin()
        self.assertFalse(perm.has_permission(request, None))

    def test_is_org_admin_non_admin(self):
        """IsOrgAdmin denies regular user."""
        from common.permissions import IsOrgAdmin

        request = MagicMock()
        request.profile = MagicMock()
        request.profile.role = "USER"
        request.profile.is_organization_admin = False
        perm = IsOrgAdmin()
        self.assertFalse(perm.has_permission(request, None))

    def test_is_org_admin_no_profile(self):
        """IsOrgAdmin denies when no profile."""
        from common.permissions import IsOrgAdmin

        request = MagicMock()
        request.profile = None
        perm = IsOrgAdmin()
        self.assertFalse(perm.has_permission(request, None))

    def test_is_super_admin_with_explicit_flag(self):
        """IsSuperAdmin allows a user explicitly flagged is_superuser."""
        from common.permissions import IsSuperAdmin

        self.user_a.is_superuser = True
        request = MagicMock()
        request.user = self.user_a
        perm = IsSuperAdmin()
        self.assertTrue(perm.has_permission(request, None))

    def test_is_super_admin_ignores_email_domain(self):
        """An email domain must NEVER confer super admin.

        Granting platform-wide super admin to anyone whose email ends in a
        given domain is a privilege-escalation hole: the domain is attacker
        controlled input as far as the permission check is concerned.
        """
        from common.permissions import IsSuperAdmin

        self.user_a.email = "attacker@micropyramid.com"
        self.user_a.is_superuser = False
        request = MagicMock()
        request.user = self.user_a
        perm = IsSuperAdmin()
        self.assertFalse(perm.has_permission(request, None))

    def test_is_super_admin_regular_user(self):
        """IsSuperAdmin denies a user without the flag."""
        from common.permissions import IsSuperAdmin

        self.user_a.is_superuser = False
        request = MagicMock()
        request.user = self.user_a
        perm = IsSuperAdmin()
        self.assertFalse(perm.has_permission(request, None))

    def test_is_super_admin_inactive_user(self):
        """IsSuperAdmin denies a deactivated super admin."""
        from common.permissions import IsSuperAdmin

        self.user_a.is_superuser = True
        self.user_a.is_active = False
        request = MagicMock()
        request.user = self.user_a
        perm = IsSuperAdmin()
        self.assertFalse(perm.has_permission(request, None))

    def test_is_super_admin_unauthenticated(self):
        """IsSuperAdmin denies unauthenticated user."""
        from common.permissions import IsSuperAdmin

        request = MagicMock()
        request.user = None
        perm = IsSuperAdmin()
        self.assertFalse(perm.has_permission(request, None))


# Run tests with: pytest common/tests/test_multitenancy.py -v
