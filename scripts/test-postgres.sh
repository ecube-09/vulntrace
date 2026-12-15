#!/bin/sh
# Run from the repository root with PostgreSQL server binaries on PATH.
set -eu
work=$(mktemp -d "${TMPDIR:-/tmp}/vtpg.XXXXXX")
trap 'if [ -f "$work/data/postmaster.pid" ]; then pg_ctl -D "$work/data" -m fast -w stop; fi; rm -rf "$work"' EXIT
initdb -D "$work/data" -U vt --no-locale -E UTF8 >/dev/null
pg_ctl -D "$work/data" -l "$work/server.log" \
    -o "-c listen_addresses='' -k '$work'" -w start
export VULNTRACE_TEST_DATABASE_URL="postgresql+psycopg://vt@/postgres?host=$work"
uv run --locked pytest "$@"
