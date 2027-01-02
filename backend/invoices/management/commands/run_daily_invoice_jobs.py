from django.core.management.base import BaseCommand

from invoices.tasks import (
    check_expired_estimates,
    check_overdue_invoices,
    process_payment_reminders,
)


class Command(BaseCommand):
    help = (
        "Mark overdue invoices and expired estimates and send the payment "
        "reminders due today, for a server without Celery beat"
    )

    def handle(self, *args, **options):
        self.stdout.write(
            f"{check_overdue_invoices()} invoice(s) marked overdue, "
            f"{check_expired_estimates()} estimate(s) marked expired, "
            f"{process_payment_reminders()} reminder(s) queued"
        )
