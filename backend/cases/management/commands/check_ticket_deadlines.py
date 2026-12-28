from django.core.management.base import BaseCommand

from cases.tasks import scan_for_breached_cases


class Command(BaseCommand):
    help = (
        "Warn about ticket deadlines that are close and escalate the ones missed, "
        "for a server without Celery beat"
    )

    def handle(self, *args, **options):
        self.stdout.write(f"{scan_for_breached_cases()} warning(s) and escalation(s)")
