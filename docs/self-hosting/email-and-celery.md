# Email and Celery

BottleCRM sends email (welcome messages, magic-link sign-in, comment mentions) and runs background
and scheduled work (recurring invoices, SLA scanning, token cleanup) through Django's email
framework and Celery, respectively. This page covers how to configure both and the one rule every
background task that touches tenant data has to follow.

## Email backend

`backend/crm/settings.py` builds `MAILERS["default"]` from `EMAIL_BACKEND`, which defaults to
`django.core.mail.backends.console.EmailBackend`: outbound mail is printed to the process's stdout
rather than delivered anywhere. `.env.example` sets `EMAIL_BACKEND` to that console backend
explicitly; `.env.docker` doesn't set `EMAIL_BACKEND` at all (only a comment noting the console
backend is what's active for local development), so it relies on the same default rather than
setting it. To send real email, set `EMAIL_BACKEND` to a working Django email backend: SMTP (see
[SMTP and Mailtrap](#smtp-and-mailtrap) below) or `django_ses.SESBackend` (see
[Amazon SES](#amazon-ses)); `django_ses` is always in `INSTALLED_APPS`, so the package is available
regardless of which backend you choose.

There is a second, coarser way the backend gets set to SES: if you set `ENV_TYPE=prod`,
`backend/crm/server_settings.py` is imported and hardcodes
`MAILERS = {"default": {"BACKEND": "django_ses.SESBackend"}}` unconditionally, overriding whatever
`EMAIL_BACKEND` you set directly. `ENV_TYPE=prod` also requires `AWS_BUCKET_NAME`,
`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SES_REGION_NAME`, `AWS_SES_REGION_ENDPOINT` and
`SENTRY_DSN` to already be set (a plain `KeyError` at import time if any is missing) and hardcodes
`SESSION_COOKIE_DOMAIN = ".bottlecrm.io"`. See
[Production deployment](production-deploy.md#static-files) for the full consequences. If you only
want SES for email and don't want the S3/Sentry/cookie-domain side effects that come with
`ENV_TYPE=prod`, set `EMAIL_BACKEND=django_ses.SESBackend` directly instead and leave `ENV_TYPE=dev`.

`DEFAULT_FROM_EMAIL` (default `noreply@localhost`) is the sender address used on every outbound
message; `ADMIN_EMAIL` (default `admin@localhost`) is separate and is what
`manage.py create_default_admin` uses for the seeded admin account, not a mail setting.

## SMTP and Mailtrap

Set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` to send through any SMTP server.
`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`,
`EMAIL_USE_SSL` and `EMAIL_TIMEOUT` are read into `MAILERS["default"]["OPTIONS"]`; `EMAIL_PORT` and
`EMAIL_TIMEOUT` are left out of `OPTIONS` entirely when unset rather than sent as `0`, so Django
picks the port itself: 465 with `EMAIL_USE_SSL`, 587 with `EMAIL_USE_TLS`, otherwise 25. An unset
or empty `EMAIL_HOST` means `localhost`, for a local relay. `ENV_TYPE=prod` still forces SES
regardless of these variables, as described above, so SMTP only takes effect with `ENV_TYPE=dev`
(the default). To run a production install on SMTP, leave `ENV_TYPE` unset and set `EMAIL_BACKEND`
directly, the same way as for SES without the `ENV_TYPE=prod` side effects.

Mailtrap is one SMTP provider among others; nothing in this codebase is Mailtrap-specific, this is
just a worked example with real host/port values.

### Mailtrap Email Sandbox (development and staging)

The Sandbox captures outbound mail in an inbox you view in the Mailtrap UI instead of delivering it
to the real recipient, which is useful for a shared dev or staging deployment where you don't want
test traffic reaching real customer addresses. From a Sandbox inbox's SMTP settings:

```bash
EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST="sandbox.smtp.mailtrap.io"
EMAIL_PORT=2525
EMAIL_HOST_USER="<inbox username>"
EMAIL_HOST_PASSWORD="<inbox password>"
EMAIL_USE_TLS=True
EMAIL_TIMEOUT=10
```

Once mail is landing in the inbox, its HTML Check and Spam Analysis tabs are worth running against
this project's email templates (welcome, magic-link, portal sign-in, case reply) since they render
across more email clients than a browser preview does. Use a separate Sandbox inbox per environment
(dev, staging, CI) rather than sharing one, or messages from one environment's run show up mixed
into another's.

### Mailtrap Email Sending (production)

Email Sending delivers to the real recipient and requires verifying the sending domain in the
Mailtrap dashboard first; set `DEFAULT_FROM_EMAIL` to an address on that verified domain, or the
provider will reject the send. Its SMTP settings:

```bash
EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST="live.smtp.mailtrap.io"
EMAIL_PORT=587
EMAIL_HOST_USER="api"
EMAIL_HOST_PASSWORD="<API token>"
EMAIL_USE_TLS=True
```

As with any SMTP provider, `send_welcome_email`, `send_magic_link_email` and `send_portal_login_email`
in `backend/common/tasks.py` log an SMTP failure rather than raising (see below), so check the
worker's logs rather than the API response if an expected email never arrives.

## Amazon SES

Once `MAILERS["default"]["BACKEND"]` resolves to `django_ses.SESBackend`, whichever of the two paths
above got you there; `crm/settings.py` reads `AWS_SES_REGION_NAME` (default `ap-south-1`) and
`AWS_SES_REGION_ENDPOINT` (default `email.{AWS_SES_REGION_NAME}.amazonaws.com`, computed from
whatever you set for the region). AWS credentials are read implicitly by `django-ses`/`boto3` from
`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` if you set them; if you don't, `boto3` falls back to
IAM role credentials, which is the intended path when running inside AWS (EC2/ECS instance role)
rather than with long-lived access keys in the environment.

The Celery tasks that actually send mail; `send_welcome_email`, `send_magic_link_email` and
`send_portal_login_email` in `backend/common/tasks.py`: catch `botocore.exceptions.ClientError` and
`OSError` (which covers `smtplib.SMTPException` and connection failures from the SMTP backend above)
around the `msg.send()` call and log the failure rather than letting the task raise, specifically
because a mail provider can reject a send (an unverified sender identity, a suppressed recipient
address, being outside the SES sandbox, bad SMTP credentials) in ways that are the provider's
problem, not a bug in the task. Check the worker's logs, not the Celery task result, if an expected
email never arrives.

## Addresses that get no email

From django-crm 1.79.0 every email is checked against a list before it goes out (`email_block`,
`backend/common/email_blocks.py`). The check is inside `EmailMessage.send`, so it covers every task.

| Reason | What is not sent | How an address gets there |
| --- | --- | --- |
| Bounced | Everything, from every organization | Amazon SES reports a permanent bounce. A full mailbox does not count |
| Marked as spam | Everything, from every organization | Amazon SES reports a complaint |
| Unsubscribed | That organization's payment reminders, surveys and account emails | The person uses the **Unsubscribe** link in one of them, and can undo it there |

Invoices, estimates, ticket replies and sign-in codes still reach somebody who unsubscribed. Sending
an invoice or estimate to an address that bounced answers with the reason instead, and a contact's
page shows it. The morning email has [its own switch](../features/morning-email.md).

An admin can choose **Try this address again** on the contact's page after a bounce (from
django-crm 1.80.0), once per address. If it bounces again it stays blocked, and a spam report cannot
be undone. SES keeps its own suppression list, so the key that sends email also needs
`ses:GetSuppressedDestination` and `ses:DeleteSuppressedDestination`.

To have SES report bounces and complaints:

1. Create an SNS topic.
2. Create an SES configuration set with an event destination that publishes **Bounces** and
   **Complaints** to that topic.
3. Set `AWS_SES_CONFIGURATION_SET` to the set's name and `EMAIL_EVENTS_TOPIC_ARN` to the topic's ARN,
   and restart the backend and the worker.
4. Subscribe `https://<your API>/api/public/email/events/` to the topic, protocol HTTPS. The backend
   confirms it. It accepts only messages Amazon signed, from that one topic.

With another mail provider, only unsubscribes are listed.

## Broker and result backend

`CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` both default to `redis://localhost:6379/0` in
`crm/settings.py`, and both `.env.example` and `.env.docker` leave them at that default (Docker
Compose's value points at the `redis` service hostname instead of `localhost`). Both need a reachable
Redis instance: `backend/crm/celery.py` constructs `Celery("crm")` and calls
`app.config_from_object("django.conf:settings", namespace="CELERY")`, so these two Django settings
are what Celery actually connects with; there's no separate Celery-specific config file.

## Running a worker

```bash
cd backend
uv run celery -A crm worker --loglevel=INFO
```

This process executes tasks queued by the API: sending the emails above, mention notifications,
team-membership propagation, and more. A separate `celery beat` process is required for anything on
a schedule: `backend/crm/celery.py` registers `app.conf.beat_schedule` with eighteen periodic
entries, including recurring-invoice generation and overdue/expired-estimate checks (daily),
outbound webhook retries and the [waiting-lead reminder](../features/lead-alerts.md#the-waiting-reminder)
(every minute), SLA breach scanning for cases (every 5 minutes),
stale-timer cleanup (every 30 minutes), retainer invoices (hourly, at 20 past: each project
retainer's month is drafted within the hour after the org's own midnight), the
[morning email](../features/morning-email.md) (hourly, at 5 past), and nightly cleanup of
read notifications, expired refresh-token records, webhook delivery logs, automation runs and
[accounts whose 30 days are over](../features/deleting-an-account.md):

```bash
cd backend
uv run celery -A crm beat --loglevel=INFO
```

Before beat is first started, or when restarting it after a long outage, run
[`advance_missed_recurring_invoices`](../reference/management-commands.md#advance_missed_recurring_invoices)
once (with `--dry-run` first) so recurring-invoice templates skip the periods missed while beat
was off instead of billing them one a night until they catch up.

Neither process is required for the API itself to answer requests, only for background and
scheduled work to actually run. A running `beat` keeps the schedule it started with, so restart it
after an upgrade that adds an entry, or the new job never fires. `docker-compose.yml` runs both as their own services,
`celery-worker` and `celery-beat`, alongside `backend`.

## RLS in background tasks

Celery workers never go through Django's request middleware, so nothing sets the PostgreSQL session
variable `app.current_org` for them the way `RequireOrgContext` does for an HTTP request. See
[PostgreSQL and RLS](postgresql-and-rls.md#verifying-isolation) for the full mechanism. Every task in
`backend/common/tasks.py` that queries an org-scoped table calls `set_rls_context(org_id)`, also
defined in that module, as its first line:

```python
from common.tasks import set_rls_context

@shared_task
def my_task(data_id, org_id):
    set_rls_context(org_id)  # required before any org-scoped query
    ...
```

Skip this and the task runs with whatever RLS context the worker's underlying database connection
happens to have, on a fresh connection, that's empty, which (per the fail-safe design described in
[PostgreSQL and RLS](postgresql-and-rls.md#why-rls)) means the query returns zero rows rather than
another org's rows, but it is still a bug: a task that's supposed to act on real data silently does
nothing. `flush_expired_refresh_tokens` is a legitimate case where no context is needed at all: it
operates on simplejwt's `OutstandingToken` table, which isn't in `ORG_SCOPED_TABLES` and carries no
`org_id` column, so there's no per-org filtering to get right in the first place.

`purge_read_notifications` is not the same kind of case, despite its own docstring's claim that "RLS
does not need a per-org context here." `notification` **is** in `ORG_SCOPED_TABLES`
(`backend/common/rls/__init__.py`) and gets the same `FORCE ROW LEVEL SECURITY` policy as every other
org-scoped table, and this task never calls `set_rls_context`. On the non-superuser database role
this project requires, it therefore runs with an empty RLS context, and its `DELETE` matches zero
rows, so instead of purging old read notifications across every org, it silently purges nothing at
all. This is exactly the failure mode described above, not an exception to it: a live bug in this
codebase's own scheduled task, worth knowing if you're relying on it to keep the `notification` table
from growing unbounded.
