from django.apps import AppConfig


class CommonConfig(AppConfig):
    name = "common"

    def ready(self):
        import common.signals  # noqa: F401  # pylint: disable=unused-import
        from common import history
        from common.app_members import install_mail_guard

        install_mail_guard()
        history.connect()
