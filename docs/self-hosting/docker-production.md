# Production with Docker

New in 1.45.0. `docker/production/` runs the whole of BottleCRM on one server from published
images: the web app, the API under Gunicorn, the background worker, the scheduler, PostgreSQL,
Redis, and Caddy, which gets and renews the HTTPS certificates for you.

## What you need

- A Linux server (x86-64) with ports 80 and 443 open, and Docker Engine with the Compose plugin,
  version 2.24 or later. Check with `docker compose version`.
- Two DNS names pointing at the server, one for the app and one for the API, for example
  `crm.example.com` and `api.crm.example.com`. The mobile app, web forms and calendar feeds use
  the second one.
- An SMTP account, or a Google OAuth client. People sign in with an emailed link or with Google,
  and there are no passwords, so nobody can sign in until one of the two works.

## Install

```bash
git clone --depth 1 https://github.com/django-crm/Django-CRM.git
cd Django-CRM/docker/production
./create-env.sh crm.example.com api.crm.example.com
```

`create-env.sh` writes `.env` with the two names and freshly generated secrets, readable only by
you. Open `.env` and fill in the email settings (or the Google ones, see
[Google OAuth](google-oauth.md)), then start it:

```bash
docker compose up -d --wait
```

The first start takes a few minutes because it creates the whole database. When the command
returns without an error, every service has passed its health check. Open `https://crm.example.com`,
sign in with your email address and create your organization.

Anyone who can reach the app can sign in and create an organization of their own. They cannot see
yours. If the CRM is only for your team, limit who can reach it with a VPN or a firewall.

## Settings

Any setting from the [environment variable reference](../reference/environment-variables.md) can go
in `.env`, except the few that `docker-compose.yml` fixes itself, such as `DEBUG` and the database
address. Run `docker compose up -d --wait` again after a change.

| Variable | Default | What it does |
|---|---|---|
| `BOTTLECRM_VERSION` | `latest` | The release to run, for both the API and the web app. |
| `WEB_CONCURRENCY` | `2` | Gunicorn worker processes. |
| `GUNICORN_THREADS` | `4` | Threads in each of them. |
| `CELERY_CONCURRENCY` | `2` | Background jobs that run at once. |

Leave `ENV_TYPE` unset. `prod` is for the hosted service and needs AWS and Sentry accounts.

## Upgrade

Take a backup first. Then:

```bash
git pull
docker compose pull
docker compose up -d --wait
```

The API applies database migrations when it starts. If you set `BOTTLECRM_VERSION`, change it
before you pull.

## Back up and restore

Two things hold your data: the database, and the `media` volume with uploaded files. Keep a copy of
`.env` with them, since the secrets cannot be generated again.

```bash
docker compose exec -T db pg_dump -U postgres -Fc crm_db > crm.dump
docker compose exec -T backend tar -cf - -C /app/media . > media.tar
```

To restore onto a new server, put the saved `.env` in `docker/production`, then load the database
before anything else starts:

```bash
docker compose up -d --wait db
docker compose exec -T db pg_restore -U postgres -d crm_db --clean --if-exists < crm.dump
docker compose up -d --wait
docker compose exec -T backend tar -xf - -C /app/media < media.tar
```

`docker compose down` keeps your data. `docker compose down -v` deletes it.

## When something is wrong

- `docker compose ps` shows which service is unhealthy, and `docker compose logs backend` (or any
  other service name) shows why.
- No HTTPS certificate: check that both DNS names point at the server and that port 80 is reachable
  from the internet, then read `docker compose logs caddy`.
- No sign-in email: read `docker compose logs celery-worker`. If the message is printed there, email
  is not set up in `.env` yet.

## Behind your own proxy

If something else already uses ports 80 and 443, remove the `caddy` service and publish
`backend` (8000) and `frontend` (3000) on `127.0.0.1` for your proxy to reach. The proxy has to
pass the original `Host`, and set `X-Forwarded-Proto` and `X-Forwarded-For` itself rather than pass
on what a visitor sent, because the API and the web app trust them.
