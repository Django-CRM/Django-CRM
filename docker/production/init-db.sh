#!/bin/sh
# Runs once, when the database volume is empty. Creates the role the app
# connects as. It must not be a superuser: PostgreSQL skips row-level security
# for those, and with it the isolation between organizations.
set -e

psql -v ON_ERROR_STOP=1 -v password="$DBPASSWORD" \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE crm_user WITH LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD :'password';
GRANT ALL PRIVILEGES ON DATABASE crm_db TO crm_user;
GRANT ALL ON SCHEMA public TO crm_user;
SQL
