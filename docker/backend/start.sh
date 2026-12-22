#!/bin/sh
# Start command of the published backend image. Celery containers run the same
# image with their own command.
set -e

python manage.py migrate --noinput

# Gunicorn reads WEB_CONCURRENCY itself. Peak database connections are
# workers x threads. /dev/shm keeps its heartbeat file off a slow disk.
exec gunicorn crm.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${WEB_CONCURRENCY:-2}" \
    --threads "${GUNICORN_THREADS:-4}" \
    --timeout 60 \
    --worker-tmp-dir /dev/shm \
    --no-control-socket \
    --access-logfile -
