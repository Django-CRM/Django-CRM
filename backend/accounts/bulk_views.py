"""Bulk edit and bulk delete for accounts."""

from accounts.access import may_delete_account, visible_accounts_qs
from accounts.updates import delete_account, update_account
from common.bulk import (
    BulkDeleteView,
    BulkFieldsSerializer,
    BulkUpdateView,
    bulk_delete_schema,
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
    remove = staticmethod(delete_account)

    @bulk_delete_schema("Accounts")
    def post(self, request):
        return super().post(request)
