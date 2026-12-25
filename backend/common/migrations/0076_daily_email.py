from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("common", "0075_account_deletion")]

    # Added off, then the default is turned on: nobody who was here before the
    # morning email starts getting it unasked.
    operations = [
        migrations.AddField(
            model_name="profile",
            name="daily_email",
            field=models.BooleanField(default=False, db_default=False),
        ),
        migrations.AlterField(
            model_name="profile",
            name="daily_email",
            field=models.BooleanField(default=True, db_default=True),
        ),
        migrations.AddField(
            model_name="profile",
            name="daily_email_sent_on",
            field=models.DateField(blank=True, editable=False, null=True),
        ),
    ]
