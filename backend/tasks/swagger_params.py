"""Schema-only parameter lists for drf-spectacular.

The ``org`` header parameter that used to lead every list here is gone; see
``common/swagger_params.py`` for why.
"""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter

organization_params = []

task_list_get_params = [
    OpenApiParameter("title", OpenApiTypes.STR, OpenApiParameter.QUERY),
    OpenApiParameter("status", OpenApiTypes.STR, OpenApiParameter.QUERY),
    OpenApiParameter("priority", OpenApiTypes.STR, OpenApiParameter.QUERY),
    OpenApiParameter(
        "subtasks",
        OpenApiTypes.STR,
        OpenApiParameter.QUERY,
        enum=["all"],
        description="`all` lists every subtask as its own row. Without it a "
        "subtask is left out where its main task is listed, unless a due date "
        "filter is set.",
    ),
]

task_delete_params = [
    OpenApiParameter(
        "subtasks",
        OpenApiTypes.STR,
        OpenApiParameter.QUERY,
        enum=["keep", "delete"],
        description="What happens to its subtasks: `keep` (the default) leaves "
        "them as tasks of their own.",
    ),
]
