from django.urls import path

from opportunity.imports import DealImportCommitView, DealImportPreviewView
from opportunity.views.aging_views import StageAgingConfigView
from opportunity.views.bulk_views import (
    OpportunityBulkDeleteView,
    OpportunityBulkMatchingIdsView,
    OpportunityBulkUpdateView,
)
from opportunity.views.export_views import DealExportView
from opportunity.views.forecast_views import DealForecastView
from opportunity.views.goal_views import (
    SalesGoalDetailView,
    SalesGoalHistoryView,
    SalesGoalLeaderboardView,
    SalesGoalListView,
)
from opportunity.views.kanban_views import (
    OpportunityKanbanView,
    OpportunityMoveView,
)
from opportunity.views.line_item_views import (
    OpportunityLineItemDetailView,
    OpportunityLineItemListView,
)
from opportunity.views.opportunity_interactions import (
    OpportunityAttachmentView,
    OpportunityCommentView,
)
from opportunity.views.opportunity_views import (
    OpportunityDetailView,
    OpportunityListView,
)
from opportunity.views.pipeline_views import (
    DealPipelineDetailView,
    DealPipelineListView,
    DealStageCreateView,
    DealStageDetailView,
    DealStageReorderView,
)
from opportunity.views.step_views import DealStepView

app_name = "api_opportunities"

urlpatterns = [
    path("", OpportunityListView.as_view()),
    path(
        "bulk/ids/",
        OpportunityBulkMatchingIdsView.as_view(),
        name="opportunities_bulk_ids",
    ),
    path(
        "bulk/update/",
        OpportunityBulkUpdateView.as_view(),
        name="opportunities_bulk_update",
    ),
    path(
        "bulk/delete/",
        OpportunityBulkDeleteView.as_view(),
        name="opportunities_bulk_delete",
    ),
    path("export/", DealExportView.as_view(), name="opportunities_export"),
    path("import/preview/", DealImportPreviewView.as_view()),
    path("import/commit/", DealImportCommitView.as_view()),
    path("forecast/", DealForecastView.as_view()),
    path("kanban/", OpportunityKanbanView.as_view()),
    path("aging-config/", StageAgingConfigView.as_view()),
    path("pipelines/", DealPipelineListView.as_view()),
    path("pipelines/<uid:pk>/", DealPipelineDetailView.as_view()),
    path("pipelines/<uid:pk>/stages/", DealStageCreateView.as_view()),
    path("pipelines/<uid:pk>/stages/reorder/", DealStageReorderView.as_view()),
    path("stages/<uid:pk>/", DealStageDetailView.as_view()),
    path("goals/", SalesGoalListView.as_view()),
    path("goals/leaderboard/", SalesGoalLeaderboardView.as_view()),
    path("goals/history/", SalesGoalHistoryView.as_view()),
    path("goals/<uid:pk>/", SalesGoalDetailView.as_view()),
    path("<uid:pk>/", OpportunityDetailView.as_view()),
    path("<uid:pk>/move/", OpportunityMoveView.as_view()),
    path("<uid:pk>/steps/<uid:step_id>/", DealStepView.as_view()),
    path("comment/<uid:pk>/", OpportunityCommentView.as_view()),
    path("attachment/<uid:pk>/", OpportunityAttachmentView.as_view()),
    # Line items
    path(
        "<uid:opportunity_id>/line-items/",
        OpportunityLineItemListView.as_view(),
        name="opportunity-line-items-list",
    ),
    path(
        "<uid:opportunity_id>/line-items/<uid:line_item_id>/",
        OpportunityLineItemDetailView.as_view(),
        name="opportunity-line-items-detail",
    ),
]
