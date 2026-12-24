from django.urls import path

from automation import save_rule_views, scoring_views, views

app_name = "api_automation"

urlpatterns = [
    path("catalogue/", views.CatalogueView.as_view(), name="catalogue"),
    path("buttons/", views.ButtonListView.as_view(), name="buttons"),
    path("buttons/<uid:pk>/click/", views.ButtonClickView.as_view(), name="click"),
    path(
        "validation-rules/",
        save_rule_views.ValidationRuleListView.as_view(),
        name="validation_rules",
    ),
    path(
        "validation-rules/<uid:pk>/",
        save_rule_views.ValidationRuleDetailView.as_view(),
        name="validation_rule",
    ),
    path(
        "scoring-rules/",
        scoring_views.ScoringRuleListView.as_view(),
        name="scoring_rules",
    ),
    path(
        "scoring-rules/<uid:pk>/",
        scoring_views.ScoringRuleDetailView.as_view(),
        name="scoring_rule",
    ),
    path("rules/", views.RuleListCreateView.as_view(), name="rules"),
    path("rules/reorder/", views.RuleReorderView.as_view(), name="reorder"),
    path("rules/<uid:pk>/", views.RuleDetailView.as_view(), name="rule"),
    path("rules/<uid:pk>/try/", views.RuleTryView.as_view(), name="try"),
    path("rules/<uid:pk>/runs/", views.RuleRunListView.as_view(), name="runs"),
]
