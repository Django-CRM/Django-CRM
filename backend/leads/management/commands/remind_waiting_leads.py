from django.core.management.base import BaseCommand

from leads.tasks import remind_waiting_leads


class Command(BaseCommand):
    help = "Remind about leads waiting for a reply, for a server without Celery beat"

    def handle(self, *args, **options):
        self.stdout.write(f"{remind_waiting_leads()} lead(s) reminded about")
