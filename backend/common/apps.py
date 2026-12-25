from django.apps import AppConfig


class CommonConfig(AppConfig):
    name = "common"

    def ready(self):
        import common.signals  # noqa: F401  # pylint: disable=unused-import
        from common import calculated, history
        from common.app_members import install_mail_guard

        install_mail_guard()
        # First, so everything else that watches a save sees the results.
        calculated.connect()
        history.connect()
