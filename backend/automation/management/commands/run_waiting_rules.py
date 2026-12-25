from django.core.management.base import BaseCommand

from automation.tasks import run_waiting_rules


class Command(BaseCommand):
    help = "Run the automation rules whose wait is over, for a server without beat"

    def handle(self, *args, **options):
        self.stdout.write(f"{run_waiting_rules()} rule(s) run")
