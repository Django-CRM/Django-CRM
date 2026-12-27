"""Bulk edit, bulk delete and "select all" for tasks."""

from rest_framework import serializers

from common.alerts import quiet
from common.bulk import (
    BulkDeleteView,
    BulkFieldsSerializer,
    BulkMatchingIdsView,
    BulkUpdateView,
    bulk_delete_schema,
    bulk_matching_ids_schema,
    bulk_update_schema,
)
from tasks import swagger_params
from tasks.access import has_task_delete_access, visible_tasks_qs
from tasks.models import Task
from tasks.updates import delete_task, update_task
from tasks.views.task_views import task_list_queryset


class BulkTaskFieldsSerializer(BulkFieldsSerializer):
    status = serializers.ChoiceField(choices=Task.STATUS_CHOICES, required=False)


class TaskBulkUpdateView(BulkUpdateView):
    visible = staticmethod(visible_tasks_qs)
    update = staticmethod(update_task)
    fields_serializer = BulkTaskFieldsSerializer

    @bulk_update_schema("Tasks", "Tasks", BulkTaskFieldsSerializer)
    def post(self, request):
        # As for leads: one alert per task would flood whoever takes a batch
        # over. The emails still go.
        with quiet():
            return super().post(request)


class TaskBulkDeleteView(BulkDeleteView):
    visible = staticmethod(visible_tasks_qs)
    may_delete = staticmethod(has_task_delete_access)
    remove = staticmethod(delete_task)

    @bulk_delete_schema("Tasks")
    def post(self, request):
        return super().post(request)


class TaskBulkMatchingIdsView(BulkMatchingIdsView):
    matching = staticmethod(task_list_queryset)

    @bulk_matching_ids_schema("Tasks", swagger_params.task_list_get_params)
    def get(self, request):
        return super().get(request)
