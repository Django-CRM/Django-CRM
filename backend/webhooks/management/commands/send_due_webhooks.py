from django.core.management.base import BaseCommand

from webhooks.tasks import dispatch_due_deliveries


class Command(BaseCommand):
    help = "Queue the webhook deliveries due a retry, for a server without Celery beat"

    def handle(self, *args, **options):
        self.stdout.write(f"{dispatch_due_deliveries()} webhook deliveries queued")
