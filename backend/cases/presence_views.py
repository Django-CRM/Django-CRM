"""Who else has a ticket open, so two people do not answer it at once.

POST   /api/cases/<pk>/viewers/  say you are here; answers with the others
DELETE /api/cases/<pk>/viewers/  say you have left

A client posts every 20 seconds while the ticket is on screen. Names live only
in the cache and lapse after `SECONDS_HERE`, so nothing is stored. Two posts at
the same instant can drop one of them until its next turn, which is harmless.
"""

import time

from django.core.cache import cache
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from cases.access import has_case_write_access, visible_cases_qs
from common.permissions import HasOrgContext

# Long enough for a browser tab in the background, whose timers run once a minute.
SECONDS_HERE = 90


class CaseViewingSerializer(serializers.Serializer):
    replying = serializers.BooleanField(default=False)


class CaseViewerSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    replying = serializers.BooleanField()


class CaseViewersResponseSerializer(serializers.Serializer):
    viewers = CaseViewerSerializer(many=True)


def _key(case):
    return f"case-viewers:{case.org_id}:{case.pk}"


def _here(case):
    """Everyone heard from lately, by profile id."""
    since = time.time() - SECONDS_HERE
    people = cache.get(_key(case)) or {}
    return {pid: who for pid, who in people.items() if who["seen"] > since}


class CaseViewersView(APIView):
    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Cases"],
        request=CaseViewingSerializer,
        responses={200: CaseViewersResponseSerializer},
    )
    def post(self, request, pk, *args, **kwargs):
        profile = request.profile
        case = get_object_or_404(visible_cases_qs(profile), pk=pk)
        if profile.is_app:
            raise PermissionDenied("An app member cannot view a ticket.")
        said = CaseViewingSerializer(data=request.data)
        said.is_valid(raise_exception=True)

        people = _here(case)
        people[str(profile.pk)] = {
            "name": profile.user.name or profile.user.email,
            # Someone who may only read the ticket cannot be replying to it.
            "replying": said.validated_data["replying"]
            and has_case_write_access(profile, case),
            "seen": time.time(),
        }
        cache.set(_key(case), people, SECONDS_HERE)

        others = [
            {"id": pid, "name": who["name"], "replying": who["replying"]}
            for pid, who in people.items()
            if pid != str(profile.pk)
        ]
        others.sort(key=lambda who: (not who["replying"], who["name"].lower()))
        return Response(CaseViewersResponseSerializer({"viewers": others}).data)

    @extend_schema(tags=["Cases"], request=None, responses={204: None})
    def delete(self, request, pk, *args, **kwargs):
        case = get_object_or_404(visible_cases_qs(request.profile), pk=pk)
        people = _here(case)
        if people.pop(str(request.profile.pk), None):
            cache.set(_key(case), people, SECONDS_HERE)
        return Response(status=status.HTTP_204_NO_CONTENT)
