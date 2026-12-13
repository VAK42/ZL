#!/bin/bash
set -e
dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$dir/.."
if [ ! -f server/.env ]; then
  echo "Missing server/.env File In $(pwd)"
  exit 1
fi
set -a
. ./server/.env
set +a
http="${HTTP:-8080}"
https="${HTTPS:-8443}"
dbURL="$(printf '%s' "${databaseURL:-}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
if [ -z "$dbURL" ]; then
  echo "Missing databaseURL In .env!"
  exit 1
fi
if docker ps --format '{{.Names}}' | grep -qx 'postgres'; then
  pgUser="$(docker exec postgres printenv POSTGRES_USER 2>/dev/null || true)"
  pgUser="${pgUser:-postgres}"
  if ! dbExists="$(docker exec postgres psql -U "$pgUser" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = 'zalo'" 2>&1)"; then
    echo "PSQL Service Error In 'postgres' Container: $dbExists"
    exit 1
  fi
  if [ "$dbExists" != "1" ]; then
    echo "Creating Zalo Database In 'postgres' Container..."
    docker exec postgres psql -U "$pgUser" -d postgres -c "CREATE DATABASE zalo;"
  fi
elif docker ps -a --format '{{.Names}}' | grep -qx 'postgres'; then
  echo "Container 'postgres' Not Running!"
  exit 1
elif command -v psql >/dev/null 2>&1; then
  if ! psql "$dbURL" -c "SELECT 1;" >/dev/null 2>&1; then
    maintURL="${dbURL%/*}/postgres"
    if ! dbExists="$(psql "$maintURL" -tAc "SELECT 1 FROM pg_database WHERE datname = 'zalo'" 2>&1)"; then
      echo "PSQL Service Unreachable Or Invalid databaseURL: $dbExists"
      exit 1
    fi
    if [ "$dbExists" != "1" ]; then
      echo "Creating Zalo Database In PSQL..."
      psql "$maintURL" -c "CREATE DATABASE zalo;"
    fi
    if ! psql "$dbURL" -c "SELECT 1;" >/dev/null 2>&1; then
      echo "Cannot Connect Using databaseURL!"
      exit 1
    fi
  fi
else
  echo "Missing Running 'postgres' Container & psql Client!"
  exit 1
fi
if command -v ufw >/dev/null 2>&1; then
  ufw allow "${http}/tcp" >/dev/null 2>&1 || true
  ufw allow "${https}/tcp" >/dev/null 2>&1 || true
fi
DOCKER_BUILDKIT=1 COMPOSE_DOCKER_CLI_BUILD=1 docker compose build
docker compose up -d --remove-orphans
docker compose restart znginx
if docker ps --format '{{.Names}}' | grep -qx 'nginx'; then
  docker restart nginx
elif command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files --type=service --no-legend 2>/dev/null | grep -q '^nginx\.service'; then
  if systemctl is-active --quiet nginx || systemctl is-enabled --quiet nginx; then
    systemctl restart nginx || sudo systemctl restart nginx
  fi
fi
docker compose ps