#!/usr/bin/env bash
# Part 1: experiments on the baseline to choose the traced classes (exp1-exp5)
# Part 2: final runs of baseline and jar 1 with the chosen classes (exp5)
# Tests whose CSV already exists in results/ are skipped.
# usage: ./run_experiments.sh [runs per version, default 5]

set -euo pipefail
cd "$(dirname "$0")/.."

RUNS="${1:-5}"
PID=""
trap 'if [[ -n "$PID" ]]; then kill "$PID" 2>/dev/null || true; fi' EXIT
mkdir -p logs artifact3/results/final artifact3/kieker

if lsof -nP -iTCP:8989 -sTCP:LISTEN > /dev/null; then
  echo "Stop the GraphHopper server that's already running first" >&2
  exit 1
fi

R="com.graphhopper.routing"
E1="$R.Router"
E2="$E1;$R.ViaRouting;com.graphhopper.util.PathMerger"
E3="$E2;$R.CHPathCalculator;$R.DijkstraBidirectionCH;$R.AbstractBidirCHAlgo;$R.AbstractBidirAlgo"
E4="$E3;$R.ch.NodeBasedCHBidirPathExtractor;$R.ch.ShortcutUnpacker"
# exp5 = exp4 without AbstractBidirAlgo, which bike's search also uses
E5="$E2;$R.CHPathCalculator;$R.DijkstraBidirectionCH;$R.AbstractBidirCHAlgo;$R.ch.NodeBasedCHBidirPathExtractor;$R.ch.ShortcutUnpacker"

run_gh() {   # usage: run_gh <version> <kieker-folder> <classes>
  local jar="artifact2/graphhopper-$1.jar"
  if [[ "$1" == baseline ]]; then
    jar="graphhopper/web/target/graphhopper-web-12.0-SNAPSHOT.jar"
  fi
  mkdir -p "$2"
  KIEKER_SIGNATURES_INCLUDE="$3" exec java \
    -javaagent:tools/kieker-2.0.4-bytebuddy.jar \
    -Dkieker.monitoring.writer.filesystem.FileWriter.customStoragePath="$2" \
    -Xmx4g \
    -Ddw.graphhopper.datareader.file=data/sachsen-260101.osm.pbf \
    -Ddw.graphhopper.graph.location="graph-cache-$1" \
    -jar "$jar" server config.yml
}

run_test() {   # usage: run_test <name> <version> <classes>
  local out="artifact3/results/$1.csv"
  local log="logs/server_${1//\//_}.log"
  if [[ -f "$out" ]]; then return; fi

  echo "=== $1 ==="
  run_gh "$2" "artifact3/kieker/$1" "$3" > "$log" 2>&1 &
  PID=$!

  until curl -sf http://localhost:8989/health > /dev/null; do
    kill -0 "$PID" || { echo "Server failed, see $log" >&2; exit 1; }
    sleep 1
  done

  ./artifact3/execute.sh load results/partial.csv
  mv artifact3/results/partial.csv "$out"

  kill "$PID"          # normal stop, so Kieker writes its last records
  wait "$PID" || true
  PID=""
  du -sh "artifact3/kieker/$1"
}

# Part 1: experiments
for i in 1 2 3 4 5; do
  list="E$i"
  run_test "exp$i" baseline "${!list}"
done

# Part 2: final runs with exp5, alternating versions
for ((run = 1; run <= RUNS; run++)); do
  for v in baseline 1; do
    run_test "final/${v}_run${run}" "$v" "$E5"
  done
done
echo "All done"
