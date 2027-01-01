#!/usr/bin/env bash
# No Supabase credentials, no existing DB, no production deployment.
set -euo pipefail
cd "$(dirname "$0")"
for command in docker psql python3; do
  command -v "$command" >/dev/null || { echo "Missing: $command. PostgreSQL tests NOT RUN." >&2; exit 2; }
done
# Docker chooses a unique name. Do not replace existing containers.
name="spaja-payment-test-$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
# Bind exclusively to loopback; port collision fails before any test.
docker run --rm -d --name "$name" -p 127.0.0.1:55432:5432 \
  -e POSTGRES_DB=spaja_payment_sandbox -e POSTGRES_PASSWORD=sandbox-only postgres:17 >/dev/null
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
ready=false
for _ in $(seq 1 45); do
  if docker exec "$name" pg_isready -U postgres -d spaja_payment_sandbox >/dev/null 2>&1; then ready=true; break; fi
  sleep 1
done
if [[ "$ready" != true ]]; then echo 'Disposable database not ready; tests NOT RUN.' >&2; exit 3; fi
SPAJA_PG_DISPOSABLE=YES python3 test_postgres.py
