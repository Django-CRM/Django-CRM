"""Every help center address, and every typed inbound address, has one owner.

Walks the orgs oldest first: `inbound_mailbox` is under FORCE ROW LEVEL
SECURITY, so it is read one org at a time, as in 0049.
"""

import hashlib

import django.db.models.deletion
from django.db import migrations, models


def claim(apps, schema_editor):
    connection = schema_editor.connection

    def set_context(value):
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('app.current_org', %s, false)", [value]
                )

    Org = apps.get_model("common", "Org")
    Address = apps.get_model("common", "HelpCenterAddress")
    Token = apps.get_model("common", "PortalAccessToken")
    Mailbox = apps.get_model("cases", "InboundMailbox")

    Address.objects.bulk_create(
        Address(slug=slug.lower(), org_id=pk)
        for pk, slug in Org.objects.exclude(help_center_slug=None).values_list(
            "pk", "help_center_slug"
        )
    )
    typed = []
    try:
        for org_id in list(Org.objects.values_list("pk", flat=True)):
            set_context(str(org_id))
            typed += Mailbox.objects.filter(
                org_id=org_id, is_generated=False
            ).values_list("created_at", "pk", "org_id", "address")
    finally:
        set_context("")
    for _, pk, org_id, address in sorted(typed, key=lambda row: row[0]):
        # `cases.inbound.generated.lookup_token`
        key = "inbound-address:" + address.strip().lower()
        Token.objects.get_or_create(
            token_hash=hashlib.sha256(key.encode()).hexdigest(),
            defaults={
                "org_id": org_id,
                "resource_type": "inbound_mailbox",
                "resource_id": pk,
            },
        )


class Migration(migrations.Migration):
    dependencies = [
        ("common", "0088_microsoft_identity"),
        ("cases", "0042_personal_email_log"),
    ]

    operations = [
        migrations.CreateModel(
            name="HelpCenterAddress",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("slug", models.CharField(max_length=50, unique=True)),
                (
                    "org",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to="common.org",
                    ),
                ),
            ],
            options={"db_table": "help_center_address"},
        ),
        migrations.RunPython(claim, migrations.RunPython.noop),
    ]
