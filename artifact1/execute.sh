#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")"

TEST="${1:?usage: ./execute.sh load|stress [out.csv]}"
OUT="${2:-$TEST.csv}"
BASE_URL="${BASE_URL:-http://localhost:8989}"

if ! curl -sf "$BASE_URL/health" > /dev/null; then
  echo "Server not reachable at $BASE_URL" >&2
  exit 1
fi

k6 run -e BASE_URL="$BASE_URL" --out csv="$OUT" "${TEST}test.js"

# RUN ./execute.sh load/stress [out.csv] 