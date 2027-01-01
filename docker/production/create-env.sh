#!/bin/sh
# Writes .env with the two addresses and freshly generated secrets.
set -e

if [ $# -ne 2 ]; then
    echo "Usage: ./create-env.sh <app address> <API address>" >&2
    echo "Example: ./create-env.sh crm.example.com api.crm.example.com" >&2
    exit 1
fi

for name in "$1" "$2"; do
    case "$name" in
        *[!A-Za-z0-9.-]* | "")
            echo "'$name' is not a plain host name. Leave out https:// and any path." >&2
            exit 1
            ;;
    esac
done
if [ "$1" = "$2" ]; then
    echo "The app and the API need two different addresses." >&2
    exit 1
fi

cd "$(dirname "$0")"
if [ -e .env ]; then
    echo ".env already exists. New secrets would lock you out of the existing" >&2
    echo "database, so it was left alone." >&2
    exit 1
fi

secret() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }

umask 077
cat > .env <<EOF
APP_DOMAIN=$1
API_DOMAIN=$2

# Generated. Keep a copy somewhere safe, with your database backups.
SECRET_KEY=$(secret)
RELAY_SECRET=$(secret)
DBPASSWORD=$(secret)
POSTGRES_PASSWORD=$(secret)

# Email. Until this is filled in, messages are printed in the worker's log.
# EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
# EMAIL_HOST=smtp.example.com
# EMAIL_PORT=587
# EMAIL_HOST_USER=
# EMAIL_HOST_PASSWORD=
# EMAIL_USE_TLS=True
# DEFAULT_FROM_EMAIL=crm@example.com

# Google sign-in (optional).
#
# Microsoft sign-in, web only (optional).
# MICROSOFT_CLIENT_ID=
# MICROSOFT_CLIENT_SECRET=
# GOOGLE_CLIENT_ID=
# GOOGLE_CLIENT_SECRET=

# Pin a release, for example 1.45.0. The default is the latest one.
# BOTTLECRM_VERSION=
EOF
echo "Wrote $(pwd)/.env. Next: docker compose up -d --wait"
