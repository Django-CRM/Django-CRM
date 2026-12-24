from django.core.management.base import BaseCommand, CommandError

from common.account_deletion import purge_due


class Command(BaseCommand):
    help = "Delete for good the accounts deactivated by their owners 30 days ago"

    def handle(self, *args, **options):
        deleted, failed = purge_due()
        self.stdout.write(f"{deleted} account(s) deleted, {failed} failed")
        if failed:
            raise CommandError("Some accounts were not deleted; see the log.")
