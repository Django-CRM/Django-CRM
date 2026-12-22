"""Bulk edit and bulk delete for tasks."""

from rest_framework import serializers

from common.bulk import (
    BulkDeleteView,
    BulkFieldsSerializer,
    BulkUpdateView,
    bulk_delete_schema,
    bulk_update_schema,
)
from tasks.access import has_task_delete_access, visible_tasks_qs
from tasks.models import Task
from tasks.updates import update_task


class BulkTaskFieldsSerializer(BulkFieldsSerializer):
    status = serializers.ChoiceField(choices=Task.STATUS_CHOICES, required=False)


class TaskBulkUpdateView(BulkUpdateView):
    visible = staticmethod(visible_tasks_qs)
    update = staticmethod(update_task)
    fields_serializer = BulkTaskFieldsSerializer

    @bulk_update_schema("Tasks", "Tasks", BulkTaskFieldsSerializer)
    def post(self, request):
        return super().post(request)


class TaskBulkDeleteView(BulkDeleteView):
    visible = staticmethod(visible_tasks_qs)
    may_delete = staticmethod(has_task_delete_access)

    @bulk_delete_schema("Tasks")
    def post(self, request):
        return super().post(request)
