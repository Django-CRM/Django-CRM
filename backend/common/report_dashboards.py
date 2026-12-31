"""Dashboards: saved reports on one page (#782).

A dashboard keeps the ids of its reports and nothing they show. The page asks
for each report's own figures, so whoever looks sees their own, and a report
they may not open never appears.
"""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from common.models import ReportDashboard, SavedReport
from common.reports import OwnedSerializer, SavedReportSerializer, readable_reports

MAX_DASHBOARDS = 50
MAX_REPORTS = 12


def openable_reports(request, dashboards):
    """``{id: report}`` for every report on ``dashboards`` the caller may open."""
    wanted = {pk for dashboard in dashboards for pk in dashboard.reports}
    return {str(r.pk): r for r in readable_reports(request).filter(pk__in=wanted)}


class ReportDashboardSerializer(OwnedSerializer, serializers.ModelSerializer):
    """A dashboard. ``reports`` holds those of its reports the caller may open,
    in its order."""

    # Needs `openable_reports` in the context as ``openable``.

    reports = serializers.SerializerMethodField()

    class Meta:
        model = ReportDashboard
        fields = (
            "id",
            "name",
            "reports",
            "is_shared",
            "owner_name",
            "is_mine",
            "can_delete",
            "created_at",
            "updated_at",
        )

    @extend_schema_field(SavedReportSerializer(many=True))
    def get_reports(self, dashboard):
        openable = self.context["openable"]
        found = [openable[pk] for pk in dashboard.reports if pk in openable]
        return SavedReportSerializer(found, many=True, context=self.context).data


def shown(request, dashboards):
    """``dashboards`` as the API returns them to this caller."""
    dashboards = list(dashboards)
    context = {"request": request, "openable": openable_reports(request, dashboards)}
    return ReportDashboardSerializer(dashboards, many=True, context=context).data


class ReportDashboardWriteSerializer(serializers.ModelSerializer):
    """What a dashboard is saved from: ``reports`` is a list of report ids."""

    reports = serializers.ListField(child=serializers.UUIDField())

    class Meta:
        model = ReportDashboard
        fields = ("name", "reports", "is_shared")

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Give the dashboard a name.")
        return value

    def validate_reports(self, ids):
        ids = [str(pk) for pk in ids]
        if not ids:
            raise serializers.ValidationError("Choose at least one report.")
        if len(ids) > MAX_REPORTS:
            raise serializers.ValidationError(
                f"A dashboard holds at most {MAX_REPORTS} reports."
            )
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("Choose each report once.")
        request = self.context["request"]
        if readable_reports(request).filter(pk__in=ids).count() != len(ids):
            raise serializers.ValidationError(
                "One of these reports does not exist, or you cannot see it."
            )
        return ids

    def validate(self, attrs):
        for field in ("org", "profile"):
            if field in self.initial_data:
                raise serializers.ValidationError({field: "This is set by the server."})
        profile = self.context["request"].profile
        stored = self.instance
        if stored is None:
            mine = ReportDashboard.objects.filter(org=profile.org, profile=profile)
            if mine.count() >= MAX_DASHBOARDS:
                raise serializers.ValidationError(
                    f"You can save at most {MAX_DASHBOARDS} dashboards."
                )
        ids = attrs.get("reports", stored.reports if stored else [])
        shared = attrs.get("is_shared", stored.is_shared if stored else False)
        # Checked only when either is being changed, so a report made private
        # later does not stop its dashboard from being renamed.
        if shared and ("reports" in attrs or "is_shared" in attrs):
            self._check_all_shared(ids)
        if stored is not None and "reports" in attrs:
            attrs["reports"] = ids + self._unseen(stored, ids)
        return attrs

    def _check_all_shared(self, ids):
        private = (
            readable_reports(self.context["request"])
            .filter(pk__in=ids, is_shared=False)
            .order_by("name")
        )
        names = ", ".join(private.values_list("name", flat=True))
        if names:
            raise serializers.ValidationError(
                {
                    "reports": f"Only you can see: {names}. Share them first, or "
                    "keep this dashboard to yourself."
                }
            )

    def _unseen(self, stored, ids):
        """What the dashboard holds that its owner was not shown, such as a
        report on a list that is off. A save must not quietly drop it."""
        seen = openable_reports(self.context["request"], [stored])
        unseen = [pk for pk in stored.reports if pk not in seen and pk not in ids]
        there = SavedReport.objects.filter(org=stored.org, pk__in=unseen)
        there = {str(pk) for pk in there.values_list("pk", flat=True)}
        return [pk for pk in unseen if pk in there][: MAX_REPORTS - len(ids)]
