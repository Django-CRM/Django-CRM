#!/usr/bin/env bash
# CI only: gives pytest a migrated PostgreSQL database to copy, so no job spends
# a minute replaying every migration. Uses the dump in $1 when the cache had one,
# otherwise builds the database from the migrations and writes that dump.
#
#   PG_CONTAINER=<id> [TEST_DB_OWNER=crm_ci] restore_test_database.sh <dump>
#
# Run pytest with TEST_DATABASE_COPY=ready afterwards (common/testing.py).
set -euo pipefail

dump="$1"
built="test_${DBNAME}"
copy="${built}_copy"
pg() { docker exec -i "$PG_CONTAINER" "$@"; }

if [ ! -s "$dump" ]; then
    uv run python -c "
import django
django.setup()
from django.db import connection
connection.creation.create_test_db(verbosity=0, autoclobber=True, serialize=False)
"
    pg pg_dump -U postgres -Fc "$built" > "$dump.partial"
    pg dropdb -U postgres "$built"
    mv "$dump.partial" "$dump"
fi

owner="${TEST_DB_OWNER:-postgres}"
pg createdb -U postgres -O "$owner" "$copy"
pg pg_restore -U postgres --exit-on-error --no-owner --role="$owner" -d "$copy" < "$dump"
