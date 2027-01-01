"""An edit, a sign-in or a delete that overlaps another request's.

The overlap is set up by hand: a row read before the other request's change and
saved after it. The locks themselves only hold on PostgreSQL.
"""

from types import SimpleNamespace
from unittest import mock

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from common import account_deletion, recycle_bin
from common.locks import lock_members
from common.models import Address, Comment, DeletedRecord, Org, Profile, User
from common.serializer import (
    CreateProfileSerializer,
    CreateUserSerializer,
    OrgAwareRefreshToken,
    OrgSettingsSerializer,
)
from leads.models import Lead

pytestmark = pytest.mark.django_db


def _save(serializer):
    serializer.is_valid(raise_exception=True)
    return serializer.save()


class TestASelfEditReadBeforeTheChange:
    def _edit(self, profile, **extra):
        return CreateProfileSerializer(
            profile, data={"phone": "+14155550123", **extra}, partial=True
        )

    def test_leaves_a_demotion_and_deactivation_standing(self, admin_profile):
        stale = Profile.objects.get(pk=admin_profile.pk)
        Profile.objects.filter(pk=stale.pk).update(
            role="USER", is_organization_admin=False, is_active=False
        )
        _save(self._edit(stale))
        now = Profile.objects.get(pk=stale.pk)
        assert (now.role, now.is_organization_admin, now.is_active) == (
            "USER",
            False,
            False,
        )
        assert now.phone == "+14155550123"

    def test_does_not_bring_a_removed_member_back(self, user_profile):
        stale = Profile.objects.get(pk=user_profile.pk)
        Profile.objects.filter(pk=stale.pk).delete()
        with pytest.raises(NotFound), transaction.atomic():
            _save(self._edit(stale))
        assert not Profile.objects.filter(pk=stale.pk).exists()

    def test_leaves_a_disabled_account_disabled(self, regular_user, org_a):
        stale = User.objects.get(pk=regular_user.pk)
        User.objects.filter(pk=stale.pk).update(is_active=False)
        _save(
            CreateUserSerializer(
                stale,
                data={"email": stale.email, "profile_pic": "https://a.example/p.png"},
                partial=True,
                org=org_a,
                editing_self=True,
            )
        )
        assert not User.objects.get(pk=stale.pk).is_active

    def test_a_role_still_sets_the_flag_with_it(self, user_profile):
        _save(
            CreateProfileSerializer(
                user_profile,
                data={"role": "ADMIN"},
                partial=True,
                can_grant_privileges=True,
            )
        )
        now = Profile.objects.get(pk=user_profile.pk)
        assert (now.role, now.is_organization_admin) == ("ADMIN", True)


def test_saving_settings_keeps_a_key_replaced_meanwhile(org_a):
    stale = Org.objects.get(pk=org_a.pk)
    Org.objects.filter(pk=org_a.pk).update(api_key="replaced")
    _save(OrgSettingsSerializer(stale, data={"city": "Pune"}, partial=True))
    now = Org.objects.get(pk=org_a.pk)
    assert (now.api_key, now.city) == ("replaced", "Pune")


class TestChangingSomebodyElse:
    def _request(self, profile):
        return SimpleNamespace(profile=profile, method="POST")

    def test_an_admin_still_here_may(self, admin_profile):
        lock_members(self._request(admin_profile))

    @pytest.mark.parametrize(
        "change", [{"role": "USER"}, {"is_active": False}], ids=["demoted", "off"]
    )
    def test_an_admin_removed_meanwhile_may_not(self, admin_profile, change):
        stale = Profile.objects.get(pk=admin_profile.pk)
        Profile.objects.filter(pk=stale.pk).update(**change)
        with pytest.raises(PermissionDenied):
            lock_members(self._request(stale))


def test_a_refresh_token_spent_meanwhile_gives_no_session(
    unauthenticated_client, admin_user, admin_profile, org_a
):
    token = OrgAwareRefreshToken.for_user_and_org(admin_user, org_a, admin_profile)
    with mock.patch(
        "rest_framework_simplejwt.tokens.RefreshToken.check_blacklist"
    ):  # Both requests read it while it was good.
        answers = [
            unauthenticated_client.post(
                "/api/auth/refresh-token/", {"refresh": str(token)}, format="json"
            )
            for _ in range(2)
        ]
    assert [answer.status_code for answer in answers] == [200, 401]
    assert BlacklistedToken.objects.filter(token__jti=token["jti"]).count() == 1


class TestTheBin:
    @pytest.fixture
    def lead(self, org_a):
        return Lead.objects.create(org=org_a, first_name="Dana", last_name="Reed")

    def _comment(self, lead):
        return Comment.objects.create(
            org=lead.org,
            content_type=ContentType.objects.get_for_model(Lead),
            object_id=lead.pk,
            comment="Call back",
        )

    def test_a_second_delete_adds_nothing(self, lead):
        again = Lead.objects.get(pk=lead.pk)
        recycle_bin.delete(lead)
        recycle_bin.delete(again)
        assert DeletedRecord.objects.count() == 1

    def test_a_record_that_is_back_keeps_its_comments(self, lead, admin_profile):
        comment = self._comment(lead)
        recycle_bin.delete(lead)
        entry = DeletedRecord.objects.get()
        twin = DeletedRecord.objects.create(
            org=entry.org,
            object_key=entry.object_key,
            record_id=entry.record_id,
            data=entry.data,
        )
        recycle_bin.restore(entry, admin_profile)
        recycle_bin.purge(twin)
        assert Comment.objects.filter(pk=comment.pk).exists()

    def test_a_record_that_is_gone_takes_them_along(self, lead):
        comment = self._comment(lead)
        recycle_bin.delete(lead)
        recycle_bin.purge(DeletedRecord.objects.get())
        assert not Comment.objects.filter(pk=comment.pk).exists()


def test_a_deleted_account_leaves_no_address_in_any_organization(
    regular_user, user_profile, org_a, org_b
):
    other = Profile.objects.create(user=regular_user, org=org_b, role="USER")
    for profile in (user_profile, other):
        profile.address = Address.objects.create(org=profile.org, city="Pune")
        profile.save()
    seen = []
    with mock.patch.object(
        account_deletion, "set_rls_context", side_effect=seen.append
    ):
        account_deletion._forget_person(regular_user)
    assert not Address.objects.filter(city="Pune").exists()
    # Once to read each, once to delete each: another's row is out of sight.
    assert sorted(map(str, seen)) == sorted([str(org_a.pk), str(org_b.pk)] * 2)
