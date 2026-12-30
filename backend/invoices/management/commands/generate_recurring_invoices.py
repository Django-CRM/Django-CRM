from django.core.management.base import BaseCommand

from invoices.tasks import generate_recurring_invoices


class Command(BaseCommand):
    help = "Create the recurring invoices due today, for a server without Celery beat"

    def handle(self, *args, **options):
        self.stdout.write(f"{generate_recurring_invoices()} invoices created")
