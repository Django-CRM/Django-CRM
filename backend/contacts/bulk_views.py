"""Bulk edit and bulk delete for contacts."""

from common.bulk import (
    BulkDeleteView,
    BulkFieldsSerializer,
    BulkUpdateView,
    bulk_delete_schema,
    bulk_update_schema,
)
from contacts.access import may_delete_contact, visible_contacts_qs
from contacts.updates import update_contact


class ContactBulkUpdateView(BulkUpdateView):
    visible = staticmethod(visible_contacts_qs)
    update = staticmethod(update_contact)

    @bulk_update_schema("contacts", "Contacts", BulkFieldsSerializer)
    def post(self, request):
        return super().post(request)


class ContactBulkDeleteView(BulkDeleteView):
    visible = staticmethod(visible_contacts_qs)
    may_delete = staticmethod(may_delete_contact)

    @bulk_delete_schema("contacts")
    def post(self, request):
        return super().post(request)
