#!/usr/bin/env bash
set -euo pipefail

export PGPASSWORD="${POSTGRES_PASSWORD}"
host="${POSTGRES_HOST:-postgres}"

until pg_isready -h "$host" -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null 2>&1; do
  sleep 1
done

warehouse_exists="$(psql -h "$host" -U "$POSTGRES_USER" -d postgres -tAc \
  "SELECT 1 FROM pg_database WHERE datname = 'knowurstars_warehouse'")"
if [[ "$warehouse_exists" != "1" ]]; then
  psql -h "$host" -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 \
    -c 'CREATE DATABASE knowurstars_warehouse'
fi

psql -h "$host" -U "$POSTGRES_USER" -d knowurstars_warehouse \
  -v ON_ERROR_STOP=1 -f /opt/warehouse/schema.sql
