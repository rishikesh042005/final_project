#!/usr/bin/env bash
set -o errexit

python backend/manage.py ensure_db_schema
python backend/manage.py migrate --noinput
python backend/manage.py refresh_stock_universe --if-empty || true
exec gunicorn config.wsgi:application --chdir backend --bind "0.0.0.0:${PORT:-8000}" --workers 2 --timeout 120
