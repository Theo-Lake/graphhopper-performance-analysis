#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."   

RUNS="${1:-3}"
PID=""
trap 'if [[ -n "$PID" ]]; then kill "$PID" 2>/dev/null || true; fi' EXIT
mkdir -p logs artifact2/results

if lsof -nP -iTCP:8989 -sTCP:LISTEN > /dev/null; then
  echo "Stop the GraphHopper server that's already running first" >&2
  exit 1
fi

run_gh() {   # usage: run_gh <version> <import|server>
  local jar="artifact2/graphhopper-$1.jar"
  if [[ "$1" == baseline ]]; then
    jar="graphhopper/web/target/graphhopper-web-12.0-SNAPSHOT.jar"
  fi
  exec java -Xmx4g \
    -Ddw.graphhopper.datareader.file=data/sachsen-260101.osm.pbf \
    -Ddw.graphhopper.graph.location="graph-cache-$1" \
    -jar "$jar" "$2" config.yml
}

for v in baseline 1 2 3; do
  if [[ ! -d "graph-cache-$v" ]]; then
    echo "Importing map for $v"
    (run_gh "$v" import) > "logs/import_$v.log" 2>&1
  fi
done

for ((run = 1; run <= RUNS; run++)); do
  for v in baseline 1 2 3; do
    out="results/${v}_run${run}.csv"
    if [[ -f "artifact2/$out" ]]; then continue; fi  

    echo "=== Version $v, run $run of $RUNS ==="
    run_gh "$v" server > "logs/server_${v}_run${run}.log" 2>&1 &
    PID=$!

    until curl -sf http://localhost:8989/health > /dev/null; do
      kill -0 "$PID" || { echo "Server failed, see logs/" >&2; exit 1; }
      sleep 1
    done

    ./artifact2/execute.sh load results/partial.csv
    mv artifact2/results/partial.csv "artifact2/$out"

    kill "$PID"
    wait "$PID" || true
    PID=""
  done
done
echo "All done"