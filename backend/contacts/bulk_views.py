"""Bulk edit, bulk delete and "select all" for contacts."""

from common.bulk import (
    BulkDeleteView,
    BulkFieldsSerializer,
    BulkMatchingIdsView,
    BulkUpdateView,
    bulk_delete_schema,
    bulk_matching_ids_schema,
    bulk_update_schema,
)
from contacts import swagger_params
from contacts.access import may_delete_contact, visible_contacts_qs
from contacts.updates import update_contact
from contacts.views import contact_list_queryset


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


class ContactBulkMatchingIdsView(BulkMatchingIdsView):
    @staticmethod
    def matching(profile, params):
        _either, listed = contact_list_queryset(profile, params)
        return listed

    @bulk_matching_ids_schema("contacts", swagger_params.contact_list_get_params)
    def get(self, request):
        return super().get(request)
