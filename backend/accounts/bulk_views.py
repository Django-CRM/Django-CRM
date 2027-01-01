"""Bulk edit, bulk delete and "select all" for accounts."""

from accounts import swagger_params
from accounts.access import may_delete_account, visible_accounts_qs
from accounts.updates import delete_account, update_account
from accounts.views import account_list_queryset
from common.bulk import (
    BulkDeleteView,
    BulkFieldsSerializer,
    BulkMatchingIdsView,
    BulkUpdateView,
    bulk_delete_schema,
    bulk_matching_ids_schema,
    bulk_update_schema,
)


class AccountBulkUpdateView(BulkUpdateView):
    visible = staticmethod(visible_accounts_qs)
    update = staticmethod(update_account)

    @bulk_update_schema("Accounts", "Accounts", BulkFieldsSerializer)
    def post(self, request):
        return super().post(request)


class AccountBulkDeleteView(BulkDeleteView):
    visible = staticmethod(visible_accounts_qs)
    may_delete = staticmethod(may_delete_account)

    def remove(self, record):
        return delete_account(record, self.request.profile)

    @bulk_delete_schema("Accounts")
    def post(self, request):
        return super().post(request)


class AccountBulkMatchingIdsView(BulkMatchingIdsView):
    matching = staticmethod(account_list_queryset)

    @bulk_matching_ids_schema("accounts", swagger_params.account_get_params)
    def get(self, request):
        return super().get(request)
