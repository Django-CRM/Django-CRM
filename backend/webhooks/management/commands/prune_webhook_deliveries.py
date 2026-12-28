from django.core.management.base import BaseCommand

from webhooks.tasks import RETENTION_DAYS, prune_webhook_deliveries


class Command(BaseCommand):
    help = (
        f"Delete webhook deliveries older than {RETENTION_DAYS} days, "
        "for a server without Celery beat"
    )

    def handle(self, *args, **options):
        self.stdout.write(f"{prune_webhook_deliveries()} webhook deliveries deleted")
