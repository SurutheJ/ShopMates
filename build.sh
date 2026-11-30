#!/usr/bin/env bash
# Run by Render on every deploy. It never seeds demo data: the demo logins share a public password.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py createcachetable

# The free plan has no shell, so the first admin is made here from environment variables.
# It does nothing once that user exists.
if [ -n "${DJANGO_SUPERUSER_USERNAME:-}" ]; then
  python manage.py createsuperuser --no-input || echo "Admin user already exists."
fi
