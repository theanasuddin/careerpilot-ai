#!/usr/bin/env bash
# The whole suite in four parts at once, which takes a third of the time. Each part has a database of
# its own next to the one that TEST_DATABASE_URL names, and makes it when it isn't there.
set -uo pipefail
cd "$(dirname "$0")"

parts=4
url=${TEST_DATABASE_URL:?"Set it the way tests/conftest.py says."}
name=${url##*/}
server=${url%/*}
output=$(mktemp -d)
running=()

for ((part = 0; part < parts; part++)); do
  psql -q "${server/+asyncpg/}/postgres" -c "create database ${name}_$part" 2> /dev/null
  mapfile -t files < <(printf '%s\n' tests/test_*.py | awk "NR % $parts == $part")
  TEST_DATABASE_URL="${url}_$part" uv run pytest -q "$@" "${files[@]}" > "$output/$part" 2>&1 &
  running+=($!)
done

failed=0
for part in "${!running[@]}"; do
  wait "${running[$part]}" || failed=1
  cat "$output/$part"
done
exit $failed
