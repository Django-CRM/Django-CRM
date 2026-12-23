"""
Kanban views for task management.
Supports both status-based (default) and custom pipeline-based kanban boards.
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.kanban import lock_pipeline, make_only_default, place_in_column
from common.permissions import HasOrgContext, may_configure
from common.validators import date_param, uuid_param
from tasks.access import assert_task_access, visible_tasks_qs
from tasks.models import Task, TaskPipeline, TaskStage
from tasks.serializer import (
    TaskKanbanCardSerializer,
    TaskMoveSerializer,
    TaskPipelineListSerializer,
    TaskPipelineSerializer,
    TaskStageSerializer,
)
from tasks.views.task_views import _model_errors

_KANBAN_COLUMN = inline_serializer(
    name="TaskKanbanColumn",
    fields={
        # A status value on the status board, a stage id on a pipeline board.
        "id": serializers.CharField(),
        "name": serializers.CharField(),
        "order": serializers.IntegerField(),
        "color": serializers.CharField(),
        "stage_type": serializers.CharField(),
        "is_status_column": serializers.BooleanField(),
        "wip_limit": serializers.IntegerField(allow_null=True),
        # Pipeline columns only.
        "maps_to_status": serializers.CharField(required=False, allow_null=True),
        "task_count": serializers.IntegerField(),
        # The first 100 of `task_count`.
        "tasks": TaskKanbanCardSerializer(many=True),
    },
    many=True,
)


class TaskKanbanView(APIView):
    """
    Kanban board view for tasks.

    Supports two modes:
    1. Status-based (default): Groups tasks by Task.status field
    2. Pipeline-based: Groups tasks by TaskStage when pipeline_id is provided
    """

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Tasks Kanban"],
        operation_id="tasks_kanban",
        parameters=[
            OpenApiParameter(name="org", required=True, type=str),
            OpenApiParameter(
                name="pipeline_id",
                description="Pipeline ID. If not provided, uses status-based columns",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="assigned_to",
                description="Filter by assigned user ID",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="priority",
                description="Filter by priority (Low/Medium/High)",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="search",
                description="Search in title and description",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="due_date__gte",
                description="Due date from",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="due_date__lte",
                description="Due date to",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="account",
                description="Filter by account ID",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="lead",
                description="Filter by lead ID",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="opportunity",
                description="Filter by opportunity ID",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                name="case",
                description="Filter by case ID",
                required=False,
                type=str,
            ),
        ],
        responses={
            200: inline_serializer(
                name="TaskKanbanResponse",
                fields={
                    "mode": serializers.ChoiceField(choices=["status", "pipeline"]),
                    "pipeline": TaskPipelineListSerializer(allow_null=True),
                    "columns": _KANBAN_COLUMN,
                    "total_tasks": serializers.IntegerField(),
                },
            )
        },
    )
    def get(self, request):
        """Get kanban board data."""
        org = request.profile.org
        pipeline_id = uuid_param(request.query_params, "pipeline_id")

        # Base queryset with filters
        queryset = (
            Task.objects.filter(org=org)
            .select_related(
                "created_by",
                "stage",
                "account",
                "lead",
                "opportunity",
                "case",
                "parent",
            )
            .prefetch_related("assigned_to", "tags", "parent__assigned_to")
        )

        # The task read rule itself, as the list and the detail view apply it:
        # no superuser clause, because the detail view has none. By id, so a
        # card with several assignees appears once.
        queryset = queryset.filter(
            pk__in=visible_tasks_qs(request.profile).values("pk")
        )

        # Apply search/filters
        queryset = self._apply_filters(queryset, request.query_params)

        if pipeline_id:
            # Pipeline-based kanban
            return self._get_pipeline_kanban(queryset, pipeline_id, request)
        # Status-based kanban
        return self._get_status_kanban(queryset, request)

    def _apply_filters(self, queryset, params):
        """Apply common filters to queryset."""
        assigned_to = uuid_param(params, "assigned_to")
        if assigned_to:
            queryset = queryset.filter(assigned_to__id=assigned_to)
        if params.get("priority"):
            queryset = queryset.filter(priority=params.get("priority"))
        if params.get("search"):
            search = params.get("search")
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(description__icontains=search)
            )
        due_date_gte = date_param(params, "due_date__gte")
        if due_date_gte:
            queryset = queryset.filter(due_date__gte=due_date_gte)
        due_date_lte = date_param(params, "due_date__lte")
        if due_date_lte:
            queryset = queryset.filter(due_date__lte=due_date_lte)
        for related in ("account", "lead", "opportunity", "case", "project"):
            related_id = uuid_param(params, related)
            if related_id:
                queryset = queryset.filter(**{f"{related}_id": related_id})
        tags = uuid_param(params, "tags")
        if tags:
            queryset = queryset.filter(tags__id=tags)
        return queryset

    def _get_status_kanban(self, queryset, request):
        """Build kanban data using Task.status as columns."""
        # Define column order and colors
        status_config = {
            "New": {"order": 1, "color": "#3B82F6", "type": "open"},
            "In Progress": {"order": 2, "color": "#F59E0B", "type": "in_progress"},
            "Completed": {"order": 3, "color": "#22C55E", "type": "completed"},
        }

        columns = []
        for status_value, label in Task.STATUS_CHOICES:
            config = status_config.get(
                status_value, {"order": 99, "color": "#6B7280", "type": "open"}
            )
            tasks = queryset.filter(status=status_value).order_by(
                "kanban_order", "-created_at"
            )

            columns.append(
                {
                    "id": status_value,  # Use status as column ID
                    "name": label,
                    "order": config["order"],
                    "color": config["color"],
                    "stage_type": config["type"],
                    "is_status_column": True,
                    "wip_limit": None,
                    "task_count": tasks.count(),
                    "tasks": TaskKanbanCardSerializer(
                        tasks[:100], many=True, context={"request": request}
                    ).data,
                }
            )

        columns.sort(key=lambda x: x["order"])

        return Response(
            {
                "mode": "status",
                "pipeline": None,
                "columns": columns,
                "total_tasks": queryset.count(),
            }
        )

    def _get_pipeline_kanban(self, queryset, pipeline_id, request):
        """Build kanban data using TaskPipeline stages as columns."""
        pipeline = get_object_or_404(
            TaskPipelineListSerializer.with_counts(
                TaskPipeline.objects.all(), request.profile
            ),
            pk=pipeline_id,
            org=request.profile.org,
            is_active=True,
        )

        # Filter tasks to this pipeline
        queryset = queryset.filter(stage__pipeline=pipeline)

        columns = []
        for stage in pipeline.stages.all().order_by("order"):
            tasks = queryset.filter(stage=stage).order_by("kanban_order", "-created_at")

            columns.append(
                {
                    "id": str(stage.id),
                    "name": stage.name,
                    "order": stage.order,
                    "color": stage.color,
                    "stage_type": stage.stage_type,
                    "wip_limit": stage.wip_limit,
                    "maps_to_status": stage.maps_to_status,
                    "is_status_column": False,
                    "task_count": tasks.count(),
                    "tasks": TaskKanbanCardSerializer(
                        tasks[:100], many=True, context={"request": request}
                    ).data,
                }
            )

        return Response(
            {
                "mode": "pipeline",
                "pipeline": TaskPipelineListSerializer(pipeline).data,
                "columns": columns,
                "total_tasks": queryset.count(),
            }
        )


class TaskMoveView(APIView):
    """Move a task to a different stage/status and update order."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Tasks Kanban"],
        operation_id="task_move",
        request=TaskMoveSerializer,
        responses={
            200: inline_serializer(
                name="TaskMoveResponse",
                fields={
                    "error": serializers.BooleanField(),
                    "message": serializers.CharField(),
                    "task": TaskKanbanCardSerializer(),
                },
            )
        },
    )
    @transaction.atomic
    def patch(self, request, pk):
        """Move task to different column and/or position."""
        org = request.profile.org
        # Locked for the transaction: the move saves the whole row, so an
        # edit committing between this read and that save would be lost.
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk, org=org)

        # A move rewrites the task's status, stage and order, so it takes the
        # task's own access rule and nothing wider. This used to add a Django
        # superuser clause, which let a superuser who is a plain member of the
        # org move any task here that `TaskDetailView.patch` refuses them.
        assert_task_access(request.profile, task)

        serializer = TaskMoveSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": True, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data

        # Handle stage change
        if "stage_id" in data:
            if data["stage_id"]:
                # Same org, and a pipeline that still exists: a deleted
                # pipeline is gone from the picker and the board, so its
                # stages must not keep accepting tasks by id. Locked for the
                # transaction (the stage row only, not its pipeline), so
                # concurrent moves into the stage take turns: each counts it
                # only after the one before has committed, and two cannot both
                # take its last WIP slot.
                stage = get_object_or_404(
                    TaskStage.objects.select_for_update(of=("self",)),
                    pk=data["stage_id"],
                    org=org,
                    pipeline__is_active=True,
                )

                # A task already in a pipeline moves within that pipeline,
                # as a lead does. One in no stage may enter any pipeline,
                # which is how it gets onto a pipeline board at all.
                if task.stage_id and task.stage.pipeline_id != stage.pipeline_id:
                    return Response(
                        {
                            "error": True,
                            "errors": f"This task is in the {task.stage.pipeline.name} "
                            "pipeline. Move it to one of that pipeline's stages.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                # WIP limit. A reorder inside the task's own stage adds
                # nothing to it, so it is never refused, even on a stage
                # already over a lowered limit.
                if stage.wip_limit and stage.pk != task.stage_id:
                    current_count = stage.tasks.exclude(pk=task.pk).count()
                    if current_count >= stage.wip_limit:
                        return Response(
                            {
                                "error": f"Stage '{stage.name}' has reached its WIP limit of {stage.wip_limit}"
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                task.stage = stage

                # Auto-update status if stage has maps_to_status
                if stage.maps_to_status:
                    task.status = stage.maps_to_status
            else:
                task.stage = None

        # Handle status change (for status-based kanban)
        if "status" in data:
            task.status = data["status"]

        # Calculate new order
        # `task.stage`/`task.status` are already the destination by this
        # point, so the column queryset describes where the card is landing.
        task.kanban_order = place_in_column(
            self._column_qs(task, org),
            above_id=data.get("above_task_id"),
            below_id=data.get("below_task_id"),
            explicit=data.get("kanban_order"),
            exclude_pk=task.pk,
        )

        # `Task.save()` runs `full_clean()`, which refuses, for one, a stage
        # whose free-text `maps_to_status` is not a task status. PATCH answers
        # that refusal 400 with the model's own errors; so does the move.
        try:
            task.save()
        except DjangoValidationError as exc:
            return Response(
                {"error": True, "errors": _model_errors(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "error": False,
                "message": "Task moved successfully",
                "task": TaskKanbanCardSerializer(
                    task, context={"request": request}
                ).data,
            }
        )

    def _column_qs(self, task, org):
        """The destination column, as a queryset.

        A board runs in one of two modes. With a pipeline, a column is a stage;
        without one, it is a status bucket among the rows that have no stage.
        Narrowing to the destination here is what lets
        ``common.kanban.place_in_column`` resolve the neighbour hints inside
        the column and ignore an id naming a card somewhere else.
        """
        if task.stage:
            return Task.objects.filter(org=org, stage=task.stage)
        return Task.objects.filter(org=org, status=task.status, stage__isnull=True)


class TaskPipelineListCreateView(APIView):
    """List and create task pipelines."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Task Pipelines"],
        operation_id="tasks_pipelines_list",
        responses={
            200: inline_serializer(
                name="TaskPipelineListResponse",
                fields={"pipelines": TaskPipelineListSerializer(many=True)},
            )
        },
    )
    def get(self, request):
        """List all pipelines for the organization."""
        org = request.profile.org
        pipelines = TaskPipelineListSerializer.with_counts(
            TaskPipeline.objects.filter(org=org, is_active=True), request.profile
        )
        serializer = TaskPipelineListSerializer(pipelines, many=True)
        return Response({"pipelines": serializer.data})

    @extend_schema(
        tags=["Task Pipelines"],
        request=TaskPipelineSerializer,
        responses={201: TaskPipelineSerializer},
    )
    @transaction.atomic
    def post(self, request):
        """Create a new pipeline."""
        org = request.profile.org

        # Only admins can create pipelines
        if not may_configure(request.profile):
            return Response(
                {"error": "Only admins can create pipelines"},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = TaskPipelineSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": True, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        make_only_default(TaskPipeline, org, serializer.validated_data)
        pipeline = serializer.save(org=org, created_by=request.user)

        # Create default stages if requested
        if request.data.get("create_default_stages", True):
            default_stages = [
                {
                    "name": "To Do",
                    "order": 1,
                    "color": "#3B82F6",
                    "stage_type": "open",
                    "maps_to_status": "New",
                },
                {
                    "name": "In Progress",
                    "order": 2,
                    "color": "#F59E0B",
                    "stage_type": "in_progress",
                    "maps_to_status": "In Progress",
                },
                {
                    "name": "Review",
                    "order": 3,
                    "color": "#8B5CF6",
                    "stage_type": "in_progress",
                    "maps_to_status": "In Progress",
                },
                {
                    "name": "Done",
                    "order": 4,
                    "color": "#22C55E",
                    "stage_type": "completed",
                    "maps_to_status": "Completed",
                },
            ]
            for stage_data in default_stages:
                TaskStage.objects.create(pipeline=pipeline, org=org, **stage_data)

        return Response(
            TaskPipelineSerializer(pipeline, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class TaskPipelineDetailView(APIView):
    """Retrieve, update, delete a pipeline."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    def get_object(self, pk, org):
        # A deleted pipeline is gone from the list and the board, so it is
        # gone here too, the same 404 as an id that does not exist, rather
        # than readable and editable by id.
        return get_object_or_404(TaskPipeline, pk=pk, org=org, is_active=True)

    @extend_schema(tags=["Task Pipelines"], responses={200: TaskPipelineSerializer})
    def get(self, request, pk):
        """Get pipeline details with all stages."""
        pipeline = self.get_object(pk, request.profile.org)
        return Response(
            TaskPipelineSerializer(pipeline, context={"request": request}).data
        )

    @extend_schema(
        tags=["Task Pipelines"],
        request=TaskPipelineSerializer(partial=True),
        responses={200: TaskPipelineSerializer},
    )
    @transaction.atomic
    def put(self, request, pk):
        """Update pipeline."""
        if not may_configure(request.profile):
            return Response(
                {"error": "Permission denied"}, status=status.HTTP_403_FORBIDDEN
            )

        pipeline = lock_pipeline(TaskPipeline, request.profile.org, pk)
        serializer = TaskPipelineSerializer(pipeline, data=request.data, partial=True)

        if not serializer.is_valid():
            return Response(
                {"error": True, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        make_only_default(
            TaskPipeline,
            request.profile.org,
            serializer.validated_data,
            keep_pk=pipeline.pk,
        )
        pipeline = serializer.save(updated_by=request.user)
        return Response(
            TaskPipelineSerializer(pipeline, context={"request": request}).data
        )

    @extend_schema(tags=["Task Pipelines"], responses={204: None})
    @transaction.atomic
    def delete(self, request, pk):
        """Delete pipeline (soft delete by setting is_active=False)."""
        if not may_configure(request.profile):
            return Response(
                {"error": "Permission denied"}, status=status.HTTP_403_FORBIDDEN
            )

        pipeline = lock_pipeline(TaskPipeline, request.profile.org, pk)

        # Check if pipeline has tasks
        task_count = Task.objects.filter(stage__pipeline=pipeline).count()
        if task_count > 0:
            return Response(
                {
                    "error": f"Cannot delete pipeline with {task_count} tasks. Move tasks first."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # A deleted pipeline cannot keep the org's one default slot.
        pipeline.is_active = False
        pipeline.is_default = False
        pipeline.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TaskStageCreateView(APIView):
    """Create a stage in a pipeline."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Task Stages"],
        request=TaskStageSerializer,
        responses={201: TaskStageSerializer},
    )
    def post(self, request, pipeline_pk):
        """Add a new stage to pipeline."""
        if not may_configure(request.profile):
            return Response(
                {"error": "Permission denied"}, status=status.HTTP_403_FORBIDDEN
            )

        org = request.profile.org
        pipeline = get_object_or_404(
            TaskPipeline, pk=pipeline_pk, org=org, is_active=True
        )

        serializer = TaskStageSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": True, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        stage = serializer.save(pipeline=pipeline, org=org, created_by=request.user)
        return Response(
            TaskStageSerializer(stage, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class TaskStageDetailView(APIView):
    """Update or delete a stage."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Task Stages"],
        request=TaskStageSerializer(partial=True),
        responses={200: TaskStageSerializer},
    )
    def put(self, request, pk):
        """Update stage."""
        if not may_configure(request.profile):
            return Response(
                {"error": "Permission denied"}, status=status.HTTP_403_FORBIDDEN
            )

        stage = get_object_or_404(
            TaskStage, pk=pk, org=request.profile.org, pipeline__is_active=True
        )
        serializer = TaskStageSerializer(stage, data=request.data, partial=True)

        if not serializer.is_valid():
            return Response(
                {"error": True, "errors": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        stage = serializer.save(updated_by=request.user)
        return Response(TaskStageSerializer(stage, context={"request": request}).data)

    @extend_schema(tags=["Task Stages"], responses={204: None})
    def delete(self, request, pk):
        """Delete stage."""
        if not may_configure(request.profile):
            return Response(
                {"error": "Permission denied"}, status=status.HTTP_403_FORBIDDEN
            )

        stage = get_object_or_404(
            TaskStage, pk=pk, org=request.profile.org, pipeline__is_active=True
        )

        # Check if stage has tasks
        task_count = stage.tasks.count()
        if task_count > 0:
            return Response(
                {
                    "error": f"Cannot delete stage with {task_count} tasks. Move tasks first."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        stage.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TaskStageReorderSerializer(serializers.Serializer):
    stage_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class TaskStageReorderView(APIView):
    """Bulk reorder stages in a pipeline."""

    permission_classes = (IsAuthenticated, HasOrgContext)

    @extend_schema(
        tags=["Task Stages"],
        request=TaskStageReorderSerializer,
        responses={
            200: inline_serializer(
                name="TaskStageReorderResponse",
                fields={"message": serializers.CharField()},
            )
        },
    )
    @transaction.atomic
    def post(self, request, pipeline_pk):
        """Reorder stages by providing ordered list of stage IDs."""
        if not may_configure(request.profile):
            return Response(
                {"error": "Permission denied"}, status=status.HTTP_403_FORBIDDEN
            )

        org = request.profile.org
        pipeline = get_object_or_404(
            TaskPipeline, pk=pipeline_pk, org=org, is_active=True
        )

        body = TaskStageReorderSerializer(data=request.data)
        if not body.is_valid():
            return Response(
                {"error": True, "errors": body.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        stage_ids = body.validated_data["stage_ids"]

        # Exactly this pipeline's stages, each once. A partial list left the
        # stages it omitted on their old numbers, colliding with the new ones,
        # and a repeated id took two positions.
        current = set(pipeline.stages.values_list("id", flat=True))
        if len(stage_ids) != len(set(stage_ids)) or set(stage_ids) != current:
            return Response(
                {
                    "error": "Send every stage of this pipeline exactly once, "
                    "in the new order."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        for order, stage_id in enumerate(stage_ids):
            pipeline.stages.filter(id=stage_id).update(order=order)

        return Response({"message": "Stages reordered successfully"})
