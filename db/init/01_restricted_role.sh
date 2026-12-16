#!/bin/bash
# Same rights as a central_postgres project role: owns one schema, cannot create schemas or extensions.
set -euo pipefail
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -v pw="$APP_PASSWORD" <<'SQL'
CREATE ROLE skillatlas LOGIN PASSWORD :'pw';
ALTER ROLE skillatlas SET search_path = skillatlas, public;
CREATE DATABASE skillatlas;
CREATE DATABASE skillatlas_test;
SQL
for db in skillatlas skillatlas_test; do
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$db" <<SQL
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA skillatlas AUTHORIZATION skillatlas;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO skillatlas;
REVOKE ALL ON DATABASE $db FROM PUBLIC;
GRANT CONNECT ON DATABASE $db TO skillatlas;
SQL
done
