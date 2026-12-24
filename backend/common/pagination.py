from rest_framework.pagination import LimitOffsetPagination

MAX_PAGE_SIZE = 1000


class CappedLimitOffsetPagination(LimitOffsetPagination):
    """The list envelope every view uses, with a ceiling on ``limit``.

    1000 is the most the web and phone ask for. A larger ``limit`` is clamped,
    not refused, so the response shape is unchanged.
    """

    max_limit = MAX_PAGE_SIZE

    def next_offset(self, page):
        """Where the page after ``page`` starts: None after the last one, 0 for
        an empty page. Counted from the page itself rather than from ids, which
        are random, so it holds for any order."""
        if not page:
            return 0
        following = self.offset + len(page)
        return None if following >= self.count else following
