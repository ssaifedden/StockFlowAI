"""Opt-in pagination for list endpoints that some screens read whole.

With ``?page=`` or ``?page_size=`` the answer is ``{"count", "next", "previous", "results"}``;
without either it stays a plain list, so existing callers that expect an array keep working.
"""
from rest_framework.pagination import PageNumberPagination


class OptionalPageNumberPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 200

    def paginate_queryset(self, queryset, request, view=None):
        params = request.query_params
        if self.page_query_param not in params and self.page_size_query_param not in params:
            return None
        return super().paginate_queryset(queryset, request, view)
