from django.core.management.base import BaseCommand, CommandError

from common.daily_email import send_due


class Command(BaseCommand):
    help = "Send the morning email to members whose organization's morning it is"

    def handle(self, *args, **options):
        sent, failed = send_due()
        self.stdout.write(f"{sent} email(s) sent, {failed} failed")
        if failed:
            raise CommandError("Some emails were not sent; see the log.")
