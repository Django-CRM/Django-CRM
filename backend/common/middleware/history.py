from common import history


class HistoryMiddleware:
    """Write the change history of a request once its view has returned."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        history.flush()
        return response
